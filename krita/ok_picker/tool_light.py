"""Light: the colour as a lit ball, or the ramp on an object."""

from . import finish, lit_shapes, ramp, scene, toolstate, zones
from .pictures import Ball, ObjectPicture
from .qt import QSize, Qt, QVBoxLayout, QWidget
from .space import clamp
from .toolkit import Item, Pick, Slide, Switch, bands_icon, button, columns, flow
from .tool_base import Tool
from .tool_ramp import LightRow


class LightTool(Tool):
    jobs = ("object", "object now")

    def build(self, add):
        state, host = self.state, self.host
        self.found, self.dots = {}, {}
        self.view = Switch([("zones", "Zones"), ("object", "Object")], lambda v: state.set("light", view=v))
        add(self.view)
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
        lit_ball = columns(self.ball, names, stretch=(1, 1))
        add(lit_ball)
        self._build_object(add)
        self.row = LightRow(self)
        add(self.row)
        self.rim = Pick(
            "Rim light",
            lambda: [
                Item("Same as light", lambda: state.set("light", rim=None), state.light["rim"] is None),
                None,
                *host.sources(lambda c: state.set("light", rim=c)),
            ],
        )
        self.ground = Pick(
            "Ground",
            lambda: [
                Item("Warm ground", lambda: state.set("light", ground=zones.GROUND), colours=[zones.GROUND]),
                None,
                *host.sources(lambda c: state.set("light", ground=c)),
            ],
        )
        around = columns(self.rim, self.ground, stretch=(1, 1))
        add(around)
        self.lamps = []
        for i, (_, name, lo, hi) in enumerate(zones.LAMPS):
            s = Slide(
                name,
                round(lo * 100),
                round(hi * 100),
                "%",
                lambda v, i=i: state.set(
                    "light", strengths=tuple(v / 100 if k == i else x for k, x in enumerate(self.strengths))
                ),
            )
            self.lamps.append(s)
            add(s)
        self.angle = Slide("Angle", -180, 180, "°", lambda v: state.set("light", azimuth=v))
        self.height_ = Slide("Height", -90, 90, "°", lambda v: state.set("light", elevation=v))
        add(self.angle)
        add(self.height_)
        self.reset = button("Reset strengths", lambda: state.set("light", strengths=None))
        end = flow([self.reset, button("Add to palette", self._keep)], push=True)
        add(end)
        self.of_zones = (lit_ball, around, *self.lamps, end)

    def _build_object(self, add):
        state, host = self.state, self.host

        def surface(**patch):
            state.set("object", surface={**state.object["surface"], **patch})

        def use(numbers, material=None):
            state.set("object", surface=dict(numbers))
            if material:
                state.set("ramp", material=material)

        def finishes():
            now = finish.preset_of(host.ramp()["material"], state.object["surface"])
            return [Item("Material's own", lambda: use({}), now == "own")] + [
                Item(name, lambda n=numbers, m=material: use(n, m), now == pid)
                for pid, name, material, numbers in finish.PRESETS
            ]

        self.picture = ObjectPicture(host.jobs, lambda c: host.take("ramp", host.ramp()["base"], c))
        self.shape = Switch(lit_shapes.SHAPES, lambda v: state.set("object", shape=v))
        self.fold = Switch(lit_shapes.FOLDS, lambda v: state.set("object", fold=v))
        self.finish = Pick("Finish", finishes)
        self.shading = Pick(
            "Shading",
            lambda: [
                Item(name, lambda on=on: state.set("object", banded=on), state.object["banded"] is on)
                for on, name in ((False, "Smooth"), (True, "Banded"))
            ],
        )
        self.surface_button = self.section("surface", "Surface")
        self.surface = QWidget()
        col = QVBoxLayout(self.surface)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        self.numbers = {
            k: Slide(name, 0, 100, "%", lambda v, k=k: surface(**{k: v / 100})) for k, name in finish.SLIDERS
        }
        for w in self.numbers.values():
            col.addWidget(w)
        self.across = button("Grain across", lambda: surface(across=not state.object["surface"].get("across")), True)
        col.addWidget(flow([self.across]))
        self.of_object = (
            self.picture,
            self.shape,
            self.fold,
            columns(self.finish, self.shading, stretch=(1, 1)),
            flow([self.surface_button]),
            self.surface,
        )
        for w in self.of_object:
            add(w)

    def _take(self, z):
        self.host.take("ramp", self.host.ramp()["base"], self.found[z])

    def _keep(self):
        self.host.keep(
            toolstate.colour_row(
                [self.found[z] for z in zones.ZONES], "Light zones", [zones.ZONE_NAMES[z] for z in zones.ZONES]
            ),
            "Light zones",
        )

    def refresh(self):
        s, r = self.state.light, self.host.ramp()
        on_object = s["view"] == "object"
        self.view.show_value(s["view"])
        o = self.state.object
        wanted = {self.fold: o["shape"] == "cloth", self.surface: self.opened == "surface"}
        for w in self.of_zones:
            w.setVisible(not on_object)
        for w in self.of_object:
            w.setVisible(on_object and wanted.get(w, True))
        self.row.show_ramp(r)
        lo, hi = (-90, 90) if on_object else (5, 85)
        height = clamp(s["elevation"], lo, hi)
        self.angle.show_value(round(s["azimuth"]))
        self.height_.span(lo, hi)
        self.height_.show_value(round(height))
        if on_object:
            return self._show_object(s, r)
        preset = scene.preset_of(r["light"], r["shadow"])
        self.strengths = s["strengths"] or (preset.strengths if preset else zones.DEFAULT_STRENGTHS)
        self.found = zones.zones_of(
            r["base"], r["material"], r["light"], r["shadow"], self.strengths, s["rim"], s["ground"]
        )
        self.ball.show_ball(zones.zone_map(s["azimuth"], height, ramp.material(r["material"]).sharp), self.found)
        for z, b in self.dots.items():
            if getattr(b, "colour", None) != self.found[z]:
                b.colour = self.found[z]
                b.setIcon(bands_icon([b.colour], 16))
        self.rim.show_value(colour=s["rim"] or r["light"])
        self.ground.show_value(colour=s["ground"])
        for w, v in zip(self.lamps, self.strengths):
            w.show_value(round(v * 100))
        self.reset.setEnabled(s["strengths"] is not None)

    def _show_object(self, s, r):
        o = self.state.object
        fin = finish.finish_of(r["material"], o["surface"])
        self.picture.show_object(
            o["shape"],
            o["fold"],
            o["banded"],
            fin,
            s["azimuth"],
            s["elevation"],
            [x.oklch for x in ramp.steps_of(r)],
            r["material"],
            r["light"],
        )
        self.shape.show_value(o["shape"])
        self.fold.show_value(o["fold"])
        now = finish.preset_of(r["material"], o["surface"])
        self.finish.show_value(
            {"own": "Material's own", "custom": "Custom"}.get(now)
            or next(name for pid, name, *_ in finish.PRESETS if pid == now)
        )
        self.shading.show_value("Banded" if o["banded"] else "Smooth")
        self.surface_button.setChecked(self.opened == "surface")
        for k, w in self.numbers.items():
            w.show_value(round(getattr(fin, k) * 100))
        self.across.setVisible("grain" in o["surface"])
        self.across.setChecked(fin.across)
