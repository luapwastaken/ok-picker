"""The colour tools under the picker: a row of tabs and the open tool. The maths is in the modules beside this one, what is
kept is in toolstate.py; a tool here reads the state and shows it, and is only made and refreshed while its tab is open.
Nothing here touches the document."""
import os

from krita import Krita

from . import kritaio, layers, palwrite, paintrecipe, ramp, registry, scene, toolstate, variations, zones
from .checks import VISIONS, closest_steps, simulate, value_collisions
from .extract import extract_steps
from .harmony import KINDS, harmony
from .kelvin import KELVIN_MAX, KELVIN_MIN, colour_to_kelvin, kelvin_to_colour
from .km import PIGMENTS
from .mix import MID_MAX, MID_MIN, PATHS, mixer, steps_along
from .models import hex_to_oklch
from .qt import (
    QApplication,
    QCheckBox,
    QColor,
    QFileDialog,
    QHBoxLayout,
    QImage,
    QInputDialog,
    QLabel,
    QLinearGradient,
    QLineEdit,
    QPainter,
    QPalette,
    QPen,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QSizePolicy,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
    event_pos,
)
from .session import from_rgb16
from .space import clamp, hex_of, turn_between, wrap
from .toolkit import Bands, BandButton, Chips, Item, Jobs, Pick, Slide, Switch, Words, bands_icon, button, flow, menu_button, popup, qcolour, small_font
from .value import grey_of, value_of
from .widgets import NumField, Reflow, Swatch, _faint, _halo, _ink, _role, draw_ring

THROTTLE = 25  # ms: a drag shows a tool at most this often
WHITE = (1.0, 0.0, 0.0)
MATERIAL_NAMES = {m.id: m.label for m in ramp.MATERIALS}


def shared_state():
    """The one ToolState every docker uses; what changes is shown in all of them and written once things rest."""
    state = registry.TOOLS.get("state")
    if state is None:
        state = registry.TOOLS["state"] = toolstate.ToolState(Krita.instance())
        timer = registry.TOOLS["timer"] = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(200)
        timer.timeout.connect(state.flush)

        def changed():
            timer.start()
            for d in list(registry.DOCKERS):
                d.tools.soon()

        state.on_change = changed
    return state


class Tools(QWidget):
    """The tabs, the open tool, and the line that says what just happened."""

    def __init__(self, docker):
        super().__init__()
        self.docker, self.state = docker, shared_state()
        self.jobs = Jobs(self)
        self.made, self.open = {}, None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(THROTTLE)
        self._timer.timeout.connect(self.refresh)
        col = self.column = QVBoxLayout(self)
        col.setContentsMargins(0, 4, 0, 0)
        col.setSpacing(6)
        self.tabs = {tid: button(label, lambda t=tid: self.press(t), True, wide=True) for tid, label in toolstate.TOOLS}
        for b in self.tabs.values():
            b.setMinimumWidth(0)  # its own minimum: a tab's name always shows whole
        col.addWidget(Reflow(self.tabs.values(), 2))
        self.notice = QWidget()
        row = QHBoxLayout(self.notice)
        row.setContentsMargins(0, 0, 0, 0)
        self.notice_words = Words()
        self.undo = button("Undo", self._undo)
        row.addWidget(self.notice_words, 1)
        row.addWidget(self.undo)
        self.notice.hide()
        self._back = None
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self.notice.hide)
        col.addWidget(self.notice)

    # ---- what a tool asks for ----

    def value(self):
        return self.docker.session.value

    def background(self):
        rgb16 = kritaio.read_background(self.docker._fresh_view())
        return from_rgb16(rgb16, self.value()[2]) if rgb16 else None

    def ramp(self):
        return self.state.ramp_at(self.value())

    def pick(self, c):
        self.docker._gesture(lambda s: s.choose(c))

    def take(self, row, base, c):
        """A swatch of a row made from `base`: the row stays where it is."""
        self.state.hold(row, base, c)
        self.pick(c)

    def rebase(self, c, **more):
        if self.state.rebase(c, **more):
            self.pick(c)

    def sources(self, fn):
        """Menu lines that take a colour from where Krita has one."""
        out = [Item("Current colour", lambda c=self.value(): fn(c), colours=[self.value()])]
        bg = self.background()
        return out + ([Item("Background colour", lambda: fn(bg), colours=[bg])] if bg else [])

    def say(self, text, back=None):
        """A line for a few seconds, with Undo where there is something to put back."""
        self._back = back
        self.notice_words.setText(text)
        self.undo.setVisible(back is not None)
        self.notice.show()
        self._notice_timer.start(8000 if back else 4000)

    def _undo(self):
        self.notice.hide()
        if self._back:
            self._back()

    def keep(self, row, what):
        self.state.add_row(row)
        self.say(f"{what} added to {self.state.palette['name']}")

    # ---- showing ----

    def press(self, tid):
        """The open tab pressed again closes it."""
        self.state.set("tabs", open=None if self.state.tabs["open"] == tid else tid)
        self.refresh()

    def soon(self):
        """Refresh before long: a drag asks far more often than a tool needs to be drawn."""
        if not self._timer.isActive():
            self._timer.start()

    def refresh(self):
        tid = self.state.tabs["open"]
        if tid != self.open:
            for name in ("layers", "paints", "check", "vary"):
                self.jobs.drop(name)
            if self.open:
                self.made[self.open].hide()
            self.open = tid
        for i, b in self.tabs.items():
            b.setChecked(i == tid)
        if tid is None:
            return
        tool = self.made.get(tid)
        if tool is None:
            tool = self.made[tid] = _TOOLS[tid](self)
            self.column.insertWidget(1, tool)
        if self.docker._usable:
            tool.refresh()
        tool.show()


class Tool(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host, self.state = host, host.state
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)
        self.build(self.column.addWidget)

    def section(self, key, text, tip=""):
        """A button that opens and closes a part of the tool. `self.opened` is the part that is open."""
        b = button(text, lambda: self._toggle(key), True, tip)
        b.key = key
        return b

    opened = None

    def _toggle(self, key):
        self.opened = None if self.opened == key else key
        self.refresh()


