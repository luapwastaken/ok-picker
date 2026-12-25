"""Anything after anything: presses, drags, typing, the wheel, other sizes and colours from Krita in an order drawn by lot, in
which nothing goes back to a known state in between. After each step the docker has to be sound: it and Krita have one
colour, its buttons show its settings, no gesture, menu or box is left open. The lot is the same on every run."""

import random

from PyQt5.QtWidgets import QApplication

from . import live
from .bench import bring, choose, menus, settle
from .crawl import Crawl, spots
from .drive import floating
from .report import K, R, check, log
from .walk_crawl import base_state
from .walk_drags import agrees

STEPS = 160
OWN_WALK = ("'Open'", "'Save as'")  # they open the file dialog: walk_files.py
WORDS = ("0", "77", "50+10", "999", "-5", "#3a7f52", "rgb(200 40 10)", "nonsense", "")


def unsound():
    """What is wrong with the docker now that nothing is going on."""
    d, s = live.D, live.D.session
    field = QApplication.focusWidget()
    wrong = {
        "the docker and Krita have two colours": not agrees(),
        "a gesture was never ended": s._depth != 0,
        "a menu is left open": QApplication.activePopupWidget() is not None,
        "a box is left open": QApplication.activeModalWidget() is not None,
        "a number is half typed in a field without the keyboard": any(
            f._edited and f is not field for f in (*d.num_fields, d.value_field)
        ),
        "the colour field shows another colour": d.colour_edit is not field and d.colour_edit.text() != s.hex(),
        "Hold value": d.hold_value.isChecked() != s.state.value_lock,
        "Hold hue": d.hold_hue.isChecked() != s.state.hue_lock,
        "the style": [k for k, b in d.style_buttons.items() if b.isChecked()] != [s.style],
        "the model": d.model_box.currentData() != s.model,
        "the tabs": [k for k, b in d.tools.tabs.items() if b.isChecked()] != [k for k in [open_tab()] if k],
        "Use sRGB colour": d.sheet is None and d.use_srgb.isVisibleTo(d.notes) != s.outside_srgb(),
    }
    return [what for what, is_so in wrong.items() if is_so]


def open_tab():
    return live.D.tools.state.tabs["open"]


class Wander:
    def __init__(self, hand, seed):
        self.hand, self.draw = hand, random.Random(seed)
        self.done, self.bad = [], []
        self.kinds = {
            self.press: 12,
            self.press_twice: 2,
            self.press_right: 1,
            self.drag: 6,
            self.type: 4,
            self.wheel: 1,
            self.resize: 1,
            self.from_krita: 1,
        }

    def run(self, steps):
        for _ in range(steps):
            step = self.draw.choices(list(self.kinds), list(self.kinds.values()))[0]
            thrown = len(R["exceptions"])
            self.done.append(step())
            self.answer()
            settle(self.hand)
            wrong = self.hand.on_gui(unsound)
            if len(R["exceptions"]) > thrown:
                wrong.append("an exception: " + R["exceptions"][-1].splitlines()[-1])
            log("  ", self.done[-1], "|", wrong or "sound")
            if wrong:
                self.bad.append((self.done[-4:], wrong))
                self.hand.key("Esc")
                self.hand.on_gui(base_state)
                settle(self.hand)

    # ---- steps: each does something and says what ----

    def spot(self):
        """A place that takes a press, brought into view."""
        inside = live.D.widget()
        found = self.hand.on_gui(lambda: [s for s in spots(inside) if not any(w in s[0] for w in OWN_WALK)])
        name, widget, x, y, _button = self.draw.choice(found)
        bring(self.hand, widget, y)
        return name, self.hand.spot(widget, x, y)

    def press(self):
        name, point = self.spot()
        self.hand.click(point)
        return "press " + name

    def press_twice(self):
        name, point = self.spot()
        self.hand.click(point, hold=0.03)
        self.hand.click(point, hold=0.03)
        return "two quick presses on " + name

    def press_right(self):
        name, point = self.spot()
        self.hand.click(point, button="right")
        return "right press " + name

    def drag(self):
        """Over any surface or slider, out of it as often as not."""
        from ok_picker.widgets import Dragged

        def shown():
            return [w for w in live.D.findChildren(Dragged) if w.isVisible()]

        found = self.hand.on_gui(shown)
        if not found:
            return "nothing to drag"
        widget = self.draw.choice(found)
        bring(self.hand, widget)
        wide, high = self.hand.on_gui(lambda: (widget.width(), widget.height()))
        a, b = [(self.draw.uniform(0, wide), self.draw.uniform(0, high)) for _ in range(2)]
        b = (b[0] * 1.6 - wide * 0.3, b[1] * 1.6 - high * 0.3)
        way = [(a[0] + (b[0] - a[0]) * i / 10, a[1] + (b[1] - a[1]) * i / 10) for i in range(11)]
        self.hand.drag([self.hand.spot(widget, *p) for p in way])
        return "drag " + type(widget).__name__

    def type(self):
        d = live.D
        fields = [*d.num_fields, d.value_field, d.colour_edit]
        shown = self.hand.on_gui(lambda: [f for f in fields if f.isVisible()])
        if not shown:
            return "no field"
        field = self.draw.choice(shown)
        bring(self.hand, field)
        self.hand.click(self.hand.spot(field))
        words, leave = self.draw.choice(WORDS), self.draw.choice(("Enter", "Esc", "Up", None))
        self.hand.type(words)
        if leave:
            self.hand.key(leave)
        return "%r into field %d, then %s" % (words, fields.index(field), leave)

    def wheel(self):
        name, point = self.spot()
        turns = self.draw.choice((-3, -1, 1, 3))
        self.hand.wheel(point, turns)
        return "wheel %d over %s" % (turns, name)

    def resize(self):
        size = self.draw.choice((240, 300, 400, 620)), self.draw.choice((420, 700, 900))
        self.hand.on_gui(lambda: floating(*size))
        return "the docker %d x %d" % size

    def from_krita(self):
        self.hand.on_gui(K.action("toggle_fg_bg").trigger)
        return "Krita swaps its colours"

    # ---- what a step may leave: a menu, a box that asks ----

    def answer(self):
        """A menu gets a line, a press beside it or Esc; a box gets words and Enter, or Esc."""
        hand = self.hand
        if hand.on_gui(menus):
            lines = hand.on_gui(Crawl(hand, "", None, None).lines)
            way = self.draw.choice(("line", "line", "line", "Esc"))
            if lines and way == "line":
                path = self.draw.choice(lines)[0]
                self.done[-1] += " > " + " > ".join(path)
                choose(hand, *path)
            else:
                self.done[-1] += ", Esc"
                for _ in hand.on_gui(menus):
                    hand.key("Esc")
        elif hand.on_gui(lambda: QApplication.activePopupWidget() is not None):  # the list of models
            keys = self.draw.choice((("Down", "Enter"), ("Up", "Enter"), ("Esc",)))
            self.done[-1] += ", " + ", ".join(keys)
            for key in keys:
                hand.key(key)
        settle(hand)
        if hand.on_gui(lambda: QApplication.activeModalWidget() is not None):
            hand.type("Zebra")
            hand.key(self.draw.choice(("Enter", "Esc")))


def wander(seed):
    def walk(hand):
        way = Wander(hand, seed)
        way.run(STEPS)
        check("%d steps drawn by lot (%d): the docker is sound after each" % (STEPS, seed), not way.bad, way.bad)
        hand.on_gui(lambda: floating(340, 900))

    return walk
