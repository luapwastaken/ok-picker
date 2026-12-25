"""What somebody new to the docker needs to see and find without help."""

import sys
import unittest

import test_hand
from test_tools_ui import QT, settle

BLUE = (0.5, 0.15, 260.0)
GREEN = (0.7, 0.15, 145.0)
# Krita's own themes: the window, a button, their words, the highlight and its words (share/color-schemes)
THEMES = {
    "dark": ("#474747", "#363636", "#c8c8c8", "#53728e", "#ebebeb"),
    "darker": ("#323232", "#2d2d2d", "#ebebeb", "#53728e", "#ffffff"),
    "bright": ("#d4d4d4", "#e4e4e4", "#282828", "#5c90bc", "#f0f0f0"),
    "neutral": ("#808080", "#888888", "#0a0a0a", "#2a5b8f", "#b4b4b4"),
    "blender": ("#303030", "#545454", "#ebebeb", "#5983c5", "#ffffff"),
    "orange": ("#1f1f1f", "#1f1f1f", "#f7f7f7", "#ffa200", "#2c1b00"),
}


@unittest.skipUnless(QT, "no PyQt here")
class Usable(unittest.TestCase):
    hand = test_hand.Hand
    setUpClass, tearDownClass = classmethod(hand.setUpClass.__func__), classmethod(hand.tearDownClass.__func__)
    setUp, tearDown = hand.setUp, hand.tearDown
    mouse, press, release, open = hand.mouse, hand.press, hand.release, hand.open

    def hex(self, colour):
        return sys.modules["ok_picker.space"].hex_of(tuple(colour))

    def set_colour(self, colour):
        self.docker._gesture(lambda s: s.choose(colour))
        settle(self.docker)

    def click(self, widget, x, y):
        self.press(widget, (x, y))
        self.release(widget, (x, y))
        settle(self.docker)

    def test_the_first_start_is_the_usual_square(self):
        self.assertEqual((self.session.style, self.session.model), ("square", "hsb"))

    def test_the_current_colour_and_recent_show_with_the_code(self):
        """Whatever the parts: the patch beside the code is the current colour, not the one before."""
        self.set_colour(BLUE)
        self.set_colour(GREEN)
        for preset in ("full", "compact"):
            self.docker.tools.state.use_preset(preset)
            settle(self.docker)
            shown = [w.isVisible() for w in (self.docker.colour_edit, self.docker.swatch, self.docker.recent_row)]
            self.assertEqual(shown, [True, True, True], preset)
            between = self.docker.swatch.mapTo(self.docker, self.core.QPoint(0, 0)).y()
            code = self.docker.colour_edit.mapTo(self.docker, self.core.QPoint(0, 0)).y()
            self.assertLess(between - code, 2 * self.docker.colour_edit.height())

    def cards(self):
        return [rows for _cell, rows in self.docker.tools.made["vary"].cells]

    def test_vary_starts_from_the_current_colour(self):
        self.open("vary")
        for colour in (BLUE, GREEN, (0.6, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)):
            self.set_colour(colour)
            cards = [tuple(map(self.hex, rows[0])) for rows in self.cards()]
            self.assertIn(self.hex(colour), cards[0])
            self.assertEqual(len(set(cards)), 6, "six that differ")
            self.assertEqual([b.caption for b in self.docker.tools.made["vary"].cell_buttons], ["Yours"] + [""] * 5)

    def test_a_new_colour_starts_vary_again(self):
        """After More like this, and with a palette open that was saved from a card."""
        vary = self.open("vary")
        self.set_colour(BLUE)
        self.click(vary.cell_buttons[2], 2, 8)
        vary.more.click()
        settle(self.docker)
        self.assertTrue(vary.back.isVisible())
        vary.use.click()
        self.set_colour(GREEN)
        self.assertIn(self.hex(GREEN), map(self.hex, self.cards()[0][0]))
        self.assertFalse(vary.back.isVisible())
        self.assertFalse(vary.sections[1].isVisible(), "a colour has nothing to lock")
        vary.source.buttons["palette"].click()
        settle(self.docker)
        self.assertNotIn(self.hex(GREEN), map(self.hex, self.cards()[0][0]))
        self.assertTrue(vary.sections[1].isVisible())
        self.click(vary.cell_buttons[1], 9, 8)
        picked = self.hex(self.session.value)
        self.assertNotEqual(picked, self.hex(GREEN))
        vary.source.buttons["current"].click()
        settle(self.docker)
        self.assertIn(picked, map(self.hex, self.cards()[0][0]), "the colour picked from the palette's card")

    def test_a_press_on_a_colour_in_vary_paints_with_it(self):
        vary = self.open("vary")
        for mode in ("colours", "light"):
            vary.mode.buttons[mode].click()
            settle(self.docker)
            cards = [rows for _cell, rows in vary.cells]
            card, wanted = vary.cell_buttons[3], cards[3][0][1]
            count = len(cards[3][0])
            self.click(card, round(5 + (card.width() - 10) * 1.5 / count), 8)
            self.assertEqual(self.hex(self.session.value), self.hex(wanted), mode)
            self.assertTrue(card.isChecked())
            self.assertEqual([rows for _cell, rows in vary.cells], cards)
            self.click(vary.cell_buttons[4], 2, 8)
            self.assertEqual(self.hex(self.session.value), self.hex(wanted), "its edge only chooses the card")
            self.assertTrue(vary.cell_buttons[4].isChecked())

    def test_the_ends_of_mix_follow_until_they_are_set(self):
        self.set_colour(BLUE)
        mix = self.open("mix")
        self.set_colour(GREEN)
        self.assertEqual(self.hex(mix.a), self.hex(GREEN))
        self.view.back.rgb = (0.9, 0.2, 0.1)
        self.view.backgroundColorChanged.emit()
        settle(self.docker)
        self.assertEqual(self.hex(mix.b), "#e6331a")
        mix.chips.picked.emit(2)
        settle(self.docker)
        self.assertNotEqual(self.hex(self.session.value), self.hex(GREEN))
        self.assertEqual((self.hex(mix.a), self.hex(mix.b)), (self.hex(GREEN), "#e6331a"))
        self.click(mix.bar, round(mix.bar.width() * 0.8), 6)
        self.assertEqual(self.hex(mix.a), self.hex(GREEN), "nor does a press on the bar")

    def test_the_menu_of_an_end_of_mix(self):
        self.set_colour(BLUE)
        self.set_colour(GREEN)
        mix = self.open("mix")
        lines = mix.ends[0].items()
        names = [line if isinstance(line, str) else line.label for line in lines]
        self.assertEqual(names[:3], ["Follow current colour", "Pin", "Current colour"])
        self.assertIn(self.hex(BLUE).upper(), names)
        self.assertEqual(mix.ends[1].items()[0].label, "Follow background colour")
        next(line for line in lines[2:] if getattr(line, "label", "") == self.hex(BLUE).upper()).fn()
        self.set_colour((0.8, 0.1, 90.0))
        self.assertEqual(self.hex(mix.a), self.hex(BLUE), "set by hand it stays")
        mix.ends[0].items()[0].fn()
        settle(self.docker)
        self.assertEqual(self.hex(mix.a), self.hex(self.session.value))

    def test_a_preset_of_the_parts_can_be_undone_also_after_a_second_one(self):
        tools = self.docker.tools
        self.docker.show_sheet()
        self.docker.sheet.shows["tints"].click()
        mine = dict(tools.state.parts)
        for name in ("minimal", "compact"):
            self.docker.sheet.presets[name].click()
            settle(self.docker)
        self.assertNotEqual(tools.state.parts, mine)
        self.assertTrue(tools.notice.isVisible() and tools.undo.isVisible())
        tools.undo.click()
        settle(self.docker)
        self.assertEqual(tools.state.parts, mine)
        self.assertFalse(self.docker.sheet.presets["compact"].isChecked())
        self.docker.sheet.presets["compact"].click()
        self.docker.sheet.shows["recent"].click()
        settle(self.docker)
        self.assertFalse(tools.notice.isVisible(), "a part changed by hand: Undo would take that back, too")

    def test_words_are_read_easily_in_every_theme(self):
        widgets = sys.modules["ok_picker.widgets"]
        roles = self.gui.QPalette.ColorRole
        for name, colours in THEMES.items():
            window, button, words, highlight, on_highlight = map(self.gui.QColor, colours)
            theme = self.gui.QPalette(button, window)
            for role in (roles.WindowText, roles.ButtonText):
                theme.setColor(role, words)
            theme.setColor(roles.Highlight, highlight)
            theme.setColor(roles.HighlightedText, on_highlight)
            self.assertGreaterEqual(widgets.contrast(*widgets.chosen_colours(theme)), 4.5, name)
            quiet = widgets.quiet_ink(theme)
            for ground in (window, button):
                self.assertGreaterEqual(widgets.contrast(widgets.over(quiet, ground), ground), 4.5, name)


if __name__ == "__main__":
    unittest.main()