def columns(*widgets, stretch=()):
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(4)
    for i, w in enumerate(widgets):
        row.addWidget(w, stretch[i] if i < len(stretch) else 0)
    return box


# ── Ramp ────────────────────────────────────────────────────────────────────────────────────────


class LightRow(QWidget):
    """The scene's light, shared by Ramp and Light: a preset, its two colours, the light's temperature."""

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        host, state = tool.host, tool.state
        self.light = Pick("Light", self._presets)
        self.lit = Pick("Lit", lambda: ["Light colour", *host.sources(lambda c: state.set("ramp", light=c))])
        self.shade = Pick("Shade", lambda: ["Shadow colour", *host.sources(lambda c: state.set("ramp", shadow=c))])
        self.kelvin = NumField(KELVIN_MIN, KELVIN_MAX, 50, 0, "K")
        self.kelvin.setToolTip("Temperature of the light, K")
        self.kelvin.committed.connect(lambda k: state.set("ramp", light=kelvin_to_colour(k, state.ramp["light"][0])))
        name = Words("Kelvin", faint=True)
        name.setFont(small_font(name))
        temperature = QWidget()
        col = QVBoxLayout(temperature)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(1)
        col.addWidget(name)
        col.addWidget(self.kelvin)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for w, n in ((self.light, 12), (self.lit, 7), (self.shade, 7), (temperature, 8)):
            row.addWidget(w, n)

    def _presets(self):
        r = self.tool.state.ramp
        now = scene.preset_of(r["light"], r["shadow"])
        return [Item(x.label, lambda x=x: self.tool.state.set("ramp", light=x.light, shadow=x.shadow), x is now, [x.light, x.shadow]) for x in scene.LIGHTS]

    def show_ramp(self, r):
        now = scene.preset_of(r["light"], r["shadow"])
        self.light.show_value(now.label if now else "Custom")
        self.lit.show_value(colour=r["light"])
        self.shade.show_value(colour=r["shadow"])
        self.kelvin.set_value(colour_to_kelvin(r["light"]))


class Curves(QWidget):
    """One channel through the ramp's steps; the column over a step drags its point up or down."""

    CHANNELS = (("Lightness", 0), ("Chroma", 1), ("Hue", 2))
    PAD, C_MAX, H_SPAN = 9, 0.4, 60

    def __init__(self, tool):
        super().__init__()
        self.tool, self.channel, self.steps, self.base, self.drag = tool, 0, [], None, None
        self.setFixedHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def sizeHint(self):
        return QSize(200, 120)

    def show_steps(self, steps, base):
        self.steps, self.base = steps, base
        self.update()

    def unit(self, ch, o):
        if ch == 2:
            return 0.5 + turn_between(self.base[2], o[2]) / (2 * self.H_SPAN)
        return o[0] if ch == 0 else o[1] / self.C_MAX

    def _xy(self, i, ch):
        u = clamp(self.unit(ch, self.steps[i].oklch), 0, 1)
        return QPointF((i + 0.5) / len(self.steps) * self.width(), self.PAD + (1 - u) * (self.height() - 2 * self.PAD))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.steps:
            i = int(clamp(event_pos(e).x() / self.width() * len(self.steps), 0, len(self.steps) - 1))
            self.drag = (self.steps[i], self.base, self.tool.host.ramp())
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        step, base, r = self.drag
        u = clamp(1 - (event_pos(e).y() - self.PAD) / (self.height() - 2 * self.PAD), 0, 1)
        l, c, h = step.oklch
        o = (u, c, h) if self.channel == 0 else (l, u * self.C_MAX, h) if self.channel == 1 else (l, c, wrap(base[2] + (u - 0.5) * 2 * self.H_SPAN))
        state = self.tool.state
        state.edit_step(r if state.ramp["follow"] else state.ramp, step.step, o)

    def mouseReleaseEvent(self, _e):
        self.drag = None

    def paintEvent(self, _event):
        p = QPainter(self)
        if not self.isEnabled():
            p.setOpacity(0.5)
        ink = _ink(self)
        p.fillRect(self.rect(), _role(self, QPalette.ColorRole.Base))
        p.setPen(QPen(_faint(ink, 45), 1))
        for u in (0, 0.5, 1):
            y = round(self.PAD + u * (self.height() - 2 * self.PAD))
            p.drawLine(0, y, self.width(), y)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for _, ch in sorted(self.CHANNELS, key=lambda c: c[1] == self.channel):
            on = ch == self.channel
            p.setPen(QPen(ink if on else _faint(ink, 80), 2 if on else 1))
            p.drawPolyline(QPolygonF([self._xy(i, ch) for i in range(len(self.steps))]))
        for i, s in enumerate(self.steps):
            p.setPen(QPen(ink, 3 if s.edited else 1.5))
            p.setBrush(qcolour(s.oklch))
            p.drawEllipse(self._xy(i, self.channel), 5, 5)


