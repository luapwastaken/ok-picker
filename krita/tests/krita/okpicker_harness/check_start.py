"""Checks before and around a document: what Krita is, the plugin manager, no document open, sample palettes."""

import json
import os
import sys
import traceback
from krita import Palette
from PyQt5.QtCore import QT_VERSION_STR, Qt, QTimer
from PyQt5.QtWidgets import QAbstractItemView, QApplication, QCheckBox, QLabel, QPushButton
from . import live
from .krita_side import SRGB
from .report import K, PHASE, R, SAMPLES, THEME, check, log, save, section, wait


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
        note = (
            "palette import: SKIPPED, no samples folder with <name>.kpl and <name>-expected.json was given "
            "(run.ps1 -Samples)"
        )
        R["skipped"].append(note)
        log(note)
        return {"skipped": note}
    for path in expected_files():
        with open(path, encoding="utf-8") as f:
            exp = json.load(f)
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
    f["docker_class"] = type(live.D).__module__ + "." + type(live.D).__name__
    f["docker_window_title"] = live.D.windowTitle()
    f["docker_object_name"] = live.D.objectName()
    f["main_window_size"] = [live.WIN.qwindow().width(), live.WIN.qwindow().height()]
    f["profiles_cmyk_u8"] = K.profiles("CMYKA", "U8")[:6]
    f["profiles_gray_u8"] = K.profiles("GRAYA", "U8")[:6]
    check(
        "docker 'ok_picker' is registered and instantiated by Krita",
        live.D is not None and f["docker_class"] == "ok_picker.docker.Docker",
        f["docker_class"],
    )
    check("window title is 'OK Picker'", f["docker_window_title"] == "OK Picker", f["docker_window_title"])
    check("View.foregroundColorChanged exists in this Krita", f["view_has_foregroundColorChanged"])
    return f


@section("nodoc_initial")
def sec_nodoc_initial():
    d = {
        "message": live.D.message.text(),
        "message_hidden": live.D.message.isHidden(),
        "controls_enabled": live.D.controls.isEnabled(),
        "view": repr(live.D._view),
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
    if live.D.isHidden():
        live.D.toggleViewAction().trigger()
    wait(600)
    R["facts"]["docker_visible_after_enable"] = live.D.isVisible()
    R["facts"]["docker_size_docked"] = [live.D.width(), live.D.height()]
