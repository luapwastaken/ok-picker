"""Number fields and the colour field, typed into by hand: what a click selects, Enter, sums, Esc, the arrows, the wheel,
Shift, and every way of leaving one."""

from PyQt5.QtWidgets import QApplication

from . import live
from .bench import CLIP, Ear, Kept, bring, click, expect, menus, settle
from .drive import put_colour, reset_docker, set_holds
from .krita_side import fg_srgb
from .report import K, check, log
from .walk_crawl import base_state, views

COLOUR = (0.62, 0.13, 30.0)
MODELS = ("hsb", "hsl", "rgb", "cmyk", "oklch")


def krita_untouched():
    """What Krita's own one-key shortcuts would change: the tool, the zoom, the turn, the brush, the dockers."""
    view = live.WIN.activeView()
    canvas = view.canvas()
    tool = next((a.objectName() for a in K.actions() if a.objectName().startswith("Krita") and a.isChecked()), None)
    return {
        "tool": tool,
        "zoom": canvas.zoomLevel(),
        "turn": canvas.rotation(),
        "mirror": canvas.mirror(),
        "size": view.brushSize(),
        "eraser": K.action("erase_action").isChecked(),
        "docker": live.D.isVisible(),
        "layers": len(K.activeDocument().rootNode().childNodes()) if K.activeDocument() else None,
    }


def field_now(field):
    return {
        "text": field.text(),
        "selected": field.selectedText(),
        "focus": QApplication.focusWidget() is field,
        "value": field.value,
    }


def number_walk(hand, field, name, value):
    """Every way of using one number field. `value()` is the number as the docker has it."""
    ask = hand.on_gui
    lo, hi, step, wrap, places = ask(lambda: (field.lo, field.hi, field.step, field.wrap, field.precision))
    middle = round(lo + (hi - lo) * 0.4, places)
    near = step / 2 + 10**-places

    def close(want):
        return abs(ask(value) - want) <= near

    click(hand, field)
    now = ask(lambda: field_now(field))
    check("%s: a click selects the whole number" % name, now["focus"] and now["selected"] == now["text"], now)
    hand.type(str(middle))
    now = ask(lambda: field_now(field))
    expect("%s: what is typed replaces the number" % name, now["text"], str(middle))
    hand.key("Enter")
    now = ask(lambda: field_now(field))
    check("%s: Enter takes the number" % name, close(middle), (ask(value), middle))
    check("%s: after Enter the number is selected and has the keyboard" % name, now["selected"] == now["text"], now)
    for key, held, by in (("Up", (), 1), ("Down", (), -1), ("Up", ("shift",), 10), ("Down", ("shift",), -10)):
        before = ask(value)
        want = min(hi, max(lo, before + by * step))
        want = (before + by * step) % hi if wrap else want
        hand.key(key, *held)
        check("%s: %s steps it by %g" % (name, "+".join((*held, key)), by * step), close(want), (before, ask(value)))
    before = ask(value)
    hand.wheel(hand.spot(field), 1)
    check("%s: the wheel steps the field that is typed in" % name, ask(value) != before, (before, ask(value)))
    before = ask(value)
    hand.type("7")
    hand.key("Esc")
    now = ask(lambda: field_now(field))
    check("%s: Esc puts the number back" % name, ask(value) == before and now["text"] != "7" and now["focus"], now)
    small = round(lo + 2 * step, places)
    hand.type("%s+%s" % (small, step))
    hand.key("Enter")
    check("%s: a sum is worked out" % name, close(small + step), (ask(value), small + step))
    before = ask(value)
    hand.type("abc")
    hand.key("Enter")
    check("%s: words leave the number as it was" % name, ask(value) == before, (before, ask(value)))


def sure_of_colour(hand):
    hand.on_gui(lambda: put_colour(COLOUR))


def picker_fields():
    """(name, style, model, the field, its number) of every number field of the picker."""
    d = live.D
    out = []
    for style in ("square", "wheel"):
        for model in MODELS:
            count = 4 if model == "cmyk" else 3
            for i in range(count):
                out.append(("%s %s %d" % (style, model, i), style, model, d.num_fields[i]))
    for model in MODELS:
        count = 4 if model == "cmyk" else 3
        for i in range(count):
            out.append(("sliders %s %d" % (model, i), "sliders", model, d.slider_rows[i].field))
    for i in range(3):
        out.append(("OKLCH %d" % i, "oklch", "oklch", d.oklch_rows[i].field))
    out.append(("Value", "square", "hsb", d.value_field))
    return out