class RampTool(Tool):
    def build(self, add):
        state, host = self.state, self.host
        self.chips = Chips(30, greys=True, menu=self._step_menu)
        self.chips.picked.connect(lambda i: host.take("ramp", host.ramp()["base"], self.steps[i].oklch))
        add(self.chips)
        self.sections = [self.section("curves", "Curves"), self.section("same", "Same value", "Other bases with the same value")]
        add(flow([*self.sections, button("Add to palette", lambda: host.keep(toolstate.ramp_row(host.ramp()), "Ramp"))], push=True))
        self.channel = Switch([(ch, label) for label, ch in Curves.CHANNELS], self._set_channel)
        self.curves = Curves(self)
        self.reset = button("Reset edited steps", lambda: state.set("ramp", edits={}))
        self.curve_box = QWidget()
        col = QVBoxLayout(self.curve_box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        col.addWidget(self.channel)
        col.addWidget(self.curves)
        col.addWidget(self.reset)
        add(self.curve_box)
        self.others = [BandButton(lambda b: host.rebase(b.base), band=16) for _ in range(8)]
        self.other_box = flow(self.others, cell=92)
        add(self.other_box)
        self.base = Pick("Base", self._base_menu)
        self.material = Pick("Material", lambda: [Item(m.label, lambda m=m: state.set("ramp", material=m.id), m.id == state.ramp["material"]) for m in ramp.MATERIALS])
        self.count = Pick("Steps", lambda: [Item(str(n), lambda n=n: state.set("ramp", steps=n), n == state.ramp["steps"]) for n in range(3, 10)])
        add(columns(self.base, self.material, self.count, stretch=(3, 3, 2)))
        self.light = LightRow(self)
        add(self.light)
        self.push = Slide("Push", 0, 200, "%", lambda v: state.set("ramp", push=v / 100))
        self.shift = Slide("Hue shift", -100, 100, "%", lambda v: state.set("ramp", hueShift=v / 100))
        self.sat = Slide("Saturation", -100, 100, "%", lambda v: state.set("ramp", sat=v / 100))
        for w in (self.push, self.shift, self.sat):
            add(w)

    def _set_channel(self, ch):
        self.curves.channel = ch
        self.curves.update()

    def _step_menu(self, i):
        s, r, state = self.steps[i], self.host.ramp(), self.state
        return [
            Item("Use as base", lambda: self.host.rebase(s.oklch, edits={}), enabled=s.step != 0),
            Item("Set to current colour", lambda c=self.host.value(): state.edit_step(r, s.step, c)),
            Item("Reset step", lambda: state.set("ramp", edits={k: v for k, v in state.ramp["edits"].items() if k != str(s.step)}), enabled=s.edited),
        ]

    def _base_menu(self):
        state, r = self.state, self.host.ramp()
        follow = state.ramp["follow"]

        def turn():
            state.set("ramp", **({"follow": False, "base": r["base"]} if follow else {"follow": True, "edits": {}}))

        return [
            Item("Follow current colour", turn, follow), "Pin", *self.host.sources(lambda c: state.set("ramp", follow=False, base=c)), None,
            Item("Subject", sub=[Item(s.label, lambda s=s: self.host.rebase(s.base, material=s.material, edits={}), colours=[s.base]) for s in scene.SUBJECTS]),
        ]

    def refresh(self):
        r = self.host.ramp()
        self.steps = steps = ramp.steps_of(r)
        names = ["Base" if s.step == 0 else f"Light {-s.step}" if s.step < 0 else f"Shadow {s.step}" for s in steps]
        self.chips.show_chips([s.oklch for s in steps], self.host.value(), names, next(i for i, s in enumerate(steps) if s.step == 0))
        for b in self.sections:
            b.setChecked(b.key == self.opened)
        self.curve_box.setVisible(self.opened == "curves")
        self.other_box.setVisible(self.opened == "same")
        if self.opened == "curves":
            self.channel.show_value(self.curves.channel)
            self.curves.show_steps(steps, r["base"])
            self.reset.setVisible(any(s.edited for s in steps))
        elif self.opened == "same":
            found = variations.ramp_alternatives(r)
            for i, b in enumerate(self.others):
                b.setVisible(i < len(found))
                if i < len(found):
                    b.base = found[i]
                    b.show_rows([[o for _, o in ramp.generate_ramp({**r, "base": found[i]})]])
                    b.setToolTip(hex_of(found[i]).upper())
        self.base.show_value("Follows" if self.state.ramp["follow"] else "Pinned", r["base"])
        self.material.show_value(MATERIAL_NAMES[r["material"]])
        self.count.show_value(str(r["steps"]))
        self.light.show_ramp(r)
        self.push.show_value(round(r["push"] * 100))
        self.shift.show_value(round(r["hueShift"] * 100))
        self.sat.show_value(round(r["sat"] * 100))


# ── Mix ─────────────────────────────────────────────────────────────────────────────────────────


class MixBar(QWidget):
    """The mix from one end to the other: a drag along it picks, and the diamond under it moves the middle."""

    BAR, MIDDLE = 26, 14

    def __init__(self, tool):
        super().__init__()
        self.tool, self.stops, self.at, self.mid, self.mode = tool, [], None, 0.5, None
        self.setFixedHeight(self.BAR + self.MIDDLE)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)

    def sizeHint(self):
        return QSize(160, self.height())

    def _along(self, e):
        return clamp(event_pos(e).x() / max(1, self.width()), 0, 1)

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self.mode = "bar" if event_pos(e).y() < self.BAR else "middle"
        if self.mode == "bar":
            self.tool.host.docker.session.begin()
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self.mode == "bar":
            self.tool.mix_to(self._along(e))
        elif self.mode == "middle":
            self.tool.pin(mid=clamp(self._along(e), MID_MIN, MID_MAX))

    def mouseReleaseEvent(self, _e):
        if self.mode == "bar":
            self.tool.host.docker._end()
        self.mode = None

    def mouseDoubleClickEvent(self, e):
        if event_pos(e).y() >= self.BAR:
            self.tool.pin(mid=0.5)
        else:
            self.mousePressEvent(e)

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Right: 0.05, Qt.Key.Key_Left: -0.05}.get(e.key())
        if d is None:
            return super().keyPressEvent(e)
        with self.tool.host.docker.session.gesture():
            self.tool.mix_to(clamp((0.5 if self.tool.pos is None else self.tool.pos) + d, 0, 1))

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
    pos = None  # where on the bar the current colour was mixed
    _key = None

    def build(self, add):
        state, host = self.state, self.host
        self.ends = [End("End A", lambda: host.sources(lambda c: self.pin(a=c))), End("End B", lambda: host.sources(lambda c: self.pin(b=c)))]
        self.bar = MixBar(self)
        box = columns(self.ends[0], self.bar, self.ends[1], stretch=(0, 1, 0))
        for e in self.ends:
            box.layout().setAlignment(e, Qt.AlignmentFlag.AlignTop)
        add(box)
        self.chips = Chips(30, greys=True)
        self.chips.picked.connect(lambda i: host.pick(self.colours[i]))
        add(self.chips)
        self.path = Pick("Mode", lambda: [Item(label, lambda p=p: state.set("mix", path=p), p == state.mix["path"]) for p, label in PATHS])
        self.count = Pick("Steps", lambda: [Item(str(n), lambda n=n: state.set("mix", steps=n), n == state.mix["steps"]) for n in range(3, 13)])
        more = menu_button("⋯", lambda: [
            Item("Swap ends", lambda: state.set("mix", a=self.b, b=self.a)),
            Item("Reset midpoint", lambda: state.set("mix", mid=0.5), enabled=state.mix["mid"] != 0.5),
        ], "Gradient options")
        add(columns(self.path, self.count, more, stretch=(4, 2, 0)))
        self.paint_button = self.section("paints", "Paint recipe", "Which paints make the current colour")
        add(flow([self.paint_button, button("Add to palette", lambda: host.keep(toolstate.colour_row(self.colours, "Gradient"), "Gradient"))], push=True))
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
            b = button(" " + x.name, lambda i=x.id: state.set("paints", owned=toolstate.flip(state.paints["owned"], i)), True)
            b.setIcon(bands_icon([x.oklch]))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.tubes[x.id] = b
        col.addWidget(flow(self.tubes.values(), gap=3))
        add(self.paints)

    def pin(self, **patch):
        """The ends are pinned: a bar that followed the current colour would shift under the hand that drags it."""
        self.state.set("mix", **{"a": self.a, "b": self.b, **patch})

    def mix_to(self, t):
        self.pos = t
        self.host.docker._edit(lambda s: s.choose(self.mix(t)))
        self.host.soon()

    def refresh(self):
        s, value = self.state.mix, self.host.value()
        if s["a"] is None or s["b"] is None:
            bg = self.host.background()
            self.a, self.b = s["a"] or value, s["b"] or bg or WHITE
            if bg:
                self.pin()
            s = self.state.mix
        self.a, self.b = s["a"] or self.a, s["b"] or self.b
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
        self.host.jobs.run("paints", (hex_of(value), tuple(p["owned"]), p["most"]), lambda: paintrecipe.recipes_steps(value, owned, p["most"]), self._show_recipes, 300)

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


