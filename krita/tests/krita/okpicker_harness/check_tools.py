"""The eight colour tools."""

import time
from PyQt5.QtWidgets import QToolButton, QWidget
from . import live
from .check_look import clipped_widgets, sheet, shot
from .drive import FIXED, area_pt, floating, mouse, put_colour, reset_docker, settle_tools, zigzag
from .krita_side import fg_srgb
from .report import THEME, check, pump, wait


def first_parts():
    """Every tool behind a tab, none open: the scratch profile keeps what the run before left."""
    state = live.D.tools.state
    state.use_preset("full")
    state.set("tabs", open=None)
    state.set("ramp", steps=5)
    settle_tools()


def run_tools(label):
    """Every colour tool, opened by its tab at two widths: nothing cut off, and what one refresh costs."""
    d = {}
    reset_docker("square", "hsb")
    first_parts()
    put_colour(FIXED)
    for width in (240, 400):
        floating(width, 960)
        images = []
        for tid, tab in live.D.tools.tabs.items():
            tab.click()
            settle_tools()
            tool = live.D.tools.made[tid]
            beyond = [
                type(w).__name__
                for w in tool.findChildren(QWidget)
                if w.isVisible() and w.mapTo(live.D.controls, w.rect().topRight()).x() > live.D.controls.width() + 1
            ]
            clipped = clipped_widgets()
            times = []
            for i in range(20):
                live.S.state.retarget((FIXED[0], FIXED[1], (FIXED[2] + i * 9) % 360))
                t = time.perf_counter()
                tool.refresh()
                times.append((time.perf_counter() - t) * 1000)
            put_colour(FIXED)
            settle_tools()
            d["%d/%s" % (width, tid)] = {"beyond_right": beyond, "clipped": clipped, "refresh_ms": round(max(times), 2)}
            check(
                "[%s] tool %s at %d px: opens, nothing cut off" % (label, tid, width),
                tool.isVisible() and tab.isChecked() and not beyond and not clipped,
                d["%d/%s" % (width, tid)],
            )
            images.append(shot(live.D.controls, "%s-tool-%s-%dpx.png" % (THEME, tid, width)))
        sheet(images, "sheet-%s-tools-%dpx.png" % (THEME, width), 4)
    d["views"] = run_tool_views(label)
    live.D.tools.tabs["ramp"].click()
    settle_tools()
    ramp, before = live.D.tools.made["ramp"], fg_srgb()
    row = list(ramp.chips.cells)
    spot = ramp.chips.rect_of(0).center()
    mouse(ramp.chips, "press", spot.x(), spot.y())
    mouse(ramp.chips, "release", spot.x(), spot.y())
    settle_tools()
    check(
        "[%s] a ramp swatch becomes Krita's colour and the ramp stays" % label,
        fg_srgb() != before and ramp.chips.cells == row,
        [before, fg_srgb()],
    )
    times = []
    for tid in ("ramp", "mix", "light", "vary"):
        if live.D.tools.state.tabs["open"] != tid:
            live.D.tools.tabs[tid].click()
        settle_tools()
        pts = zigzag(40)
        mouse(live.D.area, "press", *area_pt(*pts[0]))
        for q in pts[1:]:
            t = time.perf_counter()
            mouse(live.D.area, "move", *area_pt(*q))
            pump()
            times.append((time.perf_counter() - t) * 1000)
        mouse(live.D.area, "release", *area_pt(*pts[-1]))
    d["drag_with_tool_open_ms"] = {"median": sorted(times)[len(times) // 2], "worst": max(times)}
    check(
        "[%s] a drag move with a tool open is under 60 ms at the worst" % label,
        max(times) < 60,
        d["drag_with_tool_open_ms"],
    )
    live.D.tools.tabs[live.D.tools.state.tabs["open"]].click()
    check(
        "[%s] the open tab pressed again closes its tool" % label,
        not any(w.isVisible() for w in live.D.tools.made.values()),
        "",
    )
    wait(300)
    return d


def run_tool_views(label):
    """The other views of Light, Check and Palette, the still life, and the parts sheet with a tool pinned."""
    state, d = live.D.tools.state, {}

    def open_tool(tid):
        if state.tabs["open"] != tid:
            live.D.tools.tabs[tid].click()
        settle_tools()
        return live.D.tools.made[tid]

    def look(name, w):
        settle_tools()
        beyond = [
            type(x).__name__
            for x in w.findChildren(QWidget)
            if x.isVisible() and x.mapTo(w, x.rect().topRight()).x() > w.width() + 1
        ]
        d[name] = {"beyond_right": beyond, "clipped": clipped_widgets()}
        check("[%s] %s: nothing cut off" % (label, name), not beyond and not d[name]["clipped"], d[name])
        shot(w, "%s-view-%s.png" % (THEME, name))

    floating(260, 960)
    light = open_tool("light")
    light.view.buttons["object"].click()
    for shape in ("sphere", "cube", "cloth"):
        light.shape.buttons[shape].click()
        look("object-" + shape, light)
    times = []
    for i in range(40):
        t = time.perf_counter()
        light.angle.slider.setValue(-170 + i * 8)
        pump()
        times.append((time.perf_counter() - t) * 1000)
        wait(10)
    settle_tools()
    d["object_drag_ms"] = {"median": sorted(times)[len(times) // 2], "worst": max(times)}
    check(
        "[%s] turning the light on the object holds Krita up for less than 60 ms" % label,
        max(times) < 60 and light.picture.shown[1],
        d["object_drag_ms"],
    )
    light.view.buttons["zones"].click()
    look("layers", open_tool("layers"))
    check("[%s] the still life is drawn" % label, live.D.tools.made["layers"].still.image is not None)
    ck = open_tool("check")
    ck.view.buttons["print"].click()
    look("check-print", ck)
    ck.view.buttons["vision"].click()
    pal = open_tool("palette")
    pal.suggest_button.click()
    look("palette-suggest", pal)
    pal.suggest_button.click()
    floating(240, 960)
    live.D.show_sheet()
    live.D.sheet.shows["harmony"].buttons["pinned"].click()
    wait(100)
    look("parts", live.D.sheet)
    live.D.sheet.findChildren(QToolButton)[0].click()
    settle_tools()
    check(
        "[%s] a pinned tool shows among the parts" % label,
        live.D.controls.isVisible()
        and live.D.tools.made["harmony"].isVisible()
        and not live.D.tools.tabs["harmony"].isVisible(),
    )
    shot(live.D.controls, "%s-view-pinned.png" % THEME)
    state.use_preset("full")
    settle_tools()
    return d
