"""The docker's own widgets: the two-dimensional surface (an area or a plane), the Wheel, a gradient track, a number
field and the swatches. They only draw and report the pointer; what a move means is the session's. UI colours come from
the widget's palette; the colours of the art itself are the picker's own pixels."""

from . import arith, layout
from .areas import hue_bar
from .jsnum import js_str
from .okcolor import srgb_to_linear
from .qt import (
    QBrush,
    QColor,
    QComboBox,
    QConicalGradient,
    QEvent,
    QFontMetrics,
    QGridLayout,
    QImage,
    QLineEdit,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QSizePolicy,
    QWidget,
    Qt,
    event_pos,
    pyqtSignal,
)

MARK = 9  # room the marker ring needs round the art, so it is never cut at an edge
RING_R = 6.0
FMT = QImage.Format.Format_RGBA8888


def _role(w, role):
    return w.palette().color(role)


def _ink(w):
    return _role(w, QPalette.ColorRole.WindowText)


def _halo(w):
    return _role(w, QPalette.ColorRole.Window)


def _luminance(c):
    r, g, b = (srgb_to_linear(v) for v in (c.redF(), c.greenF(), c.blueF()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """WCAG's contrast of two colours: 1 to 21. Words need 4.5."""
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def over(c, ground):
    """A see-through colour as it shows on a ground."""
    a = c.alphaF()
    return QColor(*(round(x * a + y * (1 - a)) for x, y in zip(c.getRgb()[:3], ground.getRgb()[:3])))


def chosen_colours(palette):
    """(background, words) of a chosen button: the theme's highlight, darker or lighter where its words would be hard to read.
    A little more than they need, since Krita's style draws a button lighter than it is told."""
    back, words = (palette.color(role) for role in (QPalette.ColorRole.Highlight, QPalette.ColorRole.HighlightedText))
    dark_words = _luminance(words) < _luminance(back)
    words = QColor("#000000" if dark_words else "#ffffff")
    while contrast(back, words) < 5.5:
        back = back.lighter(104) if dark_words else back.darker(104)
    return back, words


def quiet_ink(palette):
    """The ink of words that matter less: as faint as can still be read on the docker and on a button, which Krita's style
    draws lighter than it is told."""
    ink = palette.color(QPalette.ColorRole.WindowText)
    window, button = (palette.color(role) for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Button))
    grounds = (window, button, button.lighter(130))
    for alpha in range(170, 255, 10):
        faint = _faint(ink, alpha)
        if all(contrast(over(faint, ground), ground) >= 5 for ground in grounds):
            return faint
    return ink


def _faint(c, alpha):
    c = QColor(c)
    c.setAlpha(alpha)
    return c


def image_of(art):
    """The art as an image, made once (the grid scales up smoothly when drawn)."""
    if art.image is None:
        art.image = QImage(bytes(art.px), art.w, art.rows, art.w * 4, FMT).copy()
    return art.image


def draw_ring(p, x, y, ink, halo, r=RING_R):
    """The marker: a ring in the text colour on a halo in the window colour, readable on any picker pixel and any theme."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    for colour, width in ((halo, 3.8), (ink, 1.6)):
        p.setPen(QPen(colour, width))
        p.drawEllipse(QPointF(x, y), r, r)


def _runs(p, runs, rect, art):
    sx, sy = rect.width() / art.w, rect.height() / art.rows
    for run in runs:
        if len(run) > 1:
            p.drawPolyline(QPolygonF([QPointF(rect.left() + x * sx, rect.top() + y * sy) for x, y in run]))


def paint_art(w, p, rect, art, line=None, empty_text=""):
    """The art in `rect` with its frame, gamut edges (sRGB solid, P3 dashed) and the hold's line."""
    ink, halo = _ink(w), _halo(w)
    p.fillRect(rect, _role(w, QPalette.ColorRole.Base))
    if art is not None:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawImage(rect, image_of(art))
        p.setClipRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5))
        if art.p3:
            pen = QPen(_faint(ink, 190), 1.0, Qt.PenStyle.DashLine)
            p.setPen(pen)
            _runs(p, art.p3, rect, art)
        if art.srgb:
            for colour, width in ((_faint(halo, 150), 3.0), (ink, 1.2)):
                p.setPen(QPen(colour, width))
                _runs(p, art.srgb, rect, art)
        p.setClipping(False)
    if line:
        p.setClipRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5))
        pts = QPolygonF(
            [QPointF(rect.left() + u * rect.width(), rect.top() + (1 - v) * rect.height()) for u, v in line]
        )
        for colour, width in ((halo, 3.6), (ink, 1.4)):
            p.setPen(QPen(colour, width))
            p.drawPolyline(pts)
        p.setClipping(False)
    if empty_text:
        p.setPen(QPen(ink))
        p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), empty_text)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_role(w, QPalette.ColorRole.Mid), 1))
    p.drawRect(rect)