# ── Harmony ─────────────────────────────────────────────────────────────────────────────────────


class HarmonyTool(Tool):
    def build(self, add):
        self.rows, self.base = {}, None
        width = 0
        for kind, name, _ in KINDS:
            label = QLabel(name)
            width = max(width, label.sizeHint().width())
            chips = Chips(24)
            chips.picked.connect(lambda i, k=kind: self.host.take("harmony", self.base, self.rows[k][1].cells[i]))
            plus = button("+", lambda k=kind, n=name: self.host.keep(toolstate.colour_row(self.rows[k][1].cells, n), n), tip="Add to palette")
            self.rows[kind] = (label, chips)
            add(columns(label, chips, plus, stretch=(0, 1, 0)))
        for label, _ in self.rows.values():
            label.setFixedWidth(width)

    def refresh(self):
        self.base = self.state.base_for("harmony", self.host.value())
        for kind, (_, chips) in self.rows.items():
            chips.show_chips([self.base, *harmony(self.base, kind)], self.host.value())


# ── Light ───────────────────────────────────────────────────────────────────────────────────────


class Ball(QWidget):
    """A ball in the ramp's colour under its light: a press takes the zone it lands on."""

    def __init__(self, fn):
        super().__init__()
        self.fn, self.map, self.image, self.colours = fn, None, None, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self):
        return QSize(zones.BALL, zones.BALL)

    def minimumSizeHint(self):
        return QSize(90, 90)

    def show_ball(self, m, found):
        """The picture is made once for a direction of the light; a new colour only changes its palette."""
        if m is not self.map:
            self.map, self.colours = m, None
            self.image = QImage(m.index, m.size, m.size, m.size, QImage.Format.Format_Indexed8)
        colours = m.palette(found)
        if colours != self.colours:
            self.colours = colours
            self.image.setColorTable([QColor(*c).rgb() for c in colours])
            self.update()

    def _box(self):
        side = min(self.width(), self.height())
        return QRectF((self.width() - side) / 2, 0, side, side)

    def mousePressEvent(self, e):
        r, pos = self._box(), event_pos(e)
        if e.button() != Qt.MouseButton.LeftButton or self.map is None or not r.contains(pos):
            return
        x, y = (int(clamp((a - b) / r.width() * self.map.size, 0, self.map.size - 1)) for a, b in ((pos.x(), r.left()), (pos.y(), r.top())))
        zone = self.map.px[y * self.map.size + x]
        if 1 <= zone <= len(zones.ZONES):
            self.fn(zones.ZONES[zone - 1])

    def paintEvent(self, _event):
        if self.image is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if not self.isEnabled():
            p.setOpacity(0.5)
        p.drawImage(self._box(), self.image)


