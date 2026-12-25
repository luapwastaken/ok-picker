"""A hand at the real Krita: window messages posted to its own windows, as Windows posts them for a real mouse and
keyboard. Qt's platform plugin, focus, activation, the mouse grab and popups all take part, which they do not when a Qt
event is sent straight to a widget (drive.py).

What Windows does before it posts is done here too: the message goes to the window that has captured the mouse, else to
the one under the pointer; a press asks that window whether it wants to be active (WM_MOUSEACTIVATE); a key goes to the
window with the focus. Nothing is injected (no SendInput, no cursor position), so nothing outside this process notices.

One thing Windows gets wrong here: the real mouse is on the person's own desktop, so after every move it reports that the
mouse has left. `_Stay` keeps that from Qt for the window the hand is over, or no menu would keep its line under the
pointer; when the hand moves on to another window, the one it leaves is told.

The hand runs in a thread of its own, so a menu or a dialog that waits in a loop of its own does not stop it. Everything it
reads from Qt goes through `on_gui`."""

import ctypes
import threading
import time
import traceback
from ctypes import wintypes

from PyQt5.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, QPoint, Qt, pyqtSignal
from PyQt5.QtWidgets import QApplication

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t

WM_KEYDOWN, WM_KEYUP, WM_CHAR, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0102, 0x0104, 0x0105
WM_MOUSEACTIVATE, WM_MOUSEMOVE, WM_MOUSEWHEEL, WM_MOUSELEAVE = 0x0021, 0x0200, 0x020A, 0x02A3
MA_ACTIVATE, MA_ACTIVATEANDEAT = 1, 2
HTCLIENT, GA_ROOT = 1, 2
# button -> (down, up, double, its bit in wParam)
BUTTONS = {"left": (0x0201, 0x0202, 0x0203, 0x0001), "right": (0x0204, 0x0205, 0x0206, 0x0002)}
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
HELD = {"shift": (VK_SHIFT, 0x0004), "ctrl": (VK_CONTROL, 0x0008), "alt": (VK_MENU, 0)}
KEYS = {
    "Enter": 0x0D,
    "Esc": 0x1B,
    "Tab": 0x09,
    "Backspace": 0x08,
    "Delete": 0x2E,
    "Up": 0x26,
    "Down": 0x28,
    "Left": 0x25,
    "Right": 0x27,
    "Home": 0x24,
    "End": 0x23,
    "F2": 0x71,
}
EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x2E}


class GuiThreadInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = LRESULT
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.SetActiveWindow.argtypes = [wintypes.HWND]
user32.SetFocus.argtypes = [wintypes.HWND]
user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GuiThreadInfo)]
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.VkKeyScanExW.argtypes = [wintypes.WCHAR, ctypes.c_void_p]
user32.VkKeyScanExW.restype = ctypes.c_short
user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]


class _Call:
    """Something to work out on Krita's own thread, and what came of it."""

    def __init__(self, fn):
        self.fn = fn
        self.value = None
        self.error = None

    def run(self):
        try:
            self.value = self.fn()
        except Exception as e:
            self.error = e
            self.trace = traceback.format_exc()


class _Gui(QObject):
    asked = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.thread_id = kernel32.GetCurrentThreadId()
        self.asked.connect(self._answer, Qt.BlockingQueuedConnection)

    def _answer(self, call):
        call.run()


class _Stay(QAbstractNativeEventFilter):
    """Holds back "the mouse has left" for the window the hand is over."""

    def __init__(self):
        super().__init__()
        self.over = None

    def nativeEventFilter(self, _kind, message):
        told = wintypes.MSG.from_address(int(message))
        return told.message == WM_MOUSELEAVE and told.hWnd == self.over, 0


def _signed_pair(x, y):
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


