"""What somebody new to the docker needs without help: the colour in sight, tools that paint, a way back, words that can be
read in each of Krita's themes, and nothing cut off at any width."""

from collections import Counter

from PyQt5.QtCore import QPoint, QRect, QSize
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QStyle,
    QStyleOptionComboBox,
    QStyleOptionFrame,
    QToolButton,
    QWidget,
)

from . import live
from .bench import button_named, choose, click, menu_lines, menus, settle
from .drive import floating, put_colour, set_model
from .oracle import contrast
from .report import K, check, wait
from .walk_crawl import base_state, views
from .walk_menus import show_tool

BLUE = (0.5, 0.15, 260.0)
GREEN = (0.7, 0.15, 145.0)
READABLE = 4.5  # WCAG's contrast for words


def hex_of(colour):
    from ok_picker.space import hex_of as text

    return text(tuple(colour))


def close_parts():
    if live.D.sheet is not None:
        button_named(live.D.sheet, "Done").click()


# ── the colour, Vary, Mix and the presets ───────────────────────────────────────────────────────


def run_usable(hand):
    colour_in_sight(hand)
    vary_paints(hand)
    mix_follows(hand)
    mix_end_menu(hand)
    presets_undone(hand)


def colour_in_sight(hand):
    """The current colour stands by its code, and the recent ones show, in a docker as small as a new one."""
    ask, d = hand.on_gui, live.D
    for preset in ("full", "compact"):
        ask(lambda preset=preset: (d.tools.state.use_preset(preset), put_colour(GREEN)))
        settle(hand)
        shown = ask(lambda: [w.isVisible() for w in (d.swatch, d.recent_row)])
        check("%s: the current colour and the recent ones show" % preset, shown == [True, True], shown)
        painted = ask(lambda: d.swatch.grab().toImage().pixelColor(8, 8).name())
        check("%s: ... and the patch is the current colour" % preset, painted == hex_of(GREEN), painted)
    ask(base_state)


def vary_paints(hand):
    """A press on a colour of a card paints with it and chooses the card; the cards stay as they are."""
    ask, d = hand.on_gui, live.D
    show_tool(hand, "vary")
    for colour in (BLUE, GREEN):
        ask(lambda colour=colour: put_colour(colour))
        settle(hand)
        first = ask(lambda: [hex_of(c) for c in d.tools.made["vary"].cells[0][1][0]])
        check("Vary starts from the current colour", ask(live.S.hex).lower() in first, (ask(live.S.hex), first))
    for mode in ("colours", "light"):
        ask(lambda mode=mode: d.tools.state.set("vary", mode=mode, path=[]))
        show_tool(hand, "vary")
        vary = d.tools.made["vary"]
        cards = ask(lambda: [rows for _cell, rows in vary.cells])
        wanted, count = hex_of(cards[3][0][1]), len(cards[3][0])
        card = vary.cell_buttons[3]
        click(hand, card, ask(card.width) * 1.5 / count, 8)
        settle(hand)
        now = ask(live.S.hex)
        check("Vary, %s: a press on a colour paints with it" % mode, now.lower() == wanted, (now, wanted))
        check("Vary, %s: ... and chooses the card" % mode, ask(card.isChecked))
        check("Vary, %s: ... and the cards stay" % mode, ask(lambda: [rows for _c, rows in vary.cells]) == cards)


def ends_of_mix():
    return [hex_of(c) for c in (live.D.tools.made["mix"].a, live.D.tools.made["mix"].b)]


def mix_follows(hand):
    """Until they are set by hand the ends are the current and the background colour; picking a step moves neither."""
    ask, d = hand.on_gui, live.D
    ask(lambda: d.tools.state.set("mix", end_a=None, end_b=None))
    ask(lambda: put_colour(BLUE))
    show_tool(hand, "mix")
    ask(lambda: put_colour(GREEN))
    settle(hand)
    background = ask(lambda: hex_of(d.tools.background()))
    ends = ask(ends_of_mix)
    check("Mix: the ends follow the current and the background colour", ends == [hex_of(GREEN), background], ends)
    chips = d.tools.made["mix"].chips
    click(hand, chips, ask(lambda: chips.rect_of(2).center().x()), 8)
    settle(hand)
    now = ask(live.S.hex).lower()
    check("Mix: a step paints", now != hex_of(GREEN), now)
    check("Mix: ... and moves neither end", ask(ends_of_mix) == ends, ask(ends_of_mix))


