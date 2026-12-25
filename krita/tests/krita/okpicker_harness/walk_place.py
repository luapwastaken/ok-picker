"""The docker in its place: documents and windows that come and go, types of document, files dragged over it, small sizes, and
at rest."""

import os
import time

from PyQt5.QtCore import QEvent, QMimeData, QObject, QPoint, Qt, QUrl
from PyQt5.QtGui import QDragEnterEvent, QDragLeaveEvent
from PyQt5.QtWidgets import QApplication, QDockWidget, QLabel, QSlider, QWidget

from . import live
from .bench import Ear, bring, choose, click, settle, viewport
from .check_look import shot
from .drive import floating, put_colour
from .krita_side import SRGB, close_doc, doc_matrix, new_doc
from .report import K, OUT, check, wait
from .walk_crawl import COLOUR, base_state, views
from .walk_drags import agrees
from .walk_menus import show_tool


def run_document_types(hand):
    """Every type of document the harness has: a drag, a swatch, a typed number and a tool, and Krita has the colour."""
    ask, d = hand.on_gui, live.D
    for label, model, depth, profile in ask(doc_matrix):
        doc = ask(lambda: new_doc(model, depth, profile, label)[0])
        hand.rest(0.3)
        area = [hand.spot(d.area, *at) for at in ((60, 40), (90, 60), (120, 80), (150, 50))]
        steps = {
            "a drag on the area": lambda: hand.drag(area),
            "a tint": lambda: click(hand, d.tint_row, 60, 8),
            "a typed number": lambda: (click(hand, d.num_fields[0]), hand.type("77"), hand.key("Enter")),
            "a step of the ramp": lambda: (show_tool(hand, "ramp"), click(hand, d.tools.made["ramp"].chips, 8, 8)),
            "the small swatch": lambda: click(hand, d.previous),
        }
        for name, step in steps.items():
            before = ask(live.S.hex)
            step()
            settle(hand)
            now = ask(live.S.hex)
            check("%s: %s, and Krita has the colour" % (label, name), now != before and ask(agrees), (before, now))
        ask(lambda: close_doc(doc))
    live.VIEW = ask(live.WIN.activeView)


def needed_height(width):
    """How high the docker's contents are at a width."""
    inside = live.D.scroll.widget()
    return inside.heightForWidth(width) if inside.hasHeightForWidth() else inside.sizeHint().height()


def resizes(hand, ear, seconds):
    """How often the widget the ear is on changes its size within that time."""
    ear.heard.clear()
    time.sleep(seconds)
    return hand.on_gui(lambda: ear.heard.count("resize"))


def run_rest(hand):
    """At rest nothing goes on: at no height does the docker lay itself out over and over."""
    ask, d = hand.on_gui, live.D
    for tid in (None, "ramp", "layers", "check", "palette"):
        show_tool(hand, tid)
        ear = ask(lambda: Ear(d.area))
        need = ask(lambda: needed_height(320))
        busy = []
        for high in range(max(300, need - 60), need + 90, 6):
            ask(lambda: d.resize(340, high))
            hand.rest(0.1)
            if resizes(hand, ear, 0.12) > 1 and resizes(hand, ear, 0.5) > 1:  # a slow moment is not a loop
                busy.append(high)
        check("%s open: no height makes the docker lay itself out again and again" % tid, not busy, busy[:6])
    ask(lambda: floating(340, 900))


class Moves(QObject):
    """Notes what comes, goes or changes its size in the docker. Words may take more or less room in their line."""

    KINDS = {QEvent.Show: "show", QEvent.Hide: "hide", QEvent.Resize: "resize"}

    def __init__(self):
        super().__init__()
        self.seen = set()
        self.watched = [w for w in live.D.findChildren(QWidget) if not isinstance(w, QLabel)]
        for widget in self.watched:
            widget.installEventFilter(self)

    def eventFilter(self, widget, event):
        if event.type() in self.KINDS:
            self.seen.add((self.KINDS[event.type()], type(widget).__name__))
        return False

    def stop(self):
        for widget in self.watched:
            widget.removeEventFilter(self)
        return self.seen


def run_still(hand):
    """A drag on the area with a tool open: the tool follows, and none of its parts comes, goes or changes its size."""
    ask, d = hand.on_gui, live.D
    for name, (change, inside) in ask(views).items():
        ask(lambda: (base_state(), change()))
        settle(hand)
        if ask(lambda: not d.area.isVisible() or inside() is d.controls):
            continue
        way = [hand.spot(d.area, 40 + 12 * i, 40 + 6 * i) for i in range(12)]
        moves = ask(Moves)
        hand.drag(way, step=0.04)
        settle(hand)
        seen = ask(moves.stop)
        check("%s open: a drag moves none of its parts" % name, not seen, seen)
    ask(base_state)


