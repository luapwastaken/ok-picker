"""Drags by hand: every surface, out over its edge and out of the window, with another button pressed meanwhile, with
quick second presses, and with the docker taken away in the middle."""

from PyQt5.QtWidgets import QApplication

from . import live
from .bench import Kept, bring, click, settle
from .drive import area_pt, put_colour, reset_docker, track_pt, wheel_area_pt, wheel_ring_pt
from .krita_side import gap16, krita_rgb16, set_external
from .report import K, check, log

COLOUR = (0.62, 0.13, 30.0)


def surfaces():
    """(name, style, model, the widget, a point of it for a fraction 0..1 across and up)."""
    d = live.D
    area = lambda w: lambda u, v: area_pt(u, v, w)
    track = lambda w: lambda u, _v: track_pt(w, u)
    ring = lambda u, _v: wheel_ring_pt(u * 359)
    out = [("the area %s" % m, "square", m, d.area, area(d.area)) for m in ("hsb", "hsl", "rgb", "cmyk", "oklch")]
    out += [("the bar %s" % m, "square", m, d.bar, track(d.bar)) for m in ("hsb", "rgb", "oklch")]
    out += [("the wheel's area %s" % m, "wheel", m, d.wheel, wheel_area_pt) for m in ("hsb", "hsl", "rgb")]
    out += [("the wheel's ring %s" % m, "wheel", m, d.wheel, ring) for m in ("hsb", "hsl")]
    for m in ("hsb", "hsl", "rgb", "cmyk", "oklch"):
        for i in range(4 if m == "cmyk" else 3):
            w = d.slider_rows[i].track
            out.append(("slider %s %d" % (m, i), "sliders", m, w, track(w)))
    out += [("the plane %s" % p, "oklch", p, d.plane, area(d.plane)) for p in ("lc", "ch", "hl")]
    for i in range(3):
        w = d.oklch_rows[i].track
        out.append(("the OKLCH strip %d" % i, "oklch", "lc", w, track(w)))
    return out


def show(style, model):
    if style == "oklch":
        reset_docker("oklch", "oklch", model)
    else:
        reset_docker(style, model)
    put_colour(COLOUR)


def agrees():
    return gap16(krita_rgb16(), live.S.rgb16()) <= 1


def points(hand, widget, place, steps):
    return [hand.spot(widget, *hand.on_gui(lambda u=u, v=v: place(u, v))) for u, v in steps]


def run_surfaces(hand):
    """Every surface: the colour follows a drag to its end and stays there, Krita has it, one step back undoes it."""
    ask = hand.on_gui
    for name, style, model, widget, place in ask(surfaces):
        ask(lambda: show(style, model))
        hand.rest()
        bring(hand, widget)
        before = ask(lambda: live.S.value)
        way = points(hand, widget, place, [(0.1 + i * 0.05, 0.2 + i * 0.05) for i in range(13)])
        hand.move(way[0])
        hand.press()
        seen = []
        for p in way[1:]:
            hand.move(p)
            seen.append(ask(lambda: live.S.hex()))
        hand.rest()
        last = ask(lambda: live.S.value)
        hand.release()
        hand.rest(0.3)
        after = ask(lambda: live.S.value)
        check("%s: the colour follows the drag" % name, len(set(seen)) >= 4, len(set(seen)))
        check(
            "%s: it stays where the drag ended, and Krita has it" % name, after == last and ask(agrees), (last, after)
        )
        click(hand, live.D.previous)
        back = ask(lambda: live.S.value)
        same = max(abs(a - b) for a, b in zip(before[:2], back[:2])) < 1e-3
        check("%s: the small swatch goes back to before the drag" % name, same, (before, back))


