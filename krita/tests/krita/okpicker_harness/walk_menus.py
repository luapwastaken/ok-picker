"""Menus worked by hand: opened, closed by their own button, by a press elsewhere and by Esc, held and slid along, at the
edges of the screen, with a menu inside, and with the colour changing meanwhile."""

import time

from PyQt5.QtCore import QRect
from PyQt5.QtWidgets import QApplication

from . import live
from .bench import button_named, choose, click, line_spot, menu_lines, menus, settle
from .drive import floating
from .krita_side import set_external
from .report import check, wait
from .walk_crawl import base_state


def owners():
    """Everything that opens a menu: (name, tool to open, the widget, where to press it)."""
    d = live.D
    tool = lambda tid: d.tools.made[tid]
    return [
        ("Match", None, lambda: d.match_button, None),
        ("the Copy arrow", None, lambda: d.copy_button, lambda w: w.width() - 5),
        ("Model", None, lambda: d.model_box, None),
        ("Material", "ramp", lambda: tool("ramp").material, None),
        ("Base", "ramp", lambda: tool("ramp").base, None),
        ("the gradient's options", "mix", lambda: button_named(tool("mix"), "⋯"), None),
        ("End B", "mix", lambda: tool("mix").ends[1], None),
        ("Palette", "palette", lambda: tool("palette").pick, None),
        ("Save as", "palette", lambda: tool("palette").save, None),
        ("a row's options", "palette", lambda: tool("palette").rows[0].more, None),
        ("a flat", "layers", lambda: tool("layers").flat_buttons[0], None),
    ]


def show_tool(hand, tid):
    hand.on_gui(lambda: (live.D.tools.state.set("tabs", open=tid), live.D.tools.refresh()))
    settle(hand)


def is_open(hand):
    return hand.on_gui(lambda: QApplication.activePopupWidget() is not None)


def run_toggle(hand):
    """Each opens at its button, closes when the button is pressed again, on a press elsewhere, and on Esc."""
    ask = hand.on_gui
    for name, tid, find, across in ask(owners):
        show_tool(hand, tid)
        widget = ask(find)
        x = ask(lambda: across(widget)) if across else None
        click(hand, widget, x)
        check("%s: a click opens its menu" % name, is_open(hand))
        popup = ask(lambda: QApplication.activePopupWidget().geometry())
        button = ask(lambda: QRect(widget.mapToGlobal(widget.rect().topLeft()), widget.size()))
        near = button.adjusted(-8, -8, 8, 8).intersects(popup)
        check("%s: ... at the button" % name, near, (popup, button))
        time.sleep(0.6)  # a list lets a second quick click pass
        hand.click(hand.spot(widget, x))
        time.sleep(0.2)
        check("%s: the button pressed again closes it" % name, not is_open(hand))
        close_all(hand)
        time.sleep(0.5)
        click(hand, widget, x)
        check("%s: ... and once more opens it" % name, is_open(hand))
        hand.key("Esc")
        check("%s: Esc closes it" % name, not is_open(hand))
        time.sleep(0.5)
        click(hand, widget, x)
        hand.click(hand.spot(live.D.message.parentWidget(), 2, 2))
        settle(hand)
        check("%s: a press elsewhere closes it" % name, not is_open(hand))
        close_all(hand)


def run_other_button(hand):
    """With one menu open, a press on another button does what that button says."""
    ask, d = hand.on_gui, live.D
    show_tool(hand, "ramp")
    ramp = d.tools.made["ramp"]
    click(hand, ramp.material)
    click(hand, ramp.count)
    ask(lambda: None)
    words = ask(lambda: [t for m in menus() for _i, t, _a in menu_lines(m)])
    check("one menu open, a press on another button opens that one's", words[:2] == ["3", "4"], words[:4])
    hand.key("Esc")
    click(hand, ramp.material)
    before = ask(live.S.hex)
    click(hand, ramp.chips, 10, 10)
    settle(hand)
    check("a menu open, a press on a swatch takes the swatch", ask(live.S.hex) != before and not is_open(hand))


