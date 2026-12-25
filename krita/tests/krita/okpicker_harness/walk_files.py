"""Files by hand: Save as in every format and Open again, cancelled and refused ones, pictures, and pasted colours.

Windows' own file dialog keeps lists in the user's registry, so Qt's own one stands in for it, and what that keeps goes to a
registry file of the run (RegOverridePredefKey: for this process only)."""

import ctypes
import os
from ctypes import wintypes

from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication, QFileDialog, QLineEdit, QMessageBox

from . import live
from .bench import CLIP, button_named, choose, click, settle
from .report import OUT, check, log
from .walk_menus import show_tool

HKEY_CURRENT_USER = 0xFFFFFFFF80000001
KEY_ALL_ACCESS = 0xF003F
FOLDER = os.path.join(OUT, "files")


def own_registry():
    """HKEY_CURRENT_USER of this process is a file of the run from here on. False when Windows refuses."""
    api = ctypes.WinDLL("advapi32")
    api.RegLoadAppKeyW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.HKEY), *(wintypes.DWORD,) * 3)
    api.RegOverridePredefKey.argtypes = (wintypes.HKEY, wintypes.HKEY)
    key = wintypes.HKEY()
    if api.RegLoadAppKeyW(os.path.join(OUT, "registry.dat"), ctypes.byref(key), KEY_ALL_ACCESS, 0, 0):
        return False
    return api.RegOverridePredefKey(wintypes.HKEY(HKEY_CURRENT_USER), key) == 0


class Dialogs:
    """QFileDialog as the plugin sees it: Qt's own dialogs. `asked` is what the plugin asked for last."""

    asked = None

    @classmethod
    def getOpenFileName(cls, *asked):
        cls.asked = asked[1:]
        return QFileDialog.getOpenFileName(*asked, options=QFileDialog.DontUseNativeDialog)

    @classmethod
    def getSaveFileName(cls, *asked):
        cls.asked = asked[1:]
        return QFileDialog.getSaveFileName(*asked, options=QFileDialog.DontUseNativeDialog)


def answer(hand, path=None):
    """Types a path into the open file dialog and presses Enter; without one, Esc."""
    opened = hand.until(lambda: isinstance(QApplication.activeModalWidget(), QFileDialog))
    if not opened:
        return False
    hand.rest(0.3)
    if path is None:
        hand.key("Esc")
    else:
        field = hand.on_gui(lambda: QApplication.activeModalWidget().findChild(QLineEdit))
        hand.on_gui(lambda: field.setText(path.replace("\\", "/")))
        hand.click(hand.spot(field))
        hand.key("Enter")
    hand.rest(0.3)
    if hand.on_gui(lambda: isinstance(QApplication.activeModalWidget(), QMessageBox)):
        words = hand.on_gui(lambda: QApplication.activeModalWidget().text())
        log("a box on top of the dialog:", words)
        button = hand.on_gui(lambda: QApplication.activeModalWidget().buttons()[0])
        hand.click(hand.spot(button))
    hand.until(lambda: not isinstance(QApplication.activeModalWidget(), QMessageBox))
    settle(hand)
    return True


def row_colours(p):
    from ok_picker.space import hex_of
    from ok_picker.toolstate import colours_of

    return [[hex_of(tuple(c)) for c in colours_of(p, row)] for row in p["rows"]]


def notice():
    tools = live.D.tools
    return tools.notice_words.text() if tools.notice.isVisible() else None


