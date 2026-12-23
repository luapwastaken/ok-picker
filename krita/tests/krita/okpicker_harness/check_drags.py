"""Every style and model, drag by drag: Krita's colour against the docker's after each move."""

from PyQt5.QtCore import Qt
from . import live, oracle
from .drive import (
    ALT,
    FIXED,
    Watch,
    area_pt,
    drag,
    key,
    mouse_mod,
    put_colour,
    reset_docker,
    set_plane,
    track_pt,
    wheel_area_pt,
    wheel_ring_pt,
    zigzag,
)
from .report import check, wait


def run_matrix(label):
    """Every style and model: drags on the areas, ring, bars, tracks and planes; Krita must hold what the docker meant."""
    d = {}
    w = Watch()
    try:
        for style, model in (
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
        ):
            reset_docker(style, model)
            put_colour(FIXED)
            before = live.S.hex()
            tag = "%s/%s" % (style, model)
            w.bad, w.steps = [], 0
            if style == "square":
                drag(live.D.area, [area_pt(u, v) for u, v in zigzag()], w, tag + " area")
                after_area = live.S.hex()
                drag(live.D.bar, [track_pt(live.D.bar, f) for f in (0.1, 0.4, 0.7, 0.95, 0.3)], w, tag + " bar")
                d[tag] = {"moved": after_area != before, "bar_moved": live.S.hex() != after_area}
                check(
                    "[%s] Square %s: dragging the area changes the colour and Krita follows every move"
                    % (label, model),
                    d[tag]["moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
                check(
                    "[%s] Square %s: dragging the third-component bar changes the colour and Krita follows"
                    % (label, model),
                    d[tag]["bar_moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
            elif style == "wheel":
                a0 = live.S.hex()
                drag(live.D.wheel, [wheel_ring_pt(h) for h in range(0, 360, 30)], w, tag + " ring")
                ring_moved = live.S.hex() != a0
                a1 = live.S.hex()
                drag(live.D.wheel, [wheel_area_pt(u, v) for u, v in zigzag()], w, tag + " wheel area")
                d[tag] = {"ring_moved": ring_moved, "area_moved": live.S.hex() != a1}
                check(
                    "[%s] Wheel %s: the ring and the inner area move the colour and Krita follows every move"
                    % (label, model),
                    ring_moved and d[tag]["area_moved"] and not w.bad,
                    w.bad[:2] or tag,
                )
            else:
                rows = live.D.slider_rows if style == "sliders" else live.D.oklch_rows
                moved = []
                for i, row in enumerate(rows):
                    if not row.widget.isVisible():
                        continue
                    h0 = live.S.hex()
                    drag(row.track, [track_pt(row.track, f) for f in (0.2, 0.5, 0.8, 0.35)], w, tag + " track %d" % i)
                    moved.append(live.S.hex() != h0)
                d[tag] = {"tracks_moved": moved}
                check(
                    "[%s] %s %s: each track moves the colour and Krita follows every move" % (label, style, model),
                    all(moved) and not w.bad,
                    (moved, w.bad[:2]),
                )
        # the OKLCH style: the three planes, its tracks, the Max button
        reset_docker("oklch")
        for pid in ("lc", "ch", "hl"):
            set_plane(pid)
            put_colour(FIXED)
            w.bad, w.steps = [], 0
            h0 = live.S.hex()
            drag(live.D.plane, [area_pt(u, v, live.D.plane) for u, v in zigzag(16, 0.08, 0.92)], w, "plane " + pid)
            d["plane_" + pid] = {"moved": live.S.hex() != h0, "steps": w.steps}
            check(
                "[%s] OKLCH plane %s: dragging moves the colour and Krita follows every move" % (label, pid),
                d["plane_" + pid]["moved"] and not w.bad,
                w.bad[:2] or pid,
            )
        set_plane("lc")
        put_colour(FIXED)
        w.bad = []
        h0 = live.S.hex()
        for row_i in (0, 1, 2):
            drag(
                live.D.oklch_rows[row_i].track,
                [track_pt(live.D.oklch_rows[row_i].track, f) for f in (0.3, 0.6)],
                w,
                "oklch row %d" % row_i,
            )
        live.D.max_button.click()
        wait(30)
        w.agree("max")
        c_edge = oracle.max_chroma(live.S.value[0], live.S.value[2])
        d["max_chroma"] = {"c": live.S.value[1], "edge": c_edge}
        check(
            "[%s] OKLCH Max chroma button lands on the sRGB edge at this L and hue (within 2e-4)" % label,
            abs(live.S.value[1] - c_edge) < 2e-4 and live.S.value[1] <= c_edge + 1e-9,
            d["max_chroma"],
        )
        check("[%s] OKLCH rows: Krita follows every move" % label, not w.bad, w.bad[:2])
        # the C track snaps to the sRGB edge within 4 px; Alt bypasses
        put_colour(FIXED)
        tr = live.D.oklch_rows[1].track
        edge = oracle.max_chroma(live.S.value[0], live.S.value[2])
        ch = live.D.oklch_rows[1].channel
        frac_edge = (edge - ch.span[0]) / (ch.span[1] - ch.span[0])
        px = tr.bar().width()
        snapped = []
        for dpx in (-3, -1, 2, 3):
            drag(tr, [track_pt(tr, frac_edge + dpx / px)])
            snapped.append(live.S.value[1])
        drag(tr, [track_pt(tr, frac_edge + 3 / px)], mods=ALT)
        free_c = live.S.value[1]
        d["snap"] = {"edge": edge, "landed": snapped, "alt_free": free_c}
        check(
            "[%s] C track: a drag within 4 px of the sRGB edge lands on it, just inside" % label,
            all(abs(c - edge) < 2e-4 and c <= edge + 1e-9 for c in snapped),
            d["snap"],
        )
        check("[%s] C track: Alt bypasses the snap" % label, abs(free_c - edge) > 4e-4, d["snap"])
        # keyboard on the area and the plane
        reset_docker("square", "hsb")
        put_colour(FIXED)
        h0 = live.S.hex()
        live.D.area.setFocus()
        for k in (Qt.Key_Right, Qt.Key_Right, Qt.Key_Up, Qt.Key_Left):
            key(live.D.area, k)
            w.agree("key")
        key(live.D.area, Qt.Key_Right, Qt.ShiftModifier)
        w.agree("key shift")
        check(
            "[%s] arrow keys on the Square move the colour and Krita follows" % label,
            live.S.hex() != h0 and not w.bad,
            w.bad[:2],
        )
    finally:
        w.close()
    return d


def run_write_counts():
    """One drag move writes Krita once, and Krita's echo is not taken for a pick."""
    reset_docker("square", "hsb")
    put_colour(FIXED)
    w = Watch()
    try:
        mouse_mod(live.D.area, "press", *area_pt(0.3, 0.6))
        w.reset()
        before_recent = list(live.S.recent)
        mouse_mod(live.D.area, "move", *area_pt(0.5, 0.5))
        wait(30)
        one = (len(w.writes), w.emits)
        mouse_mod(live.D.area, "move", *area_pt(0.5, 0.5))
        wait(30)
        same = len(w.writes)
        mouse_mod(live.D.area, "release", *area_pt(0.5, 0.5))
        wait(30)
        d = {
            "writes_for_one_move": one[0],
            "krita_emits_for_one_move": one[1],
            "writes_for_a_repeat": same,
            "recent_before": before_recent,
            "recent_after": list(live.S.recent),
        }
        check(
            "one drag move writes Krita once, and a move to the same place writes nothing more",
            one[0] == 1 and same == 1,
            d,
        )
        check(
            "Krita's echo of the docker's own write is ignored (no extra write, one colour in Recent per drag)",
            one[1] >= 1 and len(live.S.recent) - len(before_recent) <= 1,
            d,
        )
    finally:
        w.close()
    return d
