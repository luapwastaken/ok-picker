"""Timings for what runs per redraw and per drag event (python tests/bench.py). Not a test: it only prints."""

import functools
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ok_picker import areas, fast, hold, okcolor, planes, value  # noqa: E402


def clear_caches():
    for mod in (okcolor, fast, planes, value):
        for f in vars(mod).values():
            if isinstance(f, functools._lru_cache_wrapper):
                f.cache_clear()
    from ok_picker import models

    for f in vars(models).values():
        if isinstance(f, functools._lru_cache_wrapper):
            f.cache_clear()


def time_ms(fn, n=15, cold=True):
    """Median milliseconds of n calls (caches cleared before each when `cold`: a redraw at a value never seen)."""
    ts = []
    for i in range(n):
        if cold:
            clear_caches()
        t = time.perf_counter()
        fn(i)
        ts.append((time.perf_counter() - t) * 1000)
    return statistics.median(ts), max(ts)


def row(name, fn, n=15, cold=True, unit="ms"):
    med, worst = time_ms(fn, n, cold)
    if unit == "us":
        print(f"{name:<46}{med * 1000:9.0f} us median {worst * 1000:9.0f} us worst")
    else:
        print(f"{name:<46}{med:9.2f} ms median {worst:9.2f} ms worst")


W, R = 64, 48
print(f"python {sys.version.split()[0]}, grids {W}x{R}\n")
print("-- a full grid (caches cold)")
row("L x C plane (lc), one hue", lambda i: planes.plane_art("lc", 20 + i * 23.7, W, R))
row("C x H plane (ch), one lightness", lambda i: planes.plane_art("ch", 0.2 + i * 0.05, W, R))
row("H x L plane (hl), one chroma", lambda i: planes.plane_art("hl", 0.03 + i * 0.02, W, R))
row("held C x H plane, one value", lambda i: planes.plane_art("ch", 0, W, R, target=0.2 + i * 0.04), n=9)
row("area HSB / HSL / RGB grid", lambda i: [areas.area_grid(k, 100.0 + i, W, R) for k in ("hsb", "hsl", "rgb")])
row("area OKLCH grid (= lc plane)", lambda i: areas.area_grid("oklch", (0.6, 0.1, 20 + i * 23.7), W, R))
row(
    "L strip + H strip, 256 px", lambda i: (planes.l_strip(0.1, 20 + i, 256), planes.h_strip(0.6, 0.1 + i * 0.001, 256))
)
row("lc plane axis (63 P3 edges)", lambda i: planes.plane_axis(20 + i * 23.7))
print("-- a repeat of the same plane (plane_art is not cached; the edges are)")
row("L x C plane again", lambda i: planes.plane_art("lc", 120.0, W, R), cold=False)
print("-- one drag event")
o = (0.6, 0.12, 40.0)
want = value.value_of(o)
h0 = hold.capture(o)


def sweep(f, n=40):
    """n different events, caches kept as a drag would keep them."""
    return lambda i: [f(k) for k in range(n)]


