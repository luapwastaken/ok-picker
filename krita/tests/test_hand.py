"""What a hand and a keyboard do to the docker's controls, step by step: the click that slips, the keys Krita wants too, the
drag that is cut short. The real Krita goes through the same with real window messages (tests/krita, phase 3)."""

import importlib
import unittest

import test_tools_ui
from test_tools_ui import QT, make_docker, settle


@unittest.skipUnless(QT, "no PyQt here")
class Hand(unittest.TestCase):
    setUpClass = classmethod(test_tools_ui.ToolsUi.setUpClass.__func__)
    tearDownClass = classmethod(test_tools_ui.ToolsUi.tearDownClass.__func__)
    tearDown = test_tools_ui.ToolsUi.tearDown

    def setUp(self):
        self.core, self.gui, self.widgets = (
            importlib.import_module(f"{QT}.{name}") for name in ("QtCore", "QtGui", "QtWidgets")
        )
        self.Qt = self.core.Qt
        self.docker, self.view = make_docker()
        self.session = self.docker.session
        self.docker.resize(340, 900)
        self.docker.show()
        self.docker.activateWindow()
        settle(self.docker)
        self.errors.clear()

    # ---- the hand ----

    def mouse(self, widget, kind, at, button="LeftButton", held="LeftButton"):
        buttons = self.Qt.MouseButton
        moving = kind == "MouseMove"
        event = self.gui.QMouseEvent(
            getattr(self.core.QEvent.Type, kind),
            self.core.QPointF(*at),
            self.core.QPointF(widget.mapToGlobal(self.core.QPoint(*at))),
            buttons.NoButton if moving else getattr(buttons, button),
            getattr(buttons, held),
            self.Qt.KeyboardModifier.NoModifier,
        )
        self.widgets.QApplication.sendEvent(widget, event)

    def press(self, widget, at):
        """A press as Qt gives it on: with the keyboard first."""
        widget.setFocus(self.Qt.FocusReason.MouseFocusReason)
        self.mouse(widget, "MouseButtonPress", at)

    def release(self, widget, at):
        self.mouse(widget, "MouseButtonRelease", at, held="NoButton")

    def key(self, widget, name, text=""):
        event = self.gui.QKeyEvent(
            self.core.QEvent.Type.KeyPress, getattr(self.Qt.Key, name), self.Qt.KeyboardModifier.NoModifier, text
        )
        self.widgets.QApplication.sendEvent(widget, event)

    def keeps(self, widget, name, *modifiers):
        """Whether the widget keeps a key from Krita's shortcuts."""
        held = self.Qt.KeyboardModifier.NoModifier
        for modifier in modifiers:
            held |= getattr(self.Qt.KeyboardModifier, modifier)
        event = self.gui.QKeyEvent(self.core.QEvent.Type.ShortcutOverride, getattr(self.Qt.Key, name), held)
        event.ignore()
        widget.event(event)
        return event.isAccepted()

    def open(self, tid):
        self.docker.tools.tabs[tid].click()
        settle(self.docker)
        return self.docker.tools.made[tid]

    # ---- menus and messages ----

    def test_a_menu_does_not_lie_on_its_button(self):
        """On top of it, the second press of a double click would choose a line."""
        button = self.open("ramp").material
        screen = self.docker.screen().availableGeometry()
        for top in (screen.top(), screen.bottom() - self.docker.height()):
            self.docker.move(screen.left(), top)
            self.press(button, (10, 8))
            self.release(button, (10, 8))
            menu = self.widgets.QApplication.activePopupWidget()
            place = self.core.QRect(button.mapToGlobal(self.core.QPoint()), button.size())
            with self.subTest(top=top):
                self.assertFalse(menu.geometry().intersects(place))
            menu.close()

    def test_a_menus_own_button_only_closes_it(self):
        tool = self.open("ramp")
        for on, over in ((tool.material, True), (tool.count, False)):
            tool.material.click()
            menu = self.widgets.QApplication.activePopupWidget()
            at = menu.mapFromGlobal(on.mapToGlobal(on.rect().center()))
            self.mouse(menu, "MouseButtonPress", (at.x(), at.y()))
            with self.subTest(on=on.label):
                self.assertFalse(menu.isVisible())
                self.assertEqual(menu.testAttribute(self.Qt.WidgetAttribute.WA_NoMouseReplay), over)

    def test_a_message_is_in_sight_in_a_low_docker(self):
        self.open("ramp")
        self.docker.resize(300, 300)
        settle(self.docker)
        tools = self.docker.tools
        tools.say("Ramp added")
        settle(self.docker)
        self.assertEqual(tools.notice.visibleRegion().boundingRect(), tools.notice.rect())

    def test_undo_does_not_take_the_second_press_of_a_double_click(self):
        """It may have come up right under the button just pressed."""
        tools = self.docker.tools
        before = tools.state.palettes
        tools.state.add_colour((0.6, 0.1, 30.0))
        after = tools.state.palettes
        tools.say("Colour removed", before)
        self.mouse(tools.undo, "MouseButtonDblClick", (8, 8))
        self.release(tools.undo, (8, 8))
        self.assertIs(tools.state.palettes, after)
        self.press(tools.undo, (8, 8))
        self.release(tools.undo, (8, 8))
        self.assertEqual(tools.state.palettes, before)

    # ---- keys ----

    def test_the_arrows_are_not_krita_shortcuts_where_the_docker_uses_them(self):
        d = self.docker
        mix, light = self.open("mix"), self.open("light")
        fields = (d.num_fields[0], d.value_field, light.findChildren(type(d.value_field))[0])
        sliders = light.findChildren(self.widgets.QSlider)[:1]
        for widget in (d.area, d.wheel, d.bar, mix.bar, *fields, *sliders):
            with self.subTest(widget=type(widget).__name__):
                self.assertTrue(self.keeps(widget, "Key_Up") or widget is mix.bar)
                self.assertTrue(self.keeps(widget, "Key_Left"))
                self.assertTrue(self.keeps(widget, "Key_Right", "ShiftModifier"))
                if widget not in fields:  # there Ctrl goes from word to word
                    self.assertFalse(self.keeps(widget, "Key_Left", "ControlModifier"))

    # ---- drags ----

    def test_another_button_does_not_end_a_drag(self):
        area = self.docker.area
        self.press(area, (40, 40))
        self.mouse(area, "MouseButtonPress", (40, 40), button="RightButton")
        self.mouse(area, "MouseButtonRelease", (40, 40), button="RightButton")
        self.mouse(area, "MouseMove", (90, 60))
        there = self.session.value
        self.mouse(area, "MouseMove", (140, 60))
        self.assertNotEqual(self.session.value, there)
        self.release(area, (140, 60))
        self.assertEqual(self.session._depth, 0)

    def test_a_drag_is_over_when_its_surface_goes(self):
        area = self.docker.area
        cuts = {
            "hidden": (self.docker.hide, self.docker.show),
            "no document": (lambda: self.docker.canvasChanged(None), self.again),
        }
        for name, (cut, mend) in cuts.items():
            self.press(area, (40, 40))
            self.mouse(area, "MouseMove", (90, 60))
            cut()
            with self.subTest(name=name):
                self.assertEqual(self.session._depth, 0)
            mend()

    def again(self):
        self.docker.canvasChanged(self.docker.canvas())

    def test_the_arrows_on_the_mix_bar_show_in_recent(self):
        mix = self.open("mix")
        settle(self.docker)
        self.press(mix.bar, (100, 6))
        self.release(mix.bar, (100, 6))
        for _ in range(5):
            self.key(mix.bar, "Key_Left")
        shown = [c for c in self.docker.recent_row.cells if c]
        self.assertEqual(shown[0][1].lower(), self.session.recent[0])


if __name__ == "__main__":
    unittest.main()
