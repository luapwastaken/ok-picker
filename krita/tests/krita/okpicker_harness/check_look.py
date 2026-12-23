"""Layout at several widths, the marker ring at the edges, and the screenshots."""

import os
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton, QToolButton, QWidget
from . import live
from .drive import FIXED, area_pt, drag, floating, put_colour, reset_docker, set_holds, track_pt, wheel_area_pt
from .report import OUT, R, THEME, check, wait


def shot(widget, name):
    img = widget.grab().toImage()
    ok = img.save(os.path.join(OUT, name))
    R["screenshots"].append({"file": name, "size": [img.width(), img.height()], "saved": ok})
    return img


def clipped_widgets():
    out = []
    for cls in (QLabel, QPushButton, QToolButton, QCheckBox, QLineEdit, QComboBox):
        for wdg in live.D.findChildren(cls):
            if not wdg.isVisible() or wdg.objectName() == "qt_spinbox_lineedit":
                continue
            m = wdg.minimumSizeHint()
            if wdg.width() < m.width() - 1 or wdg.height() < m.height() - 1:
                out.append(
                    (
                        cls.__name__,
                        wdg.text() if hasattr(wdg, "text") and callable(wdg.text) else "",
                        [wdg.width(), wdg.height()],
                        [m.width(), m.height()],
                    )
                )
    return out


def run_layout(label):
    d = {}
    combos = [
        ("square", "hsb"),
        ("square", "rgb"),
        ("square", "oklch"),
        ("wheel", "hsl"),
        ("sliders", "cmyk"),
        ("oklch", "oklch"),
    ]
    for width in (240, 480, 620):
        floating(width)
        for style, model in combos:
            reset_docker(style, model)
            put_colour(FIXED)
            wait(60)
            sa = live.D.widget()
            hbar = sa.horizontalScrollBar()
            clipped = clipped_widgets()
            vis = [wd for wd in live.D.controls.findChildren(QWidget) if wd.isVisible()]
            beyond = [
                (type(wd).__name__, wd.mapTo(live.D.controls, wd.rect().topRight()).x())
                for wd in vis
                if wd.mapTo(live.D.controls, wd.rect().topRight()).x() > live.D.controls.width() + 1
            ]
            surfaces = {"area": live.D.area, "plane": live.D.plane, "wheel": live.D.wheel}
            sizes = {k: [v.width(), v.height()] for k, v in surfaces.items() if v.isVisible()}
            key_ = "%d/%s/%s" % (width, style, model)
            d[key_] = {
                "docker": [live.D.width(), live.D.height()],
                "h_scrollbar": hbar.isVisible(),
                "clipped": clipped,
                "beyond_right": beyond,
                "sizes": sizes,
            }
            ok = (
                not hbar.isVisible()
                and not clipped
                and not beyond
                and all(s[0] > 100 and s[1] > 100 for s in sizes.values())
            )
            check(
                "[%s] layout %s: nothing cut off, no horizontal scrollbar, areas scale with the width" % (label, key_),
                ok,
                d[key_] if not ok else sizes,
            )
        # the areas scale with the docker width
    a240 = d["240/square/hsb"]["sizes"]["area"]
    a480 = d["480/square/hsb"]["sizes"]["area"]
    check(
        "[%s] the Square scales with the docker width (240: %s, 480: %s)" % (label, a240, a480),
        a480[0] > a240[0] + 150 and a480[1] > a240[1],
        (a240, a480),
    )
    return d


