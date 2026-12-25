"""Mix: a gradient between two colours, and the paint recipe for the current one."""

from . import paintrecipe, toolstate
from .km import PIGMENTS
from .mix import MID_MAX, MID_MIN, PATHS, mixer, steps_along
from .qt import (
    QLabel,
    QLinearGradient,
    QPainter,
    QPalette,
    QPen,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
    event_pos,
)
from .space import clamp, hex_of
from .toolkit import Chips, Item, Pick, Switch, Words, bands_icon, button, columns, flow, menu_button, popup, qcolour
from .widgets import Dragged, Swatch, _faint, _halo, _ink, _role, draw_ring
from .tool_base import Tool, WHITE


class MixBar(Dragged):
    """The mix from one end to the other: a drag along it picks, and the diamond under it moves the middle."""

    BAR, MIDDLE = 26, 14
    own_keys = frozenset((Qt.Key.Key_Left, Qt.Key.Key_Right))

    def __init__(self, tool):
        super().__init__()
        self.tool, self.stops, self.at, self.mid, self.mode = tool, [], None, 0.5, None
        self.on_begin, self.on_end = self._begin, self._end
        self.setFixedHeight(self.BAR + self.MIDDLE)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)

    def sizeHint(self):
        return QSize(160, self.height())

    def _along(self, e):
        return clamp(event_pos(e).x() / max(1, self.width()), 0, 1)

    def _takes(self, e):
        self.mode = "bar" if event_pos(e).y() < self.BAR else "middle"
        return True

    def _begin(self):
        if self.mode == "bar":
            self.tool.host.docker.session.begin()

    def _follow(self, e):
        if self.mode == "bar":
            self.tool.mix_to(self._along(e))
        else:
            self.tool.state.set("mix", mid=clamp(self._along(e), MID_MIN, MID_MAX))

    def _end(self):
        if self.mode == "bar":
            self.tool.host.docker._end()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and event_pos(e).y() >= self.BAR:
            self.tool.state.set("mix", mid=0.5)
        else:
            self.mousePressEvent(e)

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Right: 0.05, Qt.Key.Key_Left: -0.05}.get(e.key())
        if d is None:
            return super().keyPressEvent(e)
        to = clamp((0.5 if self.tool.pos is None else self.tool.pos) + d, 0, 1)
        self.tool.host.docker._gesture(lambda _s: self.tool.mix_to(to))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.5)
        ink, r = _ink(self), QRectF(0.5, 0.5, self.width() - 1, self.BAR - 1)
        if self.stops:
            g = QLinearGradient(r.left(), 0, r.right(), 0)
            for i, c in enumerate(self.stops):
                g.setColorAt(i / (len(self.stops) - 1), qcolour(c))
            p.fillRect(r, g)
        p.setPen(QPen(_role(self, QPalette.ColorRole.Mid), 1))
        p.drawRect(r)
        if self.at is not None:
            draw_ring(p, self.at * self.width(), self.BAR / 2, ink, _halo(self))
        x, y = self.mid * self.width(), self.BAR + self.MIDDLE / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_faint(ink, 190))
        p.drawPolygon(QPolygonF([QPointF(x, y - 4), QPointF(x + 4, y), QPointF(x, y + 4), QPointF(x - 4, y)]))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_role(self, QPalette.ColorRole.Highlight), 1, Qt.PenStyle.DotLine))
            p.drawRect(r.adjusted(2, 2, -2, -2))


class End(Swatch):
    """An end of the mix: a swatch that opens a menu."""

    def __init__(self, tip, items):
        super().__init__(MixBar.BAR, clickable=True)
        self.setFixedWidth(26)
        self.setToolTip(tip)
        self.items = items
        self.clicked.connect(lambda: popup(self, self.items()))


