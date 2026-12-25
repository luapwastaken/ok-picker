"""Check: a palette in greyscale and as the colour-blind see it, and the current colour in print."""

from . import adjust
from .checks import VISIONS, nearest_riso, simulate
from .models import cmyk_of, hex_to_oklch
from .okcolor import in_p3_oklch, in_srgb_oklch, to_srgb_gamut
from .qt import QGridLayout, QLabel, Qt, QVBoxLayout, QWidget
from .toolkit import Bands, Chips, Slide, Switch, Words, button, columns, flow, qcolour
from .value import grey_of, value_of
from .widgets import Swatch
from .tool_base import Tool


class CheckRow(QWidget):
    """One way of seeing the palette: its colours that way, and the ones that come too close, with what can be done."""

    MOST = 6  # swatches shown of a run that reads as one grey

    def __init__(self, tool, name):
        super().__init__()
        self.problem = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        self.words = Words(faint=True)
        self.words.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.bands = Bands()
        self.close = []
        for i in range(self.MOST):
            c = Swatch(20, clickable=True)
            c.setMinimumWidth(14)
            c.setMaximumWidth(20)
            c.clicked.connect(lambda i=i: tool.host.pick(self.problem.swatches[i].oklch))
            self.close.append(c)
        self.ignore = button("Ignore", lambda: tool.ignore(self.problem.pairs))
        self.fix = button("Fix", lambda: tool.move(self.problem.fix))
        wide = (100,) * self.MOST + (1,)  # the swatches first, the gap after them takes the rest
        self.line = columns(*self.close, QWidget(), self.ignore, self.fix, stretch=wide)
        col.addWidget(columns(QLabel(name), self.words, stretch=(0, 1)))
        col.addWidget(self.bands)
        col.addWidget(self.line)

    def show_problem(self, p, more=0):
        self.problem = p
        self.words.setText(p.words + (f", {more} more" if more else "") if p else "✓")
        self.setToolTip("" if p else "Colours stay apart")
        self.line.setVisible(p is not None)
        if not p:
            return
        for i, c in enumerate(self.close):
            c.setVisible(i < len(p.swatches))
            if i < len(p.swatches):
                c.set_colour(qcolour(p.swatches[i].oklch).getRgb()[:3])
                c.setToolTip(p.swatches[i].name)
        self.ignore.setVisible(bool(p.pairs))
        self.fix.setVisible(bool(p.fix))


class CheckTool(Tool):
    jobs = ("check",)

    def build(self, add):
        state, host = self.state, self.host
        self.view = Switch([("vision", "Vision"), ("print", "Print")], lambda v: state.set("check", view=v))
        add(self.view)
        self.title = Words()
        add(self.title)

        self.bands = Bands()
        self.rows = {k: CheckRow(self, name) for k, name in (("grey", "Greyscale"), *VISIONS[1:])}
        self.flag_e = Slide("Min ΔE", 1, 40, "", lambda v: state.set("check", flagE=v), 0.5)
        self.flag_v = Slide("Min value", 1, 20, "", lambda v: state.set("check", flagV=v), 0.5)
        self.again = flow([button("Show ignored pairs", lambda: state.set("check", ignored=[]))])
        self.of_vision = (self.bands, *self.rows.values(), self.flag_e, self.flag_v, self.again)

        self.chips = Chips(24)
        self.chips.picked.connect(lambda i: host.pick(self.chips.cells[i]))
        self.facts = {k: QLabel() for k in ("≈CMYK", "sRGB", "P3")}
        facts = QWidget()
        grid = QGridLayout(facts)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        for i, (name, w) in enumerate(self.facts.items()):
            grid.addWidget(QLabel(name), i, 0)
            grid.addWidget(w, i, 1)
        self.ink, self.ink_name, self.ink_off = Swatch(20, clickable=True), Words(), QLabel()
        self.ink.setFixedWidth(28)
        self.ink.clicked.connect(lambda: host.pick(hex_to_oklch(self.riso[1])))
        self.outside = Words()
        self.wide = columns(self.outside, button("Map into sRGB", self._map), stretch=(1, 0))
        self.of_print = (
            self.chips,
            facts,
            columns(self.ink, self.ink_name, self.ink_off, stretch=(0, 1, 0)),
            self.wide,
        )
        for w in self.of_vision + self.of_print:
            add(w)

    def ignore(self, pairs):
        self.state.set("check", ignored=list(dict.fromkeys([*self.state.check["ignored"], *pairs])))

    def move(self, changes, words="Colours moved"):
        """The palette's colours put right, with a way back."""
        was = self.state.palettes
        self.state.recolour(changes)
        self.host.say(words, {"palettes": was})

    def _map(self):
        self.move({w.id: to_srgb_gamut(w.oklch) for w in self.far}, "Colours moved into sRGB")

    def refresh(self):
        s = self.state.check
        title, found = self.state.checked(self.host.ramp())
        self.title.setText(title)
        self.view.show_value(s["view"])
        vision = s["view"] == "vision"
        self.far = [w for w in found if not in_srgb_oklch(w.oklch)] if self.state.palette["rows"] else []
        wanted = {self.again: bool(s["ignored"]), self.wide: bool(self.far)}
        for w in self.of_vision:
            w.setVisible(vision and wanted.get(w, True))
        for w in self.of_print:
            w.setVisible(not vision and wanted.get(w, True))
        if not vision:
            return self._show_print(found)
        self.bands.show_colours([w.oklch for w in found])
        self.flag_e.show_value(s["flagE"])
        self.flag_v.show_value(s["flagV"])

        def look():
            seen = {"grey": [grey_of(value_of(w.oklch)) for w in found]}
            for kind, _ in VISIONS[1:]:
                seen[kind] = [simulate(w.oklch, kind) for w in found]
                yield
            return seen, (yield from adjust.check_steps(found, s["flagE"], s["flagV"], s["ignored"]))

        self.host.jobs.run("check", (tuple(found), s["flagE"], s["flagV"], tuple(s["ignored"])), look, self._show, 60)

    def _show(self, out):
        seen, (grey, vision) = out
        for k, colours in seen.items():
            self.rows[k].bands.show_colours(colours)
            if k == "grey":
                self.rows[k].show_problem(grey[0] if grey else None, len(grey) - 1)
            else:
                self.rows[k].show_problem(vision[k])

    def _show_print(self, found):
        value = self.host.value()
        self.chips.show_chips([w.oklch for w in found], value, [w.name for w in found])
        self.facts["≈CMYK"].setText(" ".join(map(str, cmyk_of(value))))
        self.facts["sRGB"].setText("In" if in_srgb_oklch(value) else "Out")
        self.facts["P3"].setText("In" if in_p3_oklch(value) else "Out")
        self.riso = name, ink, off = nearest_riso(value)
        self.ink.set_colour(qcolour(hex_to_oklch(ink)).getRgb()[:3])
        self.ink.setToolTip(ink.upper())
        self.ink_name.setText(f"Riso {name}")
        self.ink_off.setText(f"ΔE {off:.1f}")
        self.outside.setText(f"{len(self.far)} outside sRGB")
