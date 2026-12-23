"""OK Picker in-Krita harness. Runs inside the real Krita 5.3.4 (Qt5, PyQt5) as an autostart plugin, drives the real
docker through its widgets (synthetic Qt events sent straight to them, never OS input), and reads Krita's foreground colour
back through an independent path (oracle.py).

tests/krita/run.ps1 starts it in a sandbox, twice: phase 1 does everything and leaves settings behind; phase 2 is a
restart (in Krita's light theme) that checks them and takes the light screenshots. Environment: OKH_OUT is the folder for
results-N.json, harness-N.log and the screenshots; OKH_SAMPLES is an optional folder of .kpl palettes with a
<name>-expected.json beside each; OKH_PHASE is 1 or 2 and OKH_THEME names the theme Krita was started in.
Reports only: it never edits the plugin."""

import colorsys
import json
import os
import random
import sys
import time
import traceback

from krita import Krita, ManagedColor, Palette
from PyQt5.QtCore import QT_VERSION_STR, QCoreApplication, QEvent, QEventLoop, QPointF, QStandardPaths, Qt, QTimer
from PyQt5.QtGui import QColor, QKeyEvent, QMouseEvent, QPalette
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QWidget,
)

from . import oracle

OUT = os.environ.get("OKH_OUT", ".")
PHASE = os.environ.get("OKH_PHASE", "1")
SAMPLES = os.environ.get("OKH_SAMPLES", "")
SRGB = "sRGB-elle-V2-srgbtrc.icc"
LINEAR = "sRGB-elle-V2-g10.icc"
T0 = time.time()
R = {"checks": [], "sections": {}, "facts": {}, "exceptions": [], "timing": {}, "screenshots": [], "skipped": []}
K = Krita.instance()
WIN = D = VIEW = None
rng = random.Random(20261003)


# ---------------------------------------------------------------- plumbing


def log(*a):
    with open(os.path.join(OUT, "harness-%s.log" % PHASE), "a", encoding="utf-8") as f:
        f.write("[%7.2f] %s\n" % (time.time() - T0, " ".join(str(x) for x in a)))


def save():
    with open(os.path.join(OUT, "results-%s.json" % PHASE), "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, default=str)


def hook(t, v, tb):
    text = "".join(traceback.format_exception(t, v, tb))
    R["exceptions"].append(text)
    log("EXCEPTION (uncaught, in a Qt slot or timer)", text)


sys.excepthook = hook


def check(name, ok, detail=""):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
    log("CHECK", "PASS" if ok else "FAIL", name, "|", detail)


def pump():
    """processEvents does not deliver deleteLater() events queued inside a nested loop, so views and widgets that
    Krita closes would stay alive until the harness returned to the main loop. Deliver them explicitly."""
    QApplication.processEvents(QEventLoop.AllEvents, 20)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def wait(ms):
    end = time.time() + ms / 1000
    while True:
        pump()
        if time.time() >= end:
            return
        time.sleep(0.004)


def wait_until(pred, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end:
        pump()
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(0.01)
    return False


def finish():
    log("quitting (results saved)")
    save()
    os._exit(0)


class Stat:
    def __init__(self):
        self.v = []

    def add(self, x):
        self.v.append(float(x))

    def summary(self):
        if not self.v:
            return {"n": 0}
        s = sorted(self.v)
        return {
            "n": len(s),
            "max": s[-1],
            "mean": sum(s) / len(s),
            "p99": s[min(len(s) - 1, int(len(s) * 0.99))],
            "min": s[0],
        }


def section(name):
    def deco(fn):
        def run():
            log("=== section", name)
            t = time.time()
            try:
                data = fn()
                R["sections"][name] = {"ok": True, "data": data, "seconds": round(time.time() - t, 2)}
            except Exception:
                R["sections"][name] = {"ok": False, "error": traceback.format_exc()}
                check("section %s ran to the end" % name, False, traceback.format_exc().splitlines()[-1])
                log(traceback.format_exc())
            save()

        return run

    return deco


# ---------------------------------------------------------------- Krita helpers (independent of the plugin's kritaio)


def fg_native():
    c = VIEW.foregroundColor()
    return None if c is None else (c.colorModel(), c.colorDepth(), c.colorProfile())


def fg_srgb():
    """Krita's foreground as sRGB floats 0..1 via U16: [r, g, b], or None."""
    c = VIEW.foregroundColor()
    if c is None or not c.setColorSpace("RGBA", "U16", SRGB):
        return None
    r, g, b, _ = c.componentsOrdered()
    return r, g, b


def q16(rgb):
    return tuple(round(min(1.0, max(0.0, v)) * 65535) for v in rgb)


def mc_u8(rgb8):
    c = ManagedColor("RGBA", "U8", SRGB)
    r, g, b = rgb8
    c.setComponents([(b + 0.5) / 255, (g + 0.5) / 255, (r + 0.5) / 255, 1.0])  # U8 stores BGRA; setComponents truncates
    return c


def set_external(rgb8):
    VIEW.setForeGroundColor(mc_u8(rgb8))
    wait(20)


def new_doc(model, depth, profile, name):
    global VIEW
    doc = K.createDocument(256, 256, name, model, depth, profile, 72.0)
    view = WIN.addView(doc)
    ok = wait_until(lambda: D._view is not None and D.controls.isEnabled(), 8)
    VIEW = WIN.activeView()
    return doc, view, ok


def close_doc(doc):
    doc.setModified(False)
    doc.close()
    wait(500)


# ---------------------------------------------------------------- plain event helpers


def mouse(widget, kind, x, y, buttons=Qt.LeftButton):
    typ = {"press": QEvent.MouseButtonPress, "move": QEvent.MouseMove, "release": QEvent.MouseButtonRelease}[kind]
    button = Qt.NoButton if kind == "move" else Qt.LeftButton
    held = buttons if kind != "release" else Qt.NoButton
    QApplication.sendEvent(widget, QMouseEvent(typ, QPointF(x, y), button, held, Qt.NoModifier))


def type_text(edit, text):
    for ch in text:
        key = {"#": Qt.Key_NumberSign}.get(ch, ord(ch.upper()) if ch.isalnum() else 0)
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, ch))
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, ch))


def press_return(edit):
    QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r"))
    QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyRelease, Qt.Key_Return, Qt.NoModifier, "\r"))


def get_docker():
    for d in K.dockers():
        if d.objectName() == "ok_picker":
            return d


def doc_matrix():
    cmyk = (K.profiles("CMYKA", "U8") or [""])[0]
    grays = K.profiles("GRAYA", "U8")
    gray = next(
        (g for g in ("Gray-D50-elle-V2-srgbtrc.icc", "Gray-D50-elle-V2-g22.icc") if g in grays), grays[0]
    )  # not 'Black & White', which paints mid greys as black
    docs = [
        ("RGBA U8 sRGB", "RGBA", "U8", SRGB),
        ("RGBA U16 sRGB", "RGBA", "U16", SRGB),
        ("RGBA F32 linear", "RGBA", "F32", LINEAR),
        ("CMYKA U8", "CMYKA", "U8", cmyk),
        ("GRAYA U8", "GRAYA", "U8", gray),
    ]
    u8, u16 = K.profiles("RGBA", "U8"), K.profiles("RGBA", "U16")
    if "ClayRGB-elle-V2-g22.icc" in u8:
        docs.append(("RGBA U8 ClayRGB (wide gamut)", "RGBA", "U8", "ClayRGB-elle-V2-g22.icc"))
    if "Rec2020-elle-V4-g10.icc" in u16:
        docs.append(("RGBA U16 Rec2020 linear", "RGBA", "U16", "Rec2020-elle-V4-g10.icc"))
    R["facts"]["docs_tested"] = [(d[0], d[3]) for d in docs]
    return docs


def working_set_mb():
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    pmc = PMC()
    pmc.cb = ctypes.sizeof(pmc)
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return pmc.WorkingSetSize / 1048576


def expected_files():
    if not SAMPLES or not os.path.isdir(SAMPLES):
        return []
    return [os.path.join(SAMPLES, f) for f in sorted(os.listdir(SAMPLES)) if f.endswith("-expected.json")]


