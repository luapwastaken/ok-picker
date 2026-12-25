"""Vary: other colour schemes, or other lights, for what there is."""

from . import toolstate, variations
from .qt import Qt, QVBoxLayout, QWidget
from .toolkit import BandButton, Switch, bands_icon, button, flow
from .tool_base import Tool


class VaryTool(Tool):
    jobs = ("vary",)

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
        add(
            flow(
                [
                    button("New", lambda: self._again(seed=variations.next_seed(state.vary["seed"]))),
                    self.more,
                    self.back,
                    self.use,
                ],
                push=True,
            )
        )
        self.sections = [self.section("subjects", "Subjects"), self.section("locks", "Locks")]
        self.section_box = flow(self.sections)
        add(self.section_box)
        self.subjects = QWidget()
        col = QVBoxLayout(self.subjects)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.kinds = {
            k.id: button(k.label, lambda i=k.id: self._again(on=toolstate.flip(state.vary["on"], i)), True)
            for k in variations.KINDS
        }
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
        """A press on one of the card's colours paints with it, too; the ramp the cards are made from stays."""
        self.at = self.cell_buttons.index(b)
        if b.pressed_colour:
            self.host.take("ramp", self.host.ramp()["base"], b.pressed_colour)
        self.refresh()

    def _add(self, p):
        self.state.add_palette(p)
        self.host.say(f"{p['name']} added to palettes")

    def _use(self):
        cell = self.cells[self.at][0]
        r = self.host.ramp()
        self._add(
            toolstate.palette_of(
                self.state.free_name(cell.label), cell, self.state.like(r), [b for _, b in self.state.bases(r)]
            )
        )

    def _make(self):
        s, like = self.state.vary, self.state.like(self.host.ramp())
        bases = variations.subject_bases(variations.picked_ids(s["on"], s["tones"]))
        self._add(
            toolstate.new_palette(
                self.state.free_name("Subjects"),
                [
                    toolstate.ramp_row(variations.ramp_for(b, (like["light"], like["shadow"]), like), b.name)
                    for b in bases
                ],
            )
        )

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
        for b, words in zip(
            self.sections,
            (f"Subjects {len(s['on'])}" if s["on"] else "Subjects", f"Locks {locked}" if locked else "Locks"),
        ):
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
            b = button(
                "",
                lambda n=len(self.lock_buttons): self._again(
                    locked=toolstate.flip(self.state.vary["locked"], self.lock_buttons[n].id)
                ),
                True,
            )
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
