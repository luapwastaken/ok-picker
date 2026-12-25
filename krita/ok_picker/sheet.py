"""The parts of the docker: each part of the picker on or off, each tool off, behind a tab or pinned open, and their order,
dragged by the grip or moved with Up and Down. It stands in for the picker until Done."""

from .qt import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPainter,
    QPalette,
    QPen,
    QPointF,
    QSize,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
    event_pos,
    pyqtSignal,
)
from .toolkit import Switch, button
from .toolstate import PARTS, PRESETS, TOOLS
from .widgets import OwnKeys, _faint, _ink, _role

PLACES = (("off", "Off"), ("tab", "Tab"), ("pinned", "Pinned"))


class Grip(OwnKeys, QWidget):
    """Six dots to drag a row by. `moved(y)` is where the pointer is, in the grip; `stepped(-1 or 1)` a key."""

    moved = pyqtSignal(int)
    stepped = pyqtSignal(int)
    held = pyqtSignal(bool)
    own_keys = frozenset((Qt.Key.Key_Up, Qt.Key.Key_Down))

    def __init__(self, name):
        super().__init__()
        self.setFixedWidth(14)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip(f"Move {name}")

    def sizeHint(self):
        return QSize(14, 20)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.held.emit(True)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.moved.emit(round(event_pos(e).y()))

    def mouseReleaseEvent(self, _e):
        self.held.emit(False)

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(e.key())
        if d:
            self.stepped.emit(d)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_faint(_ink(self), 150))
        for x in (-2.5, 2.5):
            for y in (-5, 0, 5):
                p.drawEllipse(QPointF(self.width() / 2 + x, self.height() / 2 + y), 1.3, 1.3)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_role(self, QPalette.ColorRole.Highlight), 1, Qt.PenStyle.DotLine))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))


class PartsSheet(QWidget):
    def __init__(self, state, done):
        super().__init__()
        self.state = state
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(QLabel("Parts"), 1)
        head.addWidget(button("Done", done))
        col.addLayout(head)
        presets = QHBoxLayout()
        presets.setSpacing(2)
        self.presets = {}
        for name in PRESETS:
            b = self.presets[name] = button(
                name.capitalize(), lambda n=name: self._do(state.use_preset, n), True, wide=True
            )
            presets.addWidget(b, 1)
        col.addLayout(presets)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        col.addLayout(self.list)
        self.rows, self.shows, self.shown = {}, {}, None
        for pid, name in (*PARTS, *TOOLS):
            row, grip = QWidget(), Grip(name)
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 1, 0, 1)
            h.setSpacing(4)
            h.addWidget(grip)
            if (pid, name) in TOOLS:
                self.shows[pid] = Switch(PLACES, lambda to, i=pid: self._do(state.place, i, to))
                for b in self.shows[pid].buttons.values():
                    b.setMinimumWidth(0)  # its own minimum: the words always show whole
                h.addWidget(QLabel(name), 1)
                h.addWidget(self.shows[pid])
            else:
                box = self.shows[pid] = QCheckBox(name)
                box.clicked.connect(lambda on, i=pid: self._do(state.place, i, "pinned" if on else "off"))
                h.addWidget(box, 1)
            grip.moved.connect(lambda y, i=pid: self._drag(i, y))
            grip.stepped.connect(
                lambda d, i=pid: self._do(state.move_part, i, max(0, state.parts["order"].index(i) + d))
            )
            grip.held.connect(lambda on, w=row: w.setAutoFillBackground(on))
            row.setBackgroundRole(QPalette.ColorRole.Mid)
            self.rows[pid] = row
        high = max(w.sizeHint().height() for w in self.rows.values())
        for w in self.rows.values():
            w.setFixedHeight(high)
        self.refresh()

    def _do(self, fn, *args):
        fn(*args)
        self.refresh()

    def _drag(self, pid, y):
        """The row goes to the place the pointer is over."""
        order, row = self.state.parts["order"], self.rows[pid]
        to = min(
            len(order) - 1, max(0, (row.y() + y - self.rows[order[0]].y()) // (row.height() + self.list.spacing()))
        )
        if order[to] != pid:
            self._do(self.state.move_part, pid, to)
            self.list.activate()

    def refresh(self):
        parts = self.state.parts
        if parts["order"] != self.shown:
            self.shown = list(parts["order"])
            for i, pid in enumerate(self.shown):
                self.list.insertWidget(i, self.rows[pid])
        for pid, w in self.shows.items():
            place = self.state.place_of(pid)
            if isinstance(w, Switch):
                w.show_value(place)
            else:
                w.setChecked(place == "pinned")
        now = self.state.preset()
        for name, b in self.presets.items():
            b.setChecked(name == now)
