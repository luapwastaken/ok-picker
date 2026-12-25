"""The one place Qt is imported: PyQt6 first, then PyQt5 (Krita 6 is Qt6, Krita 5.3 is Qt5).

Use scoped enum names everywhere (Qt.AlignmentFlag.AlignLeft, not Qt.AlignLeft): PyQt6 needs them
and PyQt5 accepts them.
"""

try:
    from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal  # noqa: F401
    from PyQt6.QtGui import (  # noqa: F401
        QAction,
        QBrush,
        QColor,
        QConicalGradient,
        QFontMetrics,
        QIcon,
        QImage,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPalette,
        QPen,
        QPixmap,
        QPolygonF,
    )
    from PyQt6.sip import isdeleted  # noqa: F401
    from PyQt6.QtWidgets import (  # noqa: F401
        QApplication,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDockWidget,
        QFileDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QLayout,
        QLineEdit,
        QMainWindow,
        QMenu,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSlider,
        QStyle,
        QStyleOptionSlider,
        QStyleOptionToolButton,
        QToolButton,
        QToolTip,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    from PyQt5.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal  # noqa: F401
    from PyQt5.QtGui import (  # noqa: F401
        QBrush,
        QColor,
        QConicalGradient,
        QFontMetrics,
        QIcon,
        QImage,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPalette,
        QPen,
        QPixmap,
        QPolygonF,
    )
    from PyQt5.sip import isdeleted  # noqa: F401
    from PyQt5.QtWidgets import (  # noqa: F401
        QAction,
        QApplication,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDockWidget,
        QFileDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QLayout,
        QLineEdit,
        QMainWindow,
        QMenu,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSlider,
        QStyle,
        QStyleOptionSlider,
        QStyleOptionToolButton,
        QToolButton,
        QToolTip,
        QVBoxLayout,
        QWidget,
    )


def event_pos(e):
    """A mouse event's position in the widget, as a QPointF (Qt6 has position(), Qt5 pos())."""
    return e.position() if hasattr(e, "position") else QPointF(e.pos())