def run_files(hand):
    """Every format saved and opened again; the same order; cancelled, overwritten, broken, a picture, text."""
    from ok_picker import palwrite

    ask, d = hand.on_gui, live.D
    state = d.tools.state
    if not check("files: what a dialog keeps goes to the run's own registry", ask(own_registry)):
        return
    ask(lend_dialogs)
    os.makedirs(FOLDER, exist_ok=True)
    show_tool(hand, "palette")
    tool = d.tools.made["palette"]
    start = ask(lambda: state.palettes)
    want = ask(lambda: row_colours(state.palette))
    flat = [c for row in want for c in row]
    for ext, label, _write in palwrite.FORMATS:
        path = os.path.join(FOLDER, "Sample." + ext)
        click(hand, tool.save)
        choose(hand, label)
        answer(hand, path[: -len(ext) - 1] if ext == "gpl" else path)
        check("Save as %s: the file is there, and the docker says so" % label, os.path.isfile(path), ask(notice))
        said = ask(notice)
        check("Save as %s: ... by name" % label, said == "Saved Sample." + ext, said)
    for ext, label, _write in palwrite.FORMATS:
        ask(lambda: state.set("palettes", **start))
        settle(hand)
        click(hand, ask(lambda: button_named(tool, "Open")))
        answer(hand, os.path.join(FOLDER, "Sample." + ext))
        got = ask(lambda: row_colours(state.palette))
        opened = [c for row in got for c in row]
        same = opened == flat if ext != "aco" else sorted(opened) == sorted(flat)
        check(
            "Open %s: the colours come back in their order" % label,
            same and len(ask(lambda: state.palettes["list"])) == 3,
            (opened, flat),
        )
        log("  rows", ext, [len(r) for r in got], "of", [len(r) for r in want])
    refused_files(hand, tool, start)
    pictures_and_text(hand, tool, start)
    ask(lambda: state.set("palettes", **start))


def lend_dialogs():
    from ok_picker import tool_palette

    tool_palette.QFileDialog = Dialogs


def refused_files(hand, tool, start):
    ask, state = hand.on_gui, live.D.tools.state
    ask(lambda: state.set("palettes", **start))
    settle(hand)
    now = ask(lambda: state.palettes)
    click(hand, ask(lambda: button_named(tool, "Open")))
    check("Open: the dialog comes", answer(hand, None))
    check("Open, then Esc: nothing changes", ask(lambda: state.palettes) == now)
    click(hand, tool.save)
    choose(hand, "Krita")
    folder = ask(lambda: Dialogs.asked[1])
    answer(hand, None)
    check(
        "Save as Krita starts in Krita's own palettes folder",
        os.path.basename(os.path.dirname(folder)) == "palettes",
        folder,
    )
    for name, data in (
        ("broken.kpl", b"PK\x03\x04 no"),
        ("broken.ase", b"ASEF\x00"),
        ("empty.gpl", b""),
        ("empty.txt", b"no colours"),
    ):
        path = os.path.join(FOLDER, name)
        with open(path, "wb") as f:
            f.write(data)
        click(hand, ask(lambda: button_named(tool, "Open")))
        answer(hand, path)
        said = ask(notice)
        check(
            "Open %s: the docker says what is wrong, and nothing changes" % name,
            said and ask(lambda: state.palettes) == now,
            said,
        )
    path = os.path.join(FOLDER, "Sample.gpl")
    with open(path, "wb") as f:
        f.write(b"old")
    click(hand, tool.save)
    choose(hand, "GIMP")
    answer(hand, path)
    check("Save as over a file, asked and answered Yes, writes it", os.path.getsize(path) > 10, os.path.getsize(path))


def pictures_and_text(hand, tool, start):
    ask, state = hand.on_gui, live.D.tools.state
    path = os.path.join(FOLDER, "Red and blue.png")

    def draw():
        picture = QImage(400, 300, QImage.Format_RGB32)
        picture.fill(QColor("#c04020"))
        for x in range(200):
            for y in range(300):
                picture.setPixelColor(x, y, QColor("#2040c0"))
        picture.save(path)

    ask(draw)
    css = os.path.join(FOLDER, "text.css")
    with open(css, "w", encoding="utf-8") as f:
        f.write("a { color: #c04020; background: rgb(32, 64, 192) }")
    for file in (path, css):
        ask(lambda: state.set("palettes", **start))
        settle(hand)
        click(hand, ask(lambda: button_named(tool, "Open")))
        answer(hand, file)
        settle(hand)
        got = ask(lambda: sorted(c for row in row_colours(state.palette) for c in row))
        check("Open %s: its colours" % os.path.basename(file), got == ["#2040c0", "#c04020"], got)
    for text, want in (("#112233 and #445566", ["#112233", "#445566"]), ("nothing here", None)):
        ask(lambda: state.set("palettes", **start))
        settle(hand)
        CLIP.held = text
        click(hand, ask(lambda: button_named(tool, "⋯")))
        choose(hand, "Paste colours")
        settle(hand)
        last = ask(lambda: row_colours(state.palette)[-1])
        said = ask(notice)
        good = last == want if want else said and ask(lambda: state.palettes) == start
        check("Paste colours, %r in the clipboard" % text, good, (last, said))
