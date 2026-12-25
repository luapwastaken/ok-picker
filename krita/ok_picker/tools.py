"""The colour tools under the picker: a row of tabs and the open tool. Each tool has a file of its own (tool_*.py). The maths is
in the modules beside them and what is kept is in toolstate.py; a tool only reads the state and shows it, and is made and
refreshed only while its tab is open. Nothing here touches the document."""

from krita import Krita
from . import kritaio, registry, toolstate
from .qt import QApplication, QHBoxLayout, QPoint, Qt, QTimer, QToolButton, QVBoxLayout, QWidget
from .models import hex_to_oklch
from .session import from_rgb16
from .toolkit import Item, Jobs, Words, button, flow
from .tool_base import THROTTLE
from .tool_check import CheckTool
from .tool_harmony import HarmonyTool
from .tool_layers import LayersTool
from .tool_light import LightTool
from .tool_mix import MixTool
from .tool_palette import PaletteTool
from .tool_ramp import RampTool
from .tool_vary import VaryTool

AFTER_DOUBLE = 250  # ms: the second press of a double click on a tab must not meet what scrolled under the pointer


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
            for d in registry.living(registry.DOCKERS):
                d.tools.soon()

        state.on_change = changed
    return state


class Undo(QToolButton):
    """It comes up where something else may just have been pressed: the second press of that double click is not for it."""

    def mouseDoubleClickEvent(self, e):
        e.accept()


