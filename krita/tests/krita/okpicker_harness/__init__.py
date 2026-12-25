"""OK Picker in-Krita harness. Runs inside the real Krita 5.3.4 (Qt5, PyQt5) as an autostart plugin, works the real
docker, and reads Krita's foreground colour back through an independent path (oracle.py).

tests/krita/run.ps1 starts it in a sandbox, once per phase: phase 1 sends Qt events straight to the docker's widgets and
leaves settings behind; phase 2 is a restart (in Krita's light theme) that checks them and takes the light screenshots;
phase 3 works the docker with a hand (hand.py, walks.py). None of them makes OS input. Environment: OKH_OUT is the folder
for results-N.json, harness-N.log and the screenshots; OKH_SAMPLES is an optional folder of .kpl palettes with a
<name>-expected.json beside each; OKH_PHASE is the phase and OKH_THEME names the theme Krita was started in; OKH_WALKS
names the walks of phase 3, and OKH_PEN gives its hand a pen.
Reports only: it never edits the plugin."""

import os
import sys
import time
import traceback

from krita import ManagedColor
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication

from . import live
from .check_colour import (
    run_colour_field,
    run_external,
    run_fields,
    run_hold_extras,
    run_hold_value,
    run_swatches,
    run_tab_switch,
)
from .check_drags import run_matrix, run_write_counts
from .check_look import ring_clearance, run_docked, run_layout, run_screenshots, shot
from .check_rest import (
    run_actions,
    run_copy_menu,
    run_settings_restored,
    run_settings_write,
    run_stress,
    run_timing,
    run_tool_settings_restored,
    run_tool_settings_write,
)
from .check_start import enable_docker, sec_facts, sec_nodoc_initial, sec_palette, sec_plugin_manager
from .check_tools import run_tools
from .drive import (
    FIXED,
    Watch,
    area_pt,
    drag,
    floating,
    mouse_mod,
    put_colour,
    reset_docker,
    set_holds,
    set_plane,
    track_pt,
    wheel_area_pt,
    zigzag,
)
from .krita_side import SRGB, close_doc, doc_matrix, gap16, get_docker, kvalue, new_doc, q16, set_external
from .report import K, PHASE, R, T0, THEME, check, finish, hook, log, save, section, wait


sys.excepthook = hook


def clean_quit():
    """Quit through Krita's own File > Quit, so docker teardown and settings flush run for real."""
    R["facts"]["clean_quit_requested"] = True
    save()
    log("asking Krita to quit (file_quit); returning to the main loop so it can exit")

    def look():
        modal = QApplication.activeModalWidget()
        tops = [(type(w).__name__, w.windowTitle()) for w in QApplication.topLevelWidgets() if w.isVisible()]
        log(
            "3 s after file_quit: modal =",
            None if modal is None else (type(modal).__name__, modal.windowTitle()),
            "| visible top-level windows:",
            tops[:8],
        )

    QTimer.singleShot(3000, look)
    QTimer.singleShot(20000, lambda: (log("Krita did not exit within 20 s of file_quit; forcing"), finish()))
    K.action("file_quit").trigger()


def doc_sections_full(label, model, depth, profile, doc, view):
    key_ = "doc: " + label

    @section(key_)
    def run():
        d = {}
        d["matrix"] = run_matrix(label)
        d["write_counts"] = run_write_counts()
        d["hold_value"] = run_hold_value(label)
        return d

    run()
    for name, fn in (
        ("hold_extras", run_hold_extras),
        ("colour_field", run_colour_field),
        ("fields", run_fields),
        ("swatches", run_swatches),
        ("external", run_external),
    ):
        section("%s %s" % (name, label))(lambda fn=fn: fn(label))()