class Hand:
    """Made on Krita's thread, used from another. Points are pixels of the screen, as Windows counts them."""

    def __init__(self):
        self.gui = _Gui()
        self.stay = _Stay()
        QCoreApplication.instance().installNativeEventFilter(self.stay)
        self.at = (0, 0)
        self.down_buttons = []
        self.holding = []
        self.last_press = (None, 0.0, (0, 0))  # button, when, where: two quick presses are a double click
        self.pause = 0.02

    # ---- Krita's thread ----

    def on_gui(self, fn):
        """What `fn()` gives, worked out on Krita's thread."""
        if kernel32.GetCurrentThreadId() == self.gui.thread_id:
            return fn()
        call = _Call(fn)
        self.gui.asked.emit(call)
        if call.error is not None:
            raise RuntimeError(call.trace) from call.error
        return call.value

    def until(self, test, seconds=3.0):
        """Waits for `test()`, asked on Krita's thread. False when it never came true."""
        end = time.time() + seconds
        while time.time() < end:
            if self.on_gui(test):
                return True
            time.sleep(0.02)
        return bool(self.on_gui(test))

    def rest(self, seconds=0.08):
        """Long enough for what was posted to be worked through."""
        time.sleep(seconds)
        self.on_gui(lambda: None)

    def windows(self):
        """Which window of Krita is active, has the keyboard, has captured the mouse."""
        info = GuiThreadInfo()
        info.cbSize = ctypes.sizeof(info)
        user32.GetGUIThreadInfo(self.gui.thread_id, ctypes.byref(info))
        return info

    # ---- where things are ----

    def spot(self, widget, x=None, y=None):
        """The screen point over (x, y) of a widget, its middle by default."""

        def find():
            place = QPoint(
                round(widget.width() / 2 if x is None else x), round(widget.height() / 2 if y is None else y)
            )
            top = widget.window()
            inside = widget.mapTo(top, place)
            scale = top.devicePixelRatioF()
            point = wintypes.POINT(round(inside.x() * scale), round(inside.y() * scale))
            user32.ClientToScreen(int(top.winId()), ctypes.byref(point))
            return point.x, point.y

        return self.on_gui(find)

    def widget_at(self, point):
        """The widget a press at a screen point would reach, by Windows' own account of the window there."""
        window = user32.WindowFromPoint(wintypes.POINT(*point))

        def find():
            for top in QApplication.topLevelWidgets():
                if top.isVisible() and top.windowHandle() is not None and int(top.winId()) == window:
                    scale = top.devicePixelRatioF()
                    inside = wintypes.POINT(*point)
                    user32.ScreenToClient(window, ctypes.byref(inside))
                    return top.childAt(QPoint(int(inside.x / scale), int(inside.y / scale))) or top
            return None

        return self.on_gui(find)

    # ---- the mouse ----

    def _target(self):
        return self.windows().hwndCapture or user32.WindowFromPoint(wintypes.POINT(*self.at))

    def _post_mouse(self, message, extra=0):
        window = self._target()
        if not window:
            return False
        inside = wintypes.POINT(*self.at)
        user32.ScreenToClient(window, ctypes.byref(inside))
        held = extra
        for b in self.down_buttons:
            held |= BUTTONS[b][3]
        for k in self.holding:
            held |= HELD[k][1]
        return bool(user32.PostMessageW(window, message, held, _signed_pair(inside.x, inside.y)))

    def move(self, point):
        self.at = (int(point[0]), int(point[1]))
        window = self._target()
        if window != self.stay.over:
            left, self.stay.over = self.stay.over, window
            if left:
                user32.PostMessageW(left, WM_MOUSELEAVE, 0, 0)
        self._post_mouse(WM_MOUSEMOVE)
        time.sleep(self.pause)

    def press(self, button="left"):
        window = self._target()
        if window and not self.windows().hwndCapture:
            self._activate(window, BUTTONS[button][0])
        down, _up, double, _bit = BUTTONS[button]
        last, when, where = self.last_press
        near = max(abs(where[0] - self.at[0]), abs(where[1] - self.at[1])) <= 2
        quick = last == button and near and time.time() - when < user32.GetDoubleClickTime() / 1000
        self.last_press = (None, 0.0, (0, 0)) if quick else (button, time.time(), self.at)
        self.down_buttons.append(button)
        self._post_mouse(double if quick else down)
        time.sleep(self.pause)

    def _activate(self, window, message):
        """What Windows does before a press reaches a window that is not active. On a desktop nobody looks at, a window that
        becomes active because another one was closed has no keyboard yet."""
        root = user32.GetAncestor(window, GA_ROOT)
        now = self.windows()
        if root == now.hwndActive and now.hwndFocus:
            return

        def ask():
            answer = user32.SendMessageW(window, WM_MOUSEACTIVATE, root, _signed_pair(HTCLIENT, message))
            if answer in (MA_ACTIVATE, MA_ACTIVATEANDEAT):
                user32.SetActiveWindow(root)
                if not self.windows().hwndFocus:
                    user32.SetFocus(root)

        self.on_gui(ask)

    def release(self, button="left"):
        self.down_buttons.remove(button)
        self._post_mouse(BUTTONS[button][1])
        time.sleep(self.pause)

    def click(self, point, button="left", hold=0.06, slip=1):
        """A press that lasts, slips a pixel as a hand does, and lets go."""
        self.move(point)
        self.press(button)
        time.sleep(hold / 2)
        if slip:
            self.move((point[0] + slip, point[1]))
        time.sleep(hold / 2)
        self.release(button)
        self.rest()

    def drag(self, points, step=0.012, button="left"):
        self.move(points[0])
        self.press(button)
        for p in points[1:]:
            self.move(p)
            time.sleep(step)
        self.release(button)
        self.rest()

    def wheel(self, point, notches):
        """Notches of the wheel over a point: up is more than 0."""
        self.move(point)
        window = user32.WindowFromPoint(wintypes.POINT(*self.at))
        held = 0
        for k in self.holding:
            held |= HELD[k][1]
        for _ in range(abs(notches)):
            turn = 120 if notches > 0 else -120
            user32.PostMessageW(window, WM_MOUSEWHEEL, ((turn & 0xFFFF) << 16) | held, _signed_pair(*self.at))
            time.sleep(self.pause)
        self.rest()

    # ---- the keyboard ----

    def hold(self, *names):
        """Keep Shift, Ctrl or Alt down (none: let go). The state is this thread's own, not the keyboard's."""
        before = self.holding
        for name in before:
            if name not in names:
                self._post_key(HELD[name][0], False)
        self.holding = list(names)

        def keep():
            state = (ctypes.c_ubyte * 256)()
            user32.GetKeyboardState(state)
            for name, (vk, _bit) in HELD.items():
                state[vk] = 0x80 if name in names else 0
                left = {"shift": 0xA0, "ctrl": 0xA2, "alt": 0xA4}[name]
                state[left] = state[vk]
                state[left + 1] = 0
            user32.SetKeyboardState(state)

        self.rest(0.02)
        self.on_gui(keep)
        for name in names:
            if name not in before:
                self._post_key(HELD[name][0], True)
        self.rest(0.02)

    def _post_key(self, vk, down):
        info = self.windows()
        window = info.hwndFocus or info.hwndActive
        if not window:
            return
        layout = user32.GetKeyboardLayout(self.gui.thread_id)
        scan = user32.MapVirtualKeyExW(vk, 0, layout)
        bits = 1 | (scan << 16) | ((1 << 24) if vk in EXTENDED else 0)
        system = "alt" in self.holding and "ctrl" not in self.holding
        if down:
            user32.PostMessageW(window, WM_SYSKEYDOWN if system else WM_KEYDOWN, vk, bits)
        else:
            up = bits | 0xC0000000
            user32.PostMessageW(window, WM_SYSKEYUP if system else WM_KEYUP, vk, up - (1 << 32))

    def key(self, name, *held):
        """A key by its name (KEYS) or its letter, with the ones held meanwhile."""
        if held:
            self.hold(*held)
        vk = KEYS.get(name) or ord(name.upper())
        self._post_key(vk, True)
        time.sleep(self.pause)
        self._post_key(vk, False)
        self.rest(0.04)
        if held:
            self.hold()

    def type(self, text):
        """The keys that give `text` on the keyboard layout in use."""
        layout = user32.GetKeyboardLayout(self.gui.thread_id)
        for ch in text:
            found = user32.VkKeyScanExW(ch, layout)
            if found == -1:
                info = self.windows()
                user32.PostMessageW(info.hwndFocus, WM_CHAR, ord(ch), 1)
                self.rest(0.02)
                continue
            vk, state = found & 0xFF, (found >> 8) & 0xFF
            held = [name for name, bit in (("shift", 1), ("ctrl", 2), ("alt", 4)) if state & bit]
            if held:
                self.hold(*held)
            self._post_key(vk, True)
            self._post_key(vk, False)
            time.sleep(0.01)
            if held:
                self.hold()
        self.rest(0.04)


def start(hand, script):
    """Runs `script(hand)` beside Krita's own thread."""
    thread = threading.Thread(target=script, args=(hand,), daemon=True)
    thread.start()
