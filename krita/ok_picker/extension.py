"""Registers the two actions, with no shortcut: bind keys to them in Settings > Configure Krita > Keyboard Shortcuts."""

from krita import Extension

from . import registry


class OKPickerExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        for which, (name, text) in registry.NAMES.items():
            action = window.createAction(name, text, "")
            action.setCheckable(True)
            action.setChecked(registry.is_on(which))
            action.triggered.connect(lambda _checked=False, w=which: registry.toggle(w))
            registry.ACTIONS.setdefault(which, []).append(action)