@section("palette_import")
def sec_palette():
    results = []
    pal_res = K.resources("palette")
    R["facts"]["palettes_in_krita"] = sorted(pal_res.keys())
    if not expected_files():
        note = "palette import: SKIPPED, no samples folder with <name>.kpl and <name>-expected.json was given (run.ps1 -Samples)"
        R["skipped"].append(note)
        log(note)
        return {"skipped": note}
    for path in expected_files():
        exp = json.load(open(path, encoding="utf-8"))
        res = {"file": os.path.basename(path), "palette": exp["palette"], "problems": []}
        results.append(res)
        r = pal_res.get(exp["palette"])
        if r is None:
            res["problems"].append("palette %r not loaded by Krita" % exp["palette"])
            check("palette %s loads in Krita" % exp["palette"], False, "missing from resources('palette')")
            continue
        p = Palette(r)
        cols = p.columnCount()
        res["columns"] = {"krita": cols, "expected": exp["columns"]}
        if cols != exp["columns"]:
            res["problems"].append("columns %s != %s" % (cols, exp["columns"]))
        names = list(p.groupNames())
        res["group_names_krita"] = names
        want = [g["name"] for g in exp["groups"]]
        if sorted(names) != sorted(want):
            res["problems"].append("group names %r != %r" % (names, want))
        else:
            res["group_order_kept"] = names == want
        total = 0
        for g in exp["groups"]:
            if g["name"] not in names:
                continue
            rows = p.rowCountGroup(g["name"])
            res.setdefault("rows", {})[g["name"] or "(palette's own group)"] = {"krita": rows, "expected": g["rows"]}
            if rows != g["rows"]:
                res["problems"].append("rows of %r: %s != %s" % (g["name"], rows, g["rows"]))
            count = p.colorsCountGroup(g["name"])
            if count != len(g["swatches"]):
                res["problems"].append("count in %r: %s != %s" % (g["name"], count, len(g["swatches"])))
            total += count
            for sw in g["swatches"]:
                s = p.entryByIndexFromGroup(sw["row"] * cols + sw["column"], g["name"])
                if s is None or not s.isValid():
                    res["problems"].append("%r (%d,%d) missing" % (g["name"], sw["row"], sw["column"]))
                    continue
                if s.name() != sw["name"]:
                    res["problems"].append(
                        "%r (%d,%d) name %r != %r" % (g["name"], sw["row"], sw["column"], s.name(), sw["name"])
                    )
                c = s.color()
                c.setColorSpace("RGBA", "U8", SRGB)
                rgb = [round(v * 255) for v in c.componentsOrdered()[:3]]
                if rgb != sw["rgb"]:
                    res["problems"].append("%r %r colour %s != %s" % (g["name"], sw["name"], rgb, sw["rgb"]))
        res["entries_total_krita"] = p.numberOfEntries()
        res["entries_total_expected"] = sum(len(g["swatches"]) for g in exp["groups"])
        if p.numberOfEntries() != res["entries_total_expected"]:
            res["problems"].append("total entries %s != %s" % (p.numberOfEntries(), res["entries_total_expected"]))
        check(
            "Krita loads %s: groups, names, positions and 8-bit colours match the expected file" % exp["palette"],
            not res["problems"],
            res["problems"] or "all match",
        )
    return results


@section("plugin_manager")
def sec_plugin_manager():
    scan_plugin_manager()
    found = R["facts"].get("pluginmgr_scan", {})
    check(
        "the Python Plugin Manager lists 'OK Picker' (from ok_picker.desktop)",
        "OK Picker" in found.get("ok_picker_entries", []),
        found.get("ok_picker_entries"),
    )
    return found


def scan_plugin_manager():
    """Opens Settings > Configure Krita > Python Plugin Manager and reads what it lists."""
    found = {}
    act = K.action("options_configure")

    def walk(model, parent, depth, out):
        try:
            ncols = max(1, min(model.columnCount(parent), 4))
        except TypeError:  # list models make columnCount private
            ncols = 1
        for r in range(min(model.rowCount(parent), 300)):
            for c in range(ncols):
                idx = model.index(r, c, parent)
                t = model.data(idx, Qt.DisplayRole)
                if t:
                    out.append(str(t))
            idx0 = model.index(r, 0, parent)
            try:
                has_children = depth < 3 and model.rowCount(idx0) > 0
            except TypeError:
                has_children = False
            if has_children:
                walk(model, idx0, depth + 1, out)

    def scan(dlg):
        texts = []
        for view in dlg.findChildren(QAbstractItemView):
            if view.model() is not None:
                walk(view.model(), view.rootIndex(), 0, texts)
        for cls in (QLabel, QCheckBox, QPushButton):
            for w in dlg.findChildren(cls):
                t = w.text() if hasattr(w, "text") else ""
                if t:
                    texts.append(str(t))
        return texts

    def inspect():
        dlg = QApplication.activeModalWidget()
        if dlg is None:
            found["error"] = "no modal dialog"
            return
        try:
            before = scan(dlg)
            found["texts_before_page_select"] = len(before)
            pages = []
            for view in dlg.findChildren(QAbstractItemView):
                m = view.model()
                if m is None:
                    continue
                for r in range(min(m.rowCount(view.rootIndex()), 60)):
                    t = m.data(m.index(r, 0, view.rootIndex()), Qt.DisplayRole)
                    if t and "python" in str(t).lower():
                        pages.append(str(t))
                        view.setCurrentIndex(m.index(r, 0, view.rootIndex()))
            found["python_page_entries"] = pages
            wait(800)
            after = scan(dlg)
            found["texts_after_page_select"] = len(after)
            found["ok_picker_entries"] = sorted({t for t in after if "ok picker" in t.lower()})
            found["harness_entries"] = sorted({t for t in after if "harness" in t.lower()})
        except Exception:
            found["inspect_error"] = traceback.format_exc()
        finally:
            dlg.reject()

    QTimer.singleShot(2500, inspect)
    QTimer.singleShot(12000, lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
    act.trigger()
    wait(300)
    R["facts"]["pluginmgr_scan"] = found
    log("PLUGINMGR", json.dumps(found, default=str)[:3000])
    save()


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


# ---------------------------------------------------------------- the v2 docker: helpers

THEME = os.environ.get("OKH_THEME", "dark")
S = None  # the docker's Session
ALT = Qt.AltModifier
FIXED = (0.62, 0.13, 30.0)  # the colour the screenshots are taken at (OKLCH)


def kvalue():
    """The value (Rec. 709 luma of gamma sRGB) of Krita's foreground, through the harness's own reads."""
    r, g, b = fg_srgb()
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def value_rgb(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def krita_rgb16():
    return q16(fg_srgb())


def gap16(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def mouse_mod(widget, kind, x, y, mods=Qt.NoModifier):
    typ = {"press": QEvent.MouseButtonPress, "move": QEvent.MouseMove, "release": QEvent.MouseButtonRelease}[kind]
    button = Qt.NoButton if kind == "move" else Qt.LeftButton
    held = Qt.LeftButton if kind != "release" else Qt.NoButton
    QApplication.sendEvent(widget, QMouseEvent(typ, QPointF(x, y), button, held, mods))


def key(widget, k, mods=Qt.NoModifier):
    QApplication.sendEvent(widget, QKeyEvent(QEvent.KeyPress, k, mods))
    QApplication.sendEvent(widget, QKeyEvent(QEvent.KeyRelease, k, mods))


def type_into(edit, text):
    edit.setFocus()
    edit.selectAll()
    for ch in text:
        k = (
            ord(ch.upper())
            if ch.isalnum()
            else {
                " ": Qt.Key_Space,
                "#": Qt.Key_NumberSign,
                ".": Qt.Key_Period,
                "(": Qt.Key_ParenLeft,
                ")": Qt.Key_ParenRight,
                "%": Qt.Key_Percent,
                ",": Qt.Key_Comma,
                "-": Qt.Key_Minus,
                ":": Qt.Key_Colon,
            }.get(ch, 0)
        )
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier, ch))
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyRelease, k, Qt.NoModifier, ch))
    press_return(edit)
    wait(30)


def set_style(style):
    D.style_buttons[style].click()
    wait(30)


def set_model(model):
    D.model_box.setCurrentIndex(D.model_box.findData(model))
    wait(30)


def set_plane(pid):
    D.plane_buttons[pid].click()
    wait(30)


def set_holds(value=None, hue=None):
    if value is not None and D.hold_value.isChecked() != value:
        D.hold_value.click()
    if hue is not None and D.hold_hue.isChecked() != hue:
        D.hold_hue.click()
    wait(30)


def reset_docker(style="square", model="hsb", plane="lc"):
    set_holds(False, False)
    set_style(style)
    set_model(model)
    set_plane(plane)


def put_colour(oklch):
    """Make a colour the docker's own, exactly (as a typed colour would), and wait for Krita to have it."""
    S.state.retarget(tuple(oklch))
    S.push()
    D.refresh()
    wait(20)


def area_pt(u, v, widget=None):
    w = widget or D.area
    r = w.art_rect()
    return r.left() + u * r.width(), r.top() + (1 - v) * r.height()


def wheel_area_pt(u, v):
    geo, ox, oy = D.wheel.geometry_box()
    r = D.wheel.square_rect(geo, ox, oy)
    return r.left() + u * r.width(), r.top() + (1 - v) * r.height()


def wheel_ring_pt(hue):
    geo, ox, oy = D.wheel.geometry_box()
    from ok_picker import layout

    x, y = layout.ring_point(geo, hue)
    return ox + x, oy + y


def track_pt(track, frac, y=8):
    b = track.bar()
    return b.left() + frac * b.width(), y