def mix_end_menu(hand):
    """An end's menu: follow first, then the recent colours; a colour chosen there stays until it follows again."""
    ask, d = hand.on_gui, live.D
    ask(lambda: (put_colour(GREEN), d.tools.state.set("mix", end_a=None)))
    ask(lambda: setattr(live.S, "recent", [hex_of(BLUE)]))
    show_tool(hand, "mix")
    end = d.tools.made["mix"].ends[0]
    click(hand, end)
    lines = ask(lambda: [words for _i, words, _a in menu_lines(menus()[0])])
    check("Mix: an end's menu begins with following", lines[0] == "Follow current colour", lines)
    recent = hex_of(BLUE).upper()
    check("Mix: ... and has the recent colours", recent in lines, lines)
    if recent not in lines:
        hand.key("Esc")
        return
    choose(hand, recent)
    ask(lambda: put_colour(GREEN))
    settle(hand)
    check("Mix: a colour chosen there stays", ask(ends_of_mix)[0] == hex_of(BLUE), ask(ends_of_mix))
    click(hand, end)
    choose(hand, "Follow current colour")
    settle(hand)
    check("Mix: ... until the end follows again", ask(ends_of_mix)[0] == hex_of(GREEN), ask(ends_of_mix))


def presets_undone(hand):
    """Two presets in Parts, one after the other: Undo gives back the parts there were before the first."""
    ask, d = hand.on_gui, live.D
    ask(lambda: (d.tools.state.place("tints", "off"), d.show_sheet()))
    mine = ask(lambda: dict(d.tools.state.parts))
    for words in ("Minimal", "Compact"):
        click(hand, ask(lambda words=words: button_named(d.sheet, words)))
        settle(hand)
    check("Parts: a preset changes them", ask(lambda: dict(d.tools.state.parts)) != mine)
    offered = ask(lambda: d.tools.notice.isVisible() and d.tools.undo.isVisible())
    check("Parts: ... and offers Undo", offered)
    if offered:
        click(hand, d.tools.undo)
        settle(hand)
    now = ask(lambda: dict(d.tools.state.parts))
    check("Parts: ... which gives back the ones before the first preset", now == mine, now)
    click(hand, ask(lambda: button_named(d.sheet, "Done")))
    ask(base_state)


# ── words that can be read ──────────────────────────────────────────────────────────────────────


def contrast_in(image, rect):
    """The contrast of the words in a part of a picture: its most frequent colour against the one furthest from it."""
    ratio = image.devicePixelRatio()
    at = QRect((QPoint(rect.topLeft()) * ratio), QSize(rect.size()) * ratio)
    pixels = Counter(image.pixel(x, y) for x in range(at.left(), at.right()) for y in range(at.top(), at.bottom()))
    ground, *others = (QColor(rgb).getRgbF()[:3] for rgb, _count in pixels.most_common())
    return max((contrast(ground, rgb) for rgb in others), default=1.0)


