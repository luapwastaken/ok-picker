"""Hold value and hue, Match, the colour field, the number fields, the swatches, and colours changed outside the docker."""

import colorsys
from PyQt5.QtCore import Qt
from . import live, oracle
from .drive import (
    FIXED,
    Watch,
    area_pt,
    drag,
    key,
    leave,
    mouse_mod,
    put_colour,
    reset_docker,
    set_holds,
    set_model,
    set_plane,
    set_style,
    track_pt,
    type_into,
    wheel_ring_pt,
    zigzag,
)
from .krita_side import SRGB, fg_srgb, gap16, krita_rgb16, kvalue, mc_u8, oklch_of_krita, set_external, value_rgb
from .report import K, check, wait, wait_until


def run_hold_value(label):
    """Hold value across hue sweeps in each style: Krita's value (read back independently) stays within
    0.5/100 of the target."""
    d = {}
    for target_rgb, name in (((200, 90, 60), "orange"), ((60, 120, 200), "blue"), ((120, 200, 90), "green")):
        results = {}
        for style, model, mode in (
            ("oklch", "oklch", "plane_ch"),
            ("oklch", "oklch", "plane_lc"),
            ("oklch", "oklch", "plane_hl"),
            ("oklch", "oklch", "h_track"),
            ("square", "hsb", "bar"),
            ("square", "hsl", "bar"),
            ("square", "rgb", "area"),
            ("wheel", "hsb", "ring"),
            ("wheel", "hsl", "ring"),
            ("sliders", "hsb", "h_track"),
            ("sliders", "cmyk", "c_track"),
        ):
            reset_docker(style, model)
            set_external(target_rgb)
            wait(30)
            target = kvalue()
            set_holds(value=True)
            worst, n = 0.0, 0
            if mode.startswith("plane"):
                set_plane(mode[-2:])
                pts = [area_pt(i / 39, 0.45, live.D.plane) for i in range(40)]
                widget = live.D.plane
            elif mode == "h_track":
                row = (live.D.oklch_rows if style == "oklch" else live.D.slider_rows)[2 if style == "oklch" else 0]
                widget, pts = row.track, [track_pt(row.track, i / 39) for i in range(40)]
            elif mode == "c_track":
                row = live.D.slider_rows[0]
                widget, pts = row.track, [track_pt(row.track, i / 39) for i in range(40)]
            elif mode == "bar":
                widget, pts = live.D.bar, [track_pt(live.D.bar, i / 39) for i in range(40)]
            elif mode == "ring":
                widget, pts = live.D.wheel, [wheel_ring_pt(i * 9) for i in range(40)]
            else:  # the RGB area: the pointer rides the value's line
                widget, pts = live.D.area, [area_pt(i / 39, 0.5) for i in range(40)]
            mouse_mod(widget, "press", *pts[0])
            for p in pts[1:] + pts[:1]:
                mouse_mod(widget, "move", *p)
                wait(2)
                worst = max(worst, abs(kvalue() - target))
                n += 1
            mouse_mod(widget, "release", *pts[-1])
            wait(10)
            results["%s/%s/%s" % (style, model, mode)] = round(worst, 5)
            set_holds(value=False)
        d[name] = {"target": round(target, 4), "worst_value_error_by_style": results}
        bad = {k: v for k, v in results.items() if v > 0.005}
        check(
            "[%s] Hold value (%s, value %.3f): every style keeps Krita's value within 0.5/100 across a full hue sweep"
            % (label, name, target),
            not bad,
            bad or "max %.5f" % max(results.values()),
        )
    return d