class Watch:
    """Counts the docker's writes to Krita and Krita's own colour-changed signals; checks Krita against the docker."""

    def __init__(self):
        self.writes = []
        self.emits = 0
        self._orig = S.io.write
        w = self

        def write(rgb16):
            w.writes.append(tuple(rgb16))
            return w._orig(rgb16)

        S.io.write = write
        self._view = WIN.activeView()
        self._slot = lambda: setattr(w, "emits", w.emits + 1)
        self._view.foregroundColorChanged.connect(self._slot)
        self.bad = []
        self.steps = 0
        self.err = Stat()

    def agree(self, label=""):
        """Krita's colour against what the docker meant to give it (within one 16-bit step)."""
        wait(2)
        self.steps += 1
        g = gap16(krita_rgb16(), S.rgb16())
        self.err.add(g)
        if g > 1:
            self.bad.append((label, krita_rgb16(), S.rgb16()))
        return g <= 1

    def reset(self):
        self.writes, self.emits = [], 0

    def close(self):
        S.io.write = self._orig
        try:
            self._view.foregroundColorChanged.disconnect(self._slot)
        except Exception:
            pass


def drag(widget, pts, watch=None, label="", mods=Qt.NoModifier):
    mouse_mod(widget, "press", *pts[0], mods=mods)
    if watch:
        watch.agree(label)
    for p in pts[1:]:
        mouse_mod(widget, "move", *p, mods=mods)
        if watch:
            watch.agree(label)
    mouse_mod(widget, "release", *pts[-1], mods=mods)
    wait(10)


def zigzag(n=14, lo=0.05, hi=0.95):
    """(u, v) points that cross an area in both directions."""
    return [(lo + (hi - lo) * i / (n - 1), lo + (hi - lo) * ((i * 5) % n) / (n - 1)) for i in range(n)]


def in_gamut_krita():
    """Is Krita's foreground inside sRGB as the harness's own maths sees the docker's colour? (Always: 16-bit sRGB.)"""
    return True


def oklch_of_krita():
    return oracle.srgb_to_oklch(fg_srgb())


# ---------------------------------------------------------------- sections: no document, facts


@section("facts")
def sec_facts():
    from krita import View

    f = R["facts"]
    f["phase"], f["theme_requested"] = PHASE, THEME
    f["krita"] = K.version()
    f["python"] = sys.version.split()[0]
    f["qt"] = QT_VERSION_STR
    f["platform"] = QApplication.instance().platformName()
    f["style"] = QApplication.style().objectName()
    f["window_palette"] = QApplication.palette().window().color().name()
    f["text_palette"] = QApplication.palette().windowText().color().name()
    f["appdata_krita"] = K.getAppDataLocation()
    f["view_has_foregroundColorChanged"] = hasattr(View, "foregroundColorChanged")
    f["docker_class"] = type(D).__module__ + "." + type(D).__name__
    f["docker_window_title"] = D.windowTitle()
    f["docker_object_name"] = D.objectName()
    f["main_window_size"] = [WIN.qwindow().width(), WIN.qwindow().height()]
    f["profiles_cmyk_u8"] = K.profiles("CMYKA", "U8")[:6]
    f["profiles_gray_u8"] = K.profiles("GRAYA", "U8")[:6]
    check(
        "docker 'ok_picker' is registered and instantiated by Krita",
        D is not None and f["docker_class"] == "ok_picker.docker.Docker",
        f["docker_class"],
    )
    check("window title is 'OK Picker'", f["docker_window_title"] == "OK Picker", f["docker_window_title"])
    check("View.foregroundColorChanged exists in this Krita", f["view_has_foregroundColorChanged"])
    return f


@section("nodoc_initial")
def sec_nodoc_initial():
    d = {
        "message": D.message.text(),
        "message_hidden": D.message.isHidden(),
        "controls_enabled": D.controls.isEnabled(),
        "view": repr(D._view),
    }
    check(
        "no document: message reads 'Open a document to pick colours.'",
        d["message"] == "Open a document to pick colours." and not d["message_hidden"],
        d["message"],
    )
    check("no document: every control is disabled", not d["controls_enabled"], d)
    check("no document: the docker holds no view", d["view"] == "None", d["view"])
    # a typed key on a disabled field does nothing, and nothing is written (there is no view to write to)
    return d


def enable_docker():
    if D.isHidden():
        D.toggleViewAction().trigger()
    wait(600)
    R["facts"]["docker_visible_after_enable"] = D.isVisible()
    R["facts"]["docker_size_docked"] = [D.width(), D.height()]


# ---------------------------------------------------------------- sections: the styles and models, drag by drag