class MixTool(Tool):
    jobs = ("paints",)
    pos = None  # where on the bar the current colour was mixed
    _key = None

    def build(self, add):
        state, host = self.state, self.host
        self.ends = [
            End("End A", lambda: self._end_items("end_a", "Follow current colour")),
            End("End B", lambda: self._end_items("end_b", "Follow background colour")),
        ]
        self.bar = MixBar(self)
        box = columns(self.ends[0], self.bar, self.ends[1], stretch=(0, 1, 0))
        for e in self.ends:
            box.layout().setAlignment(e, Qt.AlignmentFlag.AlignTop)
        add(box)
        self.chips = Chips(30, greys=True)
        self.chips.picked.connect(lambda i: host.take("mix", self.a, self.colours[i]))
        add(self.chips)
        self.path = Pick(
            "Mode",
            lambda: [Item(label, lambda p=p: state.set("mix", path=p), p == state.mix["path"]) for p, label in PATHS],
        )
        self.count = Pick(
            "Steps",
            lambda: [
                Item(str(n), lambda n=n: state.set("mix", steps=n), n == state.mix["steps"]) for n in range(3, 13)
            ],
        )
        more = menu_button(
            "⋯",
            lambda: [
                Item("Swap ends", lambda: state.set("mix", end_a=self.b, end_b=self.a)),
                Item("Reset midpoint", lambda: state.set("mix", mid=0.5), enabled=state.mix["mid"] != 0.5),
            ],
            "Gradient options",
        )
        add(columns(self.path, self.count, more, stretch=(4, 2, 0)))
        self.paint_button = self.section("paints", "Paint recipe", "Which paints make the current colour")
        add(
            flow(
                [
                    self.paint_button,
                    button(
                        "Add to palette", lambda: host.keep(toolstate.colour_row(self.colours, "Gradient"), "Gradient")
                    ),
                ],
                push=True,
            )
        )
        self.paints = QWidget()
        col = QVBoxLayout(self.paints)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.most = Switch([(1, "1 paint"), (2, "2 paints"), (3, "3 paints")], lambda n: state.set("paints", most=n))
        col.addWidget(self.most)
        self.recipes, self.found = [], []
        for i in range(4):
            chip = Swatch(20, clickable=True)
            chip.setFixedWidth(28)
            chip.clicked.connect(lambda i=i: host.pick(self.found[i].result))
            words, off = Words(), QLabel()
            off.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            off.setMinimumWidth(off.fontMetrics().horizontalAdvance("ΔE 88.8") + 2)
            row = columns(chip, words, off, stretch=(0, 1, 0))
            row.parts = (chip, words, off)
            col.addWidget(row)
            self.recipes.append(row)
        self.none = QLabel("No paints chosen")
        col.addWidget(self.none)
        self.tubes = {}
        for x in PIGMENTS:
            b = button(
                " " + x.name, lambda i=x.id: state.set("paints", owned=toolstate.flip(state.paints["owned"], i)), True
            )
            b.setIcon(bands_icon([x.oklch]))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.tubes[x.id] = b
        col.addWidget(flow(self.tubes.values(), gap=3))
        add(self.paints)

    def _end_items(self, end, follow):
        state = self.state
        return [
            Item(follow, lambda: state.set("mix", **{end: None}), state.mix[end] is None),
            "Pin",
            *self.host.sources(lambda c: state.set("mix", **{end: c})),
        ]

    def mix_to(self, t):
        """The end that follows the current colour stays: the bar must not shift under the hand that drags it."""
        self.pos, mixed = t, self.mix(t)
        self.state.hold("mix", self.a, mixed)
        self.host.docker._edit(lambda s: s.choose(mixed))
        self.host.soon()

    def refresh(self):
        s, value = self.state.mix, self.host.value()
        self.a = s["end_a"] or self.state.base_for("mix", value)
        self.b = s["end_b"] or self.host.background() or WHITE
        key = (self.a, self.b, s["path"], s["mid"])
        if key != self._key:
            self._key = key
            self.mix = mixer(*key)
            self.bar.stops = steps_along(self.mix, 32)
        self.colours = steps_along(self.mix, s["steps"])
        for e, c in zip(self.ends, (self.a, self.b)):
            e.set_colour(qcolour(c).getRgb()[:3])
        # the marker only shows while the colour is still the one it points at
        self.bar.at = self.pos if self.pos is not None and hex_of(self.mix(self.pos)) == hex_of(value) else None
        self.bar.mid = s["mid"]
        self.bar.update()
        self.chips.show_chips(self.colours, value)
        self.path.show_value(dict(PATHS)[s["path"]])
        self.count.show_value(str(s["steps"]))
        opened = self.opened == "paints"
        self.paint_button.setChecked(opened)
        self.paints.setVisible(opened)
        if not opened:
            return
        p = self.state.paints
        self.most.show_value(p["most"])
        for i, b in self.tubes.items():
            b.setChecked(i in p["owned"])
        self.none.setVisible(not p["owned"])
        owned = [x for x in PIGMENTS if x.id in p["owned"]]
        # worked out once the colour rests: threes take a moment
        self.host.jobs.run(
            "paints",
            (hex_of(value), tuple(p["owned"]), p["most"]),
            lambda: paintrecipe.recipes_steps(value, owned, p["most"]),
            self._show_recipes,
            300,
        )

    def _show_recipes(self, found):
        self.found = found
        for i, row in enumerate(self.recipes):
            row.setVisible(i < len(found))
            if i < len(found):
                chip, words, off = row.parts
                chip.set_colour(qcolour(found[i].result).getRgb()[:3])
                chip.setToolTip(hex_of(found[i].result).upper())
                words.setText(" + ".join(f"{n} {x.name}" for x, n in found[i].parts))
                off.setText(f"ΔE {found[i].delta_e:.1f}")