def run_edges(hand):
    """Out over every edge the colour holds at the edge; released outside the window the drag is over."""
    ask = hand.on_gui
    for name, style, model, widget, place in ask(surfaces)[::3]:
        ask(lambda: show(style, model))
        hand.rest()
        bring(hand, widget)
        inside = points(hand, widget, place, [(0.5, 0.5), (0.6, 0.6)])
        far = (inside[0][0] + 700, inside[0][1] + 30)
        hand.drag([*inside, far], step=0.03)
        hand.rest(0.1)
        after = ask(lambda: live.S.value)
        check(
            "%s: a drag that ends outside the window has moved the colour" % name,
            after != COLOUR and ask(agrees),
            after,
        )
        for p in points(hand, widget, place, [(0.2, 0.2), (0.3, 0.3)]):
            hand.move(p)
        hand.rest()
        check(
            "%s: ... and it is over: the pointer coming back moves nothing" % name, ask(lambda: live.S.value) == after
        )
        depth = ask(lambda: live.S._depth)
        check("%s: ... no drag is left open" % name, depth == 0, depth)


def run_buttons(hand):
    """The right button pressed and let go during a drag does not end it."""
    ask = hand.on_gui
    for name, style, model, widget, place in ask(surfaces)[::4]:
        ask(lambda: show(style, model))
        hand.rest()
        bring(hand, widget)
        way = points(hand, widget, place, [(0.2, 0.2), (0.4, 0.4), (0.6, 0.6), (0.8, 0.8)])
        hand.move(way[0])
        hand.press()
        hand.move(way[1])
        hand.press("right")
        hand.release("right")
        hand.move(way[2])
        hand.rest()
        third = ask(lambda: live.S.value)
        hand.move(way[3])
        hand.rest()
        fourth = ask(lambda: live.S.value)
        hand.release()
        hand.rest()
        check("%s: the right button during a drag does not end it" % name, third != fourth, (third, fourth))
        check("%s: ... and the release does" % name, ask(lambda: live.S._depth) == 0)


def run_quick(hand):
    """The second of two quick presses counts like the first."""
    ask, d = hand.on_gui, live.D
    kept = ask(Kept)
    ask(lambda: (d.tools.state.set("tabs", open=None), show("square", "hsb")))
    a, b = points(hand, d.area, lambda u, v: area_pt(u, v, d.area), [(0.5, 0.5), (0.505, 0.5)])
    hand.click(a, hold=0.03)
    first = ask(lambda: live.S.value)
    hand.move(b)
    hand.press()
    for p in points(hand, d.area, lambda u, v: area_pt(u, v, d.area), [(0.6, 0.6), (0.8, 0.7)]):
        hand.move(p)
    hand.release()
    hand.rest()
    check("a drag right after a click on the same place is a drag", ask(lambda: live.S.value) != first)
    # a toggle pressed twice in a row is back where it was
    for name, w, read in (
        ("Hold hue", d.hold_hue, lambda: d.hold_hue.isChecked()),
        ("Hold value", d.hold_value, lambda: d.hold_value.isChecked()),
        ("the Harmony tab", d.tools.tabs["harmony"], lambda: d.tools.state.tabs["open"]),
    ):
        was = ask(read)
        bring(hand, w)
        point = hand.spot(w)
        hand.click(point, hold=0.03)
        once = ask(read)
        hand.click(point, hold=0.03)
        check(
            "%s pressed twice in a row is back as it was" % name,
            once != was and ask(read) == was,
            (was, once, ask(read)),
        )
    ask(lambda: (put_colour(COLOUR), setattr(live.S, "previous", (0.4, 0.05, 200.0))))
    ask(d.refresh)
    was = ask(live.S.hex)
    point = hand.spot(d.previous)
    hand.click(point, hold=0.03)
    once = ask(live.S.hex)
    hand.click(point, hold=0.03)
    check(
        "the small swatch pressed twice swaps and swaps back",
        once != was and ask(live.S.hex) == was,
        (was, once, ask(live.S.hex)),
    )
    ask(kept.back)


def ways_to_go():
    """How a docker can go in the middle of a drag, and how it comes back."""
    d = live.D
    view = live.WIN.activeView()
    canvas_only = K.action("view_show_canvas_only").trigger
    return {
        "the dockers hidden and back": (lambda: d.setVisible(False), lambda: d.setVisible(True)),
        "canvas only and back": (canvas_only, canvas_only),
        "the docker switched off and on": (lambda: d.canvasChanged(None), lambda: d.canvasChanged(view.canvas())),
        "another style chosen": (lambda: d._on_style("wheel"), lambda: d._on_style("square")),
    }