def number_now(field):
    """Whether it is being typed in, and whether it has the keyboard."""
    return field._edited, QApplication.focusWidget() is field


def run_documents(hand):
    """Another document, back to the first, none, a new one: the docker follows, and keeps the open tool."""
    ask, d = hand.on_gui, live.D
    show_tool(hand, "ramp")
    doc = ask(lambda: new_doc("RGBA", "U8", SRGB, "second")[0])
    hand.rest(0.3)
    before = ask(live.S.hex)
    click(hand, d.area, 60, 40)
    check("a second document: the docker follows", ask(live.S.hex) != before)
    click(hand, d.num_fields[0])
    hand.type("77")
    ask(lambda: close_doc(doc))
    hand.rest(0.5)
    typed, keyboard = ask(lambda: number_now(d.num_fields[0]))
    check(
        "closed with a number half typed: it is either still typed in or put back", typed == keyboard, (typed, keyboard)
    )
    for left in ask(lambda: list(K.documents())):
        ask(lambda left=left: close_doc(left))
    off = ask(lambda: (d.controls.isEnabled(), d.message.text()))
    check("no document: the controls are off and the docker says so", not off[0] and off[1], off)
    ask(lambda: new_doc("RGBA", "U8", SRGB, "hand"))
    hand.rest(0.3)
    before = ask(live.S.hex)
    click(hand, d.area, 90, 60)
    check(
        "a new document: the area works", ask(lambda: live.S._depth) == 0 and ask(live.S.hex) != before and ask(agrees)
    )
    check("... and the tool is still open", ask(lambda: d.tools.made["ramp"].isVisible()))


def open_second_window():
    """Another window of Krita's on the same document; what the walk works on is its docker from here on."""
    live.WIN = K.openWindow()
    live.WIN.qwindow().show()
    live.VIEW = live.WIN.addView(K.documents()[0])
    wait(500)
    live.D = next(d for d in live.WIN.dockers() if d.objectName() == "ok_picker")
    live.S = live.D.session
    floating(340, 900)
    live.D.move(500, 60)
    put_colour(COLOUR)


def run_second_window(hand):
    """A second window has a docker of its own: its colour is its window's, the holds and the open tool are everyone's."""
    ask, first = hand.on_gui, (live.WIN, live.D, live.S, live.VIEW)
    ask(open_second_window)
    hand.rest(0.5)
    window, second = live.WIN, live.D
    before = ask(live.S.hex)
    click(hand, second.area, 60, 40)
    check("a second window: its docker sets its colour", ask(live.S.hex) != before and ask(agrees))
    click(hand, second.hold_value)
    show_tool(hand, "ramp")
    settle(hand)
    both = ask(lambda: [(d.hold_value.isChecked(), d.tools.made["ramp"].isVisible()) for d in (first[1], second)])
    check("... Hold value and the open tool are the same in both", both == [(True, True)] * 2, both)
    click(hand, second.num_fields[0])
    hand.type("77")
    ask(window.qwindow().close)
    live.WIN, live.D, live.S, live.VIEW = first
    hand.rest(0.5)
    before = ask(live.S.hex)
    click(hand, live.D.area, 90, 60)
    check("... and once it is closed the first one works on", ask(live.S.hex) != before and ask(agrees))
    click(hand, live.D.hold_value)
    check("... its Hold value too", not ask(live.D.hold_value.isChecked))


def run_shortcuts(hand):
    """Krita's own keys go on working while the docker is used, and after a number once the canvas has been pressed."""
    ask, d = hand.on_gui, live.D
    eraser = K.action("erase_action")
    key = ask(lambda: eraser.shortcut().toString())
    canvas = ask(lambda: live.WIN.qwindow().centralWidget())
    show_tool(hand, "ramp")
    slider = ask(lambda: next(w for w in d.tools.made["ramp"].findChildren(QSlider) if w.isVisible()))
    uses = {
        "a drag on the area": lambda: hand.drag([hand.spot(d.area, 40 + 10 * i, 40) for i in range(6)]),
        "a tint": lambda: click(hand, d.tint_row, 8, 8),
        "Hold hue": lambda: click(hand, d.hold_hue),
        "a slider": lambda: click(hand, slider, 40),
        "a menu": lambda: (click(hand, d.match_button), choose(hand, "Background colour")),
        "a number and a press on the canvas": lambda: (
            click(hand, d.num_fields[0]),
            hand.type("77"),
            hand.key("Enter"),
            hand.click(hand.spot(canvas, 300, 300)),
        ),
    }
    for where, floats in (("floating", True), ("docked", False)):
        ask(lambda: (d.setFloating(floats), wait(300)))
        for name, use in uses.items():
            use()
            settle(hand)
            before = ask(eraser.isChecked)
            hand.key(key)
            after = ask(eraser.isChecked)
            hand.key(key)
            check("%s docker, after %s: Krita's %s key works" % (where, name, key), after != before, ask(focus_name))
    ask(lambda: floating(340, 900))