def ring_clearance():
    """The marker ring is never cut: at every corner and edge of each surface its pixels stay inside the widget."""
    d = {}
    floating(300)
    reset_docker("square", "hsb")
    put_colour(FIXED)
    worst = []
    cases = [(live.D.area, "square", lambda: live.D.area), (live.D.plane, "oklch", lambda: live.D.plane)]
    for surface_name, style, get in cases:
        reset_docker(style, "oklch" if style == "oklch" else "hsb")
        put_colour(FIXED)
        surf = get()
        for u, v in ((0, 0), (1, 0), (0, 1), (1, 1), (0.5, 0), (0, 0.5), (1, 0.5), (0.5, 1)):
            surf.u, surf.v = u, v
            surf.update()
            wait(20)
            img = surf.grab().toImage()
            surf.u, surf.v = 0.5, 0.5
            surf.update()
            wait(20)
            mid = surf.grab().toImage()
            diff = [
                (px, py)
                for py in range(img.height())
                for px in range(img.width())
                if img.pixel(px, py) != mid.pixel(px, py)
            ]
            # the pixels that differ include the ring at both places; the ring's neighbourhood at (u, v) must touch no
            # edge of the widget
            r = surf.art_rect()
            cx = r.left() + u * r.width()
            cy = r.top() + (1 - v) * r.height()
            near = [(px, py) for px, py in diff if abs(px - cx) <= 9 and abs(py - cy) <= 9]
            if near:
                bb = (
                    min(p[0] for p in near),
                    min(p[1] for p in near),
                    max(p[0] for p in near),
                    max(p[1] for p in near),
                )
                cut = bb[0] <= 0 or bb[1] <= 0 or bb[2] >= img.width() - 1 or bb[3] >= img.height() - 1
                if cut:
                    worst.append((surface_name, u, v, bb, [img.width(), img.height()]))
            else:
                worst.append((surface_name, u, v, "no ring pixels found", None))
    d["cut"] = worst
    check("the marker ring is whole at every edge and corner of the area and the plane", not worst, worst[:3])
    return d


COMBOS = [
    ("square", "hsb"),
    ("square", "hsl"),
    ("square", "rgb"),
    ("square", "cmyk"),
    ("square", "oklch"),
    ("wheel", "hsb"),
    ("wheel", "hsl"),
    ("sliders", "hsb"),
    ("sliders", "hsl"),
    ("sliders", "rgb"),
    ("sliders", "cmyk"),
    ("sliders", "oklch"),
    ("oklch", "lc"),
    ("oklch", "ch"),
    ("oklch", "hl"),
]


def sheet(images, name, columns):
    """The shots side by side in one picture (the docker's own grab of each), for a look at the whole set."""
    from PyQt5.QtGui import QImage, QPainter

    cell_w = max(i.width() for i in images)
    cell_h = max(i.height() for i in images)
    rows = (len(images) + columns - 1) // columns
    out = QImage(cell_w * columns, cell_h * rows, QImage.Format_RGB32)
    out.fill(QColor(120, 120, 120))
    p = QPainter(out)
    for n, img in enumerate(images):
        p.drawImage((n % columns) * cell_w, (n // columns) * cell_h, img)
    p.end()
    out.save(os.path.join(OUT, name))
    R["screenshots"].append({"file": name, "size": [out.width(), out.height()], "saved": True})


def run_screenshots(label):
    d = {}
    for width in (240, 480):
        floating(width, 880)
        for hold in (False, True):
            images = []
            for style, m in COMBOS:
                if style == "oklch":
                    reset_docker("oklch", "oklch", m)
                else:
                    reset_docker(style, m)
                put_colour(FIXED)
                set_holds(value=hold)
                if hold:
                    # one move so the hold has captured and the lines are drawn from a colour it made
                    drag(
                        live.D.area
                        if style in ("square",)
                        else live.D.plane
                        if style == "oklch"
                        else live.D.wheel
                        if style == "wheel"
                        else live.D.slider_rows[1].track,
                        [area_pt(0.45, 0.55, live.D.area)]
                        if style == "square"
                        else [area_pt(0.4, 0.5, live.D.plane)]
                        if style == "oklch"
                        else [wheel_area_pt(0.5, 0.5)]
                        if style == "wheel"
                        else [track_pt(live.D.slider_rows[1].track, 0.5)],
                    )
                wait(120)
                tag = "%s-%s" % (style, m)
                images.append(shot(live.D, "%s-%s-%dpx%s.png" % (THEME, tag, width, "-hold" if hold else "")))
            sheet(images, "sheet-%s-%dpx%s.png" % (THEME, width, "-hold" if hold else ""), 5)
        set_holds(value=False)
    d["count"] = len(R["screenshots"])
    return d


def run_docked():
    """The docker docked (its default place): usable at that width."""
    live.D.setFloating(False)
    wait(400)
    d = {"docked_size": [live.D.width(), live.D.height()], "floating": live.D.isFloating()}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    wait(100)
    d["h_scrollbar"] = live.D.widget().horizontalScrollBar().isVisible()
    shot(live.D, "%s-docked.png" % THEME)
    shot(live.WIN.qwindow(), "%s-main-window.png" % THEME)
    check(
        "docked: no horizontal scrollbar and the docker shows its controls",
        not d["h_scrollbar"] and live.D.area.isVisible(),
        d,
    )
    return d
