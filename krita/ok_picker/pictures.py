"""The pictures of Light and Layers: the ball in its zones, the object as it is lit, and the still life in the drawing's
flats. The numbers are in zones.py, lit.py and still.py; here they become images, and a press on one takes its colour."""

import array

from . import layers, lit, lit_shapes, still, zones
from .models import hex_to_oklch
from .okcolor import js_round
from .qt import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QSizePolicy,
    Qt,
    QWidget,
    event_pos,
)
from .space import clamp
from .toolkit import _policy

BLACK, WHITE = QColor(0, 0, 0), QColor(255, 255, 255)


class Picture(QWidget):
    """An image as wide as its place, `wide` by `high` in proportion, up to `most` high."""

    wide = high = 1

    def __init__(self, most):
        super().__init__()
        self.image, self.most = None, most
        _policy(self, True)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return min(self.most, w * self.high // self.wide)

    def sizeHint(self):
        return QSize(self.most * self.wide // self.high, self.most)

    def minimumSizeHint(self):
        return QSize(90, 90 * self.high // self.wide)

    def box(self):
        k = min(self.width() / self.wide, self.height() / self.high)
        w, h = self.wide * k, self.high * k
        return QRectF((self.width() - w) / 2, 0, w, h)

    def pixel(self, e):
        """The image's pixel under the pointer on a press with the left button, or None."""
        r, pos = self.box(), event_pos(e)
        if e.button() != Qt.MouseButton.LeftButton or self.image is None or not r.contains(pos):
            return None
        w, h = self.image.width(), self.image.height()
        return int(clamp((pos.x() - r.left()) / r.width() * w, 0, w - 1)), int(
            clamp((pos.y() - r.top()) / r.height() * h, 0, h - 1)
        )

    def paintEvent(self, _event):
        if self.image is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if not self.isEnabled():
            p.setOpacity(0.5)
        p.drawImage(self.box(), self.image)


class Ball(Picture):
    """A ball in the ramp's colour under its light: a press takes the zone it lands on."""

    def __init__(self, fn):
        super().__init__(zones.BALL)
        self.fn, self.map, self.colours = fn, None, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_ball(self, m, found):
        """The picture is made once for a direction of the light; a new colour only changes its palette."""
        if m is not self.map:
            self.map, self.colours = m, None
            self.image = QImage(m.index, m.size, m.size, m.size, QImage.Format.Format_Indexed8)
        colours = m.palette(found)
        if colours != self.colours:
            self.colours = colours
            self.image.setColorTable([QColor(*c).rgb() for c in colours])
            self.update()

    def mousePressEvent(self, e):
        at = self.pixel(e)
        zone = self.map.px[at[1] * self.map.size + at[0]] if at else 0
        if 1 <= zone <= len(zones.ZONES):
            self.fn(zones.ZONES[zone - 1])


class ObjectPicture(Picture):
    """The ramp on a lit shape. A small picture is made at once, so a drag shows it move, and a full one when things rest."""

    COARSE, FINE = {"cloth": 64}, {"cloth": 160}  # pixels across; the others take 72 and 200

    def __init__(self, jobs, fn):
        super().__init__(200)
        self.jobs, self.fn = jobs, fn
        self.want = self.shown = self.pixels = None
        self.lights = {}  # size -> (what lit it, the lit shape): a new colour only paints it again
        self.setCursor(Qt.CursorShape.CrossCursor)

    def show_object(self, shape, fold, banded, fin, azimuth, elevation, steps, material, light):
        self.want = want = (shape, fold, banded, fin, azimuth, elevation, tuple(steps), material, tuple(light))
        if self.shown != (want, True):
            self._coarse()
            self.jobs.run(
                "object",
                want,
                lambda: self._steps(want, self.FINE.get(shape, 200)),
                lambda px: self._show(want, px, True),
                200,
            )

    def _coarse(self):
        want = self.want

        def done(px):
            self._show(want, px, False)
            if self.want != want:
                self._coarse()

        if self.shown is None or self.shown[0] != want:
            self.jobs.latest("object now", want, lambda: self._steps(want, self.COARSE.get(want[0], 72)), done)

    def _steps(self, want, size):
        shape, fold, banded, fin, azimuth, elevation, steps, material, light = want
        key = (shape, fold, fin, azimuth, elevation)
        if self.lights.get(size, (None,))[0] != key:
            surface = yield from lit_shapes.surface_steps(shape, size, fold)
            self.lights[size] = (key, (yield from lit.light_steps(surface, fin, azimuth, elevation)))
        return (yield from lit.paint_steps(self.lights[size][1], steps, material, light, fin, banded)), size

    def _show(self, want, px, fine):
        if fine or self.shown != (want, True):
            self.pixels, size = bytes(px[0]), px[1]  # the image reads these bytes: they stay as long as it does
            self.image, self.shown = (
                QImage(self.pixels, size, size, size * 4, QImage.Format.Format_RGBA8888),
                (want, fine),
            )
            self.update()

    def mousePressEvent(self, e):
        at = self.pixel(e)
        c = self.image.pixelColor(*at) if at else None
        if c is not None and c.alpha():
            self.fn(hex_to_oklch(c.name()))


# ── the still life: a box, a ball and a can on a table, lit from the upper left, in a 360 by 270 picture ──────────

W, H = 360, 270
LEVELS = 8  # how finely a smooth edge is kept: every step more is more colours to work out


def _path(*points, ellipse=None):
    p = QPainterPath()
    if points:
        p.addPolygon(QPolygonF([QPointF(*q) for q in (*points, points[0])]))
    if ellipse:
        x, y, rx, ry = ellipse
        p.addEllipse(QPointF(x, y), rx, ry)
    return p


def _rect(x, y, w, h):
    return _path((x, y), (x + w, y), (x + w, y + h), (x, y + h))


def _crescent(path, dx, dy):
    """Where the path is and its copy moved by (dx, dy) is not: the side away from the move."""
    return path.subtracted(path.translated(dx, dy))


def _drawn(shapes):
    """A byte for each pixel: white and black paths over one another, smooth at the edges."""
    img = QImage(W, H, QImage.Format.Format_Grayscale8)
    img.fill(BLACK)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for path, colour in shapes:
        p.fillPath(path, colour)
    p.end()
    bits = img.constBits()
    bits.setsize(W * H)
    return bytes(bits)


def _still_steps():
    """(the cell each pixel is in, the cells): still.py's account of the picture, which only its colours change."""
    top, side = (
        _path((40, 128), (120, 128), (146, 109.8), (66, 109.8)),
        _path((120, 128), (146, 109.8), (146, 191.8), (120, 210)),
    )
    box = _rect(40, 128, 80, 82).united(top).united(side)
    ball = _path(ellipse=(205, 182, 38, 38))
    lid = _path(ellipse=(285, 120, 30, 9))
    body = _rect(255, 120, 60, 95).united(_path(ellipse=(285, 215, 30, 9)))
    can = body.united(lid)
    objects = (box, ball, can)  # back to front
    order = (("wall", _rect(0, 0, W, H)), ("table", _rect(0, 180, W, H)), ("box", box), ("ball", ball), ("can", can))
    casts = (
        _path((120, 210), (146, 192), (200, 196), (176, 214)),
        _path(ellipse=(246, 216, 38, 8)),
        _path(ellipse=(336, 214, 34, 8)),
    )

    def mask(*shapes):
        """Each object cuts what it covers of those behind it, then adds its own shape."""
        return [x for thing, own in zip(objects, shapes) for x in ((thing, BLACK), *((q, WHITE) for q in own))]

    masks = [
        [
            *((q, WHITE) for q in casts),
            *mask([side], [_crescent(ball, -15.96, -12.92)], [_crescent(body, -18, 0).subtracted(lid)]),
        ],
        mask([top], [_crescent(ball, 11.4, 9.88)], [lid, _crescent(body, 10, 0)]),
        mask(*([_crescent(q, -5, 0)] for q in objects)),
    ]
    planes = []
    level = bytes(js_round(v * LEVELS / 255) for v in range(256))
    for shapes in [[(q, WHITE if part == name else BLACK) for name, q in order] for part in still.PARTS] + masks:
        planes.append(_drawn(shapes).translate(level))
        yield
    numbers, index = {}, array.array("H")
    pixels = list(zip(*planes))
    for a in range(0, len(pixels), 6000):
        index.extend([numbers.setdefault(k, len(numbers)) for k in pixels[a : a + 6000]])
        yield
    cells = []
    for k in numbers:
        covers = [v / (sum(k[:5]) or 1) for v in k[:5]]
        cells.append((covers, covers.index(max(covers)), *(v / LEVELS for v in k[5:])))
    return index, cells


class StillPicture(Picture):
    """The still life in the flats: plain, under the layers, or as each flat's own ramp has it."""

    wide, high = 4, 3
    built = None  # the pixels and cells, the same for every docker

    def __init__(self, jobs):
        super().__init__(H)
        self.jobs, self.want = jobs, None

    def show_still(self, show, flats, solved, rows):
        """`solved`: the flats the layers were worked out for, and the recipe; None before there is one."""
        self.want = (show if solved or show != "layers" else "flats", tuple(flats), solved, tuple(rows))
        self._ask()

    def _ask(self):
        want = self.want

        def done(px):
            self.pixels = px
            self.image = QImage(px, W, H, W * 4, QImage.Format.Format_RGB32)
            self.update()
            if self.want != want:
                self._ask()

        self.jobs.latest("still", want, lambda: self._steps(want), done)

    def _steps(self, want):
        if StillPicture.built is None:
            StillPicture.built = yield from _still_steps()
        index, cells = self.built
        colours = []
        for a in range(0, len(cells), 60):
            colours += self._paint(cells[a : a + 60], *want)
            yield
        table = [0xFF000000 | r << 16 | g << 8 | b for r, g, b in colours]
        return array.array("I", map(table.__getitem__, index)).tobytes()

    def _paint(self, cells, show, flats, solved, rows):
        by = {f.id: f for f in flats}
        shown = [by.get(i) for i in still.default_parts([(f.id, f.material) for f in flats]).values()]
        rgb = [layers.hex_rgb(f.hex) if f else (99, 99, 99) for f in shown]
        if show == "flats":
            return still.paint_flats(cells, rgb)
        if show == "ramps":
            return still.paint_targets(
                cells,
                rgb,
                [f and [layers.hex_rgb(layers.typed_hex(o)) for o in (f.shadow, f.light, f.rim)] for f in shown],
            )
        used, r = solved
        known = {f.id for f in used}
        cast = [i for i, f in enumerate(shown) if r.cast and f and f.background and f.id in known]
        second = [i for i, f in enumerate(shown) if f and f.id in r.clip]
        return still.paint_layers(cells, rgb, rows, cast, second, r.space)
