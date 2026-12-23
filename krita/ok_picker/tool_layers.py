"""Layers: the shadow and light layers that shade all of a palette's flats at once."""

from . import layers, toolstate
from .models import hex_to_oklch
from .pictures import StillPicture
from .qt import QApplication, QCheckBox, QHBoxLayout, QLabel, Qt, QWidget
from .toolkit import BandButton, Item, Switch, Words, button, flow, popup
from .widgets import NumField, Swatch
from .tool_base import Tool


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
    jobs = ("layers", "still")

    def build(self, add):
        state = self.state
        self.solved = None  # (flats, recipe): the last answer stays up until the next one
        self.rows, self.flat_buttons = [], []
        self.still = StillPicture(self.host.jobs)
        add(self.still)
        self.show_ = Switch(
            [("layers", "Layers"), ("ramps", "Ramps"), ("flats", "Flats")], lambda v: state.set("layers", show=v)
        )
        add(self.show_)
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
        self.linear = button(
            "Linear",
            lambda: state.set("layers", space="srgb" if state.layers["space"] == "linear" else "linear"),
            True,
            "Blend in linear RGB",
        )
        self.copy = button("Copy", self._copy, tip="Copy the layers as text")
        add(flow([self.linear, self.copy], push=True))

    def _copy(self):
        QApplication.clipboard().setText(layers.recipe_text(self.rows, self.solved[1].space))
        self.host.say("Layers copied")

    def _flat_menu(self, b):
        s, fid = self.state.layers, b.flat.id

        def flip(key):
            return lambda: self.state.set("layers", **{key: toolstate.flip(s[key], fid)})

        popup(
            b,
            [
                b.flat.name,
                Item("In the drawing", flip("out"), fid not in s["out"]),
                Item("Background", flip("background"), b.flat.background),
                Item("Matters most", flip("star"), b.flat.star),
            ],
        )

    def refresh(self):
        s, r = self.state.layers, self.host.ramp()
        flats = self.state.flats(r)
        used = [f for f in flats if f.id not in s["out"]]
        # solving takes a moment: it waits until the colours rest
        self.host.jobs.run(
            "layers",
            (tuple(used), s["mode"], s["space"]),
            lambda: layers.solve_steps(used, s["space"], s["mode"]) if used else iter(()),
            lambda recipe: self._show(used, recipe),
            200,
        )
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
                b.show_rows(
                    [[hex_to_oklch(h) for h in (lit, f.hex, shade)]],
                    ("★ " if f.star else "") + f.name,
                    f.id in s["out"],
                )
        self.rows = (
            layers.rows_of(self.solved[1], self.solved[0], r["light"], r["shadow"], s["rim"], s["mood"], on)
            if self.solved
            else []
        )
        self.show_.show_value(s["show"])
        self.still.show_still(s["show"], flats, self.solved, self.rows)
        shown = {x.key: x for x in self.rows}
        for k, w in self.lines.items():
            w.setVisible(k in shown)
            if k in shown:
                w.show_row(shown[k])
        self.none.setVisible(not used)
        where = {"shadow": "in shadow", "light": "in the light"}
        bad = (
            [
                f"{f.name}: {'hue drifts' if kind == 'hue' else 'muddy'} {where[zone]}"
                for f, zone, kind in layers.muddy(*self.solved, on)
            ]
            if self.solved
            else []
        )
        self.warnings.setText("\n".join(bad))
        self.warnings.setVisible(bool(bad))
        self.copy.setEnabled(any(x.on for x in self.rows))

    def _show(self, flats, recipe):
        self.solved = (flats, recipe) if recipe else None
        self.refresh()