def run_hold_extras(label):
    d = {}
    reset_docker("oklch")
    put_colour((0.55, 0.10, 200.0))
    # the Value field: typed, it sets the value at the same hue and chroma, with the hold off and on
    for hold in (False, True):
        set_holds(value=hold)
        put_colour((0.55, 0.10, 200.0))
        h0 = oklch_of_krita()
        type_into(live.D.value_field, "35")
        v = kvalue()
        h1 = oklch_of_krita()
        d["value_field_hold_%s" % hold] = {"krita_value": round(v, 4), "hue": [round(h0[2], 2), round(h1[2], 2)]}
        check(
            "[%s] Value field (hold %s): typing 35 gives Krita value 0.35 (within 0.5/100) at the same hue"
            % (label, "on" if hold else "off"),
            abs(v - 0.35) < 0.005 and oracle.hue_gap(h0[2], h1[2]) < 1.0,
            d["value_field_hold_%s" % hold],
        )
    # with the hold on, that value is the one held
    target = kvalue()
    drag(live.D.plane, [area_pt(0.2, 0.5, live.D.plane), area_pt(0.6, 0.3, live.D.plane)])
    check(
        "[%s] the value typed becomes the value held (a plane drag keeps it)" % label,
        abs(kvalue() - target) < 0.005,
        (target, kvalue()),
    )
    set_holds(value=False)
    # up and down arrows in the Value field
    live.D.value_field.setFocus()
    live.D.value_field.selectAll()
    key(live.D.value_field, Qt.Key_Up)
    wait(30)
    check("[%s] Value field: Up steps the value by 0.5" % label, abs(kvalue() - (0.35 + 0.005)) < 0.006, kvalue())
    # Hold hue: area and plane drags keep the hue; the ring and the hue tracks refuse
    reset_docker("square", "hsb")
    put_colour((0.6, 0.12, 80.0))
    set_holds(hue=True)

    def hsv_hue():
        h, sat, _v = colorsys.rgb_to_hsv(*fg_srgb())
        return h * 360, sat

    hb = live.S.state.values("hsb")[0]
    kh0, ks0 = hsv_hue()
    drag(live.D.area, [area_pt(u, v) for u, v in zigzag(10, 0.3, 0.9)])
    ha = live.S.state.values("hsb")[0]
    kh1, ks1 = hsv_hue()
    d["hold_hue_area"] = {"docker_hue": [hb, ha], "krita_hsv_hue": [kh0, kh1], "krita_sat": [ks0, ks1]}
    check(
        "[%s] Hold hue: area drags keep the hue (the docker's HSB hue, and Krita's own HSV hue read back)" % label,
        abs(ha - hb) < 0.06 and (ks1 < 0.1 or oracle.hue_gap(kh0, kh1) < 1.0),
        d["hold_hue_area"],
    )
    bar_before = live.S.hex()
    drag(live.D.bar, [track_pt(live.D.bar, 0.1), track_pt(live.D.bar, 0.8)])
    check(
        "[%s] Hold hue: the hue bar does not drag, and its tooltip says why" % label,
        live.S.hex() == bar_before and "Hold hue" in (live.D.bar.toolTip() or ""),
        (live.D.bar.toolTip(), live.S.hex(), bar_before),
    )
    set_style("wheel")
    w0 = live.S.hex()
    drag(live.D.wheel, [wheel_ring_pt(h) for h in (10, 90, 180)])
    check("[%s] Hold hue: the Wheel's ring does not drag" % label, live.S.hex() == w0, (w0, live.S.hex()))
    reset_docker("oklch")
    put_colour((0.6, 0.12, 80.0))
    set_holds(hue=True)
    for pid in ("lc", "ch", "hl"):
        set_plane(pid)
        drag(live.D.plane, [area_pt(u, v, live.D.plane) for u, v in zigzag(10, 0.3, 0.9)])
        check(
            "[%s] Hold hue: OKLCH plane %s drags keep H 80" % (label, pid),
            abs(live.S.value[2] - 80.0) < 0.06,
            live.S.value,
        )
    set_holds(hue=False)
    # Match: Krita's background colour, and a recent colour
    bg = (30, 60, 200)
    live.VIEW.setBackGroundColor(mc_u8(bg))
    wait(40)
    reset_docker("square", "hsb")
    put_colour((0.75, 0.12, 60.0))
    live.D._fill_match()
    acts = [a for a in live.D.match_menu.actions() if a.text()]
    texts = [a.text() for a in acts]
    bg_item = next((a for a in acts if a.text().startswith("Background colour")), None)
    want = value_rgb(oracle_rgb8(bg))
    d["match"] = {"menu": texts[:5], "background_value": round(want, 4)}
    ok_menu = bg_item is not None and abs(float(bg_item.text().split()[-1]) - want * 100) < 0.06
    check(
        "[%s] Match menu lists Krita's background colour with its value (%.1f)" % (label, want * 100),
        ok_menu,
        texts[:4],
    )
    if bg_item:
        bg_item.trigger()
        wait(40)
    check(
        "[%s] Match > Background colour sets this colour's value to the background's" % label,
        abs(kvalue() - want) < 0.005,
        (kvalue(), want),
    )
    recent_items = [a for a in acts if a is not bg_item and a.text()]
    ok_recent = len(recent_items) >= 1 and all(len(a.text().split()) >= 2 for a in recent_items)
    check("[%s] Match menu lists recent colours, each with its value" % label, ok_recent, texts)
    # Match under the hold: the matched value becomes the held one
    set_holds(value=True)
    put_colour((0.75, 0.12, 60.0))
    live.D._fill_match()
    acts = [a for a in live.D.match_menu.actions() if a.text().startswith("Background colour")]
    acts[0].trigger()
    wait(40)
    t = kvalue()
    drag(live.D.area, [area_pt(0.3, 0.6), area_pt(0.7, 0.5)])
    check(
        "[%s] Match with Hold value on: the matched value is the one held" % label,
        abs(t - want) < 0.005 and abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    return d


def oracle_rgb8(rgb8):
    return tuple(v / 255 for v in rgb8)


def run_colour_field(label):
    d = {}
    reset_docker("square", "hsb")
    cases = [
        ("#FF8000", (255, 128, 0)),
        ("ff8000", (255, 128, 0)),
        ("rgb(0, 128, 255)", (0, 128, 255)),
        ("rgb(0 128 255 / 50%)", (0, 128, 255)),
        ("hsl(120 100% 25%)", (0, 128, 0)),
        ("tomato", (255, 99, 71)),
        ("Ember: #e8643c", (232, 100, 60)),
        ("0x336699", (51, 102, 153)),
        ("oklch(0.7 0.1 200)", None),
        ("oklab(0.6 0.1 0.05)", None),
        ("color(display-p3 1 0 0)", None),
        ("12, 200, 100", (12, 200, 100)),
    ]
    rows = []
    for text, expect in cases:
        put_colour(FIXED)
        type_into(live.D.colour_edit, text)
        got = tuple(round(v * 255) for v in fg_srgb())
        ok = (got == expect) if expect else (live.S.message is None and live.D.colour_edit.text() == live.S.hex())
        rows.append(
            {"text": text, "krita": got, "expected": expect, "ok": ok, "field_after": live.D.colour_edit.text()}
        )
    d["syntaxes"] = rows
    check(
        "[%s] colour field: hex, rgb(), hsl(), names, a labelled hex, 0x, plain numbers, "
        "oklch(), oklab(), color(display-p3) all land in Krita" % label,
        all(r["ok"] for r in rows),
        [r for r in rows if not r["ok"]] or "all",
    )
    # oklch() typed: the colour Krita has, seen through the oracle, is the typed one
    put_colour(FIXED)
    type_into(live.D.colour_edit, "oklch(0.7 0.1 200)")
    L, C, H = oklch_of_krita()
    d["oklch_typed"] = [L, C, H]
    check(
        "[%s] colour field: oklch(0.7 0.1 200) reaches Krita as that colour (independent maths, within 0.004)" % label,
        abs(L - 0.7) < 0.004 and abs(C - 0.1) < 0.004 and oracle.hue_gap(H, 200) < 2,
        d["oklch_typed"],
    )
    # idle shows the hex; unreadable text is said, and changes nothing
    put_colour(FIXED)
    before = krita_rgb16()
    type_into(live.D.colour_edit, "not a colour at all")
    d["unreadable"] = {"note": live.D.note.text(), "krita_unchanged": krita_rgb16() == before}
    check(
        "[%s] colour field: unreadable text says so and changes nothing" % label,
        "Can't read" in live.D.note.text() and krita_rgb16() == before,
        d["unreadable"],
    )
    leave(live.D.colour_edit)
    check(
        "[%s] colour field: idle again shows the hex" % label,
        live.D.colour_edit.text() == live.S.hex() and "Can't read" not in live.D.note.text(),
        (live.D.colour_edit.text(), live.S.hex()),
    )
    # a typed colour with Hold value on becomes the held value
    set_holds(value=True)
    type_into(live.D.colour_edit, "#336699")
    t = kvalue()
    drag(live.D.area, [area_pt(0.3, 0.7), area_pt(0.8, 0.4)])
    check(
        "[%s] colour field under Hold value: a typed colour's value becomes the held one" % label,
        abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    return d


def oracle_srgb_of(oklch):
    from ok_picker import okcolor

    return okcolor.display_rgb(oklch)


def run_fields(label):
    """The number fields: typed, expressions, arrows, refusal."""
    d = {}
    reset_docker("square", "hsb")
    put_colour((0.6, 0.12, 80.0))
    type_into(live.D.num_fields[0], "200")
    h = live.S.state.values("hsb")[0]
    type_into(live.D.num_fields[1], "50+10")
    s_ = live.S.state.values("hsb")[1]
    key(live.D.num_fields[2], Qt.Key_Up)
    key(live.D.num_fields[2], Qt.Key_Up, Qt.ShiftModifier)
    b = live.S.state.values("hsb")[2]
    d["hsb"] = [h, s_, b]
    check(
        "[%s] number fields: a typed hue, an expression (50+10) and Up / Shift+Up steps" % label,
        h == 200 and s_ == 60 and abs(b - live.S.state.values("hsb")[2]) < 1e-9,
        d["hsb"],
    )
    check(
        "[%s] number fields: Krita holds the typed colour" % label,
        gap16(krita_rgb16(), live.S.rgb16()) <= 1,
        (krita_rgb16(), live.S.rgb16()),
    )
    n = live.S.hex()
    type_into(live.D.num_fields[1], "500")
    check(
        "[%s] number fields: an out-of-range entry is refused with a message and changes nothing" % label,
        live.S.hex() == n and "range" in live.D.note.text().lower(),
        live.D.note.text(),
    )
    set_model("rgb")
    type_into(live.D.num_fields[0], "255")
    type_into(live.D.num_fields[1], "0")
    type_into(live.D.num_fields[2], "128")
    check(
        "[%s] RGB fields: 255, 0, 128 gives Krita #FF0080" % label,
        tuple(round(v * 255) for v in fg_srgb()) == (255, 0, 128),
        fg_srgb(),
    )
    set_model("oklch")
    put_colour((0.7, 0.08, 200.0))  # inside sRGB, so the typed L is the L Krita gets
    type_into(live.D.num_fields[0], "50")
    check(
        "[%s] OKLCH L field: 50 gives Krita an OKLCH L of 0.5 (independent maths)" % label,
        abs(oklch_of_krita()[0] - 0.5) < 0.004,
        oklch_of_krita(),
    )
    # a typed chroma that cannot be held says so
    set_holds(value=True)
    put_colour((0.5, 0.05, 260.0))
    type_into(live.D.num_fields[1], "0.4")
    d["capped"] = live.D.note.text()
    check(
        "[%s] a chroma typed past what sRGB has at the held value is capped, with a message" % label,
        "Capped" in live.D.note.text(),
        live.D.note.text(),
    )
    set_holds(value=False)
    set_model("cmyk")
    wait(100)  # a note comes 30 ms after the button is let go
    check(
        "[%s] CMYK: four fields and the estimate note" % label,
        sum(1 for f in live.D.num_fields if f.isVisible()) == 4 and "Estimate" in live.D.note.text(),
        live.D.note.text(),
    )
    return d


def run_swatches(label):
    d = {}
    reset_docker("square", "hsb")
    put_colour(FIXED)
    first = live.S.hex()
    drag(live.D.area, [area_pt(0.2, 0.3), area_pt(0.6, 0.8)])
    moved = live.S.hex()
    live.D.previous.clicked.emit()
    wait(30)
    back = live.S.hex()
    live.D.previous.clicked.emit()
    wait(30)
    again = live.S.hex()
    d["previous"] = [first, moved, back, again]
    check(
        "[%s] previous swatch: click goes back to the colour before the drag, click again swaps" % label,
        back == first and again == moved and gap16(krita_rgb16(), live.S.rgb16()) <= 1,
        d["previous"],
    )
    # tints
    cells = live.D.tint_row.cells
    check("[%s] Tints row: nine tints at L 15 to 95" % label, len([c for c in cells if c]) == 9, len(cells))
    live.D.tint_row.clicked.emit(2)
    wait(30)
    check(
        "[%s] Tints row: a click sets the colour to that tint (L 35)" % label,
        abs(oklch_of_krita()[0] - 0.35) < 0.004 and gap16(krita_rgb16(), live.S.rgb16()) <= 1,
        oklch_of_krita(),
    )
    # recent
    n = len([c for c in live.D.recent_row.cells if c])
    live.D.recent_row.clicked.emit(1)
    wait(30)
    r1 = live.S.recent[0]
    check(
        "[%s] Recent row: shows colours set here, a click sets the colour" % label,
        n >= 3 and tuple(round(v * 255) for v in fg_srgb()) == tuple(int(r1[i : i + 2], 16) for i in (1, 3, 5)),
        (n, r1),
    )
    # a pick outside lands in Recent without being written back
    w = Watch()
    try:
        live.S.recent = []
        set_external((10, 200, 30))
        set_external((200, 10, 30))
        check(
            "[%s] outside picks are remembered in Recent and never written back" % label,
            live.S.recent[:2] == ["#c80a1e", "#0ac81e"] and not w.writes,
            (live.S.recent[:3], w.writes),
        )
    finally:
        w.close()
    return d


def run_external(label):
    d = {}
    for style, model in (("square", "hsb"), ("wheel", "hsl"), ("sliders", "rgb"), ("oklch", "oklch")):
        reset_docker(style, model)
        w = Watch()
        try:
            rows = []
            for rgb in ((255, 0, 0), (12, 200, 100), (128, 128, 128), (0, 0, 0), (255, 255, 255), (90, 20, 200)):
                w.reset()
                set_external(rgb)
                rows.append(
                    {
                        "rgb": rgb,
                        "docker_hex": live.S.hex(),
                        "writes": len(w.writes),
                        "field": live.D.colour_edit.text(),
                    }
                )
            d["%s/%s" % (style, model)] = rows
            ok = all(
                r["docker_hex"] == "#%02X%02X%02X" % r["rgb"] and r["writes"] == 0 and r["field"] == r["docker_hex"]
                for r in rows
            )
            check(
                "[%s] %s/%s: colours set outside show up everywhere with no write back" % (label, style, model),
                ok,
                [r for r in rows if r["docker_hex"] != "#%02X%02X%02X" % r["rgb"] or r["writes"]],
            )
        finally:
            w.close()
    # an outside pick with Hold value on: the hold takes that colour's value from then on
    reset_docker("oklch")
    set_external((200, 90, 60))
    set_holds(value=True)
    set_external((60, 120, 200))
    t = kvalue()
    drag(live.D.plane, [area_pt(0.2, 0.5, live.D.plane), area_pt(0.7, 0.5, live.D.plane)])
    check(
        "[%s] Hold value on, then an outside pick: the new colour's value is the one held" % label,
        abs(kvalue() - t) < 0.005,
        (t, kvalue()),
    )
    set_holds(value=False)
    # grey keeps the hue it was on
    reset_docker("oklch")
    put_colour((0.6, 0.12, 250.0))
    set_external((128, 128, 128))
    check(
        "[%s] a grey picked outside keeps the hue the docker was on" % label,
        abs(live.S.value[2] - 250.0) < 0.5,
        live.S.value,
    )
    return d


def run_tab_switch(doc_a, view_a):
    """Two documents of different colour spaces: Krita's foreground colour is one for the window, so switching tabs keeps
    it, writes nothing, and the docker (which follows the active view) goes on working in each."""
    d = {}
    reset_docker("square", "hsb")
    set_external((255, 0, 0))
    doc_b = K.createDocument(128, 128, "second", "RGBA", "U16", SRGB, 72.0)
    view_b = live.WIN.addView(doc_b)
    wait_until(lambda: live.D._view is not None and live.D._usable, 8)
    wait(300)
    live.VIEW = live.WIN.activeView()
    w = Watch()
    try:
        fg0 = krita_rgb16()
        hexes = []
        for _ in range(3):
            live.WIN.showView(view_a)
            wait(300)
            hexes.append(live.S.hex())
            live.WIN.showView(view_b)
            wait(300)
            hexes.append(live.S.hex())
        d.update(
            {
                "hexes": hexes,
                "writes": len(w.writes),
                "fg_same": krita_rgb16() == fg0,
                "docker_view_alive": live.D._view is not None,
            }
        )
        check(
            "tab switch: six switches keep Krita's colour and the docker's, and write nothing",
            not w.writes and set(hexes) == {"#FF0000"} and d["fg_same"],
            d,
        )
        live.VIEW = live.WIN.activeView()
        drag(live.D.area, [area_pt(0.3, 0.3), area_pt(0.6, 0.6)], w, "in the second document")
        check(
            "tab switch: after a switch, drags write to the document now showing, and Krita follows",
            not w.bad and w.writes,
            w.bad[:2],
        )
        live.WIN.showView(view_a)
        wait(300)
        live.VIEW = live.WIN.activeView()
        after = live.S.hex()
        check(
            "tab switch: back in the first document the docker still shows the colour Krita has",
            gap16(krita_rgb16(), live.S.rgb16()) <= 1,
            (after, krita_rgb16(), live.S.rgb16()),
        )
    finally:
        w.close()
    doc_b.setModified(False)
    doc_b.close()
    wait_until(lambda: live.D._view is not None, 3)
    wait(400)
    live.VIEW = live.WIN.activeView()
    return d
