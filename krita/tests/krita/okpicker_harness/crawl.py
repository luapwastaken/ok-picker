"""Presses everything there is: every button, swatch and slider of a view, every line of every menu and of the menus inside
it. Each press has to change something, must not lose its target between press and release, and must leave no menu open."""

import time

from PyQt5.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QSlider,
    QToolButton,
    QWidget,
)

from .bench import Kept, bring, changed, choose, known, menu_lines, menus, settle
from .report import check, log


def words_of(widget):
    text = widget.text() if hasattr(widget, "text") else ""
    return (text or getattr(widget, "label", "") or widget.toolTip() or widget.objectName()).replace("\n", " ").strip()


def is_shown(widget, inside):
    return widget.isVisible() and widget.isEnabled() and inside.isAncestorOf(widget)


def spots(inside):
    """(name, widget, x, y, button) of every place under `inside` that takes a press."""
    from ok_picker.pictures import Ball, ObjectPicture
    from ok_picker.toolkit import Chips
    from ok_picker.widgets import Swatch, SwatchRow

    out = []
    for w in inside.findChildren(QWidget):
        if not is_shown(w, inside):
            continue
        kind, words = type(w).__name__, words_of(w)
        if isinstance(w, (QAbstractButton, QComboBox)):
            menu = getattr(w, "menu", None)
            split = callable(menu) and menu() is not None and w.popupMode() == w.MenuButtonPopup
            on_words = split or isinstance(w, QCheckBox)  # only its box and words take a press
            out.append(("%s %r" % (kind, words), w, 12 if on_words else None, None, "left"))
            if split:
                out.append(("%s %r, its arrow" % (kind, words), w, w.width() - 5, None, "left"))
        elif isinstance(w, Swatch) and w.clickable:
            out.append(("swatch %r" % words, w, None, None, "left"))
        elif isinstance(w, SwatchRow):
            for i in [i for i, c in enumerate(w.cells) if c][:12:3]:
                r = w._cell_rect(i)
                out.append(("cell %d of %s" % (i, kind), w, r.center().x(), r.center().y(), "left"))
        elif isinstance(w, Chips):
            count = len(w.cells)
            for i in sorted({0, count // 2, count - 1} if count else ()):
                r = w.rect_of(i)
                out.append(("chip %d of %d" % (i, count), w, r.center().x(), r.center().y(), "left"))
                if w.menu:
                    out.append(("chip %d of %d, right" % (i, count), w, r.center().x(), r.center().y(), "right"))
        elif isinstance(w, (Ball, ObjectPicture)):
            r = w.box()
            out.append((kind, w, r.center().x() - r.width() * 0.2, r.center().y() - r.height() * 0.2, "left"))
    return numbered(out)


def numbered(found):
    """The second and later places of one name get their number."""
    seen = {}
    out = []
    for name, *place in found:
        seen[name] = seen.get(name, 0) + 1
        out.append((name if seen[name] == 1 else "%s #%d" % (name, seen[name]), *place))
    return out


def place_of(widget):
    corner = widget.mapToGlobal(widget.rect().topLeft())
    return corner.x(), corner.y(), widget.width(), widget.height()


class Crawl:
    """`deep`: every line of every menu; otherwise, and where several places have one name, only the last line."""

    def __init__(self, hand, name, inside, setup, deep=True):
        self.hand, self.name, self.inside, self.setup, self.deep = hand, name, inside, setup, deep
        self.idle, self.moved, self.stuck, self.pressed = [], [], [], 0

    def ready(self):
        self.hand.on_gui(self.setup)
        settle(self.hand)

    def find(self, name):
        return next((s for s in self.hand.on_gui(lambda: spots(self.inside())) if s[0] == name), None)

    def press(self, spot):
        """A press on a spot: what it changed. Notes when the spot slipped away under the pointer."""
        name, widget, x, y, button = spot
        hand = self.hand
        if not bring(hand, widget, y):
            self.stuck.append(name + ": out of reach")
        before = hand.on_gui(known)
        point = hand.spot(widget, x, y)
        there = hand.widget_at(point)
        if there is not widget:
            self.stuck.append("%s: under %s" % (name, type(there).__name__))
        hand.move(point)
        hand.press(button)
        at = hand.on_gui(lambda: place_of(widget))
        time.sleep(0.07)
        still = hand.on_gui(lambda: place_of(widget) if widget.isVisible() else at)
        if still != at and not hand.on_gui(menus):
            self.moved.append((name, at, still))
        hand.release(button)
        settle(hand)
        self.pressed += 1
        return changed(before, hand.on_gui(known))

    def run(self):
        self.ready()
        for name in self.hand.on_gui(lambda: [s[0] for s in spots(self.inside())]):
            self.ready()
            spot = self.find(name)
            if spot is None:
                self.stuck.append(name + ": not there the second time")
                continue
            if repr("Open") in name:
                continue
            was_on = self.hand.on_gui(lambda: isinstance(spot[1], QToolButton) and spot[1].isChecked())
            did = self.press(spot)
            log("  ", self.name, "|", name, "|", did or "NOTHING")
            if self.hand.on_gui(menus):
                self.menu(name)
            elif not did and not was_on:
                self.idle.append(name)
            self.close_dialog(name)
        self.report()

    def close_dialog(self, name):
        """A box that asks for a name: typed into and closed."""
        if not self.hand.on_gui(lambda: isinstance(QApplication.activeModalWidget(), QInputDialog)):
            return False
        before = self.hand.on_gui(known)
        self.hand.type("Zebra 7")
        self.hand.key("Enter")
        settle(self.hand)
        if "Zebra 7" not in self.hand.on_gui(known)["parts"]:
            self.idle.append(name + ": the name typed is not taken")
        if self.hand.on_gui(lambda: QApplication.activeModalWidget() is not None):
            self.stuck.append(name + ": the box stays")
            self.hand.key("Esc")
        return changed(before, self.hand.on_gui(known))

    # ---- menus ----

    def lines(self):
        """Every way through the open menu: (words, words in the menu inside...), each with whether it is ticked."""
        out = []

        def walk(menu, path):
            for _i, text, action in menu_lines(menu):
                if not action.isEnabled():
                    continue
                if action.menu() is not None:
                    walk(action.menu(), (*path, text))
                else:
                    out.append(((*path, text), action.isCheckable() and action.isChecked()))

        walk(menus()[0], ())
        return out

    def menu(self, name):
        hand = self.hand
        lines = hand.on_gui(self.lines)
        hand.key("Esc")
        if repr("Save as") in name:
            return
        settle(hand)
        if hand.on_gui(menus):
            self.stuck.append(name + ": Esc leaves its menu open")
        for path, ticked in lines if self.deep and " #" not in name else lines[-1:]:
            self.ready()
            spot = self.find(name)
            if spot is None:
                self.stuck.append("%s: gone before %s" % (name, path))
                return
            self.press(spot)
            before = hand.on_gui(known)
            before["popup"] = False
            try:
                choose(hand, *path)
            except StopIteration:
                self.stuck.append("%s > %s: not found" % (name, " > ".join(path)))
                continue
            settle(hand)
            self.pressed += 1
            did = changed(before, hand.on_gui(known))
            log("  ", self.name, "|", name, ">", " > ".join(path), "|", did or "NOTHING", "(ticked)" if ticked else "")
            if hand.on_gui(menus):
                self.stuck.append("%s > %s: the menu stays" % (name, " > ".join(path)))
            named = self.close_dialog("%s > %s" % (name, " > ".join(path)))
            if not did and not ticked and not named:
                self.idle.append("%s > %s" % (name, " > ".join(path)))

    def report(self):
        check("%s: every one of %d presses does something" % (self.name, self.pressed), not self.idle, self.idle)
        check("%s: nothing slips away between press and release" % self.name, not self.moved, self.moved)
        check("%s: everything can be reached, no menu stays open" % self.name, not self.stuck, self.stuck)


def slide(hand, slider):
    """Drags a slider's handle over to its other half. What the number was on the way, and at the end."""
    from PyQt5.QtWidgets import QStyle, QStyleOptionSlider

    def handle():
        option = QStyleOptionSlider()
        slider.initStyleOption(option)
        return slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider).center()

    bring(hand, slider)
    at = hand.on_gui(handle)
    width = hand.on_gui(slider.width)
    y = at.y()
    end = width * (0.25 if at.x() > width / 2 else 0.75)
    way = [hand.spot(slider, at.x() + (end - at.x()) * i / 12, y) for i in range(13)]
    seen = []
    hand.move(way[0])
    hand.press()
    for p in way[1:]:
        hand.move(p)
        time.sleep(0.02)
        seen.append(hand.on_gui(slider.value))
    hand.release()
    settle(hand)
    return seen, hand.on_gui(slider.value)


def run_sliders(hand, name, inside):
    """Every slider of a view: it follows the hand, and stays where it was let go."""
    for slider in hand.on_gui(lambda: [s for s in inside().findChildren(QSlider) if is_shown(s, inside())]):
        label = hand.on_gui(lambda: slider.parentWidget().field.toolTip())
        kept = hand.on_gui(Kept)
        before = hand.on_gui(known)
        seen, end = slide(hand, slider)
        good = len(set(seen)) >= 5 and end == seen[-1] and changed(before, hand.on_gui(known))
        jumps = sum((b - a) * (seen[-1] - seen[0]) < 0 for a, b in zip(seen, seen[1:]))
        check("%s: the slider %s follows and stays" % (name, label), good and not jumps, (seen, end))
        hand.key("Up")
        settle(hand)
        check(
            "%s: ... and the arrow keys step it" % name,
            hand.on_gui(slider.value) == end + 1,
            (end, hand.on_gui(slider.value)),
        )
        hand.on_gui(kept.back)
        settle(hand)
