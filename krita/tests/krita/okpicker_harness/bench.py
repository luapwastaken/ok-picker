"""What the walks of phase 3 share: the docker's state before and after a press, a stand-in for the clipboard (the job
forbids the real one), and the ways to reach a control as a person does."""

import copy
import json

from PyQt5.QtCore import QEvent, QObject, QPoint
from PyQt5.QtWidgets import QApplication, QMenu, QToolButton

from . import live
from .drive import put_colour
from .krita_side import fg_srgb
from .report import check, log


class Clipboard:
    """Takes the text the plugin copies, and gives what a walk put in it."""

    def __init__(self):
        self.held = ""

    def text(self):
        return self.held

    def setText(self, text):
        self.held = text


class Application:
    """QApplication as the plugin sees it, with the clipboard above."""

    clip = Clipboard()

    def __getattr__(self, name):
        return getattr(QApplication, name)

    def clipboard(self):
        return self.clip


CLIP = Application.clip


def lend_clipboard():
    from ok_picker import docker, tool_layers, tool_palette

    for module in (docker, tool_layers, tool_palette):
        module.QApplication = Application()


class Ear(QObject):
    """Notes the mouse, key, focus and size events a widget gets."""

    KINDS = {
        QEvent.MouseButtonPress: "press",
        QEvent.MouseButtonRelease: "release",
        QEvent.MouseMove: "move",
        QEvent.MouseButtonDblClick: "double",
        QEvent.KeyPress: "key",
        QEvent.ShortcutOverride: "override",
        QEvent.FocusIn: "focus in",
        QEvent.FocusOut: "focus out",
        QEvent.Wheel: "wheel",
        QEvent.ContextMenu: "context menu",
        QEvent.WindowActivate: "activate",
        QEvent.WindowDeactivate: "deactivate",
        QEvent.Resize: "resize",
        QEvent.Hide: "hide",
    }

    def __init__(self, widget):
        super().__init__(widget)
        self.heard = []
        widget.installEventFilter(self)

    def eventFilter(self, _widget, event):
        kind = self.KINDS.get(event.type())
        if kind:
            self.heard.append(kind)
        return False


# ── what there is ───────────────────────────────────────────────────────────────────────────────


def tool_parts():
    """Every part of what the tools keep, by name."""
    from ok_picker import toolstate

    return {part: getattr(live.D.tools.state, part) for part in toolstate._PARTS}


def sections():
    return {tid: tool.opened for tid, tool in live.D.tools.made.items()}


def known():
    """Everything a press may change, as text to compare: the settings, the colour, the tools, what is open."""
    d, s = live.D, live.D.session
    vary = d.tools.made.get("vary")
    ramp = d.tools.made.get("ramp")
    popup = QApplication.activePopupWidget()
    return {
        "settings": s.settings(),
        "colour": [round(v, 6) for v in s.value],
        "krita": fg_srgb(),
        "previous": s.previous,
        "message": s.message,
        "parts": json.dumps(tool_parts(), default=str),
        "sections": sections(),
        "chosen": [vary and vary.at, ramp and ramp.curves.channel],
        "sheet": d.sheet is not None,
        "popup": popup is not None,
        "modal": QApplication.activeModalWidget() is not None,
        "notice": d.tools.notice_words.text() if d.tools.notice.isVisible() else None,
        "clipboard": CLIP.held,
    }


def changed(before, after):
    return [k for k in before if before[k] != after[k]]


class Kept:
    """The docker as it was, to go back to after a press."""

    def __init__(self):
        s = live.D.session
        self.parts = copy.deepcopy(tool_parts())
        self.session = (s.style, s.model, s.plane, s.copy_format, list(s.recent), s.previous)
        self.holds = (s.state.value_lock, s.state.hue_lock)
        self.value = s.value
        self.sections = sections()

    def back(self):
        d, s = live.D, live.D.session
        while QApplication.activePopupWidget() is not None:
            QApplication.activePopupWidget().close()
        if d.sheet is not None:
            d.sheet.findChildren(type(d.max_button))[0].click()
        s.style, s.model, s.plane, s.copy_format = self.session[:4]
        s.state.value_lock, s.state.hue_lock = self.holds
        put_colour(self.value)
        s.recent, s.previous = list(self.session[4]), self.session[5]
        s.message = None
        for part, was in self.parts.items():
            d.tools.state.set(part, **copy.deepcopy(was))
        for tid, opened in self.sections.items():
            d.tools.made[tid].opened = opened
        d.tools.notice.hide()
        CLIP.held = ""
        d.refresh()
        d.tools.refresh()


