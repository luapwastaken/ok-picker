"""The two actions, the Copy menu, timing, stress, and the settings across a restart."""

import json
import os
import time

from PyQt5.QtCore import QPoint

from . import live
from .check_start import working_set_mb
from .drive import FIXED, area_pt, mouse_mod, put_colour, reset_docker, set_holds, set_model, set_plane, set_style
from .krita_side import set_external
from .report import K, OUT, R, Stat, check, rng, wait


def run_actions():
    d = {}
    av = K.action("ok_picker_hold_value")
    ah = K.action("ok_picker_hold_hue")
    d["actions"] = [av is not None, ah is not None]
    check("the 'Hold value' and 'Hold hue' actions are registered", av is not None and ah is not None, d["actions"])
    if av is None or ah is None:
        return d
    d["shortcuts"] = [av.shortcut().toString(), ah.shortcut().toString()]
    d["text"] = [av.text(), ah.text()]
    check("the two actions have no default shortcut", not d["shortcuts"][0] and not d["shortcuts"][1], d["shortcuts"])
    set_holds(False, False)
    av.trigger()
    wait(60)
    on1 = (
        live.D.hold_value.isChecked(),
        live.S.state.value_lock,
        K.readSetting("ok_picker", "hold_value", ""),
        av.isChecked(),
    )
    av.trigger()
    wait(60)
    off1 = (
        live.D.hold_value.isChecked(),
        live.S.state.value_lock,
        K.readSetting("ok_picker", "hold_value", ""),
        av.isChecked(),
    )
    ah.trigger()
    wait(60)
    on2 = (live.D.hold_hue.isChecked(), live.S.state.hue_lock, K.readSetting("ok_picker", "hold_hue", ""))
    ah.trigger()
    wait(60)
    d["toggles"] = [on1, off1, on2]
    check(
        "the Hold value action toggles the docker's button and state, and back",
        on1[:3] == (True, True, "true") and off1[:3] == (False, False, "false"),
        d["toggles"],
    )
    check(
        "the Hold hue action toggles the docker's button and state",
        on2 == (True, True, "true") and not live.D.hold_hue.isChecked(),
        d["toggles"],
    )
    live.D.hold_value.click()
    wait(60)
    check(
        "the docker's Hold value button is shown on the action (checked)",
        av.isChecked() and live.S.state.value_lock,
        (av.isChecked(), live.S.state.value_lock),
    )
    live.D.hold_value.click()
    wait(60)
    check("... and unchecking it unchecks the action", not av.isChecked(), av.isChecked())
    return d


def run_copy_menu():
    d = {}
    from ok_picker import formats

    reset_docker("square", "hsb")
    put_colour(FIXED)
    ids = [a.text() for a in live.D.copy_menu.actions()]
    want = [label for _, label in formats.COPY_FORMATS]
    check("Copy as menu lists every format in COPY_FORMATS", ids == want, ids)
    texts = {fid: live.D.session.copy_text(fid) for fid, _ in formats.COPY_FORMATS}
    d["texts"] = texts
    check(
        "Copy as: every format makes text (the clipboard itself is not touched: the job forbids it)",
        all(texts.values()) and texts["hex"] == live.S.hex(),
        texts,
    )
    R["skipped"].append(
        "Copy as: copying to the system clipboard is not run (the Job Object forbids clipboard access); "
        "menu items and the text of each format are checked"
    )
    # choosing the format is remembered (without copying: set the format as the menu does)
    live.D.session.set_copy_format("oklch")
    live.D.refresh()
    check(
        "Copy as: the chosen format is remembered and shown on the button",
        K.readSetting("ok_picker", "copy_format", "") == "oklch" and "OKLCH" in live.D.copy_button.text(),
        live.D.copy_button.text(),
    )
    live.D.session.set_copy_format("hex")
    live.D.refresh()
    return d