def doc_sections_light(label, model, depth, profile, doc, view):
    @section("doc: " + label)
    def run():
        d = {}
        w = Watch()
        try:
            for style, m in (("square", "hsb"), ("wheel", "hsl"), ("sliders", "rgb"), ("oklch", "oklch")):
                reset_docker(style, m)
                put_colour(FIXED)
                w.bad, w.steps = [], 0
                widget = (
                    live.D.area
                    if style == "square"
                    else live.D.wheel
                    if style == "wheel"
                    else live.D.slider_rows[1].track
                    if style == "sliders"
                    else live.D.plane
                )
                if style == "square":
                    pts = [area_pt(u, v) for u, v in zigzag(8)]
                elif style == "wheel":
                    pts = [wheel_area_pt(u, v) for u, v in zigzag(8)]
                elif style == "sliders":
                    pts = [track_pt(widget, f) for f in (0.2, 0.5, 0.8)]
                else:
                    pts = [area_pt(u, v, live.D.plane) for u, v in zigzag(8, 0.1, 0.9)]
                drag(widget, pts, w, label + style)
                check("[%s] %s: Krita follows the drags" % (label, style), not w.bad, w.bad[:2])
            # the hold across a hue sweep on this document type
            reset_docker("oklch")
            set_external((200, 90, 60))
            t0 = kvalue()
            set_holds(value=True)
            worst = 0
            set_plane("ch")
            mouse_mod(live.D.plane, "press", *area_pt(0, 0.4, live.D.plane))
            for i in range(30):
                mouse_mod(live.D.plane, "move", *area_pt(i / 29, 0.4, live.D.plane))
                wait(2)
                worst = max(worst, abs(kvalue() - t0))
            mouse_mod(live.D.plane, "release", *area_pt(1, 0.4, live.D.plane))
            set_holds(value=False)
            d["hold_worst"] = worst
            check(
                "[%s] Hold value: Krita's value stays within 0.5/100 across a hue sweep" % label, worst < 0.005, worst
            )
        finally:
            w.close()
        return d

    run()


def per_doc_sections():
    first = True
    for label, model, depth, profile in doc_matrix():
        doc, view, ok = new_doc(model, depth, profile, label)
        check("[%s] docker connects when the document opens" % label, ok, "")
        if not ok:
            close_doc(doc)
            continue
        live.S = live.D.session
        floating(340, 900)
        if first:
            doc_sections_full(label, model, depth, profile, doc, view)
            section("layout")(lambda: run_layout(label))()
            section("ring_clearance")(ring_clearance)()
            section("actions")(run_actions)()
            section("copy_menu")(run_copy_menu)()
            section("timing")(run_timing)()
            section("stress")(run_stress)()
            section("tab_switch")(lambda: run_tab_switch(doc, view))()
            first = False
        else:
            doc_sections_light(label, model, depth, profile, doc, view)
        if label == "CMYKA U8":

            def cmyk_external():
                d = {}
                prof = profile
                reset_docker("square", "hsb")
                rows = []
                w = Watch()
                try:
                    for comps in (
                        [1.0, 0.0, 0.0, 0.0],
                        [0.0, 1.0, 1.0, 0.0],
                        [0.0, 0.0, 0.0, 1.0],
                        [0.3, 0.5, 0.2, 0.1],
                    ):
                        c = ManagedColor("CMYKA", "U8", prof)
                        c.setComponents([(v * 255 + 0.5) / 255 for v in comps] + [1.0])
                        w.reset()
                        live.VIEW.setForeGroundColor(c)
                        wait(30)
                        ref = live.VIEW.foregroundColor()
                        ref.setColorSpace("RGBA", "U16", SRGB)
                        want = q16(ref.componentsOrdered()[:3])
                        rows.append(
                            {
                                "cmyk": comps,
                                "krita_srgb16": want,
                                "docker": live.S.rgb16(),
                                "gap": gap16(want, live.S.rgb16()),
                                "writes": len(w.writes),
                            }
                        )
                finally:
                    w.close()
                d["cmyk_external"] = rows
                check(
                    "[CMYKA U8] a CMYK colour set from outside shows up converted to sRGB, with no write back",
                    all(r["gap"] <= 1 and r["writes"] == 0 for r in rows),
                    rows,
                )
                return d

            section("cmyk_external")(cmyk_external)()
        close_doc(doc)


