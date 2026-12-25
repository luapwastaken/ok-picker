"""The pieces the colour tools are built from: buttons that open menus, sliders, swatches that wrap, colour strips, a layout
that flows, and the runner that does slow work in slices. Colours come from the widget's palette; a state is shown by a
change of background or a ring all round."""

import math
import time

from .qt import (
    QAction,
    QButtonGroup,
    QColor,
    QHBoxLayout,
    QIcon,
    QLabel,
    QLayout,
    QMenu,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPoint,
    QRect,
    QRectF,
    QSize,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QStyleOptionToolButton,
    Qt,
    QTimer,
    QToolButton,
    QWidget,
    event_pos,
    pyqtSignal,
)
from .space import hex_of
from .value import grey_of, value_of
from .widgets import NumField, OwnKeys, _halo, _ink, _role, chosen_colours, quiet_ink

GAP = 4
CHIP, CHIP_GAP = 28, 3  # a swatch is at least this wide: a row too narrow for them splits into even rows


def qcolour(o):
    return QColor(hex_of(tuple(o)))


def _policy(w, tall=False):
    policy = QSizePolicy(
        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred if tall else QSizePolicy.Policy.Fixed
    )
    policy.setHeightForWidth(tall)
    w.setSizePolicy(policy)


def small_font(w):
    f = w.font()
    f.setPointSizeF(max(6.0, f.pointSizeF() * 0.85))
    return f


def paint_bands(p, rect, colours):
    """Colours side by side, filling `rect` to the pixel."""
    n = len(colours)
    for i, c in enumerate(colours):
        a, b = round(rect.left() + rect.width() * i / n), round(rect.left() + rect.width() * (i + 1) / n)
        p.fillRect(QRect(a, round(rect.top()), b - a, round(rect.height())), qcolour(c))


def bands_icon(colours, w=14):
    pm = QPixmap(w, 14)
    p = QPainter(pm)
    paint_bands(p, QRectF(0, 0, w, 14), colours)
    p.end()
    return QIcon(pm)


# ── menus ───────────────────────────────────────────────────────────────────────────────────────


class Menu(QMenu):
    """A menu, or one inside another. `button` is what opened it, if a button did: pressed again it only closes the menu.
    Qt would pass that press on to the button, and the menu would open anew."""

    def __init__(self, parent, button=None):
        super().__init__(parent)
        self.button = button

    def mousePressEvent(self, e):
        if self.button:
            at = self.button.mapFromGlobal(self.mapToGlobal(event_pos(e).toPoint()))
            menu = self
            while isinstance(menu, QMenu):
                menu.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, self.button.rect().contains(at))
                menu = menu.parentWidget()
        super().mousePressEvent(e)


class Item:
    """A menu line: its words, what it does, and maybe a check mark, colours beside it, or a submenu."""

    def __init__(self, label, fn=None, checked=None, colours=None, enabled=True, sub=None):
        self.label, self.fn, self.checked, self.colours, self.enabled, self.sub = (
            label,
            fn,
            checked,
            colours,
            enabled,
            sub,
        )


def fill(menu, items):
    """`items`: Item, a string (a heading) or None (a line)."""
    for it in items:
        if it is None:
            menu.addSeparator()
            continue
        if isinstance(it, str):
            menu.addSection(it)
            continue
        text = it.label.replace("&", "&&")
        if it.sub is not None:
            sub = fill(Menu(menu, getattr(menu, "button", None)), it.sub)
            sub.setTitle(text)
            sub.setEnabled(it.enabled)
            menu.addMenu(sub)
            continue
        a = QAction(text, menu)
        if it.colours:
            a.setIcon(bands_icon(it.colours, 14 if len(it.colours) == 1 else 28))
        if it.checked is not None:
            a.setCheckable(True)
            a.setChecked(it.checked)
        a.setEnabled(it.enabled)
        a.triggered.connect(lambda _c=False, f=it.fn: f())
        menu.addAction(a)
    return menu


def popup(owner, items, at=None):
    """A menu at a point of `owner`, or beside it when `owner` is the button that opens it."""
    menu = fill(Menu(owner, owner if at is None else None), items)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    menu.popup(_beside(owner, menu.sizeHint().height()) if at is None else owner.mapToGlobal(at))


def _beside(button, height):
    """Where a menu this high goes: under its button, or over it where the screen ends. On top of the button the second press
    of a double click would choose a line."""
    screen = button.screen().availableGeometry()
    below, above = button.mapToGlobal(QPoint(0, button.height())), button.mapToGlobal(QPoint(0, -height))
    if below.y() + height > screen.bottom() and above.y() >= screen.top():
        return above
    return below