class LightTool(Tool):
    def build(self, add):
        state, host = self.state, self.host
        self.found, self.dots = {}, {}
        self.ball = Ball(self._take)
        names = QWidget()
        col = QVBoxLayout(names)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(1)
        for z in zones.ZONES:
            b = button(" " + zones.ZONE_NAMES[z], lambda z=z: self._take(z), wide=True)
            b.setAutoRaise(True)
            b.setMinimumWidth(0)
            b.setIconSize(QSize(16, 14))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            col.addWidget(b)
            self.dots[z] = b
        add(columns(self.ball, names, stretch=(1, 1)))
        self.row = LightRow(self)
        add(self.row)
        self.rim = Pick("Rim light", lambda: [Item("Same as light", lambda: state.set("light", rim=None), state.light["rim"] is None), None, *host.sources(lambda c: state.set("light", rim=c))])
        self.ground = Pick("Ground", lambda: [Item("Warm ground", lambda: state.set("light", ground=zones.GROUND), colours=[zones.GROUND]), None, *host.sources(lambda c: state.set("light", ground=c))])
        add(columns(self.rim, self.ground, stretch=(1, 1)))
        self.lamps = []
        for i, (_, name, lo, hi) in enumerate(zones.LAMPS):
            s = Slide(name, round(lo * 100), round(hi * 100), "%", lambda v, i=i: state.set("light", strengths=tuple(v / 100 if k == i else x for k, x in enumerate(self.strengths))))
            self.lamps.append(s)
            add(s)
        self.angle = Slide("Angle", -180, 180, "°", lambda v: state.set("light", azimuth=v))
        self.height_ = Slide("Height", 5, 85, "°", lambda v: state.set("light", elevation=v))
        add(self.angle)
        add(self.height_)
        self.reset = button("Reset strengths", lambda: state.set("light", strengths=None))
        add(flow([self.reset, button("Add to palette", self._keep)], push=True))

    def _take(self, z):
        self.host.take("ramp", self.host.ramp()["base"], self.found[z])

    def _keep(self):
        self.host.keep(toolstate.colour_row([self.found[z] for z in zones.ZONES], "Light zones", [zones.ZONE_NAMES[z] for z in zones.ZONES]), "Light zones")

    def refresh(self):
        s, r = self.state.light, self.host.ramp()
        preset = scene.preset_of(r["light"], r["shadow"])
        self.strengths = s["strengths"] or (preset.strengths if preset else zones.DEFAULT_STRENGTHS)
        self.found = zones.zones_of(r["base"], r["material"], r["light"], r["shadow"], self.strengths, s["rim"], s["ground"])
        self.ball.show_ball(zones.zone_map(s["azimuth"], s["elevation"], ramp.material(r["material"]).sharp), self.found)
        for z, b in self.dots.items():
            if getattr(b, "colour", None) != self.found[z]:
                b.colour = self.found[z]
                b.setIcon(bands_icon([b.colour], 16))
        self.row.show_ramp(r)
        self.rim.show_value(colour=s["rim"] or r["light"])
        self.ground.show_value(colour=s["ground"])
        for w, v in zip(self.lamps, self.strengths):
            w.show_value(round(v * 100))
        self.angle.show_value(round(s["azimuth"]))
        self.height_.show_value(round(s["elevation"]))
        self.reset.setEnabled(s["strengths"] is not None)


# ── Layers ──────────────────────────────────────────────────────────────────────────────────────


class LayerRow(QWidget):
    def __init__(self, tool, key):
        super().__init__()
        state = tool.state
        self.hex = None
        self.setFixedHeight(NumField(0, 100, 1, 0, "%").sizeHint().height())  # with a field or without, one height
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.on = QCheckBox()
        self.on.setToolTip("Show or hide")
        self.on.clicked.connect(lambda _c=False: state.set("layers", off=toolstate.flip(state.layers["off"], key)))
        self.chip = Swatch(20, clickable=True)
        self.chip.setFixedWidth(22)
        self.chip.clicked.connect(lambda: tool.host.take("ramp", tool.host.ramp()["base"], hex_to_oklch(self.hex)))
        self.name, self.mode = QLabel(), Words(faint=True)
        self.name.setMinimumWidth(self.name.fontMetrics().horizontalAdvance("Cast shadow") + 2)
        for w, n in ((self.on, 0), (self.chip, 0), (self.name, 0), (self.mode, 1)):
            row.addWidget(w, n)
        self.pct = None
        if key in ("rim", "mood"):
            self.pct = NumField(0, 100, 1, 0, "%")
            self.pct.setToolTip("Opacity, %")
            self.pct.setFixedWidth(self.pct.minimumWidth())
            self.pct.committed.connect(lambda v: state.set("layers", **{key: round(v)}))
            row.addWidget(self.pct)
        else:
            self.words = QLabel()
            self.words.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.words.setFixedWidth(self.words.fontMetrics().horizontalAdvance("100%") + 2)
            row.addWidget(self.words)

    def show_row(self, x):
        self.hex = x.hex
        self.on.setChecked(x.on)
        self.chip.set_colour(layers.hex_rgb(x.hex))
        self.chip.setToolTip(x.hex)
        self.name.setText(x.name)
        self.mode.setText(layers.KRITA_MODE[x.mode] + (f", {x.fit}" if x.tone == "bad" else ""))
        if self.pct is not None:
            self.pct.set_value(x.pct)
        else:
            self.words.setText(f"{x.pct}%")


