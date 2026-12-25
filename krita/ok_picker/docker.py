"""The OK Picker docker: Krita's own widgets and the picker's drawing surfaces, and the Krita connection. What an edit
means is in session.py (and hold.py under it); the colour calls into Krita are in kritaio.py."""

from krita import DockWidget, Krita

from . import areas, artcache, kritaio, layout, planes, registry
from .formats import COPY_FORMATS
from .models import hex_to_oklch
from .okcolor import rgb255
from .qt import (
    QAction,
    QApplication,
    QButtonGroup,
    QColor,
    QDockWidget,
    QEvent,
    QFrame,
    QHBoxLayout,
    QIcon,
    QLabel,
    QMainWindow,
    QMenu,
    QPixmap,
    QPoint,
    QPushButton,
    QScrollArea,
    QSize,
    QSizePolicy,
    Qt,
    QTimer,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from .session import MODELS, PLANE_IDS, STYLES, Session
from .sheet import PartsSheet
from .tools import Tools
from .widgets import (
    ColourField,
    MenuBox,
    NumField,
    Reflow,
    Surface,
    Swatch,
    SwatchRow,
    TrackBar,
    WheelSurface,
    chosen_colours,
)

NO_DOCUMENT = "Open a document to pick colours."
TOO_OLD = "Needs Krita 5.3.3 or later"
WRITE_FAILED = "Krita would not take the colour."
HOLD_VALUE_TIP = "Keeps this colour's value (its grey, Rec. 709) while hue and chroma move. Applies to every style."
HOLD_HUE_TIP = "Keeps the hue while you drag."
VALUE_TIP = "Rec. 709 luma: the grey a greyscale view shows. L and C change while this is held."
MAX_TIP = "Most chroma sRGB has here"
KEEP = 24  # art kept per kind
# a checked button must read at a glance in any theme: the theme's selection colours, made readable (widgets.chosen_colours)
CHECKED = "QToolButton:checked { background-color: %s; color: %s; }"


class ChannelRow:
    """A label, a track and a field for one channel of a model (the Sliders style, the OKLCH style)."""

    def __init__(self, docker, aside=None):
        self.docker = docker
        self.channel = None
        self.model = None
        self.index = 0
        self.widget = QWidget()
        h = QHBoxLayout(self.widget)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.label = QLabel()
        self.label.setMinimumWidth(10)
        self.track = TrackBar()
        self.field = NumField()
        self.aside = aside
        h.addWidget(self.label)
        h.addWidget(self.track, 1)
        if aside is not None:
            h.addWidget(aside)
        h.addWidget(self.field)
        self.track.on_begin = docker.session.begin
        self.track.on_drag = self._drag
        self.track.on_end = docker._end
        self.track.on_step = self._step
        self.field.committed.connect(self._typed)
        self.field.refused.connect(docker._refused)

    def show_channel(self, model, i, ch):
        self.model, self.index, self.channel = model, i, ch
        self.label.setText(ch.label)
        self.field.configure(ch.lo, ch.hi, ch.step, ch.precision, ch.unit, ch.wrap)
        self.field.set_value(ch.value)
        self.track.set_state(layout.track_frac(ch.value, *ch.span), ch.track, ch.reason())

    def _drag(self, frac, alt):
        ch = self.channel
        v = layout.track_value(
            frac, ch.span[0], ch.span[1], ch.step, ch.precision, ch.lo, ch.hi, ch.snap, self.track.bar().width(), alt
        )
        if v != ch.value:
            self.docker._edit(lambda s: s.set_channel(self.model, self.index, v))

    def _step(self, n):
        ch = self.channel
        v = min(ch.hi, max(ch.lo, round(ch.value + n * ch.step, 6)))
        if ch.wrap:
            v = (ch.value + n * ch.step) % ch.hi
        self.docker._gesture(lambda s: s.set_channel(self.model, self.index, v, True))

    def _typed(self, v):
        self.docker._gesture(lambda s: s.set_channel(self.model, self.index, v, True))


class Scroll(QScrollArea):
    """Scrolls up and down only: it is never narrower than what is in it, which nobody could reach otherwise."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def minimumSizeHint(self):
        bar = self.verticalScrollBar().sizeHint().width()
        inside = self.widget().minimumSizeHint().width() if self.widget() else 0
        return QSize(inside + bar, super().minimumSizeHint().height())

    def eventFilter(self, watched, e):
        if e.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, e)


class Docker(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OK Picker")
        self._view = None  # the View wrapper foregroundColorChanged is connected on: keep it alive
        self._usable = False
        self._syncing = False
        self._tint_colours = []
        self.arts = artcache.LRU(KEEP)
        self._note_timer = QTimer(self)
        self._note_timer.setSingleShot(True)
        self._note_timer.setInterval(30)
        self._note_timer.timeout.connect(self._show_notes)
        self._room_timer = QTimer(self)
        self._room_timer.setSingleShot(True)
        self._room_timer.setInterval(400)
        self._room_timer.timeout.connect(self._make_room)
        self._theme_timer = QTimer(self)
        self._theme_timer.setSingleShot(True)
        self._theme_timer.timeout.connect(self._restyle)
        self.session = Session(_Io(self), Krita.instance())
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.controls = QWidget()
        self.controls.setStyleSheet(self._chosen_style())
        scroll = self.scroll = Scroll()
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)
        outer.addWidget(self.message)
        outer.addWidget(self.controls)
        outer.addStretch(1)
        scroll.setWidget(root)
        self.parts, self.sheet, self._outer, self._arranged = {}, None, outer, None
        self._build(QVBoxLayout(self.controls))
        whole = QWidget()
        column = QVBoxLayout(whole)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(scroll, 1)
        column.addWidget(self.tools.notice)  # at the docker's lower edge: always in sight, and nothing above it moves
        self.setWidget(whole)
        self._status(NO_DOCUMENT, usable=False)
        self.refresh()
        self.tools.refresh()
        registry.DOCKERS.add(self)

    # ---- building ----

    def _part(self, pid):
        """The layout of one part of the picker: what the parts sheet shows, hides and moves."""
        box = self.parts[pid] = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(5)
        return v

    def _build(self, column):
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        s = self.session
        small = QSizePolicy.Policy.Fixed

        # the style switch, then the model (Square, Wheel, Sliders) or the plane (OKLCH)
        v = self._part("styles")
        self.style_buttons = {}
        group = QButtonGroup(self)
        for sid, label in STYLES:
            b = QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, small)
            b.setToolTip(label + " picker")
            b.clicked.connect(lambda _c=False, x=sid: self._on_style(x))
            group.addButton(b)
            self.style_buttons[sid] = b
        v.addWidget(Reflow(self.style_buttons.values(), 2))

        row = QHBoxLayout()
        row.setSpacing(4)
        self.model_label = QLabel("Model")
        self.model_box = MenuBox()
        for mid, label in MODELS:
            self.model_box.addItem(label, mid)
        self.model_box.setToolTip("The colour model of the area and its numbers")
        self.model_box.currentIndexChanged.connect(self._on_model)
        self.plane_buttons = {}
        pgroup = QButtonGroup(self)
        self.plane_label = QLabel("Plane")
        row.addWidget(self.model_label)
        row.addWidget(self.model_box, 1)
        row.addWidget(self.plane_label)
        for pid, label in PLANE_IDS:
            b = QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, small)
            b.setToolTip(
                {
                    "lc": "Lightness by chroma, at the hue",
                    "ch": "Chroma by hue, at the lightness",
                    "hl": "Hue by lightness, at the chroma",
                }[pid]
            )
            b.clicked.connect(lambda _c=False, x=pid: self._on_plane(x))
            pgroup.addButton(b)
            row.addWidget(b, 1)
            self.plane_buttons[pid] = b
        v.addLayout(row)

        # Square: the area, the bar of its third component
        v = self._part("area")
        self.area = Surface()
        self.area.on_begin, self.area.on_end = s.begin, self._end
        self.area.on_move = lambda u, w: self._edit(lambda x: x.area_move(self._kind(), u, w))
        self.area.on_key = lambda dx, dy, big: self._key(
            lambda x: x.area_key(self._kind(), dx * (10 if big else 1), dy * (10 if big else 1))
        )
        self.area.on_resize = self._update_area
        v.addWidget(self.area)
        self.bar = TrackBar()
        self.bar_channel = None
        self.bar.on_begin, self.bar.on_end = s.begin, self._end
        self.bar.on_drag = self._bar_drag
        self.bar.on_step = self._bar_step
        v.addWidget(self.bar)

        # Wheel
        self.wheel = WheelSurface()
        self.wheel.on_begin, self.wheel.on_end = s.begin, self._end
        self.wheel.on_hue = lambda h: self._edit(lambda x: x.ring_set(areas.area_kind(x.model, True), h))
        self.wheel.on_area = lambda u, w: self._edit(lambda x: x.area_move(areas.area_kind(x.model, True), u, w))
        self.wheel.on_key = lambda dx, dy, big: self._key(
            lambda x: x.area_key(areas.area_kind(x.model, True), dx * (10 if big else 1), dy * (10 if big else 1))
        )
        self.wheel.on_resize = self._update_wheel
        v.addWidget(self.wheel)

        # OKLCH: a plane
        self.plane = Surface(axes=True)
        self.plane.on_begin, self.plane.on_end = s.begin, self._end
        self.plane.on_move = lambda u, w: self._edit(lambda x: x.plane_move(u, w))
        self.plane.on_key = lambda dx, dy, big: self._key(lambda x: x.plane_key(dx, dy, big))
        self.plane.on_resize = self._update_plane
        v.addWidget(self.plane)
        # Sliders: a style of the area's, and a part of its own under the Square and the Wheel
        self.sliders = self._part("sliders").parentWidget()
        sv = self.sliders.layout()
        sv.setSpacing(3)
        self.slider_rows = [ChannelRow(self) for _ in range(4)]
        for r in self.slider_rows:
            sv.addWidget(r.widget)

        # the model's numbers under the Square and the Wheel
        v = self._part("numbers")
        self.nums = QWidget()
        h = QHBoxLayout(self.nums)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(3)
        self.num_labels, self.num_fields = [], []
        for i in range(4):
            lab, fld = QLabel(), NumField()
            fld.committed.connect(lambda x, i=i: self._gesture(lambda s_: s_.set_channel(s_.model, i, x, True)))
            fld.refused.connect(self._refused)
            h.addWidget(lab)
            h.addWidget(fld, 1)
            self.num_labels.append(lab)
            self.num_fields.append(fld)
        v.addWidget(self.nums)

        # OKLCH: L, C, H
        self.oklch = QWidget()
        ov = QVBoxLayout(self.oklch)
        ov.setContentsMargins(0, 0, 0, 0)
        ov.setSpacing(3)
        self.max_button = QToolButton()
        self.max_button.setText("Max")
        self.max_button.setToolTip(MAX_TIP)
        self.max_button.clicked.connect(lambda _c=False: self._gesture(lambda x: x.max_chroma()))
        spacer = QWidget()
        spacer.setFixedWidth(self.max_button.sizeHint().width())
        asides = (spacer, self.max_button, QWidget())
        asides[2].setFixedWidth(self.max_button.sizeHint().width())
        self.oklch_rows = [ChannelRow(self, a) for a in asides]
        for r in self.oklch_rows:
            ov.addWidget(r.widget)
        v.addWidget(self.oklch)

        # the hold row: Hold value, Value, Hold hue, Match
        v = self._part("holds")
        self.hold_value = QToolButton()
        self.hold_value.setText("Hold value")
        self.hold_value.setCheckable(True)
        self.hold_value.setToolTip(HOLD_VALUE_TIP)
        self.hold_value.clicked.connect(lambda on: registry.set_hold("value", on))
        self.hold_hue = QToolButton()
        self.hold_hue.setText("Hold hue")
        self.hold_hue.setCheckable(True)
        self.hold_hue.setToolTip(HOLD_HUE_TIP)
        self.hold_hue.clicked.connect(lambda on: registry.set_hold("hue", on))
        self.value_box = QWidget()
        vh = QHBoxLayout(self.value_box)
        vh.setContentsMargins(0, 0, 0, 0)
        vh.setSpacing(3)
        self.value_label = QLabel("Value")
        self.value_field = NumField(0, 100, 0.5, 1)
        self.value_field.setToolTip(VALUE_TIP)
        self.value_field.committed.connect(lambda x: self._gesture(lambda s_: s_.set_value_pct(x)))
        self.value_field.refused.connect(self._refused)
        vh.addWidget(self.value_label)
        vh.addWidget(self.value_field, 1)
        self.match_button = QToolButton()
        self.match_button.setText("Match")
        self.match_button.setToolTip("Set this colour's value to another colour's")
        self.match_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.match_menu = QMenu(self.match_button)
        self.match_menu.aboutToShow.connect(self._fill_match)
        self.match_button.setMenu(self.match_menu)
        v.addWidget(Reflow((self.hold_value, self.value_box, self.hold_hue, self.match_button)))

        # the colour field and Copy as
        v = self._part("hex")
        row = QHBoxLayout()
        row.setSpacing(4)
        self.colour_edit = ColourField()
        self.colour_edit.setToolTip("Type any colour: hex, rgb(), hsl(), oklch(), a name ...")
        self.colour_edit.returnPressed.connect(self._on_colour)
        self.colour_edit.left.connect(self._colour_left)
        self.copy_button = QToolButton()
        self.copy_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.copy_button.clicked.connect(lambda _c=False: self._copy())
        self.copy_menu = QMenu(self.copy_button)
        self.copy_actions = {}
        for fid, label in COPY_FORMATS:
            a = QAction(label, self.copy_menu)
            a.setCheckable(True)
            a.triggered.connect(lambda _c=False, f=fid: self._copy(f))
            self.copy_menu.addAction(a)
            self.copy_actions[fid] = a
        self.copy_button.setMenu(self.copy_menu)
        row.addWidget(self.colour_edit, 1)
        row.addWidget(self.copy_button)
        v.addLayout(row)

        # the notes, and the way out of a colour outside sRGB
        self.notes = QWidget()  # after the colour field's place, shown with it or without
        v = QVBoxLayout(self.notes)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(5)
        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.use_srgb = QPushButton("Use sRGB colour")
        self.use_srgb.setToolTip("Make the colour sRGB shows for this one the colour")
        self.use_srgb.clicked.connect(lambda _c=False: self._gesture(lambda x: x.use_srgb()))
        v.addWidget(self.use_srgb)

        # the swatches: the colour Krita has and the one before; tints; recent colours
        v = self._part("current")
        row = QHBoxLayout()
        row.setSpacing(2)
        self.swatch = Swatch()
        self.swatch.setToolTip("Current colour")
        self.previous = Swatch(clickable=True, goes_back=True)
        self.previous.setFixedWidth(44)
        self.previous.setToolTip("Previous colour: click to go back to it, click again to swap")
        self.previous.clicked.connect(lambda: self._gesture(lambda x: x.go_previous()))
        row.addWidget(self.swatch, 1)
        row.addWidget(self.previous)
        v.addLayout(row)
        self.tint_row = SwatchRow(9)
        self.tint_row.clicked.connect(self._on_tint)
        self._captioned("tints", "Tints", self.tint_row)
        self.recent_row = SwatchRow(12)
        self.recent_row.clicked.connect(self._on_recent)
        self._captioned("recent", "Recent", self.recent_row)
        self.tools = Tools(self)
        column.addWidget(self.tools)
        self.arrange()

    def _captioned(self, pid, text, widget):
        row = QHBoxLayout()
        row.setSpacing(4)
        label = QLabel(text)
        label.setMinimumWidth(label.fontMetrics().horizontalAdvance("Recent") + 2)
        row.addWidget(label)
        row.addWidget(widget, 1)
        self._part(pid).addLayout(row)

    def arrange(self):
        """The parts shown and the pinned tools, in the order kept in the settings; the tabs come last."""
        kept = self.tools.state.parts
        if self.sheet:
            self.sheet.refresh()
        now = (tuple(kept["order"]), tuple(kept["on"]))
        if now == self._arranged:
            return
        self._arranged, column, at = now, self.controls.layout(), 0
        for pid in kept["order"]:
            w = self.parts.get(pid) or (self.tools.tool(pid) if pid in kept["on"] else None)
            for x in filter(None, (w, self.notes if pid == "hex" else None)):
                column.insertWidget(at, x)
                at += 1
        self.refresh()

    def show_sheet(self):
        """The parts sheet in the picker's place, until Done."""

        def done():
            sheet, self.sheet = self.sheet, None
            sheet.hide()
            sheet.deleteLater()
            self.controls.show()

        self.sheet = PartsSheet(self.tools.state, self.tools.use_preset, done)
        self.sheet.setStyleSheet(self._chosen_style())
        self._outer.insertWidget(1, self.sheet)
        self.controls.hide()

    def showEvent(self, e):
        super().showEvent(e)
        self._watch_room()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._watch_room()

    def _watch_room(self):
        """Krita lays its window out in several steps when it starts: the docker's height counts once it rests."""
        if not registry.has_room():
            self._room_timer.start()

    def _make_room(self):
        """New in a column Krita gives the docker a strip with no colour in it. Then it takes the height of its picker from
        the others, once; after that, and after the first colour picked in it, its height is the user's."""
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._room_timer.start()
            return
        area, column = self.parts["area"], self.parentWidget()
        if registry.has_room() or self.isFloating() or not area.isVisible() or not isinstance(column, QMainWindow):
            return
        needed = area.mapTo(self, QPoint(0, area.height())).y()
        others = [d for d in column.findChildren(QDockWidget) if d is not self and self._shares_column(d)]
        if self.height() >= needed or not others:
            return
        registry.keep_room()
        room = sum(d.height() for d in others)
        left = max(0, room + self.height() - needed) / room
        heights = [round(d.height() * left) for d in others]
        column.resizeDocks([self, *others], [needed, *heights], Qt.Orientation.Vertical)

    def _shares_column(self, dock):
        """Whether a docker is above or below this one. Behind another as a tab it has a place far outside."""
        return dock.isVisible() and not dock.isFloating() and dock.x() == self.x() and dock.width() == self.width()

    def _chosen_style(self):
        return CHECKED % tuple(c.name() for c in chosen_colours(self.palette()))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.PaletteChange:
            self._theme_timer.start()

    def _restyle(self):
        """Another theme: under a style sheet Qt keeps the colours it had, until the sheet is set again."""
        for w in filter(None, (self.controls, self.sheet)):
            w.setStyleSheet(self._chosen_style())
        self.tools.soon()

    # ---- Krita ----

    def canvasChanged(self, canvas):
        # canvas is None when the last view closes; the old view may be half destroyed by then,
        # so it is only disconnected, never called
        self._disconnect()
        if canvas is None:
            self._status(NO_DOCUMENT, usable=False)
            return
        view = canvas.view()
        if view is None:
            self._status(NO_DOCUMENT, usable=False)
        else:
            signal = getattr(view, "foregroundColorChanged", None)
            if signal is None:
                self._status(TOO_OLD, usable=False)
            else:
                self._view = view
                signal.connect(self._on_krita_color)
                view.backgroundColorChanged.connect(self.tools.soon)  # an end of Mix may follow it
                self._status("", usable=True)
                self.session.adopt(
                    kritaio.read_foreground(view)
                )  # a new view has its own colour; reading it is not picking
        self.refresh()

    def _disconnect(self):
        view, self._view = self._view, None
        if view is not None:
            try:
                view.foregroundColorChanged.disconnect(self._on_krita_color)
                view.backgroundColorChanged.disconnect(self.tools.soon)
            except (RuntimeError, TypeError):
                pass  # the view is already gone

    def _fresh_view(self):
        canvas = self.canvas()
        return canvas.view() if canvas is not None else None

    def _on_krita_color(self):
        # a colour picked outside, or the echo of one of ours (which changes nothing)
        if self.session.external(kritaio.read_foreground(self._fresh_view())):
            self.refresh()

    def write_color(self, rgb16):
        return kritaio.write_foreground(self._fresh_view(), rgb16)

    def set_hold(self, which, on):
        """Called for every docker by the Hold value and Hold hue actions (and the buttons)."""
        (self.session.set_hold_value if which == "value" else self.session.set_hold_hue)(on)
        self.refresh()

    def _status(self, text, usable):
        self._usable = usable
        self.controls.setEnabled(usable)
        self.message.setText(text)
        self.message.setVisible(bool(text))

    # ---- edits ----

    def _kind(self):
        return areas.area_kind(self.session.model)

    def _edit(self, fn):
        """One move of a drag in progress."""
        if fn(self.session):
            self.refresh()

    def _key(self, fn):
        if fn(self.session):
            self.refresh()

    def _end(self):
        self.session.end()
        self._used()
        self.refresh()

    def _gesture(self, fn):
        """A one-shot edit: it is its own gesture, so Previous and Recent see it."""
        with self.session.gesture():
            fn(self.session)
        self._used()
        self.refresh()

    def _used(self):
        """A colour was picked in Krita's column: the docker is high enough there for whoever did it."""
        if not self.isFloating():
            registry.keep_room()

    def _refused(self, why):
        self.session.message = why
        self.refresh()

    def _on_style(self, sid):
        self.session.set_style(sid)
        self.refresh()

    def _on_model(self, _i):
        if self._syncing:
            return
        self.session.set_model(self.model_box.currentData())
        self.refresh()

    def _on_plane(self, pid):
        self.session.set_plane(pid)
        self.refresh()

    def _on_colour(self):
        s = self.session
        ok = s.set_text(self.colour_edit.text())
        if ok:
            self.colour_edit.taken()
        self.refresh()
        if ok:
            self.colour_edit.selectAll()

    def _colour_left(self):
        self.session.message = None
        self.refresh()

    def _on_tint(self, i):
        base = self._tint_base()
        c = self.session.tints(base)[1][i]
        self.tools.take("tints", base, c)

    def _tint_base(self):
        """The tints stay where they are while the current colour is the one picked from them."""
        return self.tools.state.base_for("tints", self.session.value)

    def _on_recent(self, i):
        if i < len(self.session.recent):
            h = self.session.recent[i]
            self._gesture(lambda s: s.choose_hex(h))

    def _bar_drag(self, frac, alt):
        ch = self.bar_channel
        v = layout.track_value(
            frac, ch.span[0], ch.span[1], ch.step, ch.precision, ch.lo, ch.hi, ch.snap, self.bar.bar().width(), alt
        )
        if v != ch.value:
            self._edit(lambda s: s.set_channel(*self._bar_target(), v))

    def _bar_target(self):
        kind = self._kind()
        return kind, (2 if kind == "oklch" else 0)

    def _bar_step(self, n):
        ch = self.bar_channel
        v = (ch.value + n * ch.step) % ch.hi if ch.wrap else min(ch.hi, max(ch.lo, ch.value + n * ch.step))
        self._gesture(lambda s: s.set_channel(*self._bar_target(), v, True))

    def _copy(self, fmt=None):
        if fmt:
            self.session.set_copy_format(fmt)
        QApplication.clipboard().setText(self.copy_text())
        self.refresh()

    def copy_text(self):
        return self.session.copy_text()

    def _fill_match(self):
        menu = self.match_menu
        menu.clear()
        s = self.session
        bg = kritaio.read_background(self._fresh_view())
        menu.addSection("Match the value of")
        for label, rgb, value in s.match_items(bg):
            pm = QPixmap(14, 14)
            pm.fill(Qt.GlobalColor.black)
            pm.fill(_qcolor(rgb))
            a = QAction(QIcon(pm), "%s    %.1f" % (label, value * 100), menu)
            a.triggered.connect(lambda _c=False, t=value: self._gesture(lambda x: x.match_value(t)))
            menu.addAction(a)
        if bg is None and not s.recent:
            menu.addAction("Nothing to match yet").setEnabled(False)

    # ---- showing ----

    def refresh(self):
        if self._syncing:
            return  # a drag that ends because its surface is being hidden: the refresh under way shows what it did
        s = self.session
        self._syncing = True
        try:
            self._refresh(s)
        finally:
            self._syncing = False

    def _refresh(self, s):
        style = s.style
        for sid, b in self.style_buttons.items():
            b.setChecked(sid == style)
        ok = style == "oklch"
        self.model_label.setVisible(not ok)
        self.model_box.setVisible(not ok)
        self.plane_label.setVisible(ok)
        for pid, b in self.plane_buttons.items():
            b.setVisible(ok)
            b.setChecked(pid == s.plane)
        if self.model_box.currentData() != s.model:
            self.model_box.setCurrentIndex(self.model_box.findData(s.model))
        sq, wh, sl = style == "square", style == "wheel", style == "sliders"
        on = set(self.tools.state.parts["on"])
        rows = ("area" if sl else "sliders") in on and not ok  # the Sliders style is the area's own sliders
        for pid, w in self.parts.items():
            w.setVisible(rows if pid == "sliders" else pid in on and not (sl and pid in ("area", "numbers")))
        for w, shown in (
            (self.area, sq),
            (self.bar, sq),
            (self.wheel, wh),
            (self.nums, sq or wh),
            (self.plane, ok),
            (self.oklch, ok),
        ):
            w.setVisible(shown)
        if "area" not in on:
            pass
        elif sq:
            self._update_area()
        elif wh:
            self._update_wheel()
        elif ok:
            self._update_plane()
        if sq or wh:
            fields = s.fields()
            for i in range(len(self.num_fields)):  # one that stays is never hidden, or it loses the keyboard
                self.num_labels[i].setVisible(i < len(fields))
                self.num_fields[i].setVisible(i < len(fields))
            for i, ch in enumerate(fields):
                self.num_labels[i].setText(ch.label)
                f = self.num_fields[i]
                f.configure(ch.lo, ch.hi, ch.step, ch.precision, ch.unit, ch.wrap)
                f.set_value(ch.value)
        if rows:
            chs = s.channels()
            for i, row in enumerate(self.slider_rows):
                row.widget.setVisible(i < len(chs))
                if i < len(chs):
                    row.show_channel(s.model, i, chs[i])
        if ok:
            chs = s.channels("oklch")
            for i, row in enumerate(self.oklch_rows):
                row.show_channel("oklch", i, chs[i])
        # the hold row
        self.hold_value.setChecked(s.state.value_lock)
        self.hold_hue.setChecked(s.state.hue_lock)
        self.value_field.set_value(s.value_pct())
        # the colour, the notes, the swatches
        self.colour_edit.show_code(s.hex())
        for fid, a in self.copy_actions.items():
            a.setChecked(fid == s.copy_format)
        label = dict(COPY_FORMATS)[s.copy_format]
        self.copy_button.setText("Copy " + label)
        self.copy_button.setToolTip("Copy the colour as %s; the arrow picks another format" % label)
        self._show_notes()
        self.swatch.set_colour(_rgb255(s.value))
        self.previous.set_colour(_rgb255(s.previous if s.previous else s.value))
        rgbs, ts, _near = s.tints(self._tint_base())
        self.tint_row.set_cells([(c, "Set the colour to a tint at L %.0f" % (t[0] * 100)) for c, t in zip(rgbs, ts)])
        self.recent_row.set_cells([(rgb255(hex_to_oklch(h)), h.upper()) for h in s.recent])
        self.tools.soon()

    def _show_notes(self):
        """The notes, once no button is held down: coming or going in the middle of a press they would move what is pressed
        from under the pointer."""
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._note_timer.start()
            return
        s = self.session
        lines = ([s.message] if s.message else []) + s.notes() + ([] if s.write_ok else [WRITE_FAILED])
        self.note.setText("\n".join(lines))
        self.note.setVisible(bool(lines))
        self.use_srgb.setVisible(s.outside_srgb())
        self.notes.setVisible(bool(lines) or s.outside_srgb())

    def _update_area(self):
        s = self.session
        if s.style != "square":
            return
        info = s.area_info()
        r = self.area.art_rect()
        gw, gh = layout.grid_dims(r.width(), r.height())
        art = self.arts.get(
            artcache.area_key(info.kind, info.ref, gw, gh), lambda: artcache.build_area(info.kind, info.ref, gw, gh)
        )
        self.area.setToolTip(info.name)
        self.area.set_scene(art, info.u, info.v, info.line)
        ch = info.bar
        self.bar_channel = ch
        self.bar.set_state(layout.track_frac(ch.value, *ch.span), ch.track, ch.reason())

    def _update_wheel(self):
        s = self.session
        if s.style != "wheel":
            return
        info = s.area_info(wheel=True)
        geo, _ox, _oy = self.wheel.geometry_box()
        sq = geo["square"]
        gw, gh = layout.grid_dims(sq, sq)
        art = self.arts.get(
            artcache.area_key(info.kind, info.ref, gw, gh), lambda: artcache.build_area(info.kind, info.ref, gw, gh)
        )
        self.wheel.setToolTip(info.name)
        self.wheel.set_scene(art, info.u, info.v, info.ring, info.line, hue_locked=s.state.hue_lock)

    def _update_plane(self):
        s = self.session
        if s.style != "oklch":
            return
        info = s.plane_info()
        r = self.plane.art_rect()
        gw, gh = layout.grid_dims(r.width(), r.height())
        key = info.key[:-2] + (gw, gh)
        art = self.arts.get(key, lambda: artcache.build_plane(key))
        xs, ys = planes.plane_ticks(info.pid, info.axis)
        ticks = [(f, label) for _v, label, f in xs]
        cross = "v" if info.carrier else "both"
        self.plane.set_scene(art, info.u, info.v, info.line, info.empty_text if art.empty else "", cross, ticks, ys)
        legend = (
            "Solid line: sRGB edge. Dashed: P3 edge."
            if not (info.pid == "ch" and s.state.on())
            else "Solid line: sRGB edge."
        )
        self.plane.setToolTip(info.caption + "\n" + legend)


def _qcolor(rgb):
    return QColor(*(round(v) for v in rgb))


def _rgb255(o):
    return rgb255(o)


class _Io:
    """What the session writes through: the docker's Krita view, looked up fresh for each write."""

    def __init__(self, docker):
        self.docker = docker

    def write(self, rgb16):
        return self.docker.write_color(rgb16)