# ── buttons ─────────────────────────────────────────────────────────────────────────────────────


class Once(QToolButton):
    """A double click on it is one press; and where it comes up under something just pressed, the second press of that double
    click is not for it."""

    def mouseDoubleClickEvent(self, e):
        e.accept()


def button(text, fn, checkable=False, tip="", wide=False, once=False):
    b = Once() if once else QToolButton()
    b.setText(text)
    b.setToolTip(tip)
    b.setCheckable(checkable)
    if wide:
        b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    b.clicked.connect(lambda _c=False: fn())
    return b


def menu_button(text, items, tip=""):
    """A button that opens a menu made when it is pressed."""
    b = button(text, lambda: popup(b, b.items()), tip=tip)
    b.items = items
    return b


class Drawn(QToolButton):
    """A native button with its own contents. The checked state is the button's background."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event):
        opt = QStyleOptionToolButton()
        self.initStyleOption(opt)
        opt.text = ""
        p = QPainter(self)
        self.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, opt, p, self)
        if not self.isEnabled():
            p.setOpacity(0.5)
        chosen = self.isChecked()
        self.draw(p, chosen_colours(self.palette())[1] if chosen else _role(self, QPalette.ColorRole.ButtonText))

    def words(self, p, rect, text, ink, font=None):
        p.setFont(font or self.font())
        p.setPen(ink)
        align = int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        p.drawText(rect, align, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width())))


class Pick(Drawn):
    """A small label over a value in words, a colour, or both; pressing it opens a menu."""

    def __init__(self, label, items):
        super().__init__()
        self.label, self.items = label, items
        self.value, self.colour = "", None
        self.clicked.connect(lambda _c=False: popup(self, self.items()))

    def show_value(self, value="", colour=None):
        if (value, colour) != (self.value, self.colour):
            self.value, self.colour = value, colour
            self.setToolTip(f"{self.label}: {value or hex_of(tuple(colour)).upper()}")
            self.update()

    def sizeHint(self):
        return QSize(60, self.fontMetrics().height() * 2 + 6)

    def minimumSizeHint(self):
        return QSize(28, self.sizeHint().height())

    def draw(self, p, ink):
        half = (self.height() - 6) / 2
        r = QRectF(5, 2, self.width() - 9, half + 1)
        self.words(p, r, self.label, quiet_ink(self.palette()), small_font(self))
        r = r.translated(0, half + 1)
        if self.colour:
            side = 11 if self.value else r.width()
            box = QRectF(r.left(), r.center().y() - 5.5, side, 11)
            p.fillRect(box, qcolour(self.colour))
            p.setPen(QPen(_role(self, QPalette.ColorRole.Mid), 1))
            p.drawRect(box)
            r.setLeft(r.left() + side + 5)
        if self.value:
            self.words(p, r, self.value, ink)


class BandButton(Drawn):
    """Rows of colours side by side, with a caption under them."""

    MARGIN, TOP, GAP = 5, 4, 2

    def __init__(self, fn, checkable=False, band=11):
        super().__init__()
        self.rows, self.caption, self.band, self.faded = [], "", band, False
        self.pressed_colour = None  # the one under the pointer when it was pressed with the mouse
        self.setCheckable(checkable)
        self.clicked.connect(lambda _c=False: fn(self))

    def show_rows(self, rows, caption="", faded=False):
        if (rows, caption, faded) != (self.rows, self.caption, self.faded):
            self.rows, self.caption, self.faded = rows, caption, faded
            self.setToolTip(caption)
            self.updateGeometry()
            self.update()

    def colour_at(self, point):
        """The colour at a point, or None beside them."""
        row, below = divmod(point.y() - self.TOP, self.band + self.GAP)
        along = (point.x() - self.MARGIN) / max(1, self.width() - 2 * self.MARGIN)
        if not (0 <= row < len(self.rows) and below < self.band and 0 <= along < 1):
            return None
        colours = self.rows[int(row)]
        return colours[int(along * len(colours))]

    def mousePressEvent(self, e):
        self.pressed_colour = self.colour_at(event_pos(e))
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.pressed_colour = None

    def sizeHint(self):
        words = self.fontMetrics().height() + 2 if self.caption else 0
        return QSize(80, 2 * self.TOP + max(1, len(self.rows)) * (self.band + self.GAP) - self.GAP + words)

    def minimumSizeHint(self):
        return QSize(40, self.sizeHint().height())

    def draw(self, p, ink):
        if self.faded:
            p.setOpacity(0.4)
        y, width = self.TOP, self.width() - 2 * self.MARGIN
        for colours in self.rows:
            paint_bands(p, QRectF(self.MARGIN, y, width, self.band), colours)
            y += self.band + self.GAP
        if self.caption:
            self.words(p, QRectF(self.MARGIN, y, width, self.fontMetrics().height()), self.caption, ink)


class Switch(QWidget):
    """Two or more choices, one of them on."""

    def __init__(self, options, fn):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        group = QButtonGroup(self)
        self.buttons = {}
        for v, label in options:
            b = button(label, lambda v=v: fn(v), True, wide=True)
            group.addButton(b)
            row.addWidget(b, 1)
            self.buttons[v] = b

    def show_value(self, v):
        self.buttons[v].setChecked(True)


class _Slider(OwnKeys, QSlider):
    """Where 0 is in the middle the bar fills from there: filled from its left end it looked half turned up at 0."""

    def paintEvent(self, e):
        if not self.minimum() < 0 < self.maximum():
            return super().paintEvent(e)
        whole, part, style = QStyle.ComplexControl.CC_Slider, QStyle.SubControl, self.style()
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove, handle = (
            style.subControlRect(whole, opt, x, self) for x in (part.SC_SliderGroove, part.SC_SliderHandle)
        )
        room = groove.width() - handle.width()
        middle = groove.x() + handle.width() / 2 + room * -self.minimum() / (self.maximum() - self.minimum())
        now = handle.x() + handle.width() / 2
        p = QPainter(self)
        opt.subControls = part.SC_SliderGroove
        opt.sliderPosition = self.minimum()
        style.drawComplexControl(whole, opt, p, self)
        opt.sliderPosition = self.maximum()
        p.setClipRect(QRectF(min(middle, now), 0, abs(now - middle), self.height()))
        style.drawComplexControl(whole, opt, p, self)
        p.setClipping(False)
        opt.subControls = part.SC_SliderHandle
        opt.sliderPosition = self.sliderPosition()
        style.drawComplexControl(whole, opt, p, self)

    def wheelEvent(self, e):
        e.ignore()  # the docker scrolls; a slider on the way must not change


class Slide(QWidget):
    """A label, a slider and a number, in whole steps or in `step`s."""

    LABEL = "Translucency"  # every label column is as wide as the widest

    def __init__(self, label, lo, hi, unit, fn, step=1):
        super().__init__()
        self.step = step
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        name = QLabel(label)
        name.setFixedWidth(name.fontMetrics().horizontalAdvance(self.LABEL) + 2)
        self.slider = _Slider(Qt.Orientation.Horizontal)
        self.slider.setMinimumWidth(40)
        self.slider.setPageStep(10)
        self.field = NumField(lo, hi, step, 0 if step == 1 else 1, unit)
        self.field.setFixedWidth(self.field.minimumWidth())
        self.field.setToolTip(f"{label}, {unit}" if unit else label)
        self.span(lo, hi)
        row.addWidget(name)
        row.addWidget(self.slider, 1)
        row.addWidget(self.field)
        self.slider.valueChanged.connect(lambda v: fn(v * step))
        self.field.committed.connect(lambda v: fn(round(v / step) * step))

    def span(self, lo, hi):
        """Another range. The slider's own clamping is not an edit."""
        self.slider.blockSignals(True)
        self.slider.setRange(round(lo / self.step), round(hi / self.step))
        self.slider.blockSignals(False)
        self.field.lo, self.field.hi = lo, hi

    def show_value(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(round(v / self.step))
        self.slider.blockSignals(False)
        self.field.set_value(v)


class Words(QLabel):
    """A label that gives way: text too long for its place ends in dots, and shows whole as a tooltip."""

    def __init__(self, text="", faint=False):
        super().__init__(text)
        self.faint = faint
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self):
        return QSize(10, super().minimumSizeHint().height())

    def paintEvent(self, _event):
        p = QPainter(self)
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        self.setToolTip(self.text() if text != self.text() else "")
        p.setPen(quiet_ink(self.palette()) if self.faint else _ink(self))
        if not self.isEnabled():
            p.setOpacity(0.5)
        p.drawText(self.rect(), int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), text)