# ── reaching a control ──────────────────────────────────────────────────────────────────────────


def viewport():
    return live.D.scroll.viewport()


def in_view(widget, y=None):
    """How far a widget's point is outside the part of the docker that shows: 0 when it can be pressed."""
    view = viewport()
    at = widget.mapTo(view, QPoint(0, round(widget.height() / 2 if y is None else y))).y()
    margin = min(12, view.height() // 4)
    if at < margin:
        return at - margin
    if at > view.height() - margin:
        return at - (view.height() - margin)
    return 0


def bring(hand, widget, y=None):
    """Turns the wheel over the docker's edge until the widget shows. False when it does not get there."""
    inside = hand.on_gui(lambda: widget.window() is live.D.window() and live.D.scroll.isAncestorOf(widget))
    if not inside:
        return True
    for _ in range(60):
        gap = hand.on_gui(lambda: in_view(widget, y))
        if not gap:
            return True
        before = hand.on_gui(lambda: live.D.scroll.verticalScrollBar().value())
        edge = hand.on_gui(lambda: (2, viewport().height() // 2))
        hand.wheel(hand.spot(viewport(), *edge), -1 if gap > 0 else 1)
        if hand.on_gui(lambda: live.D.scroll.verticalScrollBar().value()) == before:
            return False
    return False


def button_named(inside, words):
    """The first button under `inside` with these words."""
    return next(b for b in inside.findChildren(QToolButton) if b.text() == words)


def click(hand, widget, x=None, y=None, **how):
    """Brings a widget into view and clicks it. The place it was pressed and where it was once let go are compared."""
    bring(hand, widget, y)
    point = hand.spot(widget, x, y)
    there = hand.widget_at(point)
    if there is not widget and not hand.on_gui(lambda: there is not None and widget.isAncestorOf(there)):
        log("NOT ON TOP", type(widget).__name__, "covered by", type(there).__name__)
    hand.click(point, **how)
    return point


def menus():
    """The menus that are open, outermost first."""

    def depth(menu):
        above = menu.parentWidget()
        return depth(above) + 1 if isinstance(above, QMenu) else 0

    opened = [w for w in QApplication.topLevelWidgets() if isinstance(w, QMenu) and w.isVisible()]
    return sorted(opened, key=depth)


def menu_lines(menu):
    """(index, words, action) of the lines of a menu that can be chosen."""
    return [(i, a.text().replace("&&", "&"), a) for i, a in enumerate(menu.actions()) if not a.isSeparator()]


def line_spot(hand, menu, action):
    rect = hand.on_gui(lambda: menu.actionGeometry(action))
    return hand.spot(menu, rect.x() + min(60, rect.width() // 2), rect.center().y())


def choose(hand, *words):
    """Presses the lines with these words in the open menu, one menu inside another."""
    for depth, word in enumerate(words):
        hand.until(lambda depth=depth: len(menus()) > depth)
        found = hand.on_gui(lambda depth=depth: [(menus()[-1], a) for _i, t, a in menu_lines(menus()[-1])])
        menu, action = next((m, a) for m, a in found if hand.on_gui(lambda a=a: a.text().startswith(word)))
        hand.click(line_spot(hand, menu, action))
    hand.rest()


def settle(hand, seconds=15):
    """Until the tools have shown everything they work out in the background."""
    hand.rest(0.06)
    hand.until(lambda: not live.D.tools.jobs.busy() and not live.D.tools._timer.isActive(), seconds)
    hand.rest(0.06)


def expect(name, got, want):
    return check(name, got == want, "%r, expected %r" % (got, want))
