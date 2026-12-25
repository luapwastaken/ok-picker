"""What a hand and a keyboard do to the docker's controls, step by step: the click that slips, the keys Krita wants too, the
drag that is cut short. The real Krita goes through the same with real window messages (tests/krita, phase 3)."""

import contextlib
import importlib
import sys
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

    def type(self, widget, text):
        for letter in text:
            self.key(widget, "Key_" + letter, letter)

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
        tools.say("Colour removed", {"palettes": before})
        self.mouse(tools.undo, "MouseButtonDblClick", (8, 8))
        self.release(tools.undo, (8, 8))
        self.assertIs(tools.state.palettes, after)
        self.press(tools.undo, (8, 8))
        self.release(tools.undo, (8, 8))
        self.assertEqual(tools.state.palettes, before)

    # ---- room, and what is in sight ----

    def test_a_new_docker_takes_the_room_for_its_picker_once(self):
        """In a full column Krita gives it a strip with no colour in it. Its height is the user's from then on."""
        window = self.widgets.QMainWindow()
        other = self.widgets.QDockWidget()
        tall = self.widgets.QListWidget()
        tall.setMinimumHeight(60)
        other.setWidget(tall)
        for dock in (other, self.docker):
            window.addDockWidget(self.Qt.DockWidgetArea.RightDockWidgetArea, dock)
        window.resizeDocks([other, self.docker], [5000, 10], self.Qt.Orientation.Vertical)
        window.resize(900, 700)
        window.show()
        self.wait(0.6)

        def picker_ends():
            area = self.docker.parts["area"]
            return area.mapTo(self.docker, self.core.QPoint(0, area.height())).y()

        self.assertLessEqual(picker_ends(), self.docker.height())
        window.resizeDocks([other, self.docker], [5000, 10], self.Qt.Orientation.Vertical)
        settle(self.docker)
        low = self.docker.height()
        self.docker.hide()
        self.docker.show()
        self.wait(0.6)
        self.assertEqual(self.docker.height(), low)
        self.docker.setParent(None)
        window.close()

    def test_a_tool_just_opened_comes_into_sight(self):
        self.docker.resize(300, 420)
        settle(self.docker)
        view = self.docker.scroll.viewport()
        for tid in ("ramp", "vary", "light"):
            self.docker.scroll.verticalScrollBar().setValue(0)
            tool = self.open(tid)
            self.wait(0.35)
            settle(self.docker)
            top = self.docker.tools.mapTo(view, self.core.QPoint()).y()
            end = tool.mapTo(view, self.core.QPoint(0, tool.height())).y()
            with self.subTest(tool=tid):
                self.assertGreaterEqual(top, 0)
                self.assertTrue(end <= view.height() or top == 0, (top, end, view.height()))

    def test_the_tabs_stay_under_the_pointer_for_a_double_click(self):
        """In a low docker the contents moved up as the tool closed, and the second press met the colour area."""
        self.docker.resize(300, 420)
        self.open("light")
        self.wait(0.35)
        tab = self.docker.tools.tabs["light"]
        place = tab.mapTo(self.docker, self.core.QPoint())
        tab.click()
        self.wait(0.15)
        self.assertEqual(tab.mapTo(self.docker, self.core.QPoint()), place)
        self.wait(0.4)
        self.assertEqual(self.docker.tools.minimumHeight(), 0)

    def test_a_double_click_on_a_tab_is_one_press(self):
        tools = self.docker.tools
        tab = tools.tabs["mix"]
        for opened in ("mix", None):
            self.press(tab, (10, 8))
            self.release(tab, (10, 8))
            self.mouse(tab, "MouseButtonDblClick", (10, 8))
            self.release(tab, (10, 8))
            self.assertEqual(tools.state.tabs["open"], opened)

    def test_a_shorter_tool_opens_right_under_the_tabs(self):
        self.open("light")
        self.docker.tools.tabs["vary"].click()
        self.wait(0.1)
        tools, corner = self.docker.tools, self.core.QPoint()
        tabs_end = tools.tabs["vary"].mapTo(tools, corner).y() + tools.tabs["vary"].height()
        self.assertLess(tools.made["vary"].mode.mapTo(tools, corner).y() - tabs_end, 12)

    def test_a_tool_scrolled_away_by_hand_stays_there(self):
        self.docker.resize(300, 420)
        settle(self.docker)
        self.open("vary")
        self.wait(0.35)
        self.docker.scroll.verticalScrollBar().setValue(3)
        self.wait(0.35)
        self.assertEqual(self.docker.scroll.verticalScrollBar().value(), 3)

    def test_a_slider_with_a_middle_fills_from_there(self):
        """Filled from its left end it looked half turned up at 0."""
        slide = self.open("ramp").shift

        def ends():
            slider = slide.slider
            image, middle = slider.grab().toImage(), slider.height() // 2
            ratio = image.devicePixelRatio()
            quarter = slider.width() / 4
            return [image.pixelColor(round(x * ratio), round(middle * ratio)).name() for x in (quarter, 3 * quarter)]

        slide.show_value(0)
        empty = ends()
        self.assertEqual(empty[0], empty[1])
        slide.show_value(90)
        self.assertEqual(ends()[0], empty[0])
        self.assertNotEqual(ends()[1], empty[1])
        slide.show_value(-90)
        self.assertNotEqual(ends()[0], empty[0])
        self.assertEqual(ends()[1], empty[1])

    # ---- at rest ----

    def test_a_new_colour_moves_nothing(self):
        """A tool that hides and shows its parts for a new colour flickers all through a drag, and loses a press on them."""
        state = self.docker.tools.state
        toolstate = sys.modules["ok_picker.toolstate"]
        state.add_row(toolstate.colour_row([(0.6, 0.1, 30.0), (0.602, 0.1, 250.0), (0.9, 0.03, 90.0)]))
        views = [(tool, {}) for tool in toolstate.TOOL_IDS]
        views += [("light", {"light": {"view": "object"}}), ("check", {"check": {"view": "print"}})]
        for tool, settings in views:
            state.set("tabs", open=tool)
            for part, patch in settings.items():
                state.set(part, **patch)
            self.docker.tools.pick((0.55, 0.08, 40.0))
            settle(self.docker)
            self.wait(0.3)  # a tool that has just opened takes its height once more
            with self.subTest(tool=tool, **settings):
                self.assertEqual(self.moved_by(lambda: self.docker.tools.pick((0.55, 0.08, 60.0))), set())

    def moved_by(self, change):
        """Which widgets of the docker come, go or change their size; words may take more or less room in their line."""
        event, docker, seen = self.core.QEvent.Type, self.docker, set()
        kinds = {event.Show: "show", event.Hide: "hide", event.Resize: "resize"}
        labels = self.widgets.QLabel

        class Watch(self.core.QObject):
            def eventFilter(self, widget, e):
                if e.type() in kinds and not isinstance(widget, labels):
                    seen.add((kinds[e.type()], type(widget).__name__))
                return False

        watch = Watch()
        for widget in docker.findChildren(self.widgets.QWidget):
            widget.installEventFilter(watch)
        change()
        settle(docker)
        for widget in docker.findChildren(self.widgets.QWidget):
            widget.removeEventFilter(watch)
        return seen

    # ---- keys ----

    def test_the_arrows_are_not_krita_shortcuts_where_the_docker_uses_them(self):
        d = self.docker
        mix, light = self.open("mix"), self.open("light")
        fields = (d.num_fields[0], d.value_field, light.findChildren(type(d.value_field))[0])
        sliders = light.findChildren(self.widgets.QSlider)[:1]
        for widget in (d.area, d.wheel, d.bar, mix.bar, d.model_box, *fields, *sliders):
            with self.subTest(widget=type(widget).__name__):
                self.assertTrue(self.keeps(widget, "Key_Up") or widget is mix.bar)
                self.assertTrue(self.keeps(widget, "Key_Left"))
                self.assertTrue(self.keeps(widget, "Key_Right", "ShiftModifier"))
                if widget not in fields:  # there Ctrl goes from word to word
                    self.assertFalse(self.keeps(widget, "Key_Left", "ControlModifier"))

    # ---- fields ----

    def test_a_click_that_slips_still_selects_the_number(self):
        field = self.docker.num_fields[0]
        self.press(field, (10, 8))
        self.mouse(field, "MouseMove", (13, 8))
        self.release(field, (13, 8))
        self.assertEqual(field.selectedText(), field.text())
        self.press(field, (4, 8))  # a second click puts the caret
        self.release(field, (4, 8))
        self.assertEqual(field.selectedText(), "")

    def test_after_enter_the_keyboard_stays_in_the_number(self):
        for style in ("square", "wheel", "sliders"):
            self.docker.style_buttons[style].click()
            settle(self.docker)
            field = self.docker.num_fields[1]
            self.press(field, (10, 8))
            self.release(field, (10, 8))
            self.type(field, "42")
            self.key(field, "Key_Return")
            settle(self.docker)
            with self.subTest(style=style):
                self.assertIs(self.docker.focusWidget(), field)
                self.assertEqual((field.text(), field.selectedText()), ("42", "42"))

    def test_enter_on_an_untouched_number_changes_nothing(self):
        before = self.session.value
        field = self.docker.num_fields[0]
        self.press(field, (10, 8))
        self.release(field, (10, 8))
        self.key(field, "Key_Return")
        self.assertEqual(self.session.value, before)

    def test_a_fields_own_menu_leaves_what_is_typed(self):
        popup, other = self.Qt.FocusReason.PopupFocusReason, self.Qt.FocusReason.OtherFocusReason
        out = self.core.QEvent.Type.FocusOut
        for field in (self.docker.num_fields[0], self.docker.colour_edit):
            before = self.session.value
            self.press(field, (10, 8))
            self.release(field, (10, 8))
            field.selectAll()
            self.type(field, "77")
            field.focusOutEvent(self.gui.QFocusEvent(out, popup))
            with self.subTest(field=type(field).__name__):
                self.assertEqual((field.text(), self.session.value), ("77", before))
            field.focusOutEvent(self.gui.QFocusEvent(out, other))

    def test_esc_puts_the_colour_code_back(self):
        field = self.docker.colour_edit
        code = field.text()
        self.press(field, (10, 8))
        self.release(field, (10, 8))
        self.type(field, "77")
        self.assertTrue(self.keeps(field, "Key_Escape"))
        self.key(field, "Key_Escape")
        self.assertEqual((field.text(), field.selectedText()), (code, code))
        self.assertFalse(self.keeps(field, "Key_Escape"))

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

    def test_the_wheel_passes_over_the_model(self):
        box = self.docker.model_box
        before = box.currentIndex()
        turn = self.gui.QWheelEvent(
            self.core.QPointF(5, 5),
            self.core.QPointF(5, 5),
            self.core.QPoint(),
            self.core.QPoint(0, -120),
            self.Qt.MouseButton.NoButton,
            self.Qt.KeyboardModifier.NoModifier,
            self.Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.widgets.QApplication.sendEvent(box, turn)
        self.assertEqual(box.currentIndex(), before)

    def test_the_notes_wait_for_the_release(self):
        """A note that comes or goes moves what is under it: never between a press and its release."""
        with self.held_button("docker") as let_go:
            self.session.message = "That is no colour"
            self.docker.refresh()
            settle(self.docker)
            self.assertTrue(self.docker.note.isHidden())
            let_go()
            self.wait(0.1)
            self.assertFalse(self.docker.note.isHidden())

    def test_the_message_of_the_tools_stays_until_the_release(self):
        tools = self.docker.tools
        with self.held_button("tools") as let_go:
            tools.say("Ramp added")
            tools._notice_timer.start(1)
            self.wait(0.05)
            self.assertFalse(tools.notice.isHidden())
            let_go()
            self.wait(0.3)
            self.assertTrue(tools.notice.isHidden())

    @contextlib.contextmanager
    def held_button(self, module):
        """As if a mouse button were down, for one file of the plugin; what it gives is called to let go."""
        buttons = [self.Qt.MouseButton.LeftButton]
        module = sys.modules["ok_picker." + module]
        real = module.QApplication
        module.QApplication = type("Held", (), {"mouseButtons": staticmethod(lambda: buttons[0])})
        try:
            yield lambda: buttons.__setitem__(0, self.Qt.MouseButton.NoButton)
        finally:
            module.QApplication = real

    def wait(self, seconds):
        loop = self.core.QEventLoop()
        self.core.QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    def test_the_arrows_on_the_mix_bar_show_in_recent(self):
        mix = self.open("mix")
        settle(self.docker)
        self.press(mix.bar, (100, 6))
        self.release(mix.bar, (100, 6))
        for _ in range(5):
            self.key(mix.bar, "Key_Left")
        shown = [c for c in self.docker.recent_row.cells if c]
        self.assertEqual(shown[0][1].lower(), self.session.recent[0])

    def test_another_theme_reaches_every_part(self):
        """Krita changes its theme while it runs: under a style sheet the docker kept dark words on a dark ground."""
        app = self.widgets.QApplication.instance()
        self.addCleanup(app.setPalette, app.palette())
        colour, roles = self.gui.QColor, self.gui.QPalette.ColorRole
        self.open("palette")
        self.docker.show_sheet()
        settle(self.docker)
        theme = self.gui.QPalette(colour("#3a3a3a"), colour("#474747"))
        app.setPalette(theme)
        settle(self.docker)
        kept = [w for w in self.docker.findChildren(self.widgets.QWidget) if not getattr(w, "isChecked", bool)()]
        for role in (roles.WindowText, roles.Button, roles.Base):
            wanted = {w: theme.color(w.palette().currentColorGroup(), role) for w in kept}
            behind = {type(w).__name__ for w in kept if w.palette().color(role) != wanted[w]}
            self.assertEqual(behind, set(), role)

    def test_a_closed_window_leaves_the_docker_of_the_other_one_working(self):
        """Krita deletes the docker and the actions of a window that is closed; the plugin still has them in its lists."""
        sip = importlib.import_module(f"{QT}.sip")
        registry = sys.modules["ok_picker.registry"]
        second = sys.modules["ok_picker.docker"].Docker()
        actions = [self.gui.QAction() if QT == "PyQt6" else self.widgets.QAction() for _ in range(2)]
        for action in actions:
            action.setCheckable(True)
        registry.ACTIONS["value"] = list(actions)
        sip.delete(second)
        sip.delete(actions[0])
        self.docker.hold_value.click()
        self.assertEqual(self.errors, [])
        self.assertTrue(self.docker.hold_value.isChecked())
        self.assertTrue(actions[1].isChecked())
        ramp = self.open("ramp")
        self.assertEqual(self.errors, [])
        self.assertTrue(ramp.isVisible())


if __name__ == "__main__":
    unittest.main()