# ── colours ─────────────────────────────────────────────────────────────────────────────────────


class Bands(QWidget):
    """A ramp or a palette at a glance."""

    def __init__(self, height=14):
        super().__init__()
        self.colours = []
        self.setFixedHeight(height)
        _policy(self)

    def show_colours(self, colours):
        if colours != self.colours:
            self.colours = colours
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        if not self.isEnabled():
            p.setOpacity(0.5)
        if self.colours:
            paint_bands(p, QRectF(self.rect()), self.colours)


class Chips(QWidget):
    """Swatches to pick from, in rows that come out even; a ring marks the current colour, a dot the base. With `greys` the
    grey each one becomes is under it. A right click opens a swatch's menu, where it has one."""

    picked = pyqtSignal(int)

    def __init__(self, height=22, greys=False, menu=None, widest=0):
        super().__init__()
        self.high, self.greys, self.menu, self.widest = height, greys, menu, widest
        self.cells, self.names, self.current, self.base = [], [], "", None
        self.setMouseTracking(True)
        _policy(self, True)

    def show_chips(self, colours, current, names=None, base=None):
        now = (list(colours), list(names or []), hex_of(tuple(current)), base)
        if now != (self.cells, self.names, self.current, self.base):
            size = len(self.cells)
            self.cells, self.names, self.current, self.base = now
            if len(self.cells) != size:
                self.updateGeometry()
            self.update()

    def _grid(self, w):
        """(columns, rows) for a width."""
        n = max(1, len(self.cells))
        rows = max(1, math.ceil((n * (CHIP + CHIP_GAP) - CHIP_GAP) / max(1, w)))
        cols = max(1, math.ceil(n / rows))
        return cols, math.ceil(n / cols)

    def _row(self):
        return self.high + (8 if self.greys else 0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        rows = self._grid(w)[1]
        return rows * self._row() + (rows - 1) * CHIP_GAP

    def sizeHint(self):
        return QSize(200, self.heightForWidth(max(1, self.width())))

    def minimumSizeHint(self):
        return QSize(60, self._row())

    def rect_of(self, i):
        cols = self._grid(self.width())[0]
        w = (self.width() - CHIP_GAP * (cols - 1)) / cols
        w = min(w, self.widest) if self.widest else w
        return QRectF(i % cols * (w + CHIP_GAP), i // cols * (self._row() + CHIP_GAP), w, self.high)

    def at(self, pos):
        return next(
            (i for i in range(len(self.cells)) if self.rect_of(i).adjusted(0, 0, CHIP_GAP, CHIP_GAP).contains(pos)),
            None,
        )

    def mousePressEvent(self, e):
        i = self.at(event_pos(e))
        if i is None:
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(i)
        elif e.button() == Qt.MouseButton.RightButton and self.menu:
            popup(self, self.menu(i), self.rect_of(i).bottomLeft().toPoint())

    def mouseMoveEvent(self, e):
        i = self.at(event_pos(e))
        tip = "" if i is None else hex_of(tuple(self.cells[i])).upper()
        if i is not None and i < len(self.names) and self.names[i]:
            tip = f"{self.names[i]}, {tip}"
        self.setCursor(Qt.CursorShape.PointingHandCursor if tip else Qt.CursorShape.ArrowCursor)
        self.setToolTip(tip)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.5)
        ink, halo, mid = _ink(self), _halo(self), _role(self, QPalette.ColorRole.Mid)
        for i, c in enumerate(self.cells):
            r = self.rect_of(i)
            p.fillRect(r, qcolour(c))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(mid, 1))
            p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
            if hex_of(tuple(c)) == self.current:
                p.setPen(QPen(ink, 2))
                p.drawRect(r.adjusted(1, 1, -1, -1))
                p.setPen(QPen(halo, 1))
                p.drawRect(r.adjusted(2.5, 2.5, -2.5, -2.5))
            if i == self.base:
                p.setPen(QPen(halo, 1))
                p.setBrush(ink)
                p.drawEllipse(r.center(), 3, 3)
            if self.greys:
                p.fillRect(QRectF(r.left(), r.bottom() + 3, r.width(), 5), qcolour(grey_of(value_of(c))))


