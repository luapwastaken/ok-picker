"""What every tool under the picker is built on."""

from . import ramp
from .qt import QVBoxLayout, QWidget
from .toolkit import button


THROTTLE = 25  # ms: a drag shows a tool at most this often


WHITE = (1.0, 0.0, 0.0)


MATERIAL_NAMES = {m.id: m.label for m in ramp.MATERIALS}


class Tool(QWidget):
    jobs = ()  # the names of its slow work, which stops when it is closed

    def __init__(self, host):
        super().__init__()
        self.host, self.state = host, host.state
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)
        self.build(self.column.addWidget)

    def section(self, key, text, tip=""):
        """A button that opens and closes a part of the tool. `self.opened` is the part that is open."""
        b = button(text, lambda: self._toggle(key), True, tip)
        b.key = key
        return b

    opened = None

    def _toggle(self, key):
        self.opened = None if self.opened == key else key
        self.refresh()
