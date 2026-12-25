"""The hand with the pen of a tablet instead of the mouse. Krita gets two things from each move of a pen: a tablet event, and
the mouse message Windows makes of it (this Qt makes no mouse event of its own when no widget takes the tablet event).
The first is given to Qt where its platform plugin gives it, with a window, a place and a pressure
(`QWindowSystemInterface::handleTabletEvent`); the second is posted as in hand.py. The wheel and the keyboard are as there."""

import ctypes
import os
from ctypes import wintypes

from PyQt5 import sip
from PyQt5.QtWidgets import QApplication

from .hand import Hand, user32

STYLUS, PEN, SERIAL = 2, 1, 4711
BUTTON_BITS = {"left": 1, "right": 2}  # the tip and the button on the shaft, as Qt::MouseButton
KEY_BITS = {"shift": 0x02000000, "ctrl": 0x04000000, "alt": 0x08000000}  # as Qt::KeyboardModifier
POSITION = ctypes.c_double * 2
HANDLE_TABLET_EVENT = (
    "_ZN22QWindowSystemInterface17handleTabletEventEP7QWindowRK7QPointFS4_ii"
    "6QFlagsIN2Qt11MouseButtonEEdiiddixS5_INS6_16KeyboardModifierEE"
)


def _tablet_event():
    """Qt has no Python name for it, so it is taken from Krita's own Qt5Gui.dll."""
    qt = ctypes.CDLL(os.path.join(QApplication.applicationDirPath(), "Qt5Gui.dll"))
    whole, real, pointer = ctypes.c_int, ctypes.c_double, ctypes.c_void_p
    give = getattr(qt, HANDLE_TABLET_EVENT)
    give.argtypes = [
        *(pointer, pointer, pointer, whole, whole, whole),
        *(real, whole, whole, real, real, whole, ctypes.c_longlong, whole),
    ]
    give.restype = ctypes.c_bool
    return give


class Pen(Hand):
    def __init__(self):
        super().__init__()
        self.give = _tablet_event()
        self.pressed_on = None  # (window, its QWindow) from the press to the release

    def _under(self):
        """The window under the pen, or the one it was pressed on, and Qt's own object for it."""
        if self.pressed_on:
            return self.pressed_on
        window = user32.WindowFromPoint(wintypes.POINT(*self.at))

        def find():
            for top in QApplication.topLevelWidgets():
                if top.isVisible() and top.windowHandle() is not None and int(top.winId()) == window:
                    return sip.unwrapinstance(top.windowHandle())
            return None

        return window, self.on_gui(find)

    def _tell(self, buttons):
        """The tablet event. A hand never presses evenly."""
        window, qt_window = self._under()
        if not qt_window:
            return
        inside = wintypes.POINT(*self.at)
        user32.ScreenToClient(window, ctypes.byref(inside))
        local, screen = POSITION(inside.x, inside.y), POSITION(*self.at)
        down = sum(BUTTON_BITS[b] for b in buttons)
        pressure = 0.4 + 0.2 * (sum(self.at) % 3) if buttons else 0.0
        keys = sum(KEY_BITS[k] for k in self.holding)
        tilt = (0, 0, 0.0, 0.0, 0)
        self.give(qt_window, local, screen, STYLUS, PEN, down, pressure, *tilt, SERIAL, keys)

    def move(self, point):
        self.at = (int(point[0]), int(point[1]))
        self._tell(self.down_buttons)
        super().move(point)

    def press(self, button="left"):
        under = self._under()
        self._tell([*self.down_buttons, button])
        super().press(button)
        self.pressed_on = under

    def release(self, button="left"):
        self._tell([b for b in self.down_buttons if b != button])
        super().release(button)
        if not self.down_buttons:
            self.pressed_on = None