# ── layout ──────────────────────────────────────────────────────────────────────────────────────


class Flow(QLayout):
    """Widgets one after another, on to the next line where they don't fit. With `cell` they fill even columns at least that
    wide; with `push` the last one keeps to the right; with `fill` the lines are as even as they can be, and those that can
    grow take them to the edge."""

    def __init__(self, parent=None, cell=0, push=False, fill=False, gap=GAP):
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self.cell, self.push, self.fill, self.gap, self.items = cell, push, fill, gap, []

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        shown = [i.sizeHint() for i in self.items if not i.isEmpty()]
        return QSize(
            self.cell or max((s.width() for s in shown), default=0), max((s.height() for s in shown), default=0)
        )

    def _lines(self, sizes, width):
        """How many go on each line: the fewest lines they fit on, a full line shorter than the next by one at most."""
        n = len(sizes)
        for lines in range(1, n + 1):
            counts = [n * (k + 1) // lines - n * k // lines for k in range(lines)]
            at = [sum(counts[:k]) for k in range(lines + 1)]
            if all(sum(sizes[a:b]) + self.gap * (b - a - 1) <= width for a, b in zip(at, at[1:])):
                break
        return counts

    def _fill(self, rect, move, shown):
        sizes, y, at = [i.sizeHint() for i in shown], 0, 0
        for count in self._lines([s.width() for s in sizes], rect.width()) if shown else ():
            line = sizes[at : at + count]
            grows = [bool(i.expandingDirections() & Qt.Orientation.Horizontal) for i in shown[at : at + count]]
            share = (rect.width() - sum(s.width() for s in line) - self.gap * (count - 1)) / (sum(grows) or 1)
            x = 0.0
            for item, s, grow in zip(shown[at:], line, grows):
                w = s.width() + share * grow
                if move:
                    item.setGeometry(QRect(rect.left() + round(x), rect.top() + y, round(x + w) - round(x), s.height()))
                x += w + self.gap
            at += count
            y += max(s.height() for s in line) + self.gap
        return max(0, y - self.gap)

    def _place(self, rect, move):
        shown = [i for i in self.items if not i.isEmpty()]
        if self.fill:
            return self._fill(rect, move, shown)
        x, y, high = 0, 0, 0
        cols = max(1, min(len(shown) or 1, (rect.width() + self.gap) // (self.cell + self.gap))) if self.cell else 0
        for k, item in enumerate(shown):
            size = item.sizeHint()
            w = min(size.width(), rect.width())
            if cols:
                left, right = (round((rect.width() + self.gap) * c / cols) for c in (k % cols, k % cols + 1))
                w, wrap = right - left - self.gap, k and k % cols == 0
            else:
                left, wrap = x, x and x + w > rect.width()
            if wrap:
                y, high = y + high + self.gap, 0
                left = left if cols else 0
            if self.push and k == len(shown) - 1:
                left = rect.width() - w
            if move:
                item.setGeometry(QRect(rect.left() + left, rect.top() + y, w, size.height()))
            x, high = left + w + self.gap, max(high, size.height())
        return y + high


def flow(widgets, **how):
    """The widgets in a widget of their own, flowing."""
    box = QWidget()
    lay = Flow(box, **how)
    for w in widgets:
        lay.addWidget(w)
    _policy(box, True)
    return box


def columns(*widgets, stretch=()):
    """The widgets side by side in a widget of their own."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(GAP)
    for i, w in enumerate(widgets):
        row.addWidget(w, stretch[i] if i < len(stretch) else 0)
    return box


# ── slow work, in slices ────────────────────────────────────────────────────────────────────────


class Jobs:
    """Runs generators a few milliseconds at a time between Krita's own events, so nothing ever waits for them. One job per
    name: asking again with another key drops the one under way; with the same key it changes nothing."""

    SLICE = 0.008

    def __init__(self, parent):
        self.jobs = {}  # name -> [key, start time, make, done, generator]
        self.timer = QTimer(parent)
        self.timer.timeout.connect(self._tick)

    def run(self, name, key, make, done, delay=0):
        """After `delay` ms of rest, run the generator `make()` gives and hand its result to `done`."""
        job = self.jobs.get(name)
        if job and job[0] == key:
            return
        self.jobs[name] = [key, time.perf_counter() + delay / 1000, make, done, None]
        if not self.timer.isActive():
            self.timer.start(15)

    def latest(self, name, key, make, done):
        """Like `run` with no rest, for what is shown while something is dragged: the job under way ends first, and its
        `done` asks again for whatever is wanted by then."""
        job = self.jobs.get(name)
        if not (job and job[2]):
            self.run(name, key, make, done)

    def drop(self, name):
        self.jobs.pop(name, None)

    def busy(self):
        return any(j[2] for j in self.jobs.values())

    def _tick(self):
        now = time.perf_counter()
        end = now + self.SLICE
        for name, job in list(self.jobs.items()):
            if job[2] is None or now < job[1]:
                continue
            if job[4] is None:
                job[4] = job[2]()
            while time.perf_counter() < end:
                try:
                    next(job[4])
                except StopIteration as e:
                    job[2] = job[4] = None  # done: the key stays, so the same question is not worked out twice
                    job[3](e.value)
                    break
                except Exception:
                    self.jobs.pop(name, None)
                    raise
        if not self.busy():
            self.timer.stop()