def drag_with(hand, meanwhile):
    """A drag over the area with something else happening in the middle of it. Where it was before the release."""
    ask, area = hand.on_gui, live.D.area
    ask(lambda: show("square", "hsb"))
    hand.rest()
    way = points(hand, area, lambda u, v: area_pt(u, v, area), [(0.2, 0.2), (0.4, 0.4), (0.6, 0.6)])
    hand.move(way[0])
    hand.press()
    hand.move(way[1])
    ask(meanwhile)
    hand.rest(0.2)
    hand.move(way[2])
    hand.rest()
    there = ask(lambda: (area.u, area.v))
    hand.release()
    hand.rest()
    return there


def run_taken_away(hand):
    """The docker hidden, switched off or closed over in the middle of a drag: the drag ends, and the next one is whole."""
    ask, d = hand.on_gui, live.D
    for name, (away, back) in ask(ways_to_go).items():
        drag_with(hand, away)
        ask(back)
        hand.rest(0.3)
        now = ask(lambda: (live.S._depth, d.area._down))
        check("%s in a drag: the drag is over" % name, now == (0, False), now)
        before = ask(live.S.hex)
        click(hand, d.area, 60, 40)
        now, recent = ask(lambda: (live.S.hex(), live.S.recent[0]))
        good = now != before and recent == now.lower()
        check("%s: the next press is remembered as the last colour" % name, good, (before, now, recent))
    there = drag_with(hand, lambda: set_external((10, 200, 30)))
    good = max(abs(a - 0.6) for a in there) < 0.02
    check("a colour set in Krita during a drag: the drag goes on from the pointer", good, there)


def run_alt(hand):
    """Alt during a drag on C goes past the sRGB edge, and leaves Krita's menu bar alone."""
    ask, d = hand.on_gui, live.D
    ask(lambda: show("oklch", "lc"))
    track = d.oklch_rows[1].track
    row = d.oklch_rows[1]
    hand.rest()
    snap = ask(lambda: row.channel.snap)
    at = ask(lambda: (snap - row.channel.span[0]) / (row.channel.span[1] - row.channel.span[0]))
    width = ask(lambda: track.bar().width())
    near = at + 3 / width
    start, beside = points(hand, track, lambda u, _v: track_pt(track, u), [(at / 2, 0), (near, 0)])
    hand.drag([start, beside])
    snapped = ask(lambda: live.S.value[1])
    check("a drag that ends 3 px from the sRGB edge lands on it", abs(snapped - snap) < 1e-3, (snapped, snap))
    ask(lambda: show("oklch", "lc"))
    hand.move(start)
    hand.press()
    hand.hold("alt")
    hand.move(beside)
    hand.rest()
    free = ask(lambda: live.S.value[1])
    hand.release()
    hand.hold()
    hand.rest(0.2)
    check("... with Alt held it goes past", free > snap + 1e-3, (free, snap))
    now = ask(lambda: (type(QApplication.focusWidget()).__name__, QApplication.activePopupWidget() is None))
    check("... and Alt let go does not send the keyboard to the menu bar", now[0] != "QMenuBar" and now[1], now)
    log("focus after Alt", now)


def run_krita_colours(hand):
    """Colours picked in Krita show up everywhere, and are not written back."""
    ask = hand.on_gui
    for rgb in ((200, 40, 10), (10, 40, 200), (128, 128, 128), (0, 0, 0), (255, 255, 255)):
        ask(lambda: set_external(rgb))
        settle(hand)
        want = "#%02X%02X%02X" % rgb
        now = ask(lambda: (live.S.hex(), live.D.colour_edit.text(), live.S.recent[0].upper()))
        check("a colour set in Krita shows: %s" % want, set(now) == {want}, now)
    a = ask(live.S.hex)
    ask(lambda: K.action("toggle_fg_bg").trigger())
    settle(hand)
    b = ask(live.S.hex)
    ask(lambda: K.action("toggle_fg_bg").trigger())
    settle(hand)
    check("the X key's swap shows, and back", a != b and ask(live.S.hex) == a and ask(agrees), (a, b, ask(live.S.hex)))
