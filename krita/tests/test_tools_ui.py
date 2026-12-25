"""The docker with its colour tools, driven through its widgets with a stand-in for Krita. Needs PyQt6 or PyQt5 (skipped
without one); nothing is shown on the screen."""

import importlib
import importlib.util
import os
import sys
import tempfile
import time
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", ""), "Fonts"))

QT = next((q for q in ("PyQt6", "PyQt5") if importlib.util.find_spec(q)), None)
APP = None


class Color:
    """A Krita ManagedColor in 16-bit sRGB: `rgb` is 0..1."""

    def __init__(self, *_space):
        self.rgb = (0.0, 0.0, 0.0)

    colorModel = lambda self: "RGBA"
    colorDepth = lambda self: "U16"

    def colorProfile(self):
        return sys.modules["ok_picker.kritaio"].PROFILE

    def setComponents(self, c):
        self.rgb = (c[2], c[1], c[0])

    def componentsOrdered(self):
        return [*self.rgb, 1.0]

    def setColorSpace(self, *_space):
        return True


class Store(dict):
    """Krita's settings."""

    def readSetting(self, group, key, default):
        return self.get((group, key), default)

    def writeSetting(self, group, key, value):
        self[(group, key)] = value

    def addExtension(self, _extension):
        pass

    def addDockWidgetFactory(self, _factory):
        pass


def stand_in(store, fore=(0.75, 0.42, 0.3), back=(0.16, 0.2, 0.42)):
    """A `krita` module, and a canvas with a view that has a foreground and a background colour."""
    core = importlib.import_module(QT + ".QtCore")
    widgets = importlib.import_module(QT + ".QtWidgets")

    class View(core.QObject):
        foregroundColorChanged = core.pyqtSignal()
        backgroundColorChanged = core.pyqtSignal()

        def __init__(self):
            super().__init__()
            self.fore, self.back = Color(), Color()
            self.fore.rgb, self.back.rgb = fore, back

        def foregroundColor(self):
            return self.fore

        def backgroundColor(self):
            return self.back

        def setForeGroundColor(self, c):
            self.fore = c
            self.foregroundColorChanged.emit()

    class Canvas:
        def __init__(self):
            self._view = View()

        def view(self):
            return self._view

    class DockWidget(widgets.QDockWidget):
        _canvas = None

        def canvas(self):
            return self._canvas

    krita = types.ModuleType("krita")
    krita.DockWidget, krita.ManagedColor = DockWidget, Color
    krita.Extension = type("Extension", (), {"__init__": lambda self, parent: None})
    krita.DockWidgetFactory = lambda *_a: None
    krita.DockWidgetFactoryBase = types.SimpleNamespace(DockPosition=types.SimpleNamespace(DockRight=0))
    krita.Krita = types.SimpleNamespace(instance=lambda: store)
    return krita, Canvas()


def make_docker(store=None):
    """(docker, view) in a fresh import of the plugin."""
    global APP
    widgets = importlib.import_module(QT + ".QtWidgets")
    APP = widgets.QApplication.instance() or widgets.QApplication(["test"])
    for k in [k for k in sys.modules if k == "krita" or k == "ok_picker" or k.startswith("ok_picker.")]:
        del sys.modules[k]
    sys.modules["krita"], canvas = stand_in(Store() if store is None else store)
    docker = importlib.import_module("ok_picker.docker").Docker()
    docker._canvas = canvas
    docker.canvasChanged(canvas)
    return docker, canvas.view()


def settle(docker, limit=20):
    """Let the timers run until the tools have nothing left to do."""
    end = time.time() + limit
    quiet = 0
    while quiet < 4 and time.time() < end:
        APP.processEvents()
        time.sleep(0.015)
        state = sys.modules["ok_picker.registry"].TOOLS["timer"]
        quiet = quiet + 1 if not (docker.tools._timer.isActive() or docker.tools.jobs.busy() or state.isActive()) else 0