class Tools(QWidget):
    """The tabs and the open tool. A pinned tool sits among the picker's parts, and the line that says what just happened
    (`notice`) at the docker's lower edge: the docker puts them there."""

    def __init__(self, docker):
        super().__init__()
        self.docker, self.state = docker, shared_state()
        self.jobs = Jobs(self)
        self.made, self.live = {}, []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(THROTTLE)
        self._timer.timeout.connect(self.refresh)
        self._brought = None  # how far the docker was scrolled to show a tool just opened
        self._bring_timer = QTimer(self)
        self._bring_timer.setSingleShot(True)
        self._bring_timer.timeout.connect(self._bring)
        col = self.column = QVBoxLayout(self)
        col.setContentsMargins(0, 4, 0, 0)
        col.setSpacing(6)
        self.tabs = {tid: button(label, lambda t=tid: self.press(t), True, wide=True) for tid, label in toolstate.TOOLS}
        self.tab_row = flow([*self.tabs.values(), button("⋯", docker.show_sheet, tip="Parts")], fill=True, gap=2)
        col.addWidget(self.tab_row)
        col.addStretch(1)
        self.notice = QWidget()
        row = QHBoxLayout(self.notice)
        row.setContentsMargins(4, 0, 4, 4)
        self.notice_words = Words()
        self.undo = Undo()
        self.undo.setText("Undo")
        self.undo.clicked.connect(lambda _c=False: self._undo())
        row.addWidget(self.notice_words, 1)
        row.addWidget(self.undo)
        self.notice.hide()
        self._back, self._made = None, {}  # what Undo puts back, and what it takes back: parts of the state by name
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._notice_over)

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
        if bg:
            out.append(Item("Background colour", lambda: fn(bg), colours=[bg]))
        recent = [(h, hex_to_oklch(h)) for h in self.docker.session.recent]
        lines = [Item(h.upper(), lambda c=c: fn(c), colours=[c]) for h, c in recent]
        return out + (["Recent", *lines] if lines else [])

    def say(self, text, back=None):
        """A line for a few seconds; with Undo where `back` has parts of the state as they were before the last change."""
        self._back = back
        self._made = {part: getattr(self.state, part) for part in back or ()}
        self.notice_words.setText(text)
        self.undo.setVisible(back is not None)
        self.notice.show()
        self._notice_timer.start(8000 if back else 4000)

    def _notice_over(self):
        """Its time is up. In the middle of a press it stays: without it the docker may scroll, under the pointer."""
        if QApplication.mouseButtons() == Qt.MouseButton.NoButton:
            self.notice.hide()
        else:
            self._notice_timer.start(200)

    def _undo(self):
        self.notice.hide()
        if self._back and self._unchanged():
            for part, was in self._back.items():
                self.state.set(part, **was)

    def _unchanged(self):
        """Whether what Undo would take back is still the last change: a newer one would go with it."""
        return all(getattr(self.state, part) is made for part, made in self._made.items())

    def use_preset(self, name):
        """The parts a preset replaces can be put back, also after a second preset."""
        state = self.state
        if name == state.preset():
            return
        again = "parts" in self._made and self._unchanged()
        was = self._back if again else {"parts": state.parts, "tabs": state.tabs}
        state.use_preset(name)
        self.say(f"{name.capitalize()} parts", was)

    def keep(self, row, what):
        self.state.add_row(row)
        self.say(f"{what} added to {self.state.palette['name']}")

    # ---- showing ----

    def press(self, tid):
        """The open tab pressed again closes it. The room it had stays for a moment: without it a low docker scrolls, and the
        second press of a double click would meet a colour."""
        self.setMinimumHeight(self.height())
        self.state.set("tabs", open=None if self.state.tabs["open"] == tid else tid)
        self.refresh()
        self._brought = None
        self._bring_timer.start(AFTER_DOUBLE)

    def _bring(self):
        """A tool just opened comes into sight, up to its tabs at the top: in a low docker it opened below the edge, as if
        nothing had happened. It follows while the tool still grows, until somebody scrolls."""
        if self.minimumHeight():
            self.setMinimumHeight(0)
            self._bring_timer.start(THROTTLE)  # once it is laid out without it
            return
        if self.state.tabs["open"] is None:
            return
        bar, view = self.docker.scroll.verticalScrollBar(), self.docker.scroll.viewport()
        if self._brought not in (None, bar.value()) or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return
        top = bar.value() + self.mapTo(view, QPoint(0, 0)).y()
        bar.setValue(min(top, max(bar.value(), top + self.height() - view.height())))
        self._brought = bar.value()
        if self.jobs.busy():
            self._bring_timer.start(THROTTLE)

    def soon(self):
        """Refresh before long: a drag asks far more often than a tool needs to be drawn."""
        if not self._timer.isActive():
            self._timer.start()

    def tool(self, tid):
        """The tool's widget, made the first time it is wanted."""
        if tid not in self.made:
            self.made[tid] = _TOOLS[tid](self)
        return self.made[tid]

    def refresh(self):
        if not self._unchanged():
            self._back, self._made = None, {}
            self.notice.hide()
        parts, tid = self.state.parts, self.state.tabs["open"]
        tid = tid if tid in parts["tabs"] else None
        live = [i for i in parts["order"] if i in _TOOLS and (i in parts["on"] or i == tid)]
        for i in self.live:
            if i not in live:
                self.made[i].hide()
                for name in self.made[i].jobs:
                    self.jobs.drop(name)
        self.live = live
        if tid and self.column.indexOf(self.tool(tid)) != 1:
            self.column.insertWidget(1, self.tool(tid))
        self.docker.arrange()
        rank = {self.tabs[i]: k for k, i in enumerate(i for i in parts["order"] if i in self.tabs)}
        lay = self.tab_row.layout()
        lay.items.sort(key=lambda item: rank.get(item.widget(), len(rank)))
        lay.invalidate()
        for i, b in self.tabs.items():
            b.setVisible(i in parts["tabs"])
            b.setChecked(i == tid)
        for i in live:
            if self.docker._usable:
                self.made[i].refresh()
            self.made[i].show()


_TOOLS = {
    "ramp": RampTool,
    "mix": MixTool,
    "harmony": HarmonyTool,
    "light": LightTool,
    "layers": LayersTool,
    "palette": PaletteTool,
    "check": CheckTool,
    "vary": VaryTool,
}