def words_of(widget):
    """Where a widget has words, inside it: a caption's line only, since the colours beside it are not words."""
    from ok_picker.toolkit import BandButton, Pick

    high = widget.fontMetrics().height()
    if isinstance(widget, BandButton):
        return widget.caption and QRect(5, widget.height() - high - 4, widget.width() - 10, high)
    if isinstance(widget, Pick):
        return QRect(5, 3, widget.width() - 9, (widget.height() - 6) // 2)
    return widget.text() and widget.icon().isNull() and widget.rect().adjusted(5, 4, -5, -4)


def plain_contrast():
    """The contrast of the words on a button as Krita's style draws it by itself, in the theme's own colours."""
    plain = live.D.match_button
    return contrast_in(plain.grab().toImage(), words_of(plain))


def hard_to_read(inside, enough):
    """(words, contrast) of the buttons and faint labels under `inside` that are harder to read than they may be."""
    from ok_picker.toolkit import Words

    image, found = inside.grab().toImage(), []
    for widget in inside.findChildren(QToolButton) + [w for w in inside.findChildren(Words) if w.faint]:
        if not widget.isVisible() or not widget.isEnabled():
            continue
        rect = widget.rect() if isinstance(widget, Words) and widget.text() else words_of(widget)
        if not rect:
            continue
        ratio = contrast_in(image, rect.translated(widget.mapTo(inside, QPoint(0, 0))))
        if ratio < enough:
            found.append((widget.toolTip() or widget.text(), round(ratio, 2)))
    return found


def themes():
    return [a for a in K.action("theme_menu").menu().actions() if a.text() and a.isCheckable()]


def run_words(hand):
    """In every theme Krita has, on buttons, chosen or not, and in small labels."""
    ask = hand.on_gui
    first = ask(lambda: next(a for a in themes() if a.isChecked()))
    for theme in ask(themes):
        ask(lambda theme=theme: (theme.trigger(), wait(600)))
        ask(base_state)
        settle(hand)
        name = ask(lambda theme=theme: theme.text().replace("&", ""))
        plain = ask(plain_contrast)
        check("%s: the words on Krita's own buttons can be read" % name, plain >= 4, round(plain, 2))
        enough = min(READABLE, 0.9 * plain)  # Krita blender has less than that on its own buttons
        found = {}
        for change, inside in ask(views).values():
            ask(lambda change=change: (close_parts(), base_state(), change()))
            settle(hand)
            found.update(ask(lambda inside=inside: hard_to_read(inside(), enough)))
        check("%s: every word can be read, contrast %.2f and more" % (name, enough), not found, found)
    ask(lambda: (close_parts(), first.trigger(), wait(600), base_state()))


# ── nothing cut off ─────────────────────────────────────────────────────────────────────────────


def room_in(widget):
    """(what a widget shows, how wide that is, how much room it has), or None where it has no words of its own."""
    from ok_picker.toolkit import Drawn, Words

    style, wide = widget.style(), widget.fontMetrics().horizontalAdvance
    if isinstance(widget, (Drawn, Words)):
        return None  # their words end in dots, and show whole as a tooltip
    if isinstance(widget, QLineEdit):
        option = QStyleOptionFrame()
        widget.initStyleOption(option)
        inside = style.subElementRect(QStyle.SE_LineEditContents, option, widget).width() - 4
        return widget.text(), wide(widget.text()), inside
    if isinstance(widget, QComboBox):
        option = QStyleOptionComboBox()
        widget.initStyleOption(option)
        inside = style.subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, widget).width()
        return widget.currentText(), wide(widget.currentText()), inside
    if isinstance(widget, QToolButton):
        icon = 0 if widget.icon().isNull() else widget.iconSize().width() + 4
        return widget.text(), wide(widget.text()) + icon, widget.width() - 4
    if isinstance(widget, QCheckBox):
        return widget.text(), widget.sizeHint().width(), widget.width()
    if isinstance(widget, QLabel) and not widget.wordWrap():
        return widget.text(), wide(widget.text()), widget.width()
    return None


def cut_off():
    """What of the docker shows less than its whole text, or reaches over its edge."""
    d, found = live.D, {}
    for widget in d.widget().findChildren(QWidget):
        if not widget.isVisible():
            continue
        room = room_in(widget)
        if room and room[0] and room[1] > room[2]:
            found[type(widget).__name__ + " " + room[0]] = "%d of %d px" % (room[2], room[1])
        right = widget.mapTo(d.widget(), QPoint(widget.width(), 0)).x()
        if right > d.widget().width() and d.scroll.isAncestorOf(widget):
            found[type(widget).__name__ + " over the edge"] = right - d.widget().width()
    return found


def sweep(hand, name, widths):
    """The docker at each width, or as near to it as it goes: nothing in it is cut off."""
    bad = {}
    narrowest = hand.on_gui(lambda: (live.D.resize(1, 900), wait(30), live.D.width())[-1])
    check("%s: the docker can be made as narrow as 240 px" % name, narrowest <= 240, narrowest)
    for width in widths:
        hand.on_gui(lambda width=width: (live.D.resize(width, 900), wait(15)))
        found = hand.on_gui(lambda: (live.D.width(), cut_off()))
        for what, how in found[1].items():
            bad.setdefault(what, (found[0], how))
    check("%s: nothing is cut off at any width" % name, not bad, bad)


def widest_colours():
    """The colours with the widest codes and numbers."""
    from ok_picker.models import hex_to_oklch

    return {"#DDADDA": hex_to_oklch("#ddadda"), "#FFFFFF": hex_to_oklch("#ffffff"), "#0000FF": hex_to_oklch("#0000ff")}


def run_widths(hand):
    """Every view from the narrowest docker there can be to a wide one, with the widest codes and numbers."""
    ask, d = hand.on_gui, live.D
    ask(lambda: floating(340, 900))
    widths = [*range(60, 400, 9), *range(400, 621, 22)]
    for name, (change, _inside) in ask(views).items():
        ask(lambda change=change: (close_parts(), base_state(), change()))
        ask(lambda: put_colour(widest_colours()["#DDADDA"]))
        settle(hand)
        sweep(hand, name, widths)
    ask(lambda: (close_parts(), base_state(), d.style_buttons["sliders"].click()))
    for model in ask(lambda: [d.model_box.itemData(i) for i in range(d.model_box.count())]):
        for code, colour in widest_colours().items():
            ask(lambda model=model, colour=colour: (set_model(model), put_colour(colour)))
            sweep(hand, "sliders, %s, %s" % (model, code), widths[:24])
    ask(lambda: (floating(340, 900), base_state()))