@unittest.skipUnless(QT, "no PyQt here")
class ToolsUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = {
            k: v for k, v in sys.modules.items() if k == "krita" or k == "ok_picker" or k.startswith("ok_picker.")
        }
        cls._hook, cls.errors = sys.excepthook, []
        sys.excepthook = lambda *a: cls.errors.append(a)

    @classmethod
    def tearDownClass(cls):
        sys.excepthook = cls._hook
        for k in [k for k in sys.modules if k == "krita" or k == "ok_picker" or k.startswith("ok_picker.")]:
            del sys.modules[k]
        sys.modules.update(cls._saved)

    def setUp(self):
        self.store = Store()
        self.docker, self.view = make_docker(self.store)
        self.tools, self.state = self.docker.tools, self.docker.tools.state
        self.errors.clear()

    def tearDown(self):
        settle(self.docker)
        self.docker.deleteLater()
        self.assertEqual(self.errors, [])

    def open(self, tid):
        self.tools.tabs[tid].click()
        settle(self.docker)
        return self.tools.made.get(tid)

    def fore(self):
        return tuple(round(v, 2) for v in self.view.fore.rgb)

    def test_tabs(self):
        for tid in self.tools.tabs:
            tool = self.open(tid)
            self.assertFalse(tool.isHidden(), tid)
            self.assertEqual([t for t, b in self.tools.tabs.items() if b.isChecked()], [tid])
            self.assertEqual([t for t, w in self.tools.made.items() if not w.isHidden()], [tid])
        self.open("vary")  # pressed again
        self.assertTrue(self.tools.made["vary"].isHidden())
        self.assertFalse(any(b.isChecked() for b in self.tools.tabs.values()))
        self.open("light")
        self.docker.deleteLater()
        self.docker, self.view = make_docker(self.store)  # the next start
        self.assertEqual(self.docker.tools.state.tabs["open"], "light")
        self.assertFalse(self.docker.tools.made["light"].isHidden())

    def test_no_document(self):
        self.open("mix")
        self.docker.canvasChanged(None)
        for tid in self.tools.tabs:
            self.tools.press(tid)
        settle(self.docker)
        self.assertFalse(self.docker.controls.isEnabled())

    def test_ramp_row_stays(self):
        tool = self.open("ramp")
        was, fore = list(tool.chips.cells), self.fore()
        tool.chips.picked.emit(0)
        settle(self.docker)
        self.assertNotEqual(self.fore(), fore)
        self.assertEqual(tool.chips.cells, was)
        # a colour from elsewhere starts a new ramp
        self.docker.tools.pick((0.6, 0.12, 250.0))
        settle(self.docker)
        self.assertNotEqual(tool.chips.cells, was)

    def test_pinned_base(self):
        tool = self.open("ramp")
        tool._base_menu()[0].fn()
        settle(self.docker)
        was = list(tool.chips.cells)
        self.assertEqual(tool.base.value, "Pinned")
        self.docker.tools.pick((0.6, 0.12, 250.0))
        settle(self.docker)
        self.assertEqual(tool.chips.cells, was)

    def test_mix(self):
        tool = self.open("mix")
        self.assertEqual(tool.a, self.docker.session.value)
        a, b = tool.colours[0], tool.colours[-1]
        tool.chips.picked.emit(len(tool.colours) - 1)
        settle(self.docker)
        self.assertEqual(self.fore(), (0.16, 0.2, 0.42))
        self.assertEqual((tool.colours[0], tool.colours[-1]), (a, b))
        tool.paint_button.click()
        settle(self.docker)
        self.assertTrue(tool.found)

    def test_layers_and_check(self):
        tool = self.open("layers")
        self.assertIn("shadow", {x.key for x in tool.rows})
        tool.copy.click()
        self.assertIn("Multiply", self.clip())
        check = self.open("check")
        self.assertTrue(all(w.bands.colours for w in check.rows.values()))

    def clip(self):
        return importlib.import_module(QT + ".QtWidgets").QApplication.clipboard().text()

    def test_palette_files(self):
        ramp = self.open("ramp")
        self.tools.keep(sys.modules["ok_picker.toolstate"].ramp_row(self.tools.ramp()), "Ramp")
        tool = self.open("palette")
        count = len(ramp.chips.cells)
        self.assertEqual(len(tool.rows[0].chips.cells), count)
        with tempfile.TemporaryDirectory() as folder:
            for fmt in sys.modules["ok_picker.palwrite"].FORMATS:
                tool.save_path(os.path.join(folder, "p"), fmt)
            self.assertEqual(len(os.listdir(folder)), len(sys.modules["ok_picker.palwrite"].FORMATS))
            for ext in ("kpl", "ase", "aco", "gpl", "css"):
                tool.open_path(os.path.join(folder, "p." + ext))
                p = self.state.palette
                got = [c for r in p["rows"] for c in sys.modules["ok_picker.toolstate"].colours_of(p, r)]
                self.assertEqual(len(got), count, ext)
            gui = importlib.import_module(QT + ".QtGui")
            img = gui.QImage(300, 40, gui.QImage.Format.Format_RGB32)
            img.fill(gui.QColor("#c04020"))
            path = os.path.join(folder, "Red.png")
            img.save(path)
            tool.open_path(path)
            settle(self.docker)
            self.assertEqual(self.state.palette["name"], "Red")
            tool.open_path(os.path.join(folder, "none.ase"))
        # removing can be undone
        n = len(self.state.palettes["list"])
        tool._removing("Red", self.state.remove_palette)
        self.assertEqual(len(self.state.palettes["list"]), n - 1)
        self.tools.undo.click()
        self.assertEqual(len(self.state.palettes["list"]), n)

    def test_undo_never_takes_a_newer_change_with_it(self):
        for name in ("One", "Two"):
            self.state.add_row(sys.modules["ok_picker.toolstate"].colour_row([(0.6, 0.1, 30.0)], name))
        tool = self.open("palette")
        for hue, shown in ((100.0, True), (200.0, False)):
            tool._removing("Row", lambda: self.state.remove_row(self.state.palette["rows"][0]["id"]))
            self.state.add_colour((0.7, 0.05, hue))
            newest = self.state.palettes
            if shown:
                settle(self.docker)
                self.assertTrue(self.tools.notice.isHidden())
            self.tools.undo.click()
            self.assertEqual(self.state.palettes, newest)

    def test_vary(self):
        tool = self.open("vary")
        tool.cell_buttons[1].click()
        tool.more.click()
        settle(self.docker)
        self.assertEqual(self.state.vary["path"], [2])
        tool.use.click()
        self.assertTrue(self.state.palette["rows"])

    def test_check(self):
        self.state.add_colour((0.6, 0.1, 30.0))
        self.state.add_colour((0.602, 0.1, 250.0))
        was = self.state.palettes
        tool = self.open("check")
        row = tool.rows["grey"]
        self.assertEqual(row.words.text(), "Same grey")
        row.fix.click()
        settle(self.docker)
        self.assertIsNone(row.problem)
        self.tools.undo.click()
        settle(self.docker)
        self.assertEqual(self.state.palettes["list"], was["list"])
        row.ignore.click()
        settle(self.docker)
        self.assertIsNone(row.problem)
        self.assertEqual(len(self.state.check["ignored"]), 1)
        self.state.add_colour((0.7, 0.35, 140.0))
        tool.view.buttons["print"].click()
        settle(self.docker)
        self.assertFalse(tool.wide.isHidden())
        self.assertTrue(tool.ink_name.text().startswith("Riso "))
        tool._map()
        settle(self.docker)
        self.assertTrue(tool.wide.isHidden())

    def test_suggest(self):
        tool = self.open("palette")
        tool.suggest_button.click()
        settle(self.docker)
        self.assertEqual(len(tool.found.cells), 5)
        found = list(tool.found.cells)
        self.state.set("suggest", seed=9)
        settle(self.docker)
        self.assertNotEqual(tool.found.cells, found)
        self.state.set("palview", surround="grey")
        self.state.add_colour(found[0])
        settle(self.docker)
        self.assertTrue(tool.box.autoFillBackground())

    def test_object(self):
        self.docker.resize(300, 900)
        self.docker.show()
        tool = self.open("light")
        tool.view.buttons["object"].click()
        settle(self.docker)
        for shape in ("sphere", "cube", "cloth"):
            tool.shape.buttons[shape].click()
            settle(self.docker)
            self.assertTrue(tool.picture.shown[1], shape)
            self.assertEqual(tool.picture.image.width(), 160 if shape == "cloth" else 200)
        # while the light turns, the small picture keeps up; the large one comes when it rests
        before = tool.picture.image.copy()
        for v in range(10, 100):  # it comes within a few steps; a busy computer takes longer
            tool.angle.slider.setValue(v)
            APP.processEvents()
            time.sleep(0.03)
            if not tool.picture.shown[1]:
                break
        self.assertFalse(tool.picture.shown[1])
        settle(self.docker)
        self.assertTrue(tool.picture.shown[1])
        self.assertNotEqual(tool.picture.image, before)
        was = self.docker.session.value
        self.drag(tool.picture, (0.5, 0.5))
        self.assertNotEqual(self.docker.session.value, was)
        tool.height_.slider.setValue(-60)
        tool.view.buttons["zones"].click()
        settle(self.docker)
        self.assertEqual((self.state.light["elevation"], tool.height_.slider.value()), (-60, 5))

    def test_still(self):
        tool, seen = self.open("layers"), []
        for show in ("layers", "ramps", "flats"):
            tool.show_.buttons[show].click()
            settle(self.docker)
            seen.append(tool.still.image.copy())
        self.assertEqual(len([a for i, a in enumerate(seen) if a not in seen[:i]]), 3)

    def test_parts(self):
        order = list(self.state.parts["order"])
        self.docker.show_sheet()
        sheet = self.docker.sheet
        self.assertTrue(self.docker.controls.isHidden())
        sheet.shows["harmony"].buttons["pinned"].click()
        sheet.shows["vary"].buttons["off"].click()
        sheet.shows["tints"].click()
        for _ in range(3):
            sheet.rows["harmony"].findChild(type(sheet.rows["harmony"].layout().itemAt(0).widget())).stepped.emit(-1)
        settle(self.docker)
        self.assertEqual(self.state.parts["order"].index("harmony"), order.index("harmony") - 3)
        sheet.findChildren(importlib.import_module(QT + ".QtWidgets").QToolButton)[0].click()
        self.assertIsNone(self.docker.sheet)
        d, column = self.docker, self.docker.controls.layout()
        harmony = self.tools.made["harmony"]
        self.assertFalse(harmony.isHidden())
        self.assertLess(column.indexOf(harmony), column.indexOf(self.tools))
        self.assertTrue(
            d.parts["tints"].isHidden() and self.tools.tabs["vary"].isHidden() and self.tools.tabs["harmony"].isHidden()
        )
        self.open("mix")
        self.assertFalse(harmony.isHidden() or self.tools.made["mix"].isHidden())
        # the next start has the same layout; back to a tab, the tool is under the tabs again
        settle(self.docker)
        d.deleteLater()
        self.docker, self.view = make_docker(self.store)
        self.tools, self.state = self.docker.tools, self.docker.tools.state
        self.assertFalse(self.tools.made["harmony"].isHidden())
        self.state.use_preset("full")
        settle(self.docker)
        self.assertTrue(self.tools.made["harmony"].isHidden())
        self.assertFalse(self.open("harmony").isHidden())
        self.state.use_preset("minimal")
        settle(self.docker)
        self.assertTrue(all(b.isHidden() for b in self.tools.tabs.values()))
        self.assertEqual([p for p, w in self.docker.parts.items() if not w.isHidden()], ["area"])

    def test_older_settings(self):
        self.docker.deleteLater()
        self.store = Store(
            {
                ("ok_picker", "style"): "square",
                ("ok_picker", "tool_tabs"): '{"open":"mix"}',
                ("ok_picker", "tool_light"): '{"azimuth":30,"elevation":20}',
            }
        )
        self.docker, self.view = make_docker(self.store)
        self.tools, self.state = self.docker.tools, self.docker.tools.state
        settle(self.docker)
        self.assertFalse(self.tools.made["mix"].isHidden())
        self.assertFalse(any(b.isHidden() for b in self.tools.tabs.values()))
        self.assertEqual([p for p, w in self.docker.parts.items() if w.isHidden()], ["sliders"])
        self.assertEqual((self.state.light["azimuth"], self.state.light["view"]), (30, "zones"))

    def drag(self, w, *points):
        """Press at the first point (0..1 of the widget), move through the rest, let go at the last."""
        qt, core = importlib.import_module(QT + ".QtTest").QTest, importlib.import_module(QT + ".QtCore")
        left, at = (
            core.Qt.MouseButton.LeftButton,
            [core.QPoint(int(x * w.width()), int(y * w.height())) for x, y in points],
        )
        qt.mousePress(w, left, pos=at[0])
        for p in at[1:]:
            qt.mouseMove(w, p)
        qt.mouseRelease(w, left, pos=at[-1])
        settle(self.docker)

    def test_drags(self):
        self.docker.resize(300, 900)
        self.docker.show()
        mix = self.open("mix")
        before = list(self.docker.session.recent)
        self.drag(mix.bar, (0.2, 0.2), (0.5, 0.2), (0.8, 0.2))
        self.assertAlmostEqual(mix.pos, 0.8, delta=0.02)
        self.assertIsNotNone(mix.bar.at)
        self.assertEqual(len(self.docker.session.recent), len(before) + 1)  # one drag is one pick
        self.drag(mix.bar, (0.5, 0.9), (0.7, 0.9))
        self.assertAlmostEqual(self.state.mix["mid"], 0.7, delta=0.02)
        self.assertIsNone(mix.bar.at)

        light = self.open("light")
        self.drag(light.ball, (0.5, 0.5))
        self.assertIn(self.hex(self.docker.session.value), {self.hex(c) for c in light.found.values()})

        ramp = self.open("ramp")
        ramp.sections[0].click()
        settle(self.docker)
        self.drag(ramp.curves, (0.1, 0.5), (0.1, 0.1))
        self.assertEqual(list(self.state.ramp["edits"]), [str(ramp.steps[0].step)])
        self.assertGreater(ramp.steps[0].oklch[0], 0.95)
        ramp.reset.click()
        self.assertEqual(self.state.ramp["edits"], {})

    def hex(self, c):
        return sys.modules["ok_picker.space"].hex_of(tuple(c))

    def test_menus_build(self):
        """Every menu can be made and shown, and each line has something to do."""
        from ok_picker.toolkit import Item, fill

        qw = importlib.import_module(QT + ".QtWidgets")
        self.tools.keep(sys.modules["ok_picker.toolstate"].ramp_row(self.tools.ramp()), "Ramp")
        self.state.add_colour(self.docker.session.value)

        def lines(items):
            for it in items:
                if isinstance(it, Item):
                    self.assertTrue(it.fn or it.sub is not None, it.label)
                    lines(it.sub or ())

        self.state.set("light", view="object")
        for tid in self.tools.tabs:
            tool = self.open(tid)
            if tid == "palette":
                tool.suggest_button.click()
                settle(self.docker)
            for w in tool.findChildren(qw.QWidget):
                items = getattr(w, "items", None)
                if callable(items):
                    made = items()
                    lines(made)
                    fill(qw.QMenu(), made)
                menu = getattr(w, "menu", None)
                if menu and getattr(w, "cells", None):
                    lines(menu(0))


if __name__ == "__main__":
    unittest.main()
