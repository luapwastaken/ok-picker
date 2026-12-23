"""Harmony: the colours that go with the current one round the wheel."""

from . import toolstate
from .harmony import KINDS, harmony
from .qt import QLabel
from .toolkit import Chips, button, columns
from .tool_base import Tool


class HarmonyTool(Tool):
    def build(self, add):
        self.rows, self.base = {}, None
        width = 0
        for kind, name, _ in KINDS:
            label = QLabel(name)
            width = max(width, label.sizeHint().width())
            chips = Chips(24)
            chips.picked.connect(lambda i, k=kind: self.host.take("harmony", self.base, self.rows[k][1].cells[i]))
            plus = button(
                "+",
                lambda k=kind, n=name: self.host.keep(toolstate.colour_row(self.rows[k][1].cells, n), n),
                tip="Add to palette",
            )
            self.rows[kind] = (label, chips)
            add(columns(label, chips, plus, stretch=(0, 1, 0)))
        for label, _ in self.rows.values():
            label.setFixedWidth(width)

    def refresh(self):
        self.base = self.state.base_for("harmony", self.host.value())
        for kind, (_, chips) in self.rows.items():
            chips.show_chips([self.base, *harmony(self.base, kind)], self.host.value())