ARROWS = frozenset((Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right))


class OwnKeys:
    """The keys a widget uses itself (`own_keys`, alone or with Shift) are not shortcuts while it has the keyboard. Krita
    has actions on some of them: with its Move tool on, the arrows move the layer."""

    own_keys = ARROWS

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and self._is_own(e):
            e.accept()
            return True
        return super().event(e)

    def _is_own(self, e):
        others = (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier
        )
        return e.key() in self.own_keys and not e.modifiers() & others


class Dragged(OwnKeys, QWidget):
    """Something to press with the left button and drag: `on_begin`, `_follow` for the press and each move, `on_end`. A
    drag is also over when the widget goes from sight or is switched off in the middle: no release comes then."""

    def __init__(self):
        super().__init__()
        self.on_begin = self.on_end = None
        self._down = False

    def _takes(self, _event):
        """Whether a press here starts a drag."""
        return True

    def _follow(self, event):
        raise NotImplementedError

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self._takes(e):
            return
        self._down = True
        if self.on_begin:
            self.on_begin()
        self._follow(e)

    def mouseMoveEvent(self, e):
        if self._down:
            self._follow(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._let_go()

    def _let_go(self):
        if self._down:
            self._down = False
            if self.on_end:
                self.on_end()

    def hideEvent(self, e):
        self._let_go()
        super().hideEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._let_go()
        super().changeEvent(e)


class Surface(Dragged):
    """An area or a plane: art scaled to the widget, a ring where the colour is, the pointer reported as (u, v) 0..1 from
    the left and the bottom. A plane (`axes`) also has tick labels and a crosshair."""

    def __init__(self, axes=False):
        super().__init__()
        self.axes = axes
        self.art = None
        self.line = None
        self.u = self.v = 0.5
        self.empty_text = ""
        self.crosshair = None  # None, 'both' or 'v' (a plane's lines through the colour)
        self.xticks = []  # [(fraction 0..1, label)]
        self.ylabels = ()  # top to bottom
        self.on_move = self.on_key = self.on_resize = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _small(self):
        f = self.font()
        f.setPointSizeF(max(6.0, f.pointSizeF() * 0.85))
        return f

    def margins(self):
        """left, top, right, bottom: the ring's room, and for a plane the labels'."""
        if not self.axes:
            return MARK, MARK, MARK, MARK
        fm = QFontMetrics(self._small())
        return max(MARK, fm.horizontalAdvance("100") + 6), MARK, MARK + 6, max(MARK, fm.height() + 4)

    def art_rect(self):
        l, t, r, b = self.margins()
        return QRectF(l, t, max(1, self.width() - l - r), max(1, self.height() - t - b))

    def heightForWidth(self, w):
        l, t, r, b = self.margins()
        return layout.area_height(w - l - r) + t + b

    def hasHeightForWidth(self):
        return True

    def sizeHint(self):
        return QSize(240, self.heightForWidth(240))

    def minimumSizeHint(self):
        return QSize(160, self.heightForWidth(160))

    def set_scene(self, art, u, v, line=None, empty_text="", crosshair=None, xticks=(), ylabels=()):
        self.art, self.u, self.v, self.line, self.empty_text, self.crosshair = art, u, v, line, empty_text, crosshair
        self.xticks, self.ylabels = list(xticks), tuple(ylabels)
        self.update()

    def marker_xy(self):
        r = self.art_rect()
        return r.left() + self.u * r.width(), r.top() + (1 - self.v) * r.height()

    def _uv(self, e):
        r, pos = self.art_rect(), event_pos(e)
        return (
            min(1.0, max(0.0, (pos.x() - r.left()) / r.width())),
            min(1.0, max(0.0, 1 - (pos.y() - r.top()) / r.height())),
        )

    def _follow(self, e):
        if self.on_move:
            self.on_move(*self._uv(e))

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Up: (0, 1), Qt.Key.Key_Down: (0, -1)}.get(
            e.key()
        )
        if d is None or self.on_key is None:
            return super().keyPressEvent(e)
        self.on_key(d[0], d[1], bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        e.accept()

    def resizeEvent(self, _event):
        if self.on_resize:
            self.on_resize()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.5)
        r = self.art_rect()
        paint_art(self, p, r, self.art, self.line, self.empty_text)
        x, y = self.marker_xy()
        ink, halo = _ink(self), _halo(self)
        if self.axes:
            self._paint_axes(p, r)
        if self.crosshair:
            p.setClipRect(r)
            p.setPen(QPen(_faint(ink, 80), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            if self.crosshair == "both":
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setClipping(False)
        draw_ring(p, x, y, ink, halo)
        if self.hasFocus():
            p.setPen(QPen(_role(self, QPalette.ColorRole.Highlight), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))

    def _paint_axes(self, p, r):
        p.setFont(self._small())
        fm = p.fontMetrics()
        p.setPen(QPen(quiet_ink(self.palette())))
        if self.xticks:
            centres = [r.left() + f * r.width() for f, _ in self.xticks]
            widths = [fm.horizontalAdvance(t) for _, t in self.xticks]
            for i in layout.thin_ticks(centres, widths):
                p.drawText(QPointF(centres[i] - widths[i] / 2, r.bottom() + fm.ascent() + 3), self.xticks[i][1])
        n = len(self.ylabels)
        for i, t in enumerate(self.ylabels):
            y = r.top() + r.height() * i / max(1, n - 1)
            y = min(max(y, r.top() + fm.ascent() / 2), r.bottom() - fm.descent())
            p.drawText(QPointF(r.left() - 4 - fm.horizontalAdvance(t), y + fm.ascent() / 2 - 1), t)


class WheelSurface(Dragged):
    """The hue ring, red at the top and clockwise, with an area inside it. A press on the ring steers the hue (the angle
    from the centre, so a drag may leave the ring); a press in the area picks as an area does."""

    def __init__(self):
        super().__init__()
        self.art = None
        self.line = None
        self.u = self.v = 0.5
        self.hue = 0.0
        self.hue_locked = False
        self.on_hue = self.on_area = self.on_key = self.on_resize = None
        self._mode = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return layout.wheel_side(w)

    def sizeHint(self):
        return QSize(240, 240)

    def minimumSizeHint(self):
        return QSize(layout.WHEEL_MIN, layout.WHEEL_MIN)

    def set_scene(self, art, u, v, hue, line=None, hue_locked=False):
        self.art, self.u, self.v, self.hue, self.line, self.hue_locked = art, u, v, hue, line, hue_locked
        self.update()

    def geometry_box(self):
        side = min(self.width(), self.height(), layout.WHEEL_MAX)
        return layout.wheel_geometry(side), (self.width() - side) / 2, (self.height() - side) / 2

    def square_rect(self, geo, ox, oy):
        s = geo["square"]
        return QRectF(ox + geo["cx"] - s / 2, oy + geo["cy"] - s / 2, s, s)

    def _uv(self, rect, pos):
        return (
            min(1.0, max(0.0, (pos.x() - rect.left()) / rect.width())),
            min(1.0, max(0.0, 1 - (pos.y() - rect.top()) / rect.height())),
        )

    def _takes(self, e):
        geo, ox, oy = self.geometry_box()
        pos = event_pos(e)
        self._mode = layout.wheel_hit(geo, pos.x() - ox, pos.y() - oy)
        return self._mode == "area" or (self._mode == "ring" and not self.hue_locked)

    def _follow(self, e):
        geo, ox, oy = self.geometry_box()
        pos = event_pos(e)
        if self._mode == "ring":
            if self.on_hue:
                self.on_hue(layout.hue_at(geo, pos.x() - ox, pos.y() - oy))
        elif self.on_area:
            self.on_area(*self._uv(self.square_rect(geo, ox, oy), pos))

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Up: (0, 1), Qt.Key.Key_Down: (0, -1)}.get(
            e.key()
        )
        if d is None or self.on_key is None:
            return super().keyPressEvent(e)
        self.on_key(d[0], d[1], bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        e.accept()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        geo, ox, oy = self.geometry_box()
        ink, halo = _ink(self), _halo(self)
        # the ring: the pure hues, which run linearly in sRGB between them; red at the top, clockwise
        grad = QConicalGradient(ox + geo["cx"], oy + geo["cy"], 90)
        for pos, (r, g, b) in hue_bar():
            grad.setColorAt(1 - pos, QColor(r, g, b))
        path = QPainterPath()
        path.addEllipse(QPointF(ox + geo["cx"], oy + geo["cy"]), geo["outer"], geo["outer"])
        path.addEllipse(QPointF(ox + geo["cx"], oy + geo["cy"]), geo["inner"], geo["inner"])
        path.setFillRule(Qt.FillRule.OddEvenFill)
        if self.hue_locked or not self.isEnabled():
            p.setOpacity(0.5)
        p.fillPath(path, QBrush(grad))
        p.setOpacity(1.0)
        rect = self.square_rect(geo, ox, oy)
        paint_art(self, p, rect, self.art, self.line)
        hx, hy = layout.ring_point(geo, self.hue)
        draw_ring(p, ox + hx, oy + hy, ink, halo)
        draw_ring(p, rect.left() + self.u * rect.width(), rect.top() + (1 - self.v) * rect.height(), ink, halo)
        if self.hasFocus():
            p.setPen(QPen(_role(self, QPalette.ColorRole.Highlight), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))


class TrackBar(Dragged):
    """A gradient track with a needle: the colours its number gives, the others held. Where sRGB has no colour a strip is
    clear, with a tick at each end of a run; a track bent short (chroma) is marked where its colours end."""

    NEEDLE = 6

    def __init__(self):
        super().__init__()
        self.frac = 0.0
        self.track = None
        self.reason = None  # why it doesn't drag
        self.on_drag = self.on_step = None
        self._strip = None  # ((key, width), image, ends)
        self.setFixedHeight(18)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def sizeHint(self):
        return QSize(120, 18)

    def minimumSizeHint(self):
        return QSize(40, 18)

    def set_state(self, frac, track, reason=None):
        self.frac, self.track, self.reason = frac, track, reason
        self.setToolTip((reason or (track.note if track else None)) or "")
        self.update()

    def bar(self):
        m = self.NEEDLE
        return QRectF(m, 4, max(1, self.width() - 2 * m), self.height() - 8)

    def _frac_at(self, e):
        r = self.bar()
        return min(1.0, max(0.0, (event_pos(e).x() - r.left()) / r.width()))

    def _takes(self, _event):
        return not self.reason

    def _follow(self, e):
        if self.on_drag:
            self.on_drag(self._frac_at(e), bool(e.modifiers() & Qt.KeyboardModifier.AltModifier))

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Right: 1, Qt.Key.Key_Up: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: -1}.get(e.key())
        if d is None or self.on_step is None or self.reason:
            return super().keyPressEvent(e)
        self.on_step(d * (10 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1))
        e.accept()

    def _strip_image(self, w):
        t = self.track
        key = (t.key, w)
        if self._strip is None or self._strip[0] != key:
            art = t.paint(w)
            self._strip = (key, QImage(bytes(art.px), w, 1, w * 4, FMT).copy(), art.ends)
        return self._strip

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if not self.isEnabled() or self.reason:
            p.setOpacity(0.55)
        r, t = self.bar(), self.track
        ink, halo = _ink(self), _halo(self)
        p.fillRect(r, _role(self, QPalette.ColorRole.Base))
        if t is not None:
            if t.stops:
                limit = 1.0 if t.limit is None else min(1.0, t.limit)
                span = QRectF(r.left(), r.top(), r.width() * limit, r.height())
                g = QLinearGradient(span.left(), 0, span.right(), 0)
                n = len(t.stops)
                for i, (cr, cg, cb) in enumerate(t.stops):
                    g.setColorAt(i / (n - 1), QColor(round(cr), round(cg), round(cb)))
                p.fillRect(span, QBrush(g))
                if t.limit is not None and limit < 1.0:
                    p.setPen(QPen(ink, 1))
                    x = round(span.right())
                    p.drawLine(x, int(r.top()), x, int(r.bottom()))
            elif t.paint is not None:
                w = max(1, int(r.width()))
                _key, img, ends = self._strip_image(w)
                p.drawImage(r, img)
                p.setPen(QPen(ink, 1))
                for f in ends:
                    x = round(r.left() + f * r.width())
                    p.drawLine(x, int(r.top()), x, int(r.bottom()))
        p.setPen(QPen(_role(self, QPalette.ColorRole.Mid), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        x = r.left() + self.frac * r.width()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for colour, width in ((halo, 4.0), (ink, 1.8)):
            p.setPen(QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawLine(QPointF(x, 1.5), QPointF(x, self.height() - 1.5))
        if self.hasFocus():
            p.setOpacity(1.0)
            p.setPen(QPen(_role(self, QPalette.ColorRole.Highlight), 1, Qt.PenStyle.DotLine))
            p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))


class TypeField(OwnKeys, QLineEdit):
    """A box to type in. The click that puts the caret in it selects all of it, wherever it lands and however the hand
    slips, so typing replaces what is there. Its own menu takes the keyboard only for a while: what is typed stays."""

    own_keys = ARROWS | {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape}

    def __init__(self):
        super().__init__()
        self._edited = False
        self._entered = False  # the keyboard has just come here: the first click selects all
        self.textEdited.connect(self._on_edited)

    def _on_edited(self, _t):
        self._edited = True

    def _show(self, text):
        """Another text; where all of the one before was selected, all of it is again."""
        if text == self.text():
            return
        whole = self.hasSelectedText() and self.selectedText() == self.text()
        self.setText(text)
        if whole:
            self.selectAll()

    def _put_back(self):
        """Esc: what is typed goes, and the box shows what counts."""
        raise NotImplementedError

    def _left(self):
        """The keyboard has gone elsewhere."""
        raise NotImplementedError

    def _is_own(self, e):
        return super()._is_own(e) and (self._edited or e.key() != Qt.Key.Key_Escape)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if self._entered:
            self.selectAll()

    def mouseMoveEvent(self, e):
        if not self._entered:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._entered = False
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self._edited:
            return super().mouseDoubleClickEvent(e)
        self._entered = True
        self.selectAll()

    def keyPressEvent(self, e):
        self._entered = False
        if e.key() == Qt.Key.Key_Escape and self._edited:
            self._put_back()
            self.selectAll()
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        if e.reason() != Qt.FocusReason.PopupFocusReason:
            self._entered = True
            self.selectAll()

    def focusOutEvent(self, e):
        if e.reason() != Qt.FocusReason.PopupFocusReason:
            self._left()
        super().focusOutEvent(e)


class ColourField(TypeField):
    """The colour field: Enter commits, Esc puts the code back, and so does leaving it."""

    left = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(self.fontMetrics().horizontalAdvance("#DDDDDD") + 14)  # the widest hex shows whole

    def show_code(self, code):
        """Show `code`, unless someone is typing."""
        if not self._edited:
            self._show(code)

    def taken(self):
        """What was typed is the colour now."""
        self._edited = False

    def _left(self):
        self._edited = False
        self.left.emit()

    _put_back = _left


class NumField(TypeField):
    """A number box: Enter commits what is typed (an expression, with the unit allowed), Up and Down step it (Shift x10,
    a hue wraps), Esc puts the number back. `committed(value)` is a number the field accepted; `refused(text)` is why it did
    not."""

    committed = pyqtSignal(float)
    refused = pyqtSignal(str)

    def __init__(self, lo=0, hi=100, step=1, precision=0, unit="", wrap=False):
        super().__init__()
        self.value = 0.0
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.configure(lo, hi, step, precision, unit, wrap)

    def configure(self, lo, hi, step, precision, unit="", wrap=False):
        self.lo, self.hi, self.step, self.precision, self.unit, self.wrap = lo, hi, step, precision, unit, wrap
        self.setMinimumWidth(QFontMetrics(self.font()).horizontalAdvance("0") * 4 + 14)

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance("0") * 6 + 14, super().sizeHint().height())

    def _text(self, v):
        return js_str(arith.round_to(v, self.precision))

    def set_value(self, v):
        """Show `v`, unless someone is typing."""
        self.value = v
        if not self._edited:
            self._show(self._text(v))

    def _put_back(self):
        self._edited = False
        self._show(self._text(self.value))

    def _left(self):
        if self._edited:
            self._commit()

    def _commit(self):
        v, why = arith.read_field(
            self.text(), self.lo, self.hi, self.step, self.unit or None, self.precision, self.wrap
        )
        if v is None:
            self._put_back()
            self.refused.emit(why)
            return
        self._take(v)

    def _take(self, v):
        self.value = v
        self._put_back()
        self.committed.emit(v)

    def _stepped(self, d, big):
        typed = self.text() if self._edited else None
        v = arith.step_field(
            self.value, typed, d, self.lo, self.hi, self.step, self.unit or None, self.precision, self.wrap, big
        )
        self._take(v)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._edited:
                self._commit()
            self.selectAll()
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._stepped(1 if k == Qt.Key.Key_Up else -1, bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            self.selectAll()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        if self.hasFocus() and e.angleDelta().y():
            self._stepped(1 if e.angleDelta().y() > 0 else -1, bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            e.accept()
        else:
            e.ignore()


class MenuBox(OwnKeys, QComboBox):
    """A box that opens a list. The wheel passes over it: the docker scrolls, and a choice on the way must not change."""

    def wheelEvent(self, e):
        e.ignore()


class Reflow(QWidget):
    """A row of controls that wraps into columns when the docker is narrow: one line if their minimum widths fit, else two
    columns, else one."""

    def __init__(self, widgets, gap=4):
        super().__init__()
        self.widgets, self.gap, self.cols = list(widgets), gap, None
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(gap)
        self._arrange(len(self.widgets))

    def _arrange(self, cols):
        if cols == self.cols:
            return
        self.cols = cols
        for w in self.widgets:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.widgets):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(len(self.widgets)):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        self.updateGeometry()

    def _mins(self):
        return [w.minimumSizeHint().width() for w in self.widgets]

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._arrange(layout.fit_columns(self._mins(), self.width(), self.gap))

    def minimumSizeHint(self):
        rows = -(-len(self.widgets) // (self.cols or 1))
        h = max(w.sizeHint().height() for w in self.widgets)
        return QSize(max(self._mins()), h * rows + self.gap * (rows - 1))

    def sizeHint(self):
        return QSize(sum(w.sizeHint().width() for w in self.widgets), self.minimumSizeHint().height())


def _swatch_colour(rgb):
    return QColor(*(max(0, min(255, round(v))) for v in rgb))


class Swatch(QWidget):
    """A flat colour; click it when it is a button. One that goes back to its colour has an arrow on it."""

    clicked = pyqtSignal()

    def __init__(self, height=26, clickable=False, goes_back=False):
        super().__init__()
        self.rgb = None
        self.clickable, self.goes_back = clickable, goes_back
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_colour(self, rgb):
        self.rgb = rgb
        self.update()

    def mousePressEvent(self, e):
        if self.clickable and e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.clicked.emit()

    def paintEvent(self, _event):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.rgb is not None:
            p.fillRect(r, _swatch_colour(self.rgb))
        else:
            p.fillRect(r, _role(self, QPalette.ColorRole.Base))
        p.setPen(QPen(_role(self, QPalette.ColorRole.Mid), 1))
        p.drawRect(r)
        if self.goes_back and self.rgb is not None:
            self._paint_arrow(p)

    def _paint_arrow(self, p):
        """Back: a line to the left that comes round from below, black or white as reads better."""
        ground = _swatch_colour(self.rgb)
        ink = max((QColor("#000000"), QColor("#ffffff")), key=lambda c: contrast(c, ground))
        arrow = QPainterPath(QPointF(4, -4.5))
        arrow.lineTo(QPointF(-5, -4.5))
        arrow.moveTo(QPointF(-1.5, -8))
        arrow.lineTo(QPointF(-5, -4.5))
        arrow.lineTo(QPointF(-1.5, -1))
        arrow.moveTo(QPointF(1.5, -4.5))
        arrow.arcTo(QRectF(-2.5, -4.5, 8, 8), 90, -180)
        arrow.lineTo(QPointF(-2, 3.5))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2 + 2)
        p.setPen(QPen(ink, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(arrow)


class SwatchRow(QWidget):
    """A row of small colours, each a button: the tints and the recent colours. `cells` are (0-255 colour, tooltip) or None
    for an empty place."""

    clicked = pyqtSignal(int)

    def __init__(self, n, height=20):
        super().__init__()
        self.n = n
        self.cells = [None] * n
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def sizeHint(self):
        return QSize(self.n * 16, self.height())

    def minimumSizeHint(self):
        return QSize(self.n * 8, self.height())

    def set_cells(self, cells):
        self.cells = list(cells) + [None] * (self.n - len(cells))
        self.update()

    def _cell_rect(self, i):
        gap = 2
        w = (self.width() - gap * (self.n - 1)) / self.n
        return QRectF(i * (w + gap), 0, w, self.height())

    def cell_at(self, x):
        for i in range(self.n):
            r = self._cell_rect(i)
            if r.left() <= x <= r.right() + 2:
                return i
        return None

    def mousePressEvent(self, e):
        i = self.cell_at(event_pos(e).x())
        if i is not None and self.cells[i] is not None and e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.clicked.emit(i)

    def mouseMoveEvent(self, e):
        i = self.cell_at(event_pos(e).x())
        tip = self.cells[i][1] if i is not None and self.cells[i] else ""
        self.setCursor(Qt.CursorShape.PointingHandCursor if tip else Qt.CursorShape.ArrowCursor)
        if tip != self.toolTip():
            self.setToolTip(tip)

    def paintEvent(self, _event):
        p = QPainter(self)
        mid = _role(self, QPalette.ColorRole.Mid)
        for i, c in enumerate(self.cells):
            r = self._cell_rect(i).adjusted(0.5, 0.5, -0.5, -0.5)
            if c is not None:
                p.fillRect(r, _swatch_colour(c[0]))
            p.setPen(QPen(mid, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)