def run_numbers(hand):
    ask = hand.on_gui
    before = ask(krita_untouched)
    for name, style, model, field in ask(picker_fields):
        ask(lambda style=style, model=model: reset_docker(style, model))
        sure_of_colour(hand)
        number_walk(hand, field, name, lambda field=field: field.value)
    check(
        "typing in the fields sets off none of Krita's shortcuts",
        before == ask(krita_untouched),
        (before, ask(krita_untouched)),
    )


def run_tool_numbers(hand):
    """The same for every number of the colour tools."""
    from ok_picker.widgets import NumField

    ask = hand.on_gui
    kept = ask(Kept)

    def fields(inside):
        return [f for f in inside.findChildren(NumField) if f.isVisible()]

    for view, (change, inside) in ask(views).items():
        ask(lambda: (kept.back(), base_state(), change()))
        settle(hand)
        for field in ask(lambda: fields(inside()) if inside() is not live.D.controls else []):
            name = "%s, %s" % (view, ask(field.toolTip).split(",")[0] or type(field).__name__)
            number_walk(hand, field, name, lambda field=field: field.value)
    ask(kept.back)


def run_clicks(hand):
    """Where a click lands in a number, and how the hand moves meanwhile, never matters."""
    ask, d = hand.on_gui, live.D
    ask(lambda: reset_docker("square", "hsb"))
    sure_of_colour(hand)
    field, other = d.num_fields[1], d.num_fields[2]

    def whole(name):
        now = ask(lambda: field_now(field))
        check("a click into a number selects all of it: " + name, now["focus"] and now["selected"] == now["text"], now)

    for name, x, slip, held in (
        ("at its left edge", 6, 0, ()),
        ("on the digits", 40, 0, ()),
        ("with the hand slipping 3 px", 40, 3, ()),
        ("with Shift held", 30, 0, ("shift",)),
        ("with Shift held and slipping", 30, 2, ("shift",)),
    ):
        click(hand, other)
        hand.hold(*held)
        click(hand, field, ask(lambda: field.width()) - x, slip=slip)
        hand.hold()
        whole(name)
    click(hand, other)
    click(hand, field, hold=0.6)
    whole("a slow one")
    click(hand, other)
    point = hand.spot(field)
    hand.click(point, hold=0.03)
    hand.click(point, hold=0.03)
    whole("two quick ones")
    # a drag along the digits is meant to select a part
    click(hand, other)
    click(hand, field)
    a, b = hand.spot(field, 4), hand.spot(field, ask(lambda: field.width()) - 3)
    hand.drag([b, ((a[0] + b[0]) // 2, a[1]), a])
    whole("dragged over from end to end")


def run_leaving(hand):
    """A typed number counts when the field is left, whatever is pressed next, and never comes back later."""
    ask, d = hand.on_gui, live.D
    ask(lambda: reset_docker("square", "hsb"))
    canvas = ask(lambda: live.WIN.qwindow().centralWidget())
    places = {
        "the area": lambda: d.area,
        "another field": lambda: d.num_fields[2],
        "the Hold hue button": lambda: d.hold_hue,
        "a tab": lambda: d.tools.tabs["harmony"],
        "the small swatch": lambda: d.previous,
        "a tint": lambda: d.tint_row,
        "a recent colour": lambda: d.recent_row,
        "Krita's canvas": lambda: canvas,
        "the empty part of the docker": lambda: d.message.parentWidget(),
    }
    kept = ask(Kept)
    field = d.num_fields[0]
    for name, find in places.items():
        ask(kept.back)
        sure_of_colour(hand)
        writes = []
        click(hand, field)
        hand.type("200")
        ask(lambda: writes.append(live.S.value))
        target = ask(find)
        if target is canvas:
            hand.click(hand.spot(canvas, 300, 300))
        elif target is d.message.parentWidget():
            hand.click(hand.spot(target, 100, ask(lambda: target.height()) - 3))
        else:
            click(hand, target, x=8 if target in (d.tint_row, d.recent_row) else None)
        settle(hand)
        now = ask(lambda: (field.text(), field._edited, QApplication.focusWidget() is field))
        check("a number typed and left by a press on %s is not left hanging" % name, not now[1] and not now[2], now)
        if name not in ("the area", "a tint", "a recent colour", "the small swatch"):
            check("... and it counts: " + name, abs(field.value - 200) < 1.5, now)
        shown = ask(fg_srgb)
        click(hand, d.colour_edit)
        click(hand, d.num_fields[1])
        check("... and does not come back later: " + name, ask(fg_srgb) == shown, (shown, ask(fg_srgb)))
    ask(kept.back)


def run_presses_after_typing(hand):
    """A press on a control does what it says although a field with something typed in it is left by it."""
    ask, d = hand.on_gui, live.D
    kept = ask(Kept)
    cases = {
        "the Hold hue button": (lambda: d.hold_hue, lambda: d.hold_hue.isChecked()),
        "the Hold value button": (lambda: d.hold_value, lambda: d.hold_value.isChecked()),
        "the Ramp tab": (lambda: d.tools.tabs["ramp"], lambda: d.tools.state.tabs["open"] == "ramp"),
        "the Vary tab": (lambda: d.tools.tabs["vary"], lambda: d.tools.state.tabs["open"] == "vary"),
        "Copy": (lambda: d.copy_button, lambda: CLIP.held != ""),
        "the Wheel style": (lambda: d.style_buttons["wheel"], lambda: live.S.style == "wheel"),
        "Match": (lambda: d.match_button, lambda: bool(menus())),
        "the small swatch": (lambda: d.previous, lambda: live.S.recent[0] != kept_recent),
    }
    typed = {
        "a number": (lambda: d.num_fields[0], "200"),
        "a word in a number": (lambda: d.num_fields[0], "abc"),
        "a number out of range": (lambda: d.num_fields[1], "900"),
        "a word in the colour field": (lambda: d.colour_edit, "nocolour"),
        "a word refused by Enter": (lambda: d.colour_edit, "nocolour\n"),
    }
    for what, (field, text) in typed.items():
        for name, (target, done) in cases.items():
            ask(kept.back)
            ask(lambda: reset_docker("square", "hsb"))
            ask(lambda: put_colour((0.4, 0.1, 200.0)))
            sure_of_colour(hand)
            ask(lambda: setattr(live.S, "previous", (0.4, 0.1, 200.0)))
            ask(live.D.refresh)
            kept_recent = ask(lambda: live.S.recent[0] if live.S.recent else None)
            click(hand, ask(field))
            hand.type(text.strip())
            if text.endswith("\n"):
                hand.key("Enter")
            click(hand, ask(target))
            hand.rest()
            check("with %s typed, a press on %s works" % (what, name), ask(done), ask(lambda: d.note.text()))
    ask(kept.back)


def run_colour_field(hand):
    """The colour field: what a click selects, codes and names typed, what is no colour, Esc, and leaving it."""
    ask, d = hand.on_gui, live.D
    ask(lambda: reset_docker("square", "hsb"))
    sure_of_colour(hand)
    edit = d.colour_edit

    def now():
        return ask(lambda: (edit.text(), edit.selectedText(), QApplication.focusWidget() is edit, live.S.hex()))

    click(hand, edit)
    text, selected, focus, _ = now()
    check("a click into the colour field selects the whole code", focus and selected == text, now())
    codes = {"#ff8800": "#FF8800", "rgb(10, 200, 30)": "#0AC81E", "teal": "#008080", "8040c0": "#8040C0"}
    for typed, want in codes.items():
        hand.type(typed)
        expect("the colour field shows what is typed: " + typed, now()[0], typed)
        hand.key("Enter")
        text, selected, focus, colour = now()
        check("Enter takes " + typed, colour == want and text == want, now())
        check("... and selects the code", focus and selected == text, now())
    hand.type("nocolour")
    hand.key("Enter")
    hand.rest(0.1)
    why = ask(lambda: d.note.isVisible() and d.note.text())
    check("what is no colour stays, with the reason", now()[0] == "nocolour" and why, (now(), why))
    hand.key("Esc")
    check("Esc puts the code back", now()[0] == now()[3], now())
    hand.type("#12")
    click(hand, d.area)
    check("leaving the field puts the code back", now()[0] == now()[3] and not now()[2], now())


def run_field_menus(hand):
    """The right click menu of a field leaves what is typed."""
    ask, d = hand.on_gui, live.D
    ask(lambda: reset_docker("square", "hsb"))
    for name, field, typed in (("the colour field", d.colour_edit, "#12ab"), ("a number", d.num_fields[1], "12")):
        click(hand, field)
        hand.type(typed)
        before = ask(live.S.hex)
        click(hand, field, button="right", slip=0)
        hand.until(menus)
        opened = ask(lambda: [a.text() for m in menus() for a in m.actions()])
        text = ask(field.text)
        check("the right click menu of %s opens" % name, bool(opened), opened)
        check("... and what is typed stays", text == typed and ask(live.S.hex) == before, (text, typed))
        hand.key("Esc")
        check("... also when the menu goes", ask(field.text) == typed, ask(field.text))
        hand.key("Esc")


def run_arrows(hand):
    """The arrow keys belong to what has the keyboard, also while a tool of Krita's has them as shortcuts."""
    ask, d = hand.on_gui, live.D
    ask(lambda: (K.action("KritaTransform/KisToolMove") or K.action("KritaTransform/KisToolMove")).trigger())
    hand.rest(0.3)
    log(
        "move tool",
        ask(
            lambda: [
                (a.objectName(), a.isEnabled(), a.shortcut().toString())
                for a in K.actions()
                if "movetool" in a.objectName()
            ][:9]
        ),
    )
    surfaces = {
        "the area": ("square", lambda: d.area),
        "the bar": ("square", lambda: d.bar),
        "the wheel": ("wheel", lambda: d.wheel),
        "a slider": ("sliders", lambda: d.slider_rows[1].track),
        "the plane": ("oklch", lambda: d.plane),
        "a number": ("square", lambda: d.num_fields[1]),
        "the Value field": ("square", lambda: d.value_field),
    }
    for place, floating in (("docked", False), ("floating", True)):
        ask(lambda: live.D.setFloating(floating))
        hand.rest(0.4)
        for name, (style, find) in surfaces.items():
            ask(lambda: reset_docker(style, "hsb"))
            sure_of_colour(hand)
            widget = ask(find)
            ear = ask(lambda: Ear(widget))
            click(hand, widget)
            for key, held in (("Up", ()), ("Down", ("shift",)), ("Left", ()), ("Right", ("shift",))):
                if name in ("a number", "the Value field") and key in ("Left", "Right"):
                    continue
                before = ask(lambda: live.S.value)
                ear.heard.clear()
                hand.key(key, *held)
                after = ask(lambda: live.S.value)
                check("%s: %s moves %s" % (place, "+".join((*held, key)), name), before != after, ear.heard)
    ask(lambda: K.action("KritaShape/KisToolBrush").trigger())
    hand.rest()


def run_wheel(hand):
    """The wheel over the docker scrolls it, and changes nothing on the way."""
    ask, d = hand.on_gui, live.D
    from .drive import floating

    ask(lambda: (reset_docker("square", "hsb"), floating(260, 420)))
    sure_of_colour(hand)
    kept = ask(Kept)
    for tid in ("ramp", "light", "check"):
        ask(lambda: d.tools.state.set("tabs", open=tid))
        ask(d.tools.refresh)
        settle(hand)
        from .bench import changed, known

        before = ask(known)
        bar = d.scroll.verticalScrollBar()
        ask(lambda: bar.setValue(0))
        seen = []
        for _ in range(80):
            at = hand.spot(ask(lambda: d.scroll.viewport()))
            seen.append(type(hand.widget_at(at)).__name__)
            was = ask(bar.value)
            hand.wheel(at, -1)
            if ask(bar.value) == was:
                break
        check(
            "%s: the wheel reaches the end of the docker" % tid,
            ask(lambda: bar.value() == bar.maximum()),
            (ask(bar.value), ask(bar.maximum), seen),
        )
        check(
            "%s: ... and changes nothing on the way" % tid, not changed(before, ask(known)), changed(before, ask(known))
        )
        # over each control that could take it
        for name, widget in (("the model menu", d.model_box), ("a number", d.num_fields[0])):
            before = ask(known)
            bring(hand, widget)
            hand.wheel(hand.spot(widget), 1)
            hand.wheel(hand.spot(widget), -2)
            check(
                "%s: the wheel over %s changes nothing" % (tid, name),
                not changed(before, ask(known)),
                changed(before, ask(known)),
            )
    ask(lambda: (kept.back(), floating(340, 900), set_holds(False, False)))