def run_timing():
    t = {}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    pts = [area_pt(0.1 + 0.8 * ((i * 7) % 50) / 50, 0.1 + 0.8 * ((i * 3) % 50) / 50) for i in range(100)]
    for style, model, widget, p in (("square", "hsb", live.D.area, pts), ("square", "oklch", live.D.area, pts)):
        reset_docker(style, model)
        put_colour(FIXED)
        times = Stat()
        mouse_mod(widget, "press", *p[0])
        for q in p[1:]:
            s = time.perf_counter()
            mouse_mod(widget, "move", *q)
            times.add((time.perf_counter() - s) * 1000)
        mouse_mod(widget, "release", *p[-1])
        t["area_move_ms_%s_%s" % (style, model)] = times.summary()
    reset_docker("oklch")
    set_holds(value=True)
    put_colour(FIXED)
    times = Stat()
    pp = [area_pt(0.1 + 0.8 * ((i * 7) % 50) / 50, 0.1 + 0.8 * ((i * 3) % 50) / 50, live.D.plane) for i in range(100)]
    mouse_mod(live.D.plane, "press", *pp[0])
    for q in pp[1:]:
        s = time.perf_counter()
        mouse_mod(live.D.plane, "move", *q)
        times.add((time.perf_counter() - s) * 1000)
    mouse_mod(live.D.plane, "release", *pp[-1])
    t["plane_move_ms_hold_lc"] = times.summary()
    set_holds(value=False)
    # cold plane art
    cold = Stat()
    from ok_picker import artcache

    for h in range(0, 360, 30):
        s = time.perf_counter()
        artcache.build_area("oklch", float(h), 72, 54)
        cold.add((time.perf_counter() - s) * 1000)
    t["oklch_area_art_cold_ms"] = cold.summary()
    held = Stat()
    for tgt in (0.2, 0.4, 0.6, 0.8):
        s = time.perf_counter()
        artcache.build_plane(("plane", "ch", 0, tgt, 0, 72, 54))
        held.add((time.perf_counter() - s) * 1000)
    t["held_ch_plane_cold_ms"] = held.summary()
    R["timing"] = t
    check(
        "a drag move on an area is under 40 ms at the worst (the Square, HSB and OKLCH; Hold value on the L by C plane)",
        max(
            t["area_move_ms_square_hsb"]["max"],
            t["area_move_ms_square_oklch"]["max"],
            t["plane_move_ms_hold_lc"]["max"],
        )
        < 40,
        {k: v.get("max") for k, v in t.items() if isinstance(v, dict) and "max" in v},
    )
    return t