class LayersTool(Tool):
    def build(self, add):
        state = self.state
        self.solved = None  # (flats, recipe): the last answer stays up until the next one
        self.rows, self.flat_buttons = [], []
        self.flat_box = flow([], cell=74)
        add(self.flat_box)
        self.mode = Switch([("screen", "Screen"), ("add", "Addition")], lambda m: state.set("layers", mode=m))
        self.mode.setToolTip("Light layer")
        add(self.mode)
        self.lines = {k: LayerRow(self, k) for k in toolstate.LAYER_KEYS}
        for w in self.lines.values():
            add(w)
        self.none = QLabel("Every flat is left out")
        add(self.none)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        add(self.warnings)
        self.linear = button("Linear", lambda: state.set("layers", space="srgb" if state.layers["space"] == "linear" else "linear"), True, "Blend in linear RGB")
        self.copy = button("Copy", self._copy, tip="Copy the layers as text")
        add(flow([self.linear, self.copy], push=True))

    def _copy(self):
        QApplication.clipboard().setText(layers.recipe_text(self.rows, self.solved[1].space))
        self.host.say("Layers copied")

    def _flat_menu(self, b):
        s, fid = self.state.layers, b.flat.id

        def flip(key):
            return lambda: self.state.set("layers", **{key: toolstate.flip(s[key], fid)})

        popup(b, [b.flat.name, Item("In the drawing", flip("out"), fid not in s["out"]), Item("Background", flip("background"), b.flat.background), Item("Matters most", flip("star"), b.flat.star)])

    def refresh(self):
        s, r = self.state.layers, self.host.ramp()
        flats = self.state.flats(r)
        used = [f for f in flats if f.id not in s["out"]]
        # solving takes a moment: it waits until the colours rest
        self.host.jobs.run("layers", (tuple(used), s["mode"], s["space"]), lambda: layers.solve_steps(used, s["space"], s["mode"]) if used else iter(()), lambda recipe: self._show(used, recipe), 200)
        self.mode.show_value(s["mode"])
        self.linear.setChecked(s["space"] == "linear")
        while len(self.flat_buttons) < len(flats):
            b = BandButton(self._flat_menu, band=18)
            self.flat_buttons.append(b)
            self.flat_box.layout().addWidget(b)
        on = set(toolstate.LAYER_KEYS) - set(s["off"])
        solved = {f.id: f for f in self.solved[0]} if self.solved else {}
        for i, b in enumerate(self.flat_buttons):
            b.setVisible(i < len(flats))
            if i < len(flats):
                f = b.flat = flats[i]
                known = f.id in solved and f.id not in s["out"]
                shade, lit = layers.shaded(f, self.solved[1], on) if known else (f.hex, f.hex)
                b.show_rows([[hex_to_oklch(h) for h in (lit, f.hex, shade)]], ("★ " if f.star else "") + f.name, f.id in s["out"])
        self.rows = layers.rows_of(self.solved[1], self.solved[0], r["light"], r["shadow"], s["rim"], s["mood"], on) if self.solved else []
        shown = {x.key: x for x in self.rows}
        for k, w in self.lines.items():
            w.setVisible(k in shown)
            if k in shown:
                w.show_row(shown[k])
        self.none.setVisible(not used)
        where = {"shadow": "in shadow", "light": "in the light"}
        bad = [f"{f.name}: {'hue drifts' if kind == 'hue' else 'muddy'} {where[zone]}" for f, zone, kind in layers.muddy(*self.solved, on)] if self.solved else []
        self.warnings.setText("\n".join(bad))
        self.warnings.setVisible(bool(bad))
        self.copy.setEnabled(any(x.on for x in self.rows))

    def _show(self, flats, recipe):
        self.solved = (flats, recipe) if recipe else None
        self.refresh()


# ── Palette ─────────────────────────────────────────────────────────────────────────────────────


