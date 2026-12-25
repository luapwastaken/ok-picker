"""The Hold value and Hold hue actions and the dockers they act on. Both are in Krita's shortcut settings with no key;
they flip the same settings the docker's buttons do, so every docker follows."""

import weakref

from krita import Krita

from .qt import isdeleted

DOCKERS = weakref.WeakSet()
TOOLS = {}  # what the colour tools share between dockers: their state, its timer, the last folder used
ACTIONS = {}  # "value" / "hue" -> the Krita actions (one per window)
NAMES = {
    "value": ("ok_picker_hold_value", "OK Picker: Hold value"),
    "hue": ("ok_picker_hold_hue", "OK Picker: Hold hue"),
}
KEYS = {"value": "hold_value", "hue": "hold_hue"}


def living(things):
    """Those Qt still has. Closing a window of Krita's deletes its docker and its actions, while Python keeps its side."""
    return [t for t in things if not isdeleted(t)]


def is_on(which):
    return Krita.instance().readSetting("ok_picker", KEYS[which], "false") == "true"


def has_room():
    """Whether the docker's height in Krita's column is the user's own by now."""
    return Krita.instance().readSetting("ok_picker", "has_room", "false") == "true"


def keep_room():
    if not has_room():
        Krita.instance().writeSetting("ok_picker", "has_room", "true")


def set_hold(which, on):
    """Turn a hold on or off everywhere: the dockers that exist, and the saved setting for the ones to come."""
    dockers = living(DOCKERS)
    if not dockers:
        Krita.instance().writeSetting("ok_picker", KEYS[which], "true" if on else "false")
    for d in dockers:
        d.set_hold(which, on)
    sync()


def toggle(which):
    set_hold(which, not is_on(which))


def sync():
    """Show the holds' state on their actions."""
    for which, actions in ACTIONS.items():
        on = is_on(which)
        for action in living(actions):
            if action.isChecked() != on:
                action.blockSignals(True)
                action.setChecked(on)
                action.blockSignals(False)