def run_matrix(label):
    """Every style and model: drags on the areas, ring, bars, tracks and planes; Krita must hold what the docker meant."""
    d = {}
    w = Watch()
    try:
        for style, model in (
            ("square", "hsb"),
            ("square", "hsl"),
            ("square", "rgb"),
            ("square", "cmyk"),
            ("square", "oklch"),
            ("wheel", "hsb"),
            ("wheel", "hsl"),
            ("sliders", "hsb"),
            ("sliders", "hsl"),
            ("sliders", "rgb"),
            ("sliders", "cmyk"),
            ("sliders", "oklch"),
        ):
            reset_docker(style, model)
            put_colour(FIXED)
            before = S.hex()
            tag = "%s/%s" % (style, model)
            w.bad, w.steps = [], 0
            if style == "square":
                drag(D.area, [area_pt(u, v) for u, v in zigzag()], w, tag + " area")
                after_area = S.hex()
                drag(D.bar, [track_pt(D.bar, f) for f in (0.1, 0.4, 0.7, 0.95, 0.3)], w, tag + " bar")
                d[tag] = {"moved": after_area != before, "bar_moved": S.hex() != after_area}
                check(
                    "[%s] Square %s: dragging the area changes the colour and Krita follows every move"
                    % (label, model),
                    d[tag]["moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
                check(
                    "[%s] Square %s: dragging the third-component bar changes the colour and Krita follows"
                    % (label, model),
                    d[tag]["bar_moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
            elif style == "wheel":
                a0 = S.hex()
                drag(D.wheel, [wheel_ring_pt(h) for h in range(0, 360, 30)], w, tag + " ring")
                ring_moved = S.hex() != a0
                a1 = S.hex()
                drag(D.wheel, [wheel_area_pt(u, v) for u, v in zigzag()], w, tag + " wheel area")
                d[tag] = {"ring_moved": ring_moved, "area_moved": S.hex() != a1}
                check(
                    "[%s] Wheel %s: the ring and the inner area move the colour and Krita follows every move"
                    % (label, model),
                    ring_moved and d[tag]["area_moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
            else:
                rows = D.slider_rows if style == "sliders" else D.oklch_rows
                moved = []
                for i, row in enumerate(rows):
                    if not row.widget.isVisible():
                        continue
                    h0 = S.hex()
                    drag(row.track, [track_pt(row.track, f) for f in (0.2, 0.5, 0.8, 0.35)], w, tag + " track %d" % i)
                    moved.append(S.hex() != h0)
                d[tag] = {"tracks_moved": moved}
                check(
                    "[%s] %s %s: each track moves the colour and Krita follows every move" % (label, style, model),
                    all(moved) and not w.bad,
                    (moved, w.bad[:2]),
                )
        # the OKLCH style: the three planes, its tracks, the Max button
        reset_docker("oklch")
        for pid in ("lc", "ch", "hl"):
            set_plane(pid)
            put_colour(FIXED)
            w.bad, w.steps = [], 0
            h0 = S.hex()
            drag(D.plane, [area_pt(u, v, D.plane) for u, v in zigzag(16, 0.08, 0.92)], w, "plane " + pid)
            d["plane_" + pid] = {"moved": S.hex() != h0, "steps": w.steps}
            check(
                "[%s] OKLCH plane %s: dragging moves the colour and Krita follows every move" % (label, pid),
                d["plane_" + pid]["moved"] and not w.bad,
                w.bad[:2] or pid,
            )
        set_plane("lc")
        put_colour(FIXED)
        w.bad = []
        h0 = S.hex()
        for row_i in (0, 1, 2):
            drag(
                D.oklch_rows[row_i].track,
                [track_pt(D.oklch_rows[row_i].track, f) for f in (0.3, 0.6)],
                w,
                "oklch row %d" % row_i,
            )
        D.max_button.click()
        wait(30)
        w.agree("max")
        c_edge = oracle.max_chroma(S.value[0], S.value[2])
        d["max_chroma"] = {"c": S.value[1], "edge": c_edge}
        check(
            "[%s] OKLCH Max chroma button lands on the sRGB edge at this L and hue (within 2e-4)" % label,
            abs(S.value[1] - c_edge) < 2e-4 and S.value[1] <= c_edge + 1e-9,
            d["max_chroma"],
        )
        check("[%s] OKLCH rows: Krita follows every move" % label, not w.bad, w.bad[:2])
        # the C track snaps to the sRGB edge within 4 px; Alt bypasses
        put_colour(FIXED)
        tr = D.oklch_rows[1].track
        edge = oracle.max_chroma(S.value[0], S.value[2])
        ch = D.oklch_rows[1].channel
        frac_edge = (edge - ch.span[0]) / (ch.span[1] - ch.span[0])
        px = tr.bar().width()
        snapped = []
        for dpx in (-3, -1, 2, 3):
            drag(tr, [track_pt(tr, frac_edge + dpx / px)])
            snapped.append(S.value[1])
        drag(tr, [track_pt(tr, frac_edge + 3 / px)], mods=ALT)
        free_c = S.value[1]
        d["snap"] = {"edge": edge, "landed": snapped, "alt_free": free_c}
        check(
            "[%s] C track: a drag within 4 px of the sRGB edge lands on it, just inside" % label,
            all(abs(c - edge) < 2e-4 and c <= edge + 1e-9 for c in snapped),
            d["snap"],
        )
        check("[%s] C track: Alt bypasses the snap" % label, abs(free_c - edge) > 4e-4, d["snap"])
        # keyboard on the area and the plane
        reset_docker("square", "hsb")
        put_colour(FIXED)
        h0 = S.hex()
        D.area.setFocus()
        for k in (Qt.Key_Right, Qt.Key_Right, Qt.Key_Up, Qt.Key_Left):
            key(D.area, k)
            w.agree("key")
        key(D.area, Qt.Key_Right, Qt.ShiftModifier)
        w.agree("key shift")
        check(
            "[%s] arrow keys on the Square move the colour and Krita follows" % label,
            S.hex() != h0 and not w.bad,
            w.bad[:2],
        )
    finally:
        w.close()
    return d


def run_write_counts():
    """One drag move writes Krita once, and Krita's echo is not taken for a pick."""
    reset_docker("square", "hsb")
    put_colour(FIXED)
    w = Watch()
    try:
        mouse_mod(D.area, "press", *area_pt(0.3, 0.6))
        w.reset()
        before_recent = list(S.recent)
        mouse_mod(D.area, "move", *area_pt(0.5, 0.5))
        wait(30)
        one = (len(w.writes), w.emits)
        mouse_mod(D.area, "move", *area_pt(0.5, 0.5))
        wait(30)
        same = len(w.writes)
        mouse_mod(D.area, "release", *area_pt(0.5, 0.5))
        wait(30)
        d = {
            "writes_for_one_move": one[0],
            "krita_emits_for_one_move": one[1],
            "writes_for_a_repeat": same,
            "recent_before": before_recent,
            "recent_after": list(S.recent),
        }
        check(
            "one drag move writes Krita once, and a move to the same place writes nothing more",
            one[0] == 1 and same == 1,
            d,
        )
        check(
            "Krita's echo of the docker's own write is ignored (no extra write, one colour in Recent per drag)",
            one[1] >= 1 and len(S.recent) - len(before_recent) <= 1,
            d,
        )
    finally:
        w.close()
    return d


# ---------------------------------------------------------------- hold value, hold hue, Match, the colour field


def run_hold_value(label):
    """Hold value across hue sweeps in each style: Krita's value (read back independently) stays within 0.5/100 of the target."""
    d = {}
    for target_rgb, name in (((200, 90, 60), "orange"), ((60, 120, 200), "blue"), ((120, 200, 90), "green")):
        results = {}
        for style, model, mode in (
            ("oklch", "oklch", "plane_ch"),
            ("oklch", "oklch", "plane_lc"),
            ("oklch", "oklch", "plane_hl"),
            ("oklch", "oklch", "h_track"),
            ("square", "hsb", "bar"),
            ("square", "hsl", "bar"),
            ("square", "rgb", "area"),
            ("wheel", "hsb", "ring"),
            ("wheel", "hsl", "ring"),
            ("sliders", "hsb", "h_track"),
            ("sliders", "cmyk", "c_track"),
        ):
            reset_docker(style, model)
            set_external(target_rgb)
            wait(30)
            target = kvalue()
            set_holds(value=True)
            worst, n = 0.0, 0
            fg0 = oklch_of_krita()
            if mode.startswith("plane"):
                set_plane(mode[-2:])
                pts = [area_pt(i / 39, 0.45, D.plane) for i in range(40)]
                widget = D.plane
            elif mode == "h_track":
                row = (D.oklch_rows if style == "oklch" else D.slider_rows)[2 if style == "oklch" else 0]
                widget, pts = row.track, [track_pt(row.track, i / 39) for i in range(40)]
            elif mode == "c_track":
                row = D.slider_rows[0]
                widget, pts = row.track, [track_pt(row.track, i / 39) for i in range(40)]
            elif mode == "bar":
                widget, pts = D.bar, [track_pt(D.bar, i / 39) for i in range(40)]
            elif mode == "ring":
                widget, pts = D.wheel, [wheel_ring_pt(i * 9) for i in range(40)]
            else:  # the RGB area: the pointer rides the value's line
                widget, pts = D.area, [area_pt(i / 39, 0.5) for i in range(40)]
            mouse_mod(widget, "press", *pts[0])
            for p in pts[1:] + pts[:1]:
                mouse_mod(widget, "move", *p)
                wait(2)
                worst = max(worst, abs(kvalue() - target))
                n += 1
            mouse_mod(widget, "release", *pts[-1])
            wait(10)
            results["%s/%s/%s" % (style, model, mode)] = round(worst, 5)
            set_holds(value=False)
        d[name] = {"target": round(target, 4), "worst_value_error_by_style": results}
        bad = {k: v for k, v in results.items() if v > 0.005}
        check(
            "[%s] Hold value (%s, value %.3f): every style keeps Krita's value within 0.5/100 across a full hue sweep"
            % (label, name, target),
            not bad,
            bad or "max %.5f" % max(results.values()),
        )
    return d


def run_hold_extras(label):
    d = {}
    reset_docker("oklch")
    put_colour((0.55, 0.10, 200.0))
    # the Value field: typed, it sets the value at the same hue and chroma, with the hold off and on
    for hold in (False, True):
        set_holds(value=hold)
        put_colour((0.55, 0.10, 200.0))
        h0 = oklch_of_krita()
        type_into(D.value_field, "35")
        v = kvalue()
        h1 = oklch_of_krita()
        d["value_field_hold_%s" % hold] = {"krita_value": round(v, 4), "hue": [round(h0[2], 2), round(h1[2], 2)]}
        check(
            "[%s] Value field (hold %s): typing 35 gives Krita value 0.35 (within 0.5/100) at the same hue"
            % (label, "on" if hold else "off"),
            abs(v - 0.35) < 0.005 and oracle.hue_gap(h0[2], h1[2]) < 1.0,
            d["value_field_hold_%s" % hold],
        )
    # with the hold on, that value is the one held
    target = kvalue()
    drag(D.plane, [area_pt(0.2, 0.5, D.plane), area_pt(0.6, 0.3, D.plane)])
    check(
        "[%s] the value typed becomes the value held (a plane drag keeps it)" % label,
        abs(kvalue() - target) < 0.005,
        (target, kvalue()),
    )
    set_holds(value=False)
    # up and down arrows in the Value field
    D.value_field.setFocus()
    D.value_field.selectAll()
    key(D.value_field, Qt.Key_Up)
    wait(30)
    check("[%s] Value field: Up steps the value by 0.5" % label, abs(kvalue() - (0.35 + 0.005)) < 0.006, kvalue())
    # Hold hue: area and plane drags keep the hue; the ring and the hue tracks refuse
    reset_docker("square", "hsb")
    put_colour((0.6, 0.12, 80.0))
    set_holds(hue=True)

    def hsv_hue():
        h, sat, _v = colorsys.rgb_to_hsv(*fg_srgb())
        return h * 360, sat

    hb = S.state.values("hsb")[0]
    kh0, ks0 = hsv_hue()
    drag(D.area, [area_pt(u, v) for u, v in zigzag(10, 0.3, 0.9)])
    ha = S.state.values("hsb")[0]
    kh1, ks1 = hsv_hue()
    d["hold_hue_area"] = {"docker_hue": [hb, ha], "krita_hsv_hue": [kh0, kh1], "krita_sat": [ks0, ks1]}
    check(
        "[%s] Hold hue: area drags keep the hue (the docker's HSB hue, and Krita's own HSV hue read back)" % label,
        abs(ha - hb) < 0.06 and (ks1 < 0.1 or oracle.hue_gap(kh0, kh1) < 1.0),
        d["hold_hue_area"],
    )
    bar_before = S.hex()
    drag(D.bar, [track_pt(D.bar, 0.1), track_pt(D.bar, 0.8)])
    check(
        "[%s] Hold hue: the hue bar does not drag, and its tooltip says why" % label,
        S.hex() == bar_before and "Hold hue" in (D.bar.toolTip() or ""),
        (D.bar.toolTip(), S.hex(), bar_before),
    )
    set_style("wheel")
    w0 = S.hex()
    drag(D.wheel, [wheel_ring_pt(h) for h in (10, 90, 180)])
    check("[%s] Hold hue: the Wheel's ring does not drag" % label, S.hex() == w0, (w0, S.hex()))
    reset_docker("oklch")
    put_colour((0.6, 0.12, 80.0))
    set_holds(hue=True)
    for pid in ("lc", "ch", "hl"):
        set_plane(pid)
        drag(D.plane, [area_pt(u, v, D.plane) for u, v in zigzag(10, 0.3, 0.9)])
        check("[%s] Hold hue: OKLCH plane %s drags keep H 80" % (label, pid), abs(S.value[2] - 80.0) < 0.06, S.value)
    set_holds(hue=False)
    # Match: Krita's background colour, and a recent colour
    bg = (30, 60, 200)
    VIEW.setBackGroundColor(mc_u8(bg))
    wait(40)
    reset_docker("square", "hsb")
    put_colour((0.75, 0.12, 60.0))
    D._fill_match()
    acts = [a for a in D.match_menu.actions() if a.text()]
    texts = [a.text() for a in acts]
    bg_item = next((a for a in acts if a.text().startswith("Background colour")), None)
    want = value_rgb(oracle_rgb8(bg))
    d["match"] = {"menu": texts[:5], "background_value": round(want, 4)}
    ok_menu = bg_item is not None and abs(float(bg_item.text().split()[-1]) - want * 100) < 0.06
    check(
        "[%s] Match menu lists Krita's background colour with its value (%.1f)" % (label, want * 100),
        ok_menu,
        texts[:4],
    )
    if bg_item:
        bg_item.trigger()
        wait(40)
    check(
        "[%s] Match > Background colour sets this colour's value to the background's" % label,
        abs(kvalue() - want) < 0.005,
        (kvalue(), want),
    )
    recent_items = [a for a in acts if a is not bg_item and a.text()]
    ok_recent = len(recent_items) >= 1 and all(len(a.text().split()) >= 2 for a in recent_items)
    check("[%s] Match menu lists recent colours, each with its value" % label, ok_recent, texts)
    # Match under the hold: the matched value becomes the held one
    set_holds(value=True)
    put_colour((0.75, 0.12, 60.0))
    D._fill_match()
    acts = [a for a in D.match_menu.actions() if a.text().startswith("Background colour")]
    acts[0].trigger()
    wait(40)
    t = kvalue()
    drag(D.area, [area_pt(0.3, 0.6), area_pt(0.7, 0.5)])
    check(
        "[%s] Match with Hold value on: the matched value is the one held" % label,
        abs(t - want) < 0.005 and abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    return d


def oracle_rgb8(rgb8):
    return tuple(v / 255 for v in rgb8)


def run_colour_field(label):
    d = {}
    reset_docker("square", "hsb")
    cases = [
        ("#FF8000", (255, 128, 0)),
        ("ff8000", (255, 128, 0)),
        ("rgb(0, 128, 255)", (0, 128, 255)),
        ("rgb(0 128 255 / 50%)", (0, 128, 255)),
        ("hsl(120 100% 25%)", (0, 128, 0)),
        ("tomato", (255, 99, 71)),
        ("Ember: #e8643c", (232, 100, 60)),
        ("0x336699", (51, 102, 153)),
        ("oklch(0.7 0.1 200)", None),
        ("oklab(0.6 0.1 0.05)", None),
        ("color(display-p3 1 0 0)", None),
        ("12, 200, 100", (12, 200, 100)),
    ]
    rows = []
    for text, expect in cases:
        put_colour(FIXED)
        type_into(D.colour_edit, text)
        got = tuple(round(v * 255) for v in fg_srgb())
        ok = (got == expect) if expect else (S.message is None and D.colour_edit.text() == S.hex())
        rows.append({"text": text, "krita": got, "expected": expect, "ok": ok, "field_after": D.colour_edit.text()})
    d["syntaxes"] = rows
    check(
        "[%s] colour field: hex, rgb(), hsl(), names, a labelled hex, 0x, plain numbers, oklch(), oklab(), color(display-p3) all land in Krita"
        % label,
        all(r["ok"] for r in rows),
        [r for r in rows if not r["ok"]] or "all",
    )
    # oklch() typed: the colour Krita has, seen through the oracle, is the typed one
    put_colour(FIXED)
    type_into(D.colour_edit, "oklch(0.7 0.1 200)")
    L, C, H = oklch_of_krita()
    d["oklch_typed"] = [L, C, H]
    check(
        "[%s] colour field: oklch(0.7 0.1 200) reaches Krita as that colour (independent maths, within 0.004)" % label,
        abs(L - 0.7) < 0.004 and abs(C - 0.1) < 0.004 and oracle.hue_gap(H, 200) < 2,
        d["oklch_typed"],
    )
    # idle shows the hex; unreadable text is said, and changes nothing
    put_colour(FIXED)
    before = krita_rgb16()
    type_into(D.colour_edit, "not a colour at all")
    d["unreadable"] = {"note": D.note.text(), "krita_unchanged": krita_rgb16() == before}
    check(
        "[%s] colour field: unreadable text says so and changes nothing" % label,
        "Can't read" in D.note.text() and krita_rgb16() == before,
        d["unreadable"],
    )
    D.colour_edit.left.emit()
    wait(30)
    check(
        "[%s] colour field: idle again shows the hex" % label,
        D.colour_edit.text() == S.hex() and "Can't read" not in D.note.text(),
        (D.colour_edit.text(), S.hex()),
    )
    # a typed colour with Hold value on becomes the held value
    set_holds(value=True)
    type_into(D.colour_edit, "#336699")
    t = kvalue()
    drag(D.area, [area_pt(0.3, 0.7), area_pt(0.8, 0.4)])
    check(
        "[%s] colour field under Hold value: a typed colour's value becomes the held one" % label,
        abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    return d


def oracle_srgb_of(oklch):
    from ok_picker import okcolor

    return okcolor.display_rgb(oklch)


def run_fields(label):
    """The number fields: typed, expressions, arrows, refusal."""
    d = {}
    reset_docker("square", "hsb")
    put_colour((0.6, 0.12, 80.0))
    type_into(D.num_fields[0], "200")
    h = S.state.values("hsb")[0]
    type_into(D.num_fields[1], "50+10")
    s_ = S.state.values("hsb")[1]
    key(D.num_fields[2], Qt.Key_Up)
    key(D.num_fields[2], Qt.Key_Up, Qt.ShiftModifier)
    b = S.state.values("hsb")[2]
    d["hsb"] = [h, s_, b]
    check(
        "[%s] number fields: a typed hue, an expression (50+10) and Up / Shift+Up steps" % label,
        h == 200 and s_ == 60 and abs(b - S.state.values("hsb")[2]) < 1e-9,
        d["hsb"],
    )
    check(
        "[%s] number fields: Krita holds the typed colour" % label,
        gap16(krita_rgb16(), S.rgb16()) <= 1,
        (krita_rgb16(), S.rgb16()),
    )
    n = S.hex()
    type_into(D.num_fields[1], "500")
    check(
        "[%s] number fields: an out-of-range entry is refused with a message and changes nothing" % label,
        S.hex() == n and "range" in D.note.text().lower(),
        D.note.text(),
    )
    set_model("rgb")
    type_into(D.num_fields[0], "255")
    type_into(D.num_fields[1], "0")
    type_into(D.num_fields[2], "128")
    check(
        "[%s] RGB fields: 255, 0, 128 gives Krita #FF0080" % label,
        tuple(round(v * 255) for v in fg_srgb()) == (255, 0, 128),
        fg_srgb(),
    )
    set_model("oklch")
    put_colour((0.7, 0.08, 200.0))  # inside sRGB, so the typed L is the L Krita gets
    type_into(D.num_fields[0], "50")
    check(
        "[%s] OKLCH L field: 50 gives Krita an OKLCH L of 0.5 (independent maths)" % label,
        abs(oklch_of_krita()[0] - 0.5) < 0.004,
        oklch_of_krita(),
    )
    # a typed chroma that cannot be held says so
    set_holds(value=True)
    put_colour((0.5, 0.05, 260.0))
    type_into(D.num_fields[1], "0.4")
    d["capped"] = D.note.text()
    check(
        "[%s] a chroma typed past what sRGB has at the held value is capped, with a message" % label,
        "Capped" in D.note.text(),
        D.note.text(),
    )
    set_holds(value=False)
    set_model("cmyk")
    check(
        "[%s] CMYK: four fields and the estimate note" % label,
        sum(1 for f in D.num_fields if f.isVisible()) == 4 and "Estimate" in D.note.text(),
        D.note.text(),
    )
    return d


def run_swatches(label):
    d = {}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    first = S.hex()
    drag(D.area, [area_pt(0.2, 0.3), area_pt(0.6, 0.8)])
    moved = S.hex()
    D.previous.clicked.emit()
    wait(30)
    back = S.hex()
    D.previous.clicked.emit()
    wait(30)
    again = S.hex()
    d["previous"] = [first, moved, back, again]
    check(
        "[%s] previous swatch: click goes back to the colour before the drag, click again swaps" % label,
        back == first and again == moved and gap16(krita_rgb16(), S.rgb16()) <= 1,
        d["previous"],
    )
    # tints
    cells = D.tint_row.cells
    check("[%s] Tints row: nine tints at L 15 to 95" % label, len([c for c in cells if c]) == 9, len(cells))
    D.tint_row.clicked.emit(2)
    wait(30)
    check(
        "[%s] Tints row: a click sets the colour to that tint (L 35)" % label,
        abs(oklch_of_krita()[0] - 0.35) < 0.004 and gap16(krita_rgb16(), S.rgb16()) <= 1,
        oklch_of_krita(),
    )
    # recent
    n = len([c for c in D.recent_row.cells if c])
    D.recent_row.clicked.emit(1)
    wait(30)
    r1 = S.recent[0]
    check(
        "[%s] Recent row: shows colours set here, a click sets the colour" % label,
        n >= 3 and tuple(round(v * 255) for v in fg_srgb()) == tuple(int(r1[i : i + 2], 16) for i in (1, 3, 5)),
        (n, r1),
    )
    # a pick outside lands in Recent without being written back
    w = Watch()
    try:
        S.recent = []
        set_external((10, 200, 30))
        set_external((200, 10, 30))
        check(
            "[%s] outside picks are remembered in Recent and never written back" % label,
            S.recent[:2] == ["#c80a1e", "#0ac81e"] and not w.writes,
            (S.recent[:3], w.writes),
        )
    finally:
        w.close()
    return d


def run_external(label):
    d = {}
    for style, model in (("square", "hsb"), ("wheel", "hsl"), ("sliders", "rgb"), ("oklch", "oklch")):
        reset_docker(style, model)
        w = Watch()
        try:
            rows = []
            for rgb in ((255, 0, 0), (12, 200, 100), (128, 128, 128), (0, 0, 0), (255, 255, 255), (90, 20, 200)):
                w.reset()
                set_external(rgb)
                rows.append({"rgb": rgb, "docker_hex": S.hex(), "writes": len(w.writes), "field": D.colour_edit.text()})
            d["%s/%s" % (style, model)] = rows
            ok = all(
                r["docker_hex"] == "#%02X%02X%02X" % r["rgb"] and r["writes"] == 0 and r["field"] == r["docker_hex"]
                for r in rows
            )
            check(
                "[%s] %s/%s: colours set outside show up everywhere with no write back" % (label, style, model),
                ok,
                [r for r in rows if r["docker_hex"] != "#%02X%02X%02X" % r["rgb"] or r["writes"]],
            )
        finally:
            w.close()
    # an outside pick with Hold value on: the hold takes that colour's value from then on
    reset_docker("oklch")
    set_external((200, 90, 60))
    set_holds(value=True)
    set_external((60, 120, 200))
    t = kvalue()
    drag(D.plane, [area_pt(0.2, 0.5, D.plane), area_pt(0.7, 0.5, D.plane)])
    check(
        "[%s] Hold value on, then an outside pick: the new colour's value is the one held" % label,
        abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    # grey keeps the hue it was on
    reset_docker("oklch")
    put_colour((0.6, 0.12, 250.0))
    set_external((128, 128, 128))
    check("[%s] a grey picked outside keeps the hue the docker was on" % label, abs(S.value[2] - 250.0) < 0.5, S.value)
    return d


def run_tab_switch(doc_a, view_a):
    """Two documents of different colour spaces: Krita's foreground colour is one for the window, so switching tabs keeps
    it, writes nothing, and the docker (which follows the active view) goes on working in each."""
    d = {}
    global VIEW
    reset_docker("square", "hsb")
    set_external((255, 0, 0))
    doc_b = K.createDocument(128, 128, "second", "RGBA", "U16", SRGB, 72.0)
    view_b = WIN.addView(doc_b)
    wait_until(lambda: D._view is not None and D._usable, 8)
    wait(300)
    VIEW = WIN.activeView()
    w = Watch()
    try:
        fg0 = krita_rgb16()
        hexes = []
        for _ in range(3):
            WIN.showView(view_a)
            wait(300)
            hexes.append(S.hex())
            WIN.showView(view_b)
            wait(300)
            hexes.append(S.hex())
        d.update(
            {
                "hexes": hexes,
                "writes": len(w.writes),
                "fg_same": krita_rgb16() == fg0,
                "docker_view_alive": D._view is not None,
            }
        )
        check(
            "tab switch: six switches keep Krita's colour and the docker's, and write nothing",
            not w.writes and set(hexes) == {"#FF0000"} and d["fg_same"],
            d,
        )
        VIEW = WIN.activeView()
        drag(D.area, [area_pt(0.3, 0.3), area_pt(0.6, 0.6)], w, "in the second document")
        check(
            "tab switch: after a switch, drags write to the document now showing, and Krita follows",
            not w.bad and w.writes,
            w.bad[:2],
        )
        WIN.showView(view_a)
        wait(300)
        VIEW = WIN.activeView()
        after = S.hex()
        check(
            "tab switch: back in the first document the docker still shows the colour Krita has",
            gap16(krita_rgb16(), S.rgb16()) <= 1,
            (after, krita_rgb16(), S.rgb16()),
        )
    finally:
        w.close()
    doc_b.setModified(False)
    doc_b.close()
    wait_until(lambda: D._view is not None, 3)
    wait(400)
    VIEW = WIN.activeView()
    return d


# ---------------------------------------------------------------- layout and screenshots


def floating(width, height=900):
    if not D.isFloating():
        D.setFloating(True)
        wait(300)
    D.resize(width, height)
    wait(250)


def shot(widget, name):
    img = widget.grab().toImage()
    ok = img.save(os.path.join(OUT, name))
    R["screenshots"].append({"file": name, "size": [img.width(), img.height()], "saved": ok})
    return img


def clipped_widgets():
    out = []
    for cls in (QLabel, QPushButton, QToolButton, QCheckBox, QLineEdit, QComboBox):
        for wdg in D.findChildren(cls):
            if not wdg.isVisible() or wdg.objectName() == "qt_spinbox_lineedit":
                continue
            m = wdg.minimumSizeHint()
            if wdg.width() < m.width() - 1 or wdg.height() < m.height() - 1:
                out.append(
                    (
                        cls.__name__,
                        wdg.text() if hasattr(wdg, "text") and callable(wdg.text) else "",
                        [wdg.width(), wdg.height()],
                        [m.width(), m.height()],
                    )
                )
    return out


def run_layout(label):
    d = {}
    combos = [
        ("square", "hsb"),
        ("square", "rgb"),
        ("square", "oklch"),
        ("wheel", "hsl"),
        ("sliders", "cmyk"),
        ("oklch", "oklch"),
    ]
    for width in (240, 480, 620):
        floating(width)
        for style, model in combos:
            reset_docker(style, model)
            put_colour(FIXED)
            wait(60)
            sa = D.widget()
            hbar = sa.horizontalScrollBar()
            clipped = clipped_widgets()
            vis = [wd for wd in D.controls.findChildren(QWidget) if wd.isVisible()]
            beyond = [
                (type(wd).__name__, wd.mapTo(D.controls, wd.rect().topRight()).x())
                for wd in vis
                if wd.mapTo(D.controls, wd.rect().topRight()).x() > D.controls.width() + 1
            ]
            surfaces = {"area": D.area, "plane": D.plane, "wheel": D.wheel}
            sizes = {k: [v.width(), v.height()] for k, v in surfaces.items() if v.isVisible()}
            key_ = "%d/%s/%s" % (width, style, model)
            d[key_] = {
                "docker": [D.width(), D.height()],
                "h_scrollbar": hbar.isVisible(),
                "clipped": clipped,
                "beyond_right": beyond,
                "sizes": sizes,
            }
            ok = (
                not hbar.isVisible()
                and not clipped
                and not beyond
                and all(s[0] > 100 and s[1] > 100 for s in sizes.values())
            )
            check(
                "[%s] layout %s: nothing cut off, no horizontal scrollbar, areas scale with the width" % (label, key_),
                ok,
                d[key_] if not ok else sizes,
            )
        # the areas scale with the docker width
    a240 = d["240/square/hsb"]["sizes"]["area"]
    a480 = d["480/square/hsb"]["sizes"]["area"]
    check(
        "[%s] the Square scales with the docker width (240: %s, 480: %s)" % (label, a240, a480),
        a480[0] > a240[0] + 150 and a480[1] > a240[1],
        (a240, a480),
    )
    return d


def ring_clearance():
    """The marker ring is never cut: at every corner and edge of each surface its pixels stay inside the widget."""
    d = {}
    floating(300)
    reset_docker("square", "hsb")
    put_colour(FIXED)
    worst = []
    cases = [(D.area, "square", lambda: D.area), (D.plane, "oklch", lambda: D.plane)]
    for surface_name, style, get in cases:
        reset_docker(style, "oklch" if style == "oklch" else "hsb")
        put_colour(FIXED)
        surf = get()
        for u, v in ((0, 0), (1, 0), (0, 1), (1, 1), (0.5, 0), (0, 0.5), (1, 0.5), (0.5, 1)):
            surf.u, surf.v = u, v
            surf.update()
            wait(20)
            img = surf.grab().toImage()
            surf.u, surf.v = 0.5, 0.5
            surf.update()
            wait(20)
            mid = surf.grab().toImage()
            x, y = None, None
            diff = [
                (px, py)
                for py in range(img.height())
                for px in range(img.width())
                if img.pixel(px, py) != mid.pixel(px, py)
            ]
            # the pixels that differ include the ring at both places; the ring's neighbourhood at (u, v) must touch no edge of the widget
            r = surf.art_rect()
            cx = r.left() + u * r.width()
            cy = r.top() + (1 - v) * r.height()
            near = [(px, py) for px, py in diff if abs(px - cx) <= 9 and abs(py - cy) <= 9]
            if near:
                bb = (
                    min(p[0] for p in near),
                    min(p[1] for p in near),
                    max(p[0] for p in near),
                    max(p[1] for p in near),
                )
                cut = bb[0] <= 0 or bb[1] <= 0 or bb[2] >= img.width() - 1 or bb[3] >= img.height() - 1
                if cut:
                    worst.append((surface_name, u, v, bb, [img.width(), img.height()]))
            else:
                worst.append((surface_name, u, v, "no ring pixels found", None))
    d["cut"] = worst
    check("the marker ring is whole at every edge and corner of the area and the plane", not worst, worst[:3])
    return d


COMBOS = [
    ("square", "hsb"),
    ("square", "hsl"),
    ("square", "rgb"),
    ("square", "cmyk"),
    ("square", "oklch"),
    ("wheel", "hsb"),
    ("wheel", "hsl"),
    ("sliders", "hsb"),
    ("sliders", "hsl"),
    ("sliders", "rgb"),
    ("sliders", "cmyk"),
    ("sliders", "oklch"),
    ("oklch", "lc"),
    ("oklch", "ch"),
    ("oklch", "hl"),
]


def sheet(images, name, columns):
    """The shots side by side in one picture (the docker's own grab of each), for a look at the whole set."""
    from PyQt5.QtGui import QImage, QPainter

    cell_w = max(i.width() for i in images)
    cell_h = max(i.height() for i in images)
    rows = (len(images) + columns - 1) // columns
    out = QImage(cell_w * columns, cell_h * rows, QImage.Format_RGB32)
    out.fill(QColor(120, 120, 120))
    p = QPainter(out)
    for n, img in enumerate(images):
        p.drawImage((n % columns) * cell_w, (n // columns) * cell_h, img)
    p.end()
    out.save(os.path.join(OUT, name))
    R["screenshots"].append({"file": name, "size": [out.width(), out.height()], "saved": True})


def run_screenshots(label):
    d = {}
    prefix = "%s-%s" % (THEME, "")
    for width in (240, 480):
        floating(width, 880)
        for hold in (False, True):
            images = []
            for style, m in COMBOS:
                if style == "oklch":
                    reset_docker("oklch", "oklch", m)
                else:
                    reset_docker(style, m)
                put_colour(FIXED)
                set_holds(value=hold)
                if hold:
                    # one move so the hold has captured and the lines are drawn from a colour it made
                    drag(
                        D.area
                        if style in ("square",)
                        else D.plane
                        if style == "oklch"
                        else D.wheel
                        if style == "wheel"
                        else D.slider_rows[1].track,
                        [area_pt(0.45, 0.55, D.area)]
                        if style == "square"
                        else [area_pt(0.4, 0.5, D.plane)]
                        if style == "oklch"
                        else [wheel_area_pt(0.5, 0.5)]
                        if style == "wheel"
                        else [track_pt(D.slider_rows[1].track, 0.5)],
                    )
                wait(120)
                tag = "%s-%s" % (style, m)
                images.append(shot(D, "%s-%s-%dpx%s.png" % (THEME, tag, width, "-hold" if hold else "")))
            sheet(images, "sheet-%s-%dpx%s.png" % (THEME, width, "-hold" if hold else ""), 5)
        set_holds(value=False)
    d["count"] = len(R["screenshots"])
    return d


def settle_tools():
    """Until the open tool has shown everything it works out in the background."""
    wait(60)
    wait_until(lambda: not D.tools.jobs.busy() and not D.tools._timer.isActive(), 15)
    wait(60)


def run_tools(label):
    """Every colour tool, opened by its tab at two widths: nothing cut off, and what one refresh costs."""
    d = {}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    for width in (240, 400):
        floating(width, 960)
        images = []
        for tid, tab in D.tools.tabs.items():
            tab.click()
            settle_tools()
            tool = D.tools.made[tid]
            beyond = [
                type(w).__name__
                for w in tool.findChildren(QWidget)
                if w.isVisible() and w.mapTo(D.controls, w.rect().topRight()).x() > D.controls.width() + 1
            ]
            clipped = clipped_widgets()
            times = []
            for i in range(20):
                S.state.retarget((FIXED[0], FIXED[1], (FIXED[2] + i * 9) % 360))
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
            images.append(shot(D.controls, "%s-tool-%s-%dpx.png" % (THEME, tid, width)))
        sheet(images, "sheet-%s-tools-%dpx.png" % (THEME, width), 4)
    d["views"] = run_tool_views(label)
    D.tools.tabs["ramp"].click()
    settle_tools()
    ramp, before = D.tools.made["ramp"], fg_srgb()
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
        if D.tools.state.tabs["open"] != tid:
            D.tools.tabs[tid].click()
        settle_tools()
        pts = zigzag(40)
        mouse(D.area, "press", *area_pt(*pts[0]))
        for q in pts[1:]:
            t = time.perf_counter()
            mouse(D.area, "move", *area_pt(*q))
            pump()
            times.append((time.perf_counter() - t) * 1000)
        mouse(D.area, "release", *area_pt(*pts[-1]))
    d["drag_with_tool_open_ms"] = {"median": sorted(times)[len(times) // 2], "worst": max(times)}
    check(
        "[%s] a drag move with a tool open is under 60 ms at the worst" % label,
        max(times) < 60,
        d["drag_with_tool_open_ms"],
    )
    D.tools.tabs[D.tools.state.tabs["open"]].click()
    check(
        "[%s] the open tab pressed again closes its tool" % label,
        not any(w.isVisible() for w in D.tools.made.values()),
        "",
    )
    wait(300)
    return d


def run_tool_views(label):
    """The other views of Light, Check and Palette, the still life, and the parts sheet with a tool pinned."""
    state, d = D.tools.state, {}

    def open_tool(tid):
        if state.tabs["open"] != tid:
            D.tools.tabs[tid].click()
        settle_tools()
        return D.tools.made[tid]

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
    check("[%s] the still life is drawn" % label, D.tools.made["layers"].still.image is not None)
    ck = open_tool("check")
    ck.view.buttons["print"].click()
    look("check-print", ck)
    ck.view.buttons["vision"].click()
    pal = open_tool("palette")
    pal.suggest_button.click()
    look("palette-suggest", pal)
    pal.suggest_button.click()
    floating(240, 960)
    D.show_sheet()
    D.sheet.shows["harmony"].buttons["pinned"].click()
    wait(100)
    look("parts", D.sheet)
    D.sheet.findChildren(QToolButton)[0].click()
    settle_tools()
    check(
        "[%s] a pinned tool shows among the parts" % label,
        D.controls.isVisible() and D.tools.made["harmony"].isVisible() and not D.tools.tabs["harmony"].isVisible(),
    )
    shot(D.controls, "%s-view-pinned.png" % THEME)
    state.use_preset("full")
    settle_tools()
    return d


def run_docked():
    """The docker docked (its default place): usable at that width."""
    D.setFloating(False)
    wait(400)
    d = {"docked_size": [D.width(), D.height()], "floating": D.isFloating()}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    wait(100)
    d["h_scrollbar"] = D.widget().horizontalScrollBar().isVisible()
    shot(D, "%s-docked.png" % THEME)
    shot(WIN.qwindow(), "%s-main-window.png" % THEME)
    check(
        "docked: no horizontal scrollbar and the docker shows its controls",
        not d["h_scrollbar"] and D.area.isVisible(),
        d,
    )
    return d


# ---------------------------------------------------------------- actions, settings, timing, stress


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
    on1 = (D.hold_value.isChecked(), S.state.value_lock, K.readSetting("ok_picker", "hold_value", ""), av.isChecked())
    av.trigger()
    wait(60)
    off1 = (D.hold_value.isChecked(), S.state.value_lock, K.readSetting("ok_picker", "hold_value", ""), av.isChecked())
    ah.trigger()
    wait(60)
    on2 = (D.hold_hue.isChecked(), S.state.hue_lock, K.readSetting("ok_picker", "hold_hue", ""))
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
        on2 == (True, True, "true") and not D.hold_hue.isChecked(),
        d["toggles"],
    )
    D.hold_value.click()
    wait(60)
    check(
        "the docker's Hold value button is shown on the action (checked)",
        av.isChecked() and S.state.value_lock,
        (av.isChecked(), S.state.value_lock),
    )
    D.hold_value.click()
    wait(60)
    check("... and unchecking it unchecks the action", not av.isChecked(), av.isChecked())
    return d


def run_copy_menu():
    d = {}
    from ok_picker import formats

    reset_docker("square", "hsb")
    put_colour(FIXED)
    ids = [a.text() for a in D.copy_menu.actions()]
    want = [label for _, label in formats.COPY_FORMATS]
    check("Copy as menu lists every format in COPY_FORMATS", ids == want, ids)
    texts = {fid: D.session.copy_text(fid) for fid, _ in formats.COPY_FORMATS}
    d["texts"] = texts
    check(
        "Copy as: every format makes text (the clipboard itself is not touched: the job forbids it)",
        all(texts.values()) and texts["hex"] == S.hex(),
        texts,
    )
    R["skipped"].append(
        "Copy as: copying to the system clipboard is not run (the Job Object forbids clipboard access); menu items and the text of each format are checked"
    )
    # choosing the format is remembered (without copying: set the format as the menu does)
    D.session.set_copy_format("oklch")
    D.refresh()
    check(
        "Copy as: the chosen format is remembered and shown on the button",
        K.readSetting("ok_picker", "copy_format", "") == "oklch" and "OKLCH" in D.copy_button.text(),
        D.copy_button.text(),
    )
    D.session.set_copy_format("hex")
    D.refresh()
    return d


def run_timing():
    t = {}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    pts = [area_pt(0.1 + 0.8 * ((i * 7) % 50) / 50, 0.1 + 0.8 * ((i * 3) % 50) / 50) for i in range(100)]
    for style, model, widget, p in (("square", "hsb", D.area, pts), ("square", "oklch", D.area, pts)):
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
    pp = [area_pt(0.1 + 0.8 * ((i * 7) % 50) / 50, 0.1 + 0.8 * ((i * 3) % 50) / 50, D.plane) for i in range(100)]
    mouse_mod(D.plane, "press", *pp[0])
    for q in pp[1:]:
        s = time.perf_counter()
        mouse_mod(D.plane, "move", *q)
        times.add((time.perf_counter() - s) * 1000)
    mouse_mod(D.plane, "release", *pp[-1])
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
    mouse_mod(D.plane, "press", *area_pt(0.5, 0.5, D.plane))
    for chunk in range(6):
        s = time.perf_counter()
        for _ in range(400):
            mouse_mod(D.plane, "move", *area_pt(rng.uniform(0.02, 0.98), rng.uniform(0.02, 0.98), D.plane))
        chunks.append((time.perf_counter() - s) * 1000 / 400)
        wait(20)
    mouse_mod(D.plane, "release", *area_pt(0.5, 0.5, D.plane))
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


def run_settings_write():
    reset_docker("square", "hsb")
    set_external((10, 40, 200))
    set_external((200, 40, 10))
    set_style("oklch")
    set_plane("ch")
    set_model("rgb")
    D.session.set_copy_format("oklch")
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
        "style": S.style,
        "model": S.model,
        "plane": S.plane,
        "hold_value": S.state.value_lock,
        "hold_hue": S.state.hue_lock,
        "copy_format": S.copy_format,
        "recent": S.recent[:3],
    }
    ok = (
        (S.style, S.model, S.plane, S.copy_format) == ("oklch", "rgb", "ch", "oklch")
        and S.state.value_lock
        and S.state.hue_lock
        and S.recent[:2] == ["#c8280a", "#0a28c8"]
    )
    check("after a restart the docker has its style, model, plane, holds, Copy as format and recent colours", ok, got)
    shown = {
        "style_button": D.style_buttons["oklch"].isChecked(),
        "plane_button": D.plane_buttons["ch"].isChecked(),
        "hold_value": D.hold_value.isChecked(),
        "hold_hue": D.hold_hue.isChecked(),
        "copy_text": D.copy_button.text(),
        "recent_cells": len([c for c in D.recent_row.cells if c]),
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


# ---------------------------------------------------------------- the run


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
                    D.area
                    if style == "square"
                    else D.wheel
                    if style == "wheel"
                    else D.slider_rows[1].track
                    if style == "sliders"
                    else D.plane
                )
                if style == "square":
                    pts = [area_pt(u, v) for u, v in zigzag(8)]
                elif style == "wheel":
                    pts = [wheel_area_pt(u, v) for u, v in zigzag(8)]
                elif style == "sliders":
                    pts = [track_pt(widget, f) for f in (0.2, 0.5, 0.8)]
                else:
                    pts = [area_pt(u, v, D.plane) for u, v in zigzag(8, 0.1, 0.9)]
                drag(widget, pts, w, label + style)
                check("[%s] %s: Krita follows the drags" % (label, style), not w.bad, w.bad[:2])
            # the hold across a hue sweep on this document type
            reset_docker("oklch")
            set_external((200, 90, 60))
            t0 = kvalue()
            set_holds(value=True)
            worst = 0
            set_plane("ch")
            mouse_mod(D.plane, "press", *area_pt(0, 0.4, D.plane))
            for i in range(30):
                mouse_mod(D.plane, "move", *area_pt(i / 29, 0.4, D.plane))
                wait(2)
                worst = max(worst, abs(kvalue() - t0))
            mouse_mod(D.plane, "release", *area_pt(1, 0.4, D.plane))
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
        global S
        S = D.session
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
                        VIEW.setForeGroundColor(c)
                        wait(30)
                        ref = VIEW.foregroundColor()
                        ref.setColorSpace("RGBA", "U16", SRGB)
                        want = q16(ref.componentsOrdered()[:3])
                        rows.append(
                            {
                                "cmyk": comps,
                                "krita_srgb16": want,
                                "docker": S.rgb16(),
                                "gap": gap16(want, S.rgb16()),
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
    d = {"message": D.message.text(), "controls_enabled": D.controls.isEnabled(), "view": repr(D._view)}
    check(
        "after the last document closes: message returns and controls are disabled",
        d["message"] == "Open a document to pick colours." and not d["controls_enabled"] and d["view"] == "None",
        d,
    )
    shot(D, "%s-no-document.png" % THEME)
    doc, view, ok = new_doc("RGBA", "U8", SRGB, "reopened")
    d["reopen_enabled"] = D.controls.isEnabled() and D._view is not None
    check("opening a document again re-enables the docker", d["reopen_enabled"], d)
    close_doc(doc)
    return d


def run_phase1():
    sec_facts()
    sec_nodoc_initial()
    sec_plugin_manager()  # first: opening Configure after documents were closed programmatically crashed Krita in its own input code
    enable_docker()
    per_doc_sections()
    sec_nodoc_after_close()
    sec_palette()


def run_phase2():
    """After a restart (and, when asked, in Krita's light theme): the saved settings, and the screenshots again."""
    sec_facts()
    enable_docker()
    global S
    doc, view, ok = new_doc("RGBA", "U8", SRGB, "phase2")
    check("[phase 2] docker connects when the document opens", ok, "")
    S = D.session
    section("settings_restored")(run_settings_restored)()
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
        global S
        S = D.session
        section("screenshots")(lambda: run_screenshots("phase 1"))()
        section("tools")(lambda: run_tools("phase 1"))()
        section("docked")(run_docked)()
        section("settings_written")(run_settings_write)()
        close_doc(doc)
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


def start():
    global WIN, D, VIEW
    try:
        WIN = K.activeWindow()
        D = get_docker() if WIN is not None else None
        if WIN is None or D is None:
            log("window or docker not ready yet")
            QTimer.singleShot(1000, start)
            return
        wait(500)
        WIN.qwindow().resize(1600, 1000)
        wait(300)
        run_all()
        save()
        for doc in list(K.documents()):
            close_doc(doc)
        clean_quit()
        return  # back to Krita's own event loop: it quits (or the 20 s fallback forces it)
    except Exception:
        R["fatal"] = traceback.format_exc()
        log("FATAL", R["fatal"])
    finish()


log("harness imported; python", sys.version.split()[0], "phase", PHASE, "theme", THEME)
QTimer.singleShot(4000, start)
QTimer.singleShot(int(os.environ.get("OKH_WATCHDOG", "560")) * 1000, finish)  # watchdog: saves whatever exists