def run_stress():
    import gc

    d = {}
    reset_docker("oklch")
    put_colour(FIXED)
    gc.collect()
    wait(200)
    m0 = working_set_mb()
    chunks = []
    mouse_mod(live.D.plane, "press", *area_pt(0.5, 0.5, live.D.plane))
    for _chunk in range(6):
        s = time.perf_counter()
        for _ in range(400):
            mouse_mod(live.D.plane, "move", *area_pt(rng.uniform(0.02, 0.98), rng.uniform(0.02, 0.98), live.D.plane))
        chunks.append((time.perf_counter() - s) * 1000 / 400)
        wait(20)
    mouse_mod(live.D.plane, "release", *area_pt(0.5, 0.5, live.D.plane))
    for _ in range(300):
        set_external((rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    wait(300)
    gc.collect()
    m1 = working_set_mb()
    d["drag_ms_per_event_per_400"] = [round(c, 3) for c in chunks]
    d["working_set_mb"] = [round(m0, 1), round(m1, 1)]
    check(
        "stress: time per drag event does not grow over 2400 events",
        chunks[-1] < chunks[0] * 1.6 + 0.5,
        d["drag_ms_per_event_per_400"],
    )
    check(
        "stress: memory grows by less than 40 MB over 2400 drags and 300 outside picks",
        m1 - m0 < 40,
        d["working_set_mb"],
    )
    return d


FINAL = {
    "style": "oklch",
    "model": "rgb",
    "plane": "ch",
    "hold_value": "true",
    "hold_hue": "true",
    "copy_format": "oklch",
}


def left_palette():
    """A palette whose words a settings file could trip over."""
    from ok_picker import toolstate

    state = live.D.tools.state
    ramp = {k: v for k, v in state.ramp.items() if k != "follow"}
    rows = [
        toolstate.ramp_row({**ramp, "base": (0.55, 0.12, 30.0)}, "Skin; a=b, [c]"),
        toolstate.colour_row([(0.6, 0.1, 30.0), (0.9, 0.03, 90.0)], "", ['"Öl"', "赤 \\n 100 %"]),
    ]
    return toolstate.new_palette("Über, 'all' #1", rows)


def tool_settings():
    """What the colour tools keep, as the settings file has it."""
    return {p: K.readSetting("ok_picker", "tool_" + p, "") for p in ("parts", "tabs", "ramp", "palettes")}


def run_tool_settings_write():
    """Ramp of seven steps pinned above the area, Mix off, Palette open with a palette of its own: phase 2 looks for them."""
    state = live.D.tools.state
    palette = left_palette()
    state.set("ramp", steps=7)
    state.place("ramp", "pinned")
    state.move_part("ramp", 0)
    state.place("mix", "off")
    state.open_tool("palette")
    state.set("palettes", list=[palette], at=palette["id"])
    wait(400)
    written = tool_settings()
    check("the tools' settings are written to Krita's config", all(written.values()), written)
    R["facts"]["tool_settings"] = written


def run_tool_settings_restored():
    """Must be the first to touch the tools of phase 2."""
    d = live.D
    with open(os.path.join(OUT, "results-1.json"), encoding="utf-8") as f:
        left = json.load(f)["facts"]["tool_settings"]
    state = {p: json.loads(left[p]) for p in left}
    now = {p: json.loads(json.dumps(getattr(d.tools.state, p))) for p in left}
    check("after a restart the tools have every setting they had", now == state, (now, state))
    ramp, palette = d.tools.made.get("ramp"), d.tools.made.get("palette")
    shown = {
        "ramp": ramp is not None and ramp.isVisible(),
        "above the area": ramp is not None and ramp.mapTo(d, QPoint(0, 0)).y() < d.area.mapTo(d, QPoint(0, 0)).y(),
        "palette": palette is not None and palette.isVisible() and len(palette.rows) == 2,
        "no tab for Mix": not d.tools.tabs["mix"].isVisible(),
    }
    check("... and shows them: Ramp pinned above the area, Palette open, no tab for Mix", all(shown.values()), shown)


def run_settings_write():
    reset_docker("square", "hsb")
    set_external((10, 40, 200))
    set_external((200, 40, 10))
    set_style("oklch")
    set_plane("ch")
    set_model("rgb")
    live.D.session.set_copy_format("oklch")
    set_holds(True, True)
    wait(80)
    got = {k: K.readSetting("ok_picker", k, "<unset>") for k in list(FINAL) + ["recent"]}
    ok = all(got[k] == v for k, v in FINAL.items()) and got["recent"].startswith("#c8280a")
    check(
        "settings are written to Krita's config (style, model, plane, holds, Copy as format, recent colours)", ok, got
    )
    R["facts"]["settings_written"] = got
    return got


def run_settings_restored():
    got = {
        "style": live.S.style,
        "model": live.S.model,
        "plane": live.S.plane,
        "hold_value": live.S.state.value_lock,
        "hold_hue": live.S.state.hue_lock,
        "copy_format": live.S.copy_format,
        "recent": live.S.recent[:3],
    }
    ok = (
        (live.S.style, live.S.model, live.S.plane, live.S.copy_format) == ("oklch", "rgb", "ch", "oklch")
        and live.S.state.value_lock
        and live.S.state.hue_lock
        and live.S.recent[:2] == ["#c8280a", "#0a28c8"]
    )
    check("after a restart the docker has its style, model, plane, holds, Copy as format and recent colours", ok, got)
    shown = {
        "style_button": live.D.style_buttons["oklch"].isChecked(),
        "plane_button": live.D.plane_buttons["ch"].isChecked(),
        "hold_value": live.D.hold_value.isChecked(),
        "hold_hue": live.D.hold_hue.isChecked(),
        "copy_text": live.D.copy_button.text(),
        "recent_cells": len([c for c in live.D.recent_row.cells if c]),
    }
    check(
        "after a restart the buttons show them (OKLCH, C x H, both holds on, Copy OKLCH, recent swatches)",
        shown["style_button"]
        and shown["plane_button"]
        and shown["hold_value"]
        and shown["hold_hue"]
        and "OKLCH" in shown["copy_text"]
        and shown["recent_cells"] >= 2,
        shown,
    )
    av, ah = K.action("ok_picker_hold_value"), K.action("ok_picker_hold_hue")
    check(
        "after a restart the Hold actions are shown checked",
        av is not None and ah is not None and av.isChecked() and ah.isChecked(),
        (av and av.isChecked(), ah and ah.isChecked()),
    )
    return {"state": got, "shown": shown}