def run_slide(hand):
    """Pressed, held, slid down to a line and let go there: the line is chosen."""
    ask, d = hand.on_gui, live.D
    for name, widget, lines in (("Match", d.match_button, 2), ("the model box", d.model_box, 2)):
        ask(lambda: live.S.state.set_value(0.3) and d.refresh())
        before = ask(lambda: (round(live.S.value_pct(), 1), live.S.model))
        point = hand.spot(widget)
        hand.move(point)
        hand.press()
        time.sleep(0.3)
        if not is_open(hand):
            hand.release()
            hand.key("Esc")
            check("%s: opens on the press" % name, False)
            continue
        if ask(menus):
            menu, action = ask(lambda: (menus()[0], menu_lines(menus()[0])[lines][2]))
            to = line_spot(hand, menu, action)
        else:
            view = ask(lambda: widget.view())
            to = hand.spot(view.viewport(), 20, ask(lambda: view.sizeHintForRow(0)) * (lines + 0.5))
        for i in range(1, 9):
            hand.move((point[0] + (to[0] - point[0]) * i // 8, point[1] + (to[1] - point[1]) * i // 8))
        time.sleep(0.4)
        hand.release()
        settle(hand)
        after = ask(lambda: (round(live.S.value_pct(), 1), live.S.model))
        check(
            "%s: held, slid to a line and let go takes that line" % name,
            after != before and not is_open(hand),
            (before, after),
        )
        close_all(hand)


def to_corner(where):
    """The floating docker, into a corner of its screen."""
    d = live.D
    screen = QApplication.desktop().availableGeometry(d)
    frame = d.frameGeometry()
    x = screen.right() - frame.width() if "right" in where else screen.left()
    y = screen.bottom() - frame.height() if "bottom" in where else screen.top()
    d.move(x, y)
    wait(200)


def run_corners(hand):
    """In every corner of the screen: a menu is whole on it, a quick second click chooses nothing, and a menu inside a menu
    opens beside the pointer, not under it."""
    ask, d = hand.on_gui, live.D
    ramp = ask(lambda: d.tools.tool("ramp"))
    for where in ("top left", "bottom left", "top right", "bottom right"):
        ask(lambda: (floating(280, 700), base_state()))
        show_tool(hand, "ramp")
        ask(lambda: to_corner(where))
        for name, button in (("Material", ramp.material), ("Base", ramp.base), ("Match", d.match_button)):
            menu_on_screen(hand, "%s, %s" % (where, name), button)
        menu_inside(hand, where, ramp.base)
    ask(lambda: (floating(340, 900), d.move(60, 60)))


def menu_on_screen(hand, name, button):
    ask, d = hand.on_gui, live.D
    before = ask(lambda: (d.tools.state.ramp, live.S.value))
    point = click(hand, button)
    place = ask(lambda: menus()[0].geometry())
    screen = ask(lambda: QApplication.desktop().screenGeometry(d))
    check("%s: the whole menu is on the screen" % name, screen.contains(place), (place, screen))
    hand.key("Esc")
    time.sleep(0.5)
    hand.click(point, hold=0.03)
    hand.click(point, hold=0.03)
    settle(hand)
    after = ask(lambda: (d.tools.state.ramp, live.S.value))
    check("%s: a double click chooses nothing by itself" % name, before == after, place)
    close_all(hand)
    time.sleep(0.5)


def menu_inside(hand, where, button):
    """Base > Subject > Sky."""
    ask = hand.on_gui
    click(hand, button)
    outer, line = ask(lambda: (menus()[0], next(a for _i, t, a in menu_lines(menus()[0]) if t == "Subject")))
    x, y = line_spot(hand, outer, line)
    hand.click((x, y))
    opened = hand.until(lambda: len(menus()) > 1)
    place = ask(lambda: menus()[-1].geometry())
    check(
        "%s: the menu inside Base opens beside the pointer" % where, opened and not place.contains(x, y), (place, x, y)
    )
    before = ask(live.S.hex)
    inner, line = ask(lambda: (menus()[-1], next((a for _i, t, a in menu_lines(menus()[-1]) if t == "Sky"), None)))
    if line is not None:
        hand.click(line_spot(hand, inner, line))
    settle(hand)
    check("%s: ... and its lines work" % where, ask(live.S.hex) != before and not is_open(hand), before)
    close_all(hand)


def close_all(hand):
    while is_open(hand):
        hand.key("Esc")


def run_keys(hand):
    """A menu goes by the keyboard, too; and stays open and right while a colour comes from Krita."""
    ask, d = hand.on_gui, live.D
    show_tool(hand, "ramp")
    ramp = d.tools.made["ramp"]
    click(hand, ramp.material)
    for _ in range(3):
        hand.key("Down")
    hand.key("Enter")
    settle(hand)
    check(
        "Down three times and Enter chooses the third line",
        ask(lambda: d.tools.state.ramp["material"]) != "cloth",
        ask(lambda: d.tools.state.ramp["material"]),
    )
    click(hand, d.match_button)
    ask(lambda: set_external((20, 60, 200)))
    settle(hand)
    check("a colour set in Krita leaves an open menu open", is_open(hand))
    choose(hand, "Background")
    settle(hand)
    check("... and its line does what it says", ask(live.S.value_pct) < 1, ask(live.S.value_pct))
    # a line of the row menu that asks for a name, answered and refused
    show_tool(hand, "palette")
    row = d.tools.made["palette"].rows[0]
    for answer, want in (("Enter", "Robe"), ("Esc", "Robe")):
        click(hand, row.more)
        choose(hand, "Rename")
        hand.until(lambda: QApplication.activeModalWidget() is not None)
        hand.type("Robe" if answer == "Enter" else "Never")
        hand.key(answer)
        settle(hand)
        check("Rename, answered with %s" % answer, ask(lambda: d.tools.state.palette["rows"][0]["name"]) == want)
