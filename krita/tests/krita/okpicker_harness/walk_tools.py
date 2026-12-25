"""What the hand does inside the tools: dragging the rows of Parts, the mix bar and Ramp's curves."""

import time

from . import live
from .bench import bring, button_named, click, settle
from .report import check
from .walk_menus import show_tool


def drag_row(hand, pid, steps):
    """Drags a row of Parts by its dots. Whether it was marked during the drag, and after it."""
    from ok_picker.sheet import Grip

    ask, sheet = hand.on_gui, live.D.sheet
    row = sheet.rows[pid]
    grip = ask(lambda: row.findChildren(Grip)[0])
    bring(hand, grip)
    middle, far = ask(lambda: (grip.height() / 2, steps * (row.height() + sheet.list.spacing())))
    x, y = hand.spot(grip, 7, middle)
    end = hand.spot(grip, 7, middle + far)[1]
    hand.move((x, y))
    hand.press()
    for i in range(1, 25):
        hand.move((x + i % 3, y + (end - y) * i // 24))
    held = ask(row.autoFillBackground)
    hand.release()
    settle(hand)
    return held, ask(row.autoFillBackground)


def run_parts(hand):
    """The rows of Parts dragged by their dots, also past the top, and moved by the keys."""
    ask, d = hand.on_gui, live.D
    order = lambda: ask(lambda: list(d.tools.state.parts["order"]))
    ask(d.show_sheet)
    hand.rest(0.2)
    for pid, steps in (("styles", 3), ("numbers", -2), ("ramp", 4), ("vary", -5)):
        before = order()
        marked = drag_row(hand, pid, steps)
        want = [x for x in before if x != pid]
        want.insert(max(0, before.index(pid) + steps), pid)
        check("Parts: %s dragged by %d rows lands there" % (pid, steps), order() == want, (order(), want))
        check("Parts: the row being dragged is marked, and only then", marked == (True, False), marked)
    drag_row(hand, "recent", -30)
    check("Parts: dragged past the top it is first", order()[0] == "recent", order()[:3])
    click(hand, ask(lambda: d.sheet.rows["recent"].layout().itemAt(0).widget()))
    for _ in range(3):
        hand.key("Down")
    check("Parts: the arrow keys move a row", order().index("recent") == 3, order()[:5])
    pin_and_clear(hand)


def pin_and_clear(hand):
    """A tool pinned and a part cleared: Done shows the picker like that."""
    ask, d = hand.on_gui, live.D
    state = d.tools.state
    click(hand, d.sheet.shows["mix"].buttons["pinned"])
    click(hand, d.sheet.shows["tints"], 12)
    places = ask(lambda: (state.place_of("mix"), state.place_of("tints")))
    check("Parts: Pinned and a cleared box are taken", places == ("pinned", "off"), places)
    click(hand, ask(lambda: button_named(d.sheet, "Done")))
    settle(hand)
    widgets = (d.controls, d.tools.made["mix"], d.parts["tints"], d.tools.tabs["mix"])
    shown = ask(lambda: [w.isVisible() for w in widgets])
    good = shown == [True, True, False, False]
    check("Parts: Done shows the picker with the pinned tool and without what is off", good, shown)


def run_mix(hand):
    """The mix bar: a drag picks, the arrow keys step."""
    ask, d = hand.on_gui, live.D
    show_tool(hand, "mix")
    ask(lambda: (d.tools.state.set("mix", end_a=(0.62, 0.13, 30.0), end_b=(0.8, 0.1, 200.0)), d.tools.refresh()))
    bar = d.tools.made["mix"].bar
    bring(hand, bar)
    way = [hand.spot(bar, ask(bar.width) * f, 12) for f in (0.1, 0.3, 0.5, 0.7, 0.9)]
    seen = []
    hand.move(way[0])
    hand.press()
    for p in way[1:]:
        hand.move(p)
        hand.rest(0.05)
        seen.append(ask(live.S.hex))
    hand.release()
    settle(hand)
    check("Mix: a drag along the bar picks all the way", len(set(seen)) == 4 and ask(live.S.hex) == seen[-1], seen)
    at = ask(lambda: bar.at)
    check("Mix: ... and the ring stays where it was let go", at is not None and abs(at - 0.9) < 0.02, at)
    hand.key("Left")
    settle(hand)
    now = ask(live.S.hex)
    check("Mix: the arrow keys step along it", now != seen[-1], (seen[-1], now))
    top = ask(lambda: d.recent_row.cells[0][1])
    check("Mix: ... and Recent shows it at once", top == now, (top, now))
    mix_middle(hand, bar)


def mix_middle(hand, bar):
    """The diamond moves the middle, and a double click on it puts it back."""
    ask, state = hand.on_gui, live.D.tools.state
    width = ask(bar.width)
    hand.drag([hand.spot(bar, width * f, 33) for f in (0.5, 0.4, 0.3, 0.25)])
    settle(hand)
    middle = ask(lambda: state.mix["mid"])
    check("Mix: the diamond follows a drag", abs(middle - 0.25) < 0.02, middle)
    time.sleep(0.6)
    point = hand.spot(bar, width * 0.25, 33)
    hand.click(point, hold=0.03)
    hand.click(point, hold=0.03)
    settle(hand)
    middle = ask(lambda: state.mix["mid"])
    check("Mix: a double click on it puts the middle back", middle == 0.5, middle)


def run_curves(hand):
    """Each channel's points dragged in Ramp's curves; the step keeps its colour, and Reset puts all back."""
    ask, d = hand.on_gui, live.D
    state = d.tools.state
    show_tool(hand, "ramp")
    tool = d.tools.made["ramp"]
    click(hand, tool.sections[0])
    for channel in (0, 1, 2):
        click(hand, tool.channel.buttons[channel])
        curves = tool.curves
        bring(hand, curves)
        steps = ask(lambda: [s.oklch for s in tool.steps])
        w, h = ask(lambda: (curves.width(), curves.height()))
        x = w * 0.9
        hand.drag([hand.spot(curves, x, h * f) for f in (0.5, 0.4, 0.3, 0.25)], step=0.04)
        settle(hand)
        now = ask(lambda: [s.oklch for s in tool.steps])
        others = [i for i in range(3) if i != channel]
        moved = abs(now[-1][channel] - steps[-1][channel]) > 1e-3
        same = all(abs(now[-1][i] - steps[-1][i]) < 1e-6 for i in others) and now[:-1] == steps[:-1]
        check(
            "Curves: channel %d of the last step follows the hand, nothing else moves" % channel,
            moved and same,
            (steps[-1], now[-1]),
        )
    click(hand, tool.reset)
    settle(hand)
    check("Curves: Reset edited steps puts them back", not ask(lambda: state.ramp["edits"]))
