"""Driving the docker: Qt events sent straight to its widgets, never real input, and a watch on what it writes to Krita."""

from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtGui import QFocusEvent, QKeyEvent, QMouseEvent
from PyQt5.QtWidgets import QApplication
from . import live
from .krita_side import gap16, krita_rgb16
from .report import Stat, wait, wait_until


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


ALT = Qt.AltModifier


FIXED = (0.62, 0.13, 30.0)  # the colour the screenshots are taken at (OKLCH)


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


def leave(edit):
    """The keyboard goes elsewhere."""
    QApplication.sendEvent(edit, QFocusEvent(QEvent.FocusOut, Qt.MouseFocusReason))
    wait(30)


def set_style(style):
    live.D.style_buttons[style].click()
    wait(30)


def set_model(model):
    live.D.model_box.setCurrentIndex(live.D.model_box.findData(model))
    wait(30)


def set_plane(pid):
    live.D.plane_buttons[pid].click()
    wait(30)


def set_holds(value=None, hue=None):
    if value is not None and live.D.hold_value.isChecked() != value:
        live.D.hold_value.click()
    if hue is not None and live.D.hold_hue.isChecked() != hue:
        live.D.hold_hue.click()
    wait(30)


def reset_docker(style="square", model="hsb", plane="lc"):
    set_holds(False, False)
    set_style(style)
    set_model(model)
    set_plane(plane)


def put_colour(oklch):
    """Make a colour the docker's own, exactly (as a typed colour would), and wait for Krita to have it."""
    live.S.state.retarget(tuple(oklch))
    live.S.push()
    live.D.refresh()
    wait(20)


def area_pt(u, v, widget=None):
    w = widget or live.D.area
    r = w.art_rect()
    return r.left() + u * r.width(), r.top() + (1 - v) * r.height()


def wheel_area_pt(u, v):
    geo, ox, oy = live.D.wheel.geometry_box()
    r = live.D.wheel.square_rect(geo, ox, oy)
    return r.left() + u * r.width(), r.top() + (1 - v) * r.height()


def wheel_ring_pt(hue):
    geo, ox, oy = live.D.wheel.geometry_box()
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
        self._orig = live.S.io.write
        w = self

        def write(rgb16):
            w.writes.append(tuple(rgb16))
            return w._orig(rgb16)

        live.S.io.write = write
        self._view = live.WIN.activeView()
        self._slot = lambda: setattr(w, "emits", w.emits + 1)
        self._view.foregroundColorChanged.connect(self._slot)
        self.bad = []
        self.steps = 0
        self.err = Stat()

    def agree(self, label=""):
        """Krita's colour against what the docker meant to give it (within one 16-bit step)."""
        wait(2)
        self.steps += 1
        g = gap16(krita_rgb16(), live.S.rgb16())
        self.err.add(g)
        if g > 1:
            self.bad.append((label, krita_rgb16(), live.S.rgb16()))
        return g <= 1

    def reset(self):
        self.writes, self.emits = [], 0

    def close(self):
        live.S.io.write = self._orig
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


def floating(width, height=900):
    """The docker as a window of its own, no higher than the screen: on a scaled display that is less than 900."""
    height = min(height, QApplication.primaryScreen().availableGeometry().height() - 100)
    if not live.D.isFloating():
        live.D.setFloating(True)
        wait(300)
    live.D.resize(width, height)
    wait(250)


def settle_tools():
    """Until the open tool has shown everything it works out in the background."""
    wait(60)
    wait_until(lambda: not live.D.tools.jobs.busy() and not live.D.tools._timer.isActive(), 15)
    wait(60)
