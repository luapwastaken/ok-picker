"""The crawler (crawl.py) let loose on every view of the docker, at several widths, docked and floating."""

from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtWidgets import QApplication

from . import live
from .bench import Kept, settle
from .crawl import Crawl, run_sliders
from .drive import floating, put_colour, reset_docker
from .report import check, log, wait

COLOUR = (0.62, 0.13, 30.0)
OUTSIDE = (0.7, 0.3, 140.0)
# Krita gives a docker that shares its column a strip of some 80 px: less than one turn of the wheel.
DOCKED_HEIGHT = 600


def sample_palette():
    """A palette with everything: two ramps, loose colours of which two share a grey and one is outside sRGB, names."""
    from ok_picker import toolstate

    state = live.D.tools.state
    ramp = {k: v for k, v in state.ramp.items() if k != "follow"}
    evening = {"light": (0.9, 0.08, 60.0), "shadow": (0.3, 0.06, 280.0)}
    rows = [
        toolstate.ramp_row({**ramp, "base": (0.55, 0.12, 30.0)}, "Skin"),
        toolstate.ramp_row({**ramp, **evening, "base": (0.45, 0.1, 250.0)}, "Coat"),
        toolstate.colour_row([(0.6, 0.1, 30.0), (0.602, 0.1, 250.0), (0.9, 0.03, 90.0), (0.2, 0.02, 280.0), OUTSIDE]),
        toolstate.colour_row([(0.7, 0.1, 100.0), (0.5, 0.1, 160.0)], "Leaves", ["Light", ""]),
    ]
    return toolstate.new_palette("Sample", rows)


def base_state():
    """The docker in a known state, with the sample palette in front."""
    from ok_picker import toolstate

    state = live.D.tools.state
    for part, clean in toolstate._PARTS.items():
        state.set(part, **clean({}))
    reset_docker("square", "hsb")
    first, second = sample_palette(), toolstate.new_palette("Other", [toolstate.colour_row([(0.5, 0.1, 60.0)])])
    state.set("palettes", list=[first, second], at=first["id"])
    for tool in live.D.tools.made.values():
        tool.opened = None
    put_colour((0.4, 0.05, 200.0))
    live.S.recent = ["#c84020", "#208040", "#3050a0", "#808080", "#f0e0c0"]
    live.S.previous = (0.5, 0.05, 90.0)
    put_colour(COLOUR)


def tool_view(tid, opened=None, **parts):
    """(what sets the view up, what it is made of)"""

    def change():
        state = live.D.tools.state
        state.set("tabs", open=tid)
        for part, patch in parts.items():
            state.set(part, **patch)
        live.D.tools.refresh()
        live.D.tools.made[tid].opened = opened
        live.D.tools.refresh()

    return change, lambda: live.D.tools.made[tid]


def picker_view(style, model, colour=COLOUR):
    def change():
        if style == "oklch":
            reset_docker("oklch", "oklch", model)
        else:
            reset_docker(style, model)
        put_colour(colour)

    return change, lambda: live.D.controls


def views():
    from ok_picker.space import hex_of

    edits = {"follow": False, "base": (0.55, 0.12, 40.0), "edits": {"1": (0.4, 0.12, 20.0), "-1": (0.8, 0.1, 50.0)}}
    ends = {"end_a": (0.55, 0.12, 40.0), "end_b": (0.8, 0.1, 200.0), "mid": 0.3}
    lamps = {"strengths": (0.5, 0.5, 0.5, 0.5), "rim": (0.9, 0.1, 100.0), "ground": (0.5, 0.05, 200.0)}
    cloth = {"shape": "cloth", "surface": {"grain": 0.5, "gloss": 0.4}}
    return {
        "square": picker_view("square", "hsb"),
        "wheel": picker_view("wheel", "hsl"),
        "sliders": picker_view("sliders", "cmyk"),
        "oklch": picker_view("oklch", "ch", OUTSIDE),
        "ramp": tool_view("ramp"),
        "ramp curves": tool_view("ramp", "curves", ramp=edits),
        "ramp same value": tool_view("ramp", "same"),
        "mix": tool_view("mix", mix=ends),
        "mix paints": tool_view("mix", "paints", mix=ends),
        "harmony": tool_view("harmony"),
        "light": tool_view("light", light=lamps),
        "light object": tool_view("light", light={"view": "object"}),
        "light cloth": tool_view("light", "surface", light={"view": "object"}, object=cloth),
        "layers": tool_view("layers"),
        "palette": tool_view("palette"),
        "palette suggest": tool_view("palette", "suggest"),
        "check": tool_view("check"),
        "check ignored": tool_view("check", check={"ignored": ["x", "y"], "flagE": 30, "flagV": 15}),
        "check print": tool_view("check", check={"view": "print"}),
        "vary": tool_view("vary", vary={"path": [1], "root": hex_of(COLOUR)}),
        "vary subjects": tool_view("vary", "subjects", vary={"on": ["skin", "hair"]}),
        "vary locks": tool_view("vary", "locks", vary={"from": "palette"}),
        "vary light": tool_view("vary", vary={"mode": "light"}),
        "parts": ((lambda: live.D.show_sheet()), lambda: live.D.sheet),
    }


def crawl(names=None, deep=True):
    """A walk over these views, or over all of them."""

    def walk(hand):
        ask = hand.on_gui
        kept = ask(Kept)
        found = ask(views)
        for name in names or found:
            change, inside = found[name]

            def setup(change=change):
                kept.back()
                base_state()
                change()

            crawler = Crawl(hand, name, inside, setup, deep)
            crawler.run()
            crawler.ready()
            if name not in ("square", "wheel", "sliders", "oklch", "parts"):
                run_sliders(hand, name, inside)
            log(name, "pressed", crawler.pressed)
        ask(kept.back)
        settle(hand)

    return walk


def window_on_screen():
    """Krita opens its window partly below the screen here: a press there reaches nothing."""
    room = QApplication.primaryScreen().availableGeometry()
    live.WIN.qwindow().setGeometry(room.adjusted(0, 40, 0, -10))
    wait(300)


def on_screen():
    docker = QRect(live.D.mapToGlobal(QPoint(0, 0)), live.D.size())
    return QApplication.primaryScreen().geometry().contains(docker)


def at_width(width, docked):
    """Every view at another width, docked or floating, with one line of each menu."""

    def place():
        if docked:
            window_on_screen()
            live.D.setFloating(False)
            wait(300)
            live.WIN.qwindow().resizeDocks([live.D], [width], Qt.Horizontal)
            live.WIN.qwindow().resizeDocks([live.D], [DOCKED_HEIGHT], Qt.Vertical)
            wait(300)
        else:
            floating(width, 900)

    def walk(hand):
        hand.on_gui(place)
        log("the docker is", hand.on_gui(lambda: (live.D.width(), live.D.height())), "docked" if docked else "floating")
        check("the whole docker is on the screen", hand.on_gui(on_screen))
        crawl(deep=False)(hand)
        hand.on_gui(lambda: floating(340, 900))

    return walk