class PaletteRow(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.row = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self.name = Words()
        self.more = menu_button("⋯", lambda: tool.row_menu(self.row), "Row options")
        self.more.setAutoRaise(True)
        self.chips = Chips(24)
        self.chips.picked.connect(lambda i: tool.host.pick(self.chips.cells[i]))
        col.addWidget(columns(self.name, self.more, stretch=(1, 0)))
        col.addWidget(self.chips)
        self.tool = tool

    def show_row(self, row, p, current):
        self.row = row
        self.name.setText(("★ " if row.get("hero") else "") + row["name"])
        loose = "ramp" not in row
        self.chips.widest = 46 if loose else 0
        self.chips.menu = (lambda i: self.tool.chip_menu(row, i)) if loose else None
        self.chips.show_chips(toolstate.colours_of(p, row), current, row.get("names"))


class PaletteTool(Tool):
    def build(self, add):
        self.pick = Pick("Palette", self._choose)
        self.save = menu_button("Save as", lambda: [Item(label, lambda f=(ext, label, make): self._save(f)) for ext, label, make in palwrite.FORMATS])
        add(columns(self.pick, button("Open", self._open, tip="Open a palette, text or picture"), self.save, menu_button("⋯", self._more, "Palette options"), stretch=(1,)))
        self.none = QLabel("No colours yet")
        add(self.none)
        self.rows, self.box = [], QWidget()
        self.list = QVBoxLayout(self.box)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(6)
        add(self.box)
        add(flow([button("Add colour", lambda: self.state.add_colour(self.host.value()))]))

    def refresh(self):
        p = self.state.palette
        self.pick.show_value(p["name"])
        self.save.setEnabled(bool(p["rows"]))
        self.none.setVisible(not p["rows"])
        self.box.setVisible(bool(p["rows"]))
        while len(self.rows) < len(p["rows"]):
            self.rows.append(PaletteRow(self))
            self.list.addWidget(self.rows[-1])
        for i, w in enumerate(self.rows):
            if i < len(p["rows"]):
                w.show_row(p["rows"][i], p, self.host.value())
            w.setVisible(i < len(p["rows"]))

    # ---- menus ----

    def _choose(self):
        state, hue = self.state, self.host.value()[2]
        like = {k: v for k, v in state.ramp.items() if k != "follow"}
        return [
            *(Item(p["name"], lambda i=p["id"]: state.set("palettes", at=i), p is state.palette, [c for r in p["rows"] for c in toolstate.colours_of(p, r)][:8] or None) for p in state.palettes["list"]),
            None,
            Item("New palette", lambda: state.add_palette(toolstate.new_palette(state.free_name()))),
            Item("New from current colour", sub=[Item(s.label, lambda i=s.id: state.add_palette(toolstate.limited_set(i, hue, like)), colours=s.make(hue)) for s in scene.SETS]),
        ]

    def _more(self):
        state = self.state
        return [
            Item("Rename", lambda: self._rename("Palette name", state.palette["name"], state.rename_palette)),
            Item("Paste colours", self._paste),
            Item("Light on every ramp", enabled=bool(state.ramps()), sub=[Item(x.label, lambda x=x: state.set_light(x.light, x.shadow), colours=[x.light, x.shadow]) for x in scene.LIGHTS]),
            None,
            Item("Remove palette", lambda: self._removing(state.palette["name"], state.remove_palette)),
        ]

    def row_menu(self, row):
        state, rid = self.state, row["id"]
        ids = [r["id"] for r in state.palette["rows"]]
        ramp_lines = [
            Item("Edit in Ramp", lambda: (state.set("ramp", **row["ramp"], follow=False), self.host.press("ramp"))),
            Item("Replace with current ramp", lambda r=self.host.ramp(): state.change_row(rid, ramp={k: v for k, v in r.items() if k != "follow"})),
            Item("Hero ramp", lambda: state.set_hero(rid, not row.get("hero")), bool(row.get("hero"))),
            None,
        ]
        return [
            *(ramp_lines if "ramp" in row else ()),
            Item("Rename", lambda: self._rename("Row name", row["name"], lambda n: state.change_row(rid, name=n))),
            Item("Move up", lambda: state.move_row(rid, -1), enabled=ids[0] != rid),
            Item("Move down", lambda: state.move_row(rid, 1), enabled=ids[-1] != rid),
            None,
            Item("Remove", lambda: self._removing(row["name"], lambda: state.remove_row(rid))),
        ]

    def chip_menu(self, row, i):
        return [Item("Set to current colour", lambda c=self.host.value(): self.state.set_colour(row["id"], i, c)),
                Item("Remove", lambda: self._removing("Colour", lambda: self.state.remove_colour(row["id"], i)))]

    def _removing(self, what, fn):
        was = self.state.palettes
        fn()
        self.host.say(f"{what} removed", lambda: self.state.set("palettes", **was))

    def _rename(self, title, now, fn):
        name, ok = QInputDialog.getText(self, title, title, QLineEdit.EchoMode.Normal, now)
        if ok and name.strip():
            fn(name.strip())

    # ---- files ----

    def _paste(self):
        try:
            self.state.add_row(toolstate.from_text(QApplication.clipboard().text()))
        except ValueError as e:
            self.host.say(str(e))

    def _open(self):
        kinds = (*toolstate.palread.EXTENSIONS, *toolstate.TEXTS, *toolstate.IMAGES)
        path, _ = QFileDialog.getOpenFileName(self, "Open", registry.TOOLS.get("folder", ""), f"Palettes, text and pictures ({' '.join('*.' + k for k in kinds)});;All files (*)")
        if path:
            registry.TOOLS["folder"] = os.path.dirname(path)
            self.open_path(path)

    def open_path(self, path):
        try:
            if toolstate.extension(path) in toolstate.IMAGES:
                return self._open_picture(path)
            with open(path, "rb") as f:
                self._opened(toolstate.read_file(path, f.read()))
        except (ValueError, OSError) as e:
            self.host.say(e.strerror if isinstance(e, OSError) and e.strerror else str(e))

    def _opened(self, p):
        self.state.add_palette(p)
        self.host.say(f"{p['name']} opened")

    def _open_picture(self, path):
        img = QImage(path)
        if img.isNull():
            raise ValueError("Krita can't open this picture")
        if max(img.width(), img.height()) > 200:
            img = img.scaled(200, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img = img.convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = img.width(), img.height()
        bits = img.constBits()
        bits.setsize(w * h * 4)
        px = bytes(bits)
        self.host.say("Reading the picture")

        def done(found):
            if found:
                self._opened(toolstate.new_palette(toolstate.stem(path), [toolstate.colour_row([o for o, _ in found])]))
            else:
                self.host.say("No colours in the picture")
            self.host.jobs.drop("picture")

        self.host.jobs.run("picture", path, lambda: extract_steps(px, w, h, 8), done)

    def _save(self, fmt):
        ext, label, _ = fmt
        name = toolstate.file_name(self.state.palette["name"], ext)
        folder = registry.TOOLS.get("folder", "")
        if ext == "kpl":  # where Krita keeps its palettes: one saved there is in the Palette docker from the next start
            data = getattr(Krita, "getAppDataLocation", None)
            own = os.path.join(data(), "palettes") if data else ""
            folder = own if os.path.isdir(own) else folder
        path, _ = QFileDialog.getSaveFileName(self, "Save as", os.path.join(folder, name), f"{label.rsplit(' (', 1)[0]} (*.{ext})")
        if path:
            if ext != "kpl":
                registry.TOOLS["folder"] = os.path.dirname(path)
            self.save_path(path, fmt)

    def save_path(self, path, fmt):
        ext, _, make = fmt
        if not path.lower().endswith("." + ext):
            path += "." + ext
        p = self.state.palette
        try:
            with open(path, "wb") as f:
                f.write(make(p["name"], toolstate.swatches_of(p)))
        except OSError as e:
            return self.host.say(e.strerror or str(e))
        self.host.say(f"Saved {os.path.basename(path)}")


# ── Check ───────────────────────────────────────────────────────────────────────────────────────


class CheckRow(QWidget):
    def __init__(self, host, name):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self.name = QLabel(name)
        self.words = Words(faint=True)
        self.words.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.pair, self.found = [], None
        for i in range(2):
            c = Swatch(16, clickable=True)
            c.setFixedWidth(22)
            c.clicked.connect(lambda i=i: host.pick(self.found[i].oklch))
            self.pair.append(c)
        self.bands = Bands()
        col.addWidget(columns(self.name, self.words, *self.pair, stretch=(0, 1)))
        col.addWidget(self.bands)

    def show_pair(self, words, found=None):
        self.found = found
        self.words.setText(words)
        for i, c in enumerate(self.pair):
            c.setVisible(found is not None)
            if found:
                c.set_colour(qcolour(found[i].oklch).getRgb()[:3])
                c.setToolTip(found[i].name)


class CheckTool(Tool):
    def build(self, add):
        self.rows = {k: CheckRow(self.host, name) for k, name in (("all", ""), ("grey", "Greyscale"), *VISIONS[1:])}
        for w in self.rows.values():
            add(w)
        self.rows["all"].show_pair("")

    def refresh(self):
        title, found = self.state.checked(self.host.ramp())
        colours = [w.oklch for w in found]
        self.rows["all"].name.setText(title)
        self.rows["all"].bands.show_colours(colours)

        def look():
            groups = [w.group for w in found]
            same = value_collisions(colours, groups=groups)
            yield
            out = {"grey": ([grey_of(value_of(o)) for o in colours], same[0] if same else None, f"{len(same)} pairs the same grey" if len(same) > 1 else "Same grey")}
            for kind, _ in VISIONS[1:]:
                close = yield from closest_steps(colours, kind, groups=groups)
                bad = close if close and close[3] else None
                out[kind] = ([simulate(o, kind) for o in colours], bad, f"Look alike, ΔE {close[2]:.1f}" if bad else "")
                yield
            return out

        self.host.jobs.run("check", tuple(found), look, lambda out: self._show(found, out), 60)

    def _show(self, found, out):
        for k, (seen, pair, words) in out.items():
            self.rows[k].bands.show_colours(seen)
            if pair:
                self.rows[k].show_pair(words, (found[pair[0]], found[pair[1]]))
            else:
                self.rows[k].show_pair("Colours stay apart")


# ── Vary ────────────────────────────────────────────────────────────────────────────────────────


class VaryTool(Tool):
    def build(self, add):
        state = self.state
        self.at, self.cells, self.lock_buttons = 0, [], []
        self.mode = Switch([("colours", "Colours"), ("light", "Light")], lambda m: self._again(mode=m))
        add(self.mode)
        self.cell_buttons = [BandButton(self._choose, True, band=10) for _ in range(variations.COUNT)]
        add(flow(self.cell_buttons, cell=80))
        self.back = button("Back", lambda: self._go(path=state.vary["path"][:-1]))
        self.more = button("More like this", lambda: self._go(path=[*state.vary["path"], self.at + 1]))
        self.use = button("Use", self._use, tip="Add to the palettes")
        add(flow([button("New", lambda: self._again(seed=variations.next_seed(state.vary["seed"]))), self.more, self.back, self.use], push=True))
        self.sections = [self.section("subjects", "Subjects"), self.section("locks", "Locks")]
        self.section_box = flow(self.sections)
        add(self.section_box)
        self.subjects = QWidget()
        col = QVBoxLayout(self.subjects)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.kinds = {k.id: button(k.label, lambda i=k.id: self._again(on=toolstate.flip(state.vary["on"], i)), True) for k in variations.KINDS}
        col.addWidget(flow(self.kinds.values(), gap=3))
        self.tones = {}
        for k in variations.KINDS:
            if k.tones:
                self.tones[k.id] = Switch(k.tones, lambda t, i=k.id: self._again(tones={**state.vary["tones"], i: t}))
                col.addWidget(self.tones[k.id])
        self.make = button("Make ramps", self._make)
        col.addWidget(flow([self.make]))
        add(self.subjects)
        self.locks = flow([], gap=3)
        add(self.locks)

    def _go(self, **patch):
        self.at = 0
        self.state.set("vary", **patch)

    def _again(self, **patch):
        self._go(path=[], **patch)

    def _choose(self, b):
        self.at = self.cell_buttons.index(b)
        self.refresh()

    def _add(self, p):
        self.state.add_palette(p)
        self.host.say(f"{p['name']} added to palettes")

    def _use(self):
        cell = self.cells[self.at][0]
        r = self.host.ramp()
        self._add(toolstate.palette_of(self.state.free_name(cell.label), cell, self.state.like(r), [b for _, b in self.state.bases(r)]))

    def _make(self):
        s, like = self.state.vary, self.state.like(self.host.ramp())
        bases = variations.subject_bases(variations.picked_ids(s["on"], s["tones"]))
        self._add(toolstate.new_palette(self.state.free_name("Subjects"), [toolstate.ramp_row(variations.ramp_for(b, (like["light"], like["shadow"]), like), b.name) for b in bases]))

    def refresh(self):
        s, r = self.state.vary, self.host.ramp()
        found = self.state.bases(r)
        bases, like = [b for _, b in found], self.state.like(r)
        self.host.jobs.run("vary", repr((bases, like, s)), lambda: toolstate.vary_steps(bases, like, s), self._show, 60)
        self.mode.show_value(s["mode"])
        for i, b in enumerate(self.cell_buttons):
            b.setVisible(i < len(self.cells))
            b.setChecked(i == self.at)
            if i < len(self.cells):
                b.show_rows(self.cells[i][1], self.cells[i][0].label)
        has = self.at < len(self.cells)
        self.use.setEnabled(has)
        self.more.setEnabled(has and len(s["path"]) < variations.MAX_DEPTH)
        self.back.setVisible(bool(s["path"]))
        colours = s["mode"] == "colours"
        self.section_box.setVisible(colours)
        locked = sum(b.locked for b in bases)
        for b, words in zip(self.sections, (f"Subjects {len(s['on'])}" if s["on"] else "Subjects", f"Locks {locked}" if locked else "Locks")):
            b.setText(words)
            b.setChecked(b.key == self.opened)
        self.subjects.setVisible(colours and self.opened == "subjects")
        self.locks.setVisible(colours and self.opened == "locks")
        for i, b in self.kinds.items():
            b.setChecked(i in s["on"])
        for k in variations.KINDS:
            if k.tones:
                self.tones[k.id].setVisible(k.id in s["on"])
                self.tones[k.id].show_value(variations.tone_of(k, s["tones"]))
        self.make.setEnabled(bool(s["on"]))
        while len(self.lock_buttons) < len(found):
            b = button("", lambda n=len(self.lock_buttons): self._again(locked=toolstate.flip(self.state.vary["locked"], self.lock_buttons[n].id)), True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.lock_buttons.append(b)
            self.locks.layout().addWidget(b)
        for i, b in enumerate(self.lock_buttons):
            b.setVisible(i < len(found))
            if i < len(found):
                b.id = found[i][0]
                b.setText(" " + found[i][1].name)
                b.setIcon(bands_icon([found[i][1].base]))
                b.setChecked(found[i][1].locked)

    def _show(self, cells):
        self.cells = cells
        self.at = min(self.at, max(0, len(cells) - 1))
        self.refresh()


_TOOLS = {"ramp": RampTool, "mix": MixTool, "harmony": HarmonyTool, "light": LightTool, "layers": LayersTool, "palette": PaletteTool, "check": CheckTool, "vary": VaryTool}