@section("nodoc_after_close")
def sec_nodoc_after_close():
    for doc in list(K.documents()):
        close_doc(doc)
    wait(500)
    d = {"message": live.D.message.text(), "controls_enabled": live.D.controls.isEnabled(), "view": repr(live.D._view)}
    check(
        "after the last document closes: message returns and controls are disabled",
        d["message"] == "Open a document to pick colours." and not d["controls_enabled"] and d["view"] == "None",
        d,
    )
    shot(live.D, "%s-no-document.png" % THEME)
    doc, view, ok = new_doc("RGBA", "U8", SRGB, "reopened")
    d["reopen_enabled"] = live.D.controls.isEnabled() and live.D._view is not None
    check("opening a document again re-enables the docker", d["reopen_enabled"], d)
    close_doc(doc)
    return d


def run_phase1():
    sec_facts()
    sec_nodoc_initial()
    # first: opening Configure after documents were closed programmatically crashed Krita in its own input code
    sec_plugin_manager()
    enable_docker()
    per_doc_sections()
    sec_nodoc_after_close()
    sec_palette()


def run_phase2():
    """After a restart (and, when asked, in Krita's light theme): the saved settings, and the screenshots again."""
    sec_facts()
    enable_docker()
    doc, view, ok = new_doc("RGBA", "U8", SRGB, "phase2")
    check("[phase 2] docker connects when the document opens", ok, "")
    live.S = live.D.session
    section("settings_restored")(run_settings_restored)()
    section("tool_settings_restored")(run_tool_settings_restored)()
    section("actions_after_restart")(run_actions)()
    floating(340, 900)
    section("screenshots")(lambda: run_screenshots("phase 2"))()
    section("tools")(lambda: run_tools("phase 2"))()
    section("docked")(run_docked)()
    close_doc(doc)


def run_all():
    (run_phase1 if PHASE == "1" else run_phase2)()
    if PHASE == "1":
        # the screenshots and the saved settings come last: they leave the docker in a known state for phase 2
        doc, view, ok = new_doc("RGBA", "U8", SRGB, "shots")
        live.S = live.D.session
        section("screenshots")(lambda: run_screenshots("phase 1"))()
        section("tools")(lambda: run_tools("phase 1"))()
        section("docked")(run_docked)()
        section("settings_written")(run_settings_write)()
        section("tool_settings_written")(run_tool_settings_write)()
        close_doc(doc)
    summarize()


def summarize():
    check("no uncaught exception in any Qt slot or timer", not R["exceptions"], len(R["exceptions"]))
    passed = sum(1 for c in R["checks"] if c["ok"])
    R["summary"] = {
        "checks": len(R["checks"]),
        "passed": passed,
        "failed": [c["name"] for c in R["checks"] if not c["ok"]],
        "skipped": R["skipped"],
        "seconds": round(time.time() - T0, 1),
    }
    log("SUMMARY", R["summary"])


def end():
    """Results saved, documents closed, Krita asked to quit."""
    save()
    for doc in list(K.documents()):
        close_doc(doc)
    clean_quit()


def start_walks():
    """Phase 3: a document, the docker floating, and a hand in a thread of its own."""
    from .hand import Hand, start as start_hand
    from .pen import Pen
    from .walks import run_walks

    enable_docker()
    new_doc("RGBA", "U8", SRGB, "hand")
    live.S = live.D.session
    wait(800)
    shot(live.WIN.qwindow(), "start.png")
    floating(340, 900)
    live.D.move(60, 60)
    wait(200)

    def script(h):
        run_walks(h)
        h.on_gui(lambda: (summarize(), finish()))

    live.HAND = Pen() if os.environ.get("OKH_PEN") else Hand()
    start_hand(live.HAND, script)


def start():
    try:
        live.WIN = K.activeWindow()
        live.D = get_docker() if live.WIN is not None else None
        if live.WIN is None or live.D is None:
            log("window or docker not ready yet")
            QTimer.singleShot(1000, start)
            return
        wait(500)
        live.WIN.qwindow().resize(1600, 1000)
        wait(300)
        if PHASE == "3":
            start_walks()
            return
        run_all()
        end()
        return  # back to Krita's own event loop: it quits (or the 20 s fallback forces it)
    except Exception:
        R["fatal"] = traceback.format_exc()
        log("FATAL", R["fatal"])
    finish()


log("harness imported; python", sys.version.split()[0], "phase", PHASE, "theme", THEME)


QTimer.singleShot(4000, start)


QTimer.singleShot(int(os.environ.get("OKH_WATCHDOG", "560")) * 1000, finish)  # watchdog: saves whatever exists
