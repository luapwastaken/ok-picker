"""The line that says what just happened, and its Undo."""

from PyQt5.QtWidgets import QApplication

from . import live
from .bench import bring, button_named, choose, click, settle, viewport
from .drive import floating, put_colour
from .report import check
from .walk_menus import show_tool


def rows_now():
    return [(r["name"], len(r.get("colours", ())) or "ramp") for r in live.D.tools.state.palette["rows"]]


def offer():
    """The words of the message that shows, whether it has Undo, and whether all of it is in sight."""
    tools = live.D.tools
    if not tools.notice.isVisible():
        return None
    whole = tools.notice.visibleRegion().boundingRect() == tools.notice.rect()
    return tools.notice_words.text(), tools.undo.isVisible(), whole


def offered(name, now):
    return check("%s: Undo is offered, in sight" % name, bool(now) and now[1] and now[2], now)


def undo(hand):
    click(hand, live.D.tools.undo)
    settle(hand)


def remove_row(hand, tool, i):
    click(hand, tool.rows[i].more)
    choose(hand, "Remove")
    settle(hand)


def rename_row(hand, tool, i):
    click(hand, tool.rows[i].more)
    choose(hand, "Rename")
    hand.until(lambda: QApplication.activeModalWidget() is not None)
    hand.type("Newer")
    hand.key("Enter")


def run_undo(hand):
    """Undo gives back what was removed or moved."""
    ask = hand.on_gui
    show_tool(hand, "palette")
    tool = live.D.tools.made["palette"]
    was = ask(rows_now)
    remove_row(hand, tool, 1)
    offered("a row removed", ask(offer))
    undo(hand)
    check("... and Undo brings it back", ask(rows_now) == was and ask(offer) is None, (was, ask(rows_now)))
    remove_row(hand, tool, 0)
    remove_row(hand, tool, 0)
    undo(hand)
    check("two rows removed: Undo brings back the last one", ask(rows_now) == was[1:], (was, ask(rows_now)))
    show_tool(hand, "check")
    state = live.D.tools.state
    before = ask(lambda: state.palettes["list"])
    click(hand, live.D.tools.made["check"].rows["grey"].fix)
    settle(hand)
    offered("Fix", ask(offer))
    check("Fix moves the colours", ask(lambda: state.palettes["list"]) != before)
    undo(hand)
    check("... and Undo brings them back", ask(lambda: state.palettes["list"]) == before)


def run_undo_late(hand):
    """Something else changed after a removal: Undo is gone, or leaves the newer change alone."""
    ask, state = hand.on_gui, live.D.tools.state
    show_tool(hand, "palette")
    tool = live.D.tools.made["palette"]
    ask(lambda: put_colour((0.3, 0.05, 300.0)))
    changes = {
        "a colour added": lambda: click(hand, ask(lambda: button_named(tool, "Add colour"))),
        "another palette chosen": lambda: (click(hand, tool.pick), choose(hand, "Other")),
        "a row renamed": lambda: rename_row(hand, tool, 0),
    }
    for name, change in changes.items():
        start = ask(lambda: state.palettes)
        remove_row(hand, tool, 0)
        change()
        settle(hand)
        newest = ask(lambda: state.palettes)
        now = ask(offer)
        if now and now[1]:
            undo(hand)
        kept = ask(lambda: state.palettes)
        check("%s after a removal: Undo does not take it back" % name, kept == newest, now)
        ask(lambda: state.set("palettes", **start))
        settle(hand)


def run_message(hand):
    """In a low docker a message shows, moves nothing, and does not take the second of two quick presses."""
    ask, d = hand.on_gui, live.D
    ask(lambda: floating(340, 420))
    for tid, words in (("ramp", "Add to palette"), ("check", "Fix")):
        show_tool(hand, tid)
        ask(d.tools.notice.hide)
        button = ask(lambda: button_named(d.tools.made[tid], words))
        bring(hand, button)
        ask(lambda: to_lower_edge(button))
        place = ask(lambda: button.mapToGlobal(button.rect().center()))
        before = ask(lambda: d.tools.state.palettes)
        point = hand.spot(button)
        hand.click(point, hold=0.03)
        now = ask(offer)
        check("%s in a low docker: the message is in sight" % words, bool(now) and now[2], now)
        after = ask(lambda: button.mapToGlobal(button.rect().center()))
        check("%s: ... and nothing moves" % words, after == place, (place, after))
        hand.click(point, hold=0.03)
        settle(hand)
        check("%s: a second quick press does not press Undo" % words, ask(lambda: d.tools.state.palettes) != before)
    ask(lambda: floating(340, 900))


def to_lower_edge(widget):
    """As low as it goes: the message comes up right there."""
    bar, view = live.D.scroll.verticalScrollBar(), viewport()
    bar.setValue(bar.value() + widget.mapTo(view, widget.rect().bottomLeft()).y() - view.height() + 2)
