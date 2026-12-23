"""Ramp: light to shadow steps of a colour, and the curves to drag single steps on."""

from . import ramp, scene, toolstate, variations
from .kelvin import KELVIN_MAX, KELVIN_MIN, colour_to_kelvin, kelvin_to_colour
from .qt import (
    QHBoxLayout,
    QPainter,
    QPalette,
    QPen,
    QPointF,
    QPolygonF,
    QSize,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
    event_pos,
)
from .space import clamp, hex_of, turn_between, wrap
from .toolkit import BandButton, Chips, Item, Pick, Slide, Switch, Words, button, columns, flow, qcolour, small_font
from .widgets import NumField, _faint, _ink, _role
from .tool_base import MATERIAL_NAMES, Tool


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
        return [
            Item(
                x.label,
                lambda x=x: self.tool.state.set("ramp", light=x.light, shadow=x.shadow),
                x is now,
                [x.light, x.shadow],
            )
            for x in scene.LIGHTS
        ]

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
        o = (
            (u, c, h)
            if self.channel == 0
            else (l, u * self.C_MAX, h)
            if self.channel == 1
            else (l, c, wrap(base[2] + (u - 0.5) * 2 * self.H_SPAN))
        )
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
        self.sections = [
            self.section("curves", "Curves"),
            self.section("same", "Same value", "Other bases with the same value"),
        ]
        add(
            flow(
                [*self.sections, button("Add to palette", lambda: host.keep(toolstate.ramp_row(host.ramp()), "Ramp"))],
                push=True,
            )
        )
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
        self.material = Pick(
            "Material",
            lambda: [
                Item(m.label, lambda m=m: state.set("ramp", material=m.id), m.id == state.ramp["material"])
                for m in ramp.MATERIALS
            ],
        )
        self.count = Pick(
            "Steps",
            lambda: [
                Item(str(n), lambda n=n: state.set("ramp", steps=n), n == state.ramp["steps"]) for n in range(3, 10)
            ],
        )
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
            Item(
                "Reset step",
                lambda: state.set("ramp", edits={k: v for k, v in state.ramp["edits"].items() if k != str(s.step)}),
                enabled=s.edited,
            ),
        ]

    def _base_menu(self):
        state, r = self.state, self.host.ramp()
        follow = state.ramp["follow"]

        def turn():
            state.set("ramp", **({"follow": False, "base": r["base"]} if follow else {"follow": True, "edits": {}}))

        return [
            Item("Follow current colour", turn, follow),
            "Pin",
            *self.host.sources(lambda c: state.set("ramp", follow=False, base=c)),
            None,
            Item(
                "Subject",
                sub=[
                    Item(s.label, lambda s=s: self.host.rebase(s.base, material=s.material, edits={}), colours=[s.base])
                    for s in scene.SUBJECTS
                ],
            ),
        ]

    def refresh(self):
        r = self.host.ramp()
        self.steps = steps = ramp.steps_of(r)
        names = ["Base" if s.step == 0 else f"Light {-s.step}" if s.step < 0 else f"Shadow {s.step}" for s in steps]
        self.chips.show_chips(
            [s.oklch for s in steps], self.host.value(), names, next(i for i, s in enumerate(steps) if s.step == 0)
        )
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