row(
    "hsb_move (hue)",
    lambda i: hold.hsb_move(h0, (40.0, 50.0, 60.0), (40.0 + i * 3, 50.0, 60.0)),
    cold=False,
    unit="us",
    n=200,
)
row(
    "hsl_move (hue)",
    lambda i: hold.hsl_move(h0, (40.0, 50.0, 60.0), (40.0 + i * 3, 50.0, 60.0)),
    cold=False,
    unit="us",
    n=200,
)
row(
    "oklch_move (hue sweep, reachable)",
    lambda i: hold.oklch_move(h0, o, (0.6, 0.12, 40.0 + i * 1.7)),
    cold=False,
    unit="us",
    n=200,
)
row(
    "oklch_move (chroma, reachable)",
    lambda i: hold.oklch_move(h0, o, (0.6, 0.02 + i * 0.0003, 40.0)),
    cold=False,
    unit="us",
    n=200,
)
dark_blue = hold.capture((0.3, 0.1, 265.0))
row(
    "oklch_move (hue sweep, chroma gives way)",
    lambda i: hold.oklch_move(dark_blue, (0.3, 0.1, 265.0), (0.3, 0.3, 90.0 + i * 1.3)),
    cold=False,
    unit="us",
    n=200,
)
row(
    "same, cold (nothing cached: first event)",
    lambda i: hold.oklch_move(dark_blue, (0.3, 0.1, 265.0), (0.3, 0.3, 90.0 + i * 1.3)),
    unit="us",
    n=60,
)
row(
    "project_move (RGB / CMYK drag)",
    lambda i: hold.project_move(h0, (0.6, 0.05 + i * 0.0004, 100.0 + i * 1.1)),
    cold=False,
    unit="us",
    n=200,
)
row(
    "value.hold_value alone",
    lambda i: value.hold_value(0.4, 0.05 + i * 0.001, 30 + i * 1.7),
    cold=False,
    unit="us",
    n=200,
)
row("okcolor.to_hex (in gamut)", lambda i: okcolor.to_hex((0.6, 0.1, 30.0 + i)), cold=False, unit="us", n=500)
row("okcolor.to_hex (gamut mapped)", lambda i: okcolor.to_hex((0.6, 0.35, 30.0 + i)), cold=False, unit="us", n=500)
st = hold.PickerState(o, value_lock=True)
row(
    "PickerState.set_channel (oklch hue, locked)",
    lambda i: st.set_channel("oklch", 2, 40.0 + i * 1.7),
    cold=False,
    unit="us",
    n=200,
)
row("PickerState.area_move (hsb)", lambda i: st.area_move("hsb", 0.3 + i * 0.001, 0.5), cold=False, unit="us", n=200)
print("-- the colour tools")
from ok_picker import layers, paintrecipe, ramp, scene, space, toolstate, variations, zones  # noqa: E402
from ok_picker.km import PIGMENTS  # noqa: E402

state = toolstate.ToolState(
    type("Store", (), {"readSetting": lambda self, g, k, d: d, "writeSetting": lambda self, *a: None})()
)
r = state.ramp_at((0.62, 0.13, 30.0))
light = scene.LIGHTS[0]
row("a ramp", lambda i: ramp.steps_of({**r, "base": (0.62, 0.13, 30.0 + i)}))
row(
    "the light zones",
    lambda i: zones.zones_of(
        (0.62, 0.13, 30.0 + i), "cloth", light.light, light.shadow, zones.DEFAULT_STRENGTHS, None, zones.GROUND
    ),
)
row("the ball, a new light direction", lambda i: zones.zone_map(i * 7, 45, 0.5))
print("-- worked out in slices")
row(
    "the layers of one flat",
    lambda i: space.finish(layers.solve_steps(state.flats({**r, "base": (0.62, 0.13, 30.0 + i)}), "srgb", "screen")),
    n=7,
)
row(
    "paint recipes, 2 paints",
    lambda i: space.finish(paintrecipe.recipes_steps((0.62, 0.13, 30.0 + i), PIGMENTS, 2)),
    n=7,
)
row(
    "paint recipes, 3 paints",
    lambda i: space.finish(paintrecipe.recipes_steps((0.62, 0.13, 30.0 + i), PIGMENTS, 3)),
    n=3,
)
row("other ramps of the same value", lambda i: variations.ramp_alternatives({**r, "base": (0.62, 0.13, 30.0 + i)}), n=7)
print("-- the object under Light: all of it, then a new light, then a new colour")
from ok_picker import finish, lit, lit_shapes  # noqa: E402

fin, steps = finish.finish_of("cloth"), [s.oklch for s in ramp.steps_of(r)]
for shape, fold, sizes in (
    ("sphere", "", (72, 200)),
    ("cube", "", (72, 200)),
    ("cloth", "curtain", (64, 160)),
    ("cloth", "crumple", (64, 160)),
):
    for size in sizes:

        def shape_at(_i=0):
            lit_shapes._KEPT.clear()
            return space.finish(lit_shapes.surface_steps(shape, size, fold))

        row(f"{fold or shape}, {size} px: shape", shape_at, n=3)
        sf = shape_at()
        row(f"{fold or shape}, {size} px: light", lambda i: space.finish(lit.light_steps(sf, fin, 40 + i, 45)), n=5)
        seen = space.finish(lit.light_steps(sf, fin, 40, 45))
        row(
            f"{fold or shape}, {size} px: colours",
            lambda i: space.finish(lit.paint_steps(seen, steps, "cloth", light.light, fin)),
            n=5,
        )