def focus_name():
    return type(QApplication.focusWidget()).__name__


def run_drops(hand):
    """A file dragged over the docker is not taken by it, nor typed into a field."""
    ask, d = hand.on_gui, live.D

    def drag_over(widget):
        files = QMimeData()
        files.setUrls([QUrl.fromLocalFile(os.path.join(OUT, "some.png"))])
        event = QDragEnterEvent(widget.rect().center(), Qt.CopyAction, files, Qt.LeftButton, Qt.NoModifier)
        event.ignore()
        QApplication.sendEvent(widget, event)
        QApplication.sendEvent(widget, QDragLeaveEvent())
        return event.isAccepted()

    places = {"the area": d.area, "the colour field": d.colour_edit, "a number": d.num_fields[0]}
    before = ask(lambda: d.colour_edit.text())
    for docked in (False, True):
        ask(lambda: (d.setFloating(not docked), wait(300)))
        for name, widget in places.items():
            where = "docked" if docked else "floating"
            check("a file over %s of the %s docker is refused" % (name, where), not ask(lambda: drag_over(widget)))
    check("... and the fields stay as they are", ask(lambda: d.colour_edit.text()) == before)
    ask(lambda: floating(340, 900))


def picker_ends():
    """Where the picker's colours end, in the docker."""
    area = live.D.parts["area"]
    return area.mapTo(live.D, QPoint(0, area.height())).y()


def run_room(hand):
    """New in Krita's full column the docker takes the room its picker needs, once: later its height is the user's."""
    ask, d = hand.on_gui, live.D
    window = live.WIN.qwindow()

    def squeeze():
        column = [w for w in window.findChildren(QDockWidget) if w.x() == d.x() and w.isVisible() and w is not d]
        window.resizeDocks([d, *column], [10] + [500] * len(column), Qt.Vertical)
        wait(300)

    def come_back():
        d.hide()
        wait(100)
        d.show()
        wait(800)

    ask(lambda: (d.setFloating(False), wait(800), squeeze()))
    ask(lambda: K.writeSetting("ok_picker", "has_room", "true"))
    low = ask(d.height)
    check("in a full column Krita squeezes the docker", low < ask(picker_ends), low)
    ask(come_back)
    check("a height the user has chosen stays", ask(d.height) == low, (low, ask(d.height)))
    ask(lambda: (K.writeSetting("ok_picker", "has_room", "false"), come_back()))
    got, needed = ask(d.height), ask(picker_ends)
    check("new there the docker shows all of its picker", got >= needed, (got, needed))
    ask(lambda: shot(window, "first-room.png"))
    ask(lambda: floating(340, 900))


def run_opened(hand):
    """A tool opened by its tab in a low docker comes into sight. A double click on the tab is one press, on nothing else."""
    ask, d = hand.on_gui, live.D
    ask(lambda: floating(260, 420))
    for tid, tab in d.tools.tabs.items():
        ask(lambda: (d.tools.state.set("tabs", open=None), d.tools.refresh()))
        settle(hand)
        click(hand, tab)
        hand.rest(0.35)
        settle(hand)
        view = viewport()
        top, end = ask(lambda: [d.tools.mapTo(view, QPoint(0, y)).y() for y in (0, d.tools.height())])
        in_sight = top >= 0 and (end <= view.height() or top <= 1)
        check("%s opened in a low docker is in sight" % tid, in_sight, (top, end, view.height()))
        bring(hand, tab)
        point, before = hand.spot(tab), ask(live.S.hex)
        hand.click(point, hold=0.03)
        hand.click(point, hold=0.03)
        hand.rest(0.35)
        now = (ask(lambda: d.tools.state.tabs["open"]), ask(live.S.hex))
        check("%s: a double click on its tab closes it and picks no colour" % tid, now == (None, before), now)
    ask(lambda: floating(340, 900))


def run_reach(hand):
    """How the docker fares at a narrow and low size: every control can be brought into sight."""
    ask, d = hand.on_gui, live.D
    for width, high in ((240, 300), (400, 300), (620, 420)):
        ask(lambda: floating(width, high))
        for tid in ("ramp", "mix", "light", "layers", "palette", "check", "vary"):
            show_tool(hand, tid)
            widgets = ask(
                lambda: [w for w in d.tools.made[tid].findChildren(QWidget) if w.isVisible() and w.toolTip()][::6]
            )
            bad = [type(w).__name__ for w in widgets if not bring(hand, w)]
            check("%d x %d, %s: the wheel brings everything into sight" % (width, high, tid), not bad, bad)
    ask(lambda: floating(340, 900))
