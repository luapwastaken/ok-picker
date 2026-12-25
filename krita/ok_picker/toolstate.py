"""What the colour tools keep, with no Qt and no Krita: the ramp being worked on, the gradient, the palettes, and the rest
of each tool's settings, saved as JSON in the store the session uses. One `ToolState` serves every docker, so two windows
never write over each other's palettes. A change calls `on_change` (the dockers show it) and marks its part to be written:
the owner calls `flush` once things rest.

A row is a dict: id, name, and either `ramp` (its settings, so it opens again; `hero` on at most one) or `colours` with
optional `names`."""

import json
import math
import re
import time

from . import finish, generate, layers, lit_shapes, palread, palwrite, parse, ramp, scene, variations
from .km import PIGMENTS
from .mix import MID_MAX, MID_MIN, PATHS
from .names import auto_name
from .okcolor import linear_to_srgb, to_oklch
from .session import GROUP
from .space import hex_of
from .value import hold_value, value_of
from .zones import DEFAULT_STRENGTHS, GROUND, LAMPS

TOOLS = (
    ("ramp", "Ramp"),
    ("mix", "Mix"),
    ("harmony", "Harmony"),
    ("light", "Light"),
    ("layers", "Layers"),
    ("palette", "Palette"),
    ("check", "Check"),
    ("vary", "Vary"),
)
TOOL_IDS = tuple(i for i, _ in TOOLS)
PARTS = (
    ("styles", "Styles"),
    ("area", "Picker"),
    ("numbers", "Numbers"),
    ("sliders", "Sliders"),
    ("holds", "Hold"),
    ("hex", "Colour code"),
    ("current", "Current and previous"),
    ("tints", "Tints"),
    ("recent", "Recent"),
)
PART_IDS = tuple(i for i, _ in PARTS + TOOLS)
# what a layout starts from: the parts shown, and the tools behind tabs
PRESETS = {
    "full": (tuple(i for i, _ in PARTS if i != "sliders"), TOOL_IDS),
    "compact": (("area", "holds", "hex", "current", "recent"), TOOL_IDS),
    "minimal": (("area",), ()),
}
LAYER_KEYS = ("rim", "mood", "light", "shadow2", "shadow", "cast")


# ── reading what was saved: any shape made safe ─────────────────────────────────────────────────


def number(v, lo, hi, other):
    return (
        min(hi, max(lo, v)) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else other
    )


def colour(v, other=None):
    ok = isinstance(v, (list, tuple)) and len(v) == 3 and all(number(x, -1e9, 1e9, None) is not None for x in v)
    return tuple(v) if ok else other


def _one_of(v, options, other):
    return v if isinstance(v, str) and v in options else other


def _strings(v, options=None):
    return [x for x in v if isinstance(x, str) and (options is None or x in options)] if isinstance(v, list) else []


def clean_ramp(s):
    s = s if isinstance(s, dict) else {}
    r = ramp.make_ramp(
        colour(s.get("base"), (0.6, 0.12, 40)),
        colour(s.get("light")),
        colour(s.get("shadow")),
        _one_of(s.get("material"), {m.id for m in ramp.MATERIALS}, "cloth"),
        number(s.get("push"), 0, 2, 0),
        number(s.get("hueShift"), -1, 1, 0),
        number(s.get("sat"), -1, 1, 0),
        round(number(s.get("steps"), 3, 9, 5)),
    )
    edits = s.get("edits")
    r["edits"] = (
        {k: colour(v) for k, v in edits.items() if re.fullmatch(r"-?[1-9]", k) and colour(v)}
        if isinstance(edits, dict)
        else {}
    )
    return r


def _clean_row(r):
    if not isinstance(r, dict):
        return None
    colours = [c for c in map(colour, r["colours"] if isinstance(r.get("colours"), list) else []) if c]
    made = r.get("ramp")
    if not isinstance(made, dict) and not colours:
        return None
    out = {
        "id": r["id"] if isinstance(r.get("id"), str) else new_id(),
        "name": r["name"] if isinstance(r.get("name"), str) else "Colours",
    }
    if isinstance(made, dict):
        return {**out, "ramp": clean_ramp(made), **({"hero": True} if r.get("hero") else {})}
    names = r.get("names")
    fits = isinstance(names, list) and len(names) == len(colours)
    return {**out, "colours": colours, **({"names": [str(n) for n in names]} if fits else {})}


def _clean_palettes(s):
    out = []
    for p in s["list"] if isinstance(s.get("list"), list) else []:
        if isinstance(p, dict):
            rows = p.get("rows")
            out.append(
                {
                    "id": str(p.get("id") or new_id()),
                    "name": str(p.get("name") or "Palette"),
                    "rows": [r for r in map(_clean_row, rows if isinstance(rows, list) else []) if r],
                }
            )
    out = out or [new_palette("Palette 1")]
    return {"list": out, "at": s.get("at") if any(p["id"] == s.get("at") for p in out) else out[0]["id"]}


def _clean_anchors(s):
    out = {}
    for row in ("ramp", "harmony", "tints", "mix", "vary"):
        h = s.get(row)
        ok = isinstance(h, list) and len(h) == 2 and colour(h[0]) and isinstance(h[1], str)
        out[row] = (colour(h[0]), h[1]) if ok else None
    return out


def _clean_light(s):
    v = s.get("strengths")
    own = isinstance(v, list) and len(v) == 4
    return {
        "strengths": tuple(number(x, lo, hi, d) for x, (_, _, lo, hi), d in zip(v, LAMPS, DEFAULT_STRENGTHS))
        if own
        else None,
        "rim": colour(s.get("rim")),
        "ground": colour(s.get("ground"), GROUND),
        "azimuth": number(s.get("azimuth"), -180, 180, -45),
        "elevation": number(s.get("elevation"), -90, 90, 45),
        "view": _one_of(s.get("view"), ("zones", "object"), "zones"),
    }


def _clean_object(s):
    v = s.get("surface")
    own = {k: number(v.get(k), 0, 1, None) for k, _ in finish.SLIDERS} if isinstance(v, dict) else {}
    return {
        "shape": _one_of(s.get("shape"), dict(lit_shapes.SHAPES), "sphere"),
        "fold": _one_of(s.get("fold"), dict(lit_shapes.FOLDS), "curtain"),
        "banded": s.get("banded") is True,
        "surface": {
            **{k: x for k, x in own.items() if x is not None},
            **({"across": True} if own and v.get("across") is True else {}),
        },
    }


def _clean_parts(s):
    """The picker's parts and the tools in order; which are shown (a tool: pinned open), and which tools are behind tabs.
    A layout saved by an older version gets what has been added since: a part last in the order, a tool as a tab."""

    def ids(v):
        return list(dict.fromkeys(_strings(v, PART_IDS)))

    had = ids(s.get("order"))
    on = ids(s["on"]) if isinstance(s.get("on"), list) else list(PRESETS["full"][0])
    tabs = [i for i in ids(s["tabs"]) if i in TOOL_IDS] if isinstance(s.get("tabs"), list) else list(TOOL_IDS)
    tabs += [i for i in TOOL_IDS if tabs and i not in had and i not in tabs]
    return {"order": [*had, *(i for i in PART_IDS if i not in had)], "on": on, "tabs": [i for i in tabs if i not in on]}


def _path(v):
    return [int(x) for x in v if number(x, 1, 6, None) == x][: variations.MAX_DEPTH] if isinstance(v, list) else []


def _tones(v):
    return (
        {k.id: v[k.id] for k in variations.KINDS if k.tones and v.get(k.id) in dict(k.tones)}
        if isinstance(v, dict)
        else {}
    )


_PARTS = {
    "tabs": lambda s: {"open": _one_of(s.get("open"), TOOL_IDS, None)},
    "anchors": _clean_anchors,
    "ramp": lambda s: {**clean_ramp(s), "follow": s.get("follow") is not False},
    "mix": lambda s: {
        "end_a": colour(s.get("end_a")),  # set by hand; None: it follows the current colour
        "end_b": colour(s.get("end_b")),  # None: it follows the background colour
        "steps": round(number(s.get("steps"), 3, 12, 5)),
        "path": _one_of(s.get("path"), dict(PATHS), "lab"),
        "mid": number(s.get("mid"), MID_MIN, MID_MAX, 0.5),
    },
    "paints": lambda s: {
        "owned": _strings(s["owned"], {p.id for p in PIGMENTS})
        if isinstance(s.get("owned"), list)
        else [p.id for p in PIGMENTS],
        "most": round(number(s.get("most"), 1, 3, 2)),
    },
    "light": _clean_light,
    "layers": lambda s: {
        "mode": _one_of(s.get("mode"), ("screen", "add"), "screen"),
        "space": _one_of(s.get("space"), ("srgb", "linear"), "srgb"),
        "out": _strings(s.get("out")),
        "background": _strings(s.get("background")),
        "star": _strings(s.get("star")),
        "off": _strings(s["off"], LAYER_KEYS) if isinstance(s.get("off"), list) else ["mood"],
        "rim": round(number(s.get("rim"), 0, 100, 35)),
        "mood": round(number(s.get("mood"), 0, 100, 15)),
        "show": _one_of(s.get("show"), ("layers", "ramps", "flats"), "layers"),
    },
    "palettes": _clean_palettes,
    "vary": lambda s: {
        "from": _one_of(s.get("from"), ("current", "palette"), "current"),
        "mode": _one_of(s.get("mode"), ("colours", "light"), "colours"),
        "seed": int(number(s.get("seed"), 0, 2**31, 240817)),
        "path": _path(s.get("path")),  # More like this: the card picked at each step
        "root": s.get("root") if isinstance(s.get("root"), str) else "",  # the bases the first cards were made from
        "on": _strings(s.get("on"), {k.id for k in variations.KINDS}),
        "tones": _tones(s.get("tones")),
        "locked": _strings(s.get("locked")),
    },
    "parts": _clean_parts,
    "object": _clean_object,
    "check": lambda s: {
        "view": _one_of(s.get("view"), ("vision", "print"), "vision"),
        "flagE": number(s.get("flagE"), 1, 40, 10),
        "flagV": number(s.get("flagV"), 1, 20, 6),
        "ignored": _strings(s.get("ignored")),
    },
    "suggest": lambda s: {
        "style": _one_of(s.get("style"), {p.id for p in generate.STYLES}, "quiet"),
        "from": _one_of(s.get("from"), ("all", "current"), "all"),
        "count": round(number(s.get("count"), 2, 12, 5)),
        "seed": int(number(s.get("seed"), 0, 999999, 1)),
    },
    "palview": lambda s: {
        "surround": _one_of(s.get("surround"), ("plain", "grey", "ground"), "plain"),
        "colours": s.get("colours") if s.get("colours") in IMAGE_COLOURS else 8,
    },
}

_made = 0


def new_id():
    global _made
    _made += 1
    return f"{time.time_ns() // 1000:x}{_made:x}"


def new_palette(name, rows=()):
    return {"id": new_id(), "name": name, "rows": list(rows)}


def ramp_row(r, name=None):
    return {"id": new_id(), "name": name or auto_name(r["base"]), "ramp": clean_ramp(r)}


def colour_row(colours, name="Colours", names=None):
    return {
        "id": new_id(),
        "name": name,
        "colours": [tuple(c) for c in colours],
        **({"names": list(names)} if names and any(names) else {}),
    }


def flip(items, x):
    return [i for i in items if i != x] if x in items else [*items, x]


class ToolState:
    def __init__(self, store=None):
        self.store = store
        self.on_change = lambda: None
        self.waiting = set()
        for part, clean in _PARTS.items():
            saved = None
            if store is not None:
                try:
                    saved = json.loads(store.readSetting(GROUP, "tool_" + part, "") or "null")
                except ValueError:
                    pass
            setattr(self, part, clean(saved if isinstance(saved, dict) else {}))

    def set(self, part, **patch):
        setattr(self, part, {**getattr(self, part), **patch})
        self.waiting.add(part)
        self.on_change()

    def flush(self):
        """Write what changed since the last time."""
        waiting, self.waiting = self.waiting, set()
        for part in waiting if self.store is not None else ():
            self.store.writeSetting(GROUP, "tool_" + part, json.dumps(getattr(self, part), separators=(",", ":")))

    # ── anchors: a row made from the current colour stays put when one of its own swatches is picked ──

    def hold(self, row, base, picked):
        """`picked` was taken from the row made from `base`."""
        self.set("anchors", **{row: (tuple(base), hex_of(tuple(picked)))})

    def base_for(self, row, value):
        """The colour `row` is made from while the current colour is `value`: any colour but the one picked starts it again."""
        h = self.anchors[row]
        return h[0] if h and h[1] == hex_of(tuple(value)) else tuple(value)

    # ── the parts of the docker ──

    def place_of(self, i):
        p = self.parts
        return "pinned" if i in p["on"] else "tab" if i in p["tabs"] else "off"

    def place(self, i, to):
        """Where a part or a tool goes: "off", "tab" (a tool) or "pinned" (a part is shown)."""
        p = self.parts
        self.set(
            "parts",
            on=[x for x in p["on"] if x != i] + [i] * (to == "pinned"),
            tabs=[x for x in p["tabs"] if x != i] + [i] * (to == "tab"),
        )
        self._close()

    def move_part(self, i, to):
        order = [x for x in self.parts["order"] if x != i]
        order.insert(to, i)
        self.set("parts", order=order)

    def use_preset(self, name):
        on, tabs = PRESETS[name]
        self.set("parts", on=list(on), tabs=list(tabs))
        self._close()

    def preset(self):
        now = (set(self.parts["on"]), set(self.parts["tabs"]))
        return next((k for k, (on, tabs) in PRESETS.items() if now == (set(on), set(tabs))), None)

    def _close(self):
        if self.tabs["open"] and self.tabs["open"] not in self.parts["tabs"]:
            self.set("tabs", open=None)

    def open_tool(self, i):
        """A tool another one sends the person to: one that is off gets a tab."""
        place = self.place_of(i)
        if place == "off":
            self.place(i, "tab")
        if place != "pinned":
            self.set("tabs", open=i)

    # ── the ramp being worked on ──

    def ramp_at(self, value):
        return {**self.ramp, "base": self.base_for("ramp", value)} if self.ramp["follow"] else self.ramp

    def rebase(self, base, **more):
        """Another colour for the ramp. True while it follows: the current colour is then what has to change."""
        follow = self.ramp["follow"]
        if follow:
            self.set("anchors", ramp=None)  # the new base may be the very swatch picked last
        self.set("ramp", **more, **({} if follow else {"base": tuple(base)}))
        return follow

    def edit_step(self, r, step, c):
        """A step edited by hand keeps its colour, and the ramp its base; the base's own colour moves the ramp."""
        if step == 0:
            self.set("ramp", follow=False, base=tuple(c))
        else:
            self.set("ramp", follow=False, base=r["base"], edits={**r["edits"], str(step): tuple(c)})

    # ── palettes ──

    @property
    def palette(self):
        return next(p for p in self.palettes["list"] if p["id"] == self.palettes["at"])

    def _put(self, **patch):
        now = self.palette
        self.set("palettes", list=[{**p, **patch} if p is now else p for p in self.palettes["list"]])

    def add_palette(self, p):
        """An untouched empty palette makes way for one with colours."""
        keep = [
            x
            for x in self.palettes["list"]
            if x["rows"] or not p["rows"] or not re.fullmatch(r"Palette \d+", x["name"])
        ]
        self.set("palettes", list=[*keep, p], at=p["id"])

    def free_name(self, stem="Palette"):
        taken = {p["name"] for p in self.palettes["list"]}
        n = 1
        while f"{stem} {n}" in taken:
            n += 1
        return f"{stem} {n}"

    def rename_palette(self, name):
        self._put(name=name)

    def remove_palette(self):
        was = self.palettes["list"]
        i = was.index(self.palette)
        left = was[:i] + was[i + 1 :] or [new_palette("Palette 1")]
        self.set("palettes", list=left, at=left[min(i, len(left) - 1)]["id"])

    def add_row(self, row):
        self._put(rows=[*self.palette["rows"], row])

    def change_row(self, rid, **patch):
        self._put(rows=[{**r, **patch} if r["id"] == rid else r for r in self.palette["rows"]])

    def remove_row(self, rid):
        self._put(rows=[r for r in self.palette["rows"] if r["id"] != rid])

    def move_row(self, rid, by):
        rows = list(self.palette["rows"])
        i = next(k for k, r in enumerate(rows) if r["id"] == rid)
        if 0 <= i + by < len(rows):
            rows.insert(i + by, rows.pop(i))
            self._put(rows=rows)

    def set_hero(self, rid, on):
        """At most one hero: the other ramps lose a little chroma beside it."""
        rows = [{k: v for k, v in r.items() if k != "hero"} for r in self.palette["rows"]]
        self._put(rows=[{**r, "hero": True} if on and r["id"] == rid else r for r in rows])

    def set_light(self, light, shadow):
        """The same light on every ramp."""
        self._put(
            rows=[
                {**r, "ramp": {**r["ramp"], "light": tuple(light), "shadow": tuple(shadow)}} if "ramp" in r else r
                for r in self.palette["rows"]
            ]
        )

    def add_colour(self, c):
        """The colour goes on the end of the palette's loose colours, once."""
        row = next((r for r in reversed(self.palette["rows"]) if "ramp" not in r and r["name"] == "Colours"), None)
        if row is None:
            self.add_row(colour_row([c]))
        elif hex_of(tuple(c)) not in map(hex_of, row["colours"]):
            self.change_row(
                row["id"],
                colours=[*row["colours"], tuple(c)],
                **({"names": [*row["names"], ""]} if "names" in row else {}),
            )

    def set_colour(self, rid, i, c):
        row = next(r for r in self.palette["rows"] if r["id"] == rid)
        self.change_row(rid, colours=[tuple(c) if k == i else x for k, x in enumerate(row["colours"])])

    def remove_colour(self, rid, i):
        row = next(r for r in self.palette["rows"] if r["id"] == rid)
        if len(row["colours"]) == 1:
            return self.remove_row(rid)
        self.change_row(rid, **{k: row[k][:i] + row[k][i + 1 :] for k in ("colours", "names") if k in row})

    def name_colour(self, rid, i, name):
        row = next(r for r in self.palette["rows"] if r["id"] == rid)
        names = row.get("names") or [""] * len(row["colours"])
        self.change_row(rid, names=[name if k == i else x for k, x in enumerate(names)])

    def duplicate_row(self, rid):
        rows = list(self.palette["rows"])
        i = next(k for k, r in enumerate(rows) if r["id"] == rid)
        rows.insert(i + 1, {**{k: v for k, v in rows[i].items() if k != "hero"}, "id": new_id()})
        self._put(rows=rows)

    def recolour(self, changes):
        """Swatches given new colours, by id (swatches_of): a loose colour, a step kept by hand, or a ramp's base, which its
        ramp follows."""
        p, rows = self.palette, []
        for r in p["rows"]:
            mine = {int(k.rpartition(":")[2]): tuple(c) for k, c in changes.items() if k.rpartition(":")[0] == r["id"]}
            if mine and "ramp" not in r:
                r = {**r, "colours": [mine.get(i, c) for i, c in enumerate(r["colours"])]}
            elif mine:
                base, edits = r["ramp"]["base"], {**r["ramp"]["edits"], **{str(k): c for k, c in mine.items() if k}}
                if 0 in mine:  # a ramp beside the hero is shown with less chroma than its base has
                    base = hold_value(value_of(mine[0]), base[1], base[2]) if quiet_of(p, r) else mine[0]
                r = {**r, "ramp": {**r["ramp"], "base": base, "edits": edits}}
            rows.append(r)
        self._put(rows=rows)

    def ramps(self):
        return [r for r in self.palette["rows"] if "ramp" in r]

    # ── what the other tools make of the ramp and the palette ──

    def flats(self, r):
        """The flats Layers shades: the ramp being worked on, and the palette's ramps (without a copy of the same base)."""
        s = self.layers

        def flat(fid, name, x):
            shadow, light, rim = layers.targets_of(x, ramp.steps_of(x))
            return layers.Flat(
                fid,
                name,
                hex_of(x["base"]).upper(),
                x["material"],
                shadow,
                light,
                fid in s["star"],
                fid in s["background"],
                rim,
            )

        kept = [flat(x["id"], x["name"], x["ramp"]) for x in self.ramps()]
        now = flat("ramp", "Ramp", r)
        return kept if any(f.hex == now.hex for f in kept) else [now, *kept]

    def varies_palette(self):
        return self.vary["from"] == "palette" and bool(self.ramps())

    def varied(self, value):
        """What Vary varies, the current colour or the palette's ramps, as [(id, base)]; and the ramp whose light, steps and
        push the cells take."""
        if not self.varies_palette():
            base, r = self.base_for("vary", value), self.ramp_at(value)
            return [("current", variations.Base(auto_name(base), base, r["material"]))], r
        rows, locked = self.ramps(), self.vary["locked"]
        found = [
            (x["id"], variations.Base(x["name"], x["ramp"]["base"], x["ramp"]["material"], x["id"] in locked))
            for x in rows
        ]
        return found, rows[-1]["ramp"]

    def checked(self, r):
        """What Check looks at: (title, swatches)."""
        found = swatches_of(self.palette)
        if found:
            return self.palette["name"], found
        return "Ramp", [
            palwrite.Swatch(f"Step {s.step}" if s.step else "Base", s.oklch, "ramp", s.step, id=str(s.step))
            for s in ramp.steps_of(r)
        ]

    def suggested(self, value):
        """More colours for the palette, in the gaps its own leave."""
        s = self.suggest
        own = [w.oklch for w in swatches_of(self.palette) if w.group is None or w.step == 0]
        return generate.generate(
            s["seed"], s["count"], s["style"], (tuple(value),) if s["from"] == "current" or not own else (), own
        )


def quiet_of(p, row):
    return ramp.QUIET if not row.get("hero") and any(r.get("hero") for r in p["rows"]) else 0


def colours_of(p, row):
    """A row's colours as shown: a ramp's steps, quieter beside a hero."""
    return row["colours"] if "ramp" not in row else [s.oklch for s in ramp.steps_of(row["ramp"], quiet_of(p, row))]


def swatches_of(p):
    """The palette as the writers take it."""
    out = []
    for row in p["rows"]:
        if "ramp" in row:
            for o, s in zip(colours_of(p, row), ramp.steps_of(row["ramp"])):
                name = f"{row['name']} {'shadow' if s.step > 0 else 'light'} {abs(s.step)}" if s.step else row["name"]
                out.append(palwrite.Swatch(name, o, row["id"], s.step, id=f"{row['id']}:{s.step}"))
        else:
            names = row.get("names") or [""] * len(row["colours"])
            for i, (o, n) in enumerate(zip(row["colours"], names)):
                name = n or (auto_name(o) if row["name"] == "Colours" else f"{row['name']} {i + 1}")
                out.append(palwrite.Swatch(name, o, id=f"{row['id']}:{i}"))
    return out


def root_of(bases):
    return " ".join(hex_of(tuple(b.base)) for b in bases)


def path_of(s, bases):
    """Another colour, or a palette changed since, starts again at the first cards."""
    return s["path"] if s["root"] == root_of(bases) else []


def vary_steps(bases, like, s):
    """The six cells for Vary's settings, each with its ramps: [(cell, [colours])]. Yields while it works."""
    light = (like["light"], like["shadow"])
    subjects = variations.picked_ids(s["on"], s["tones"])
    closer, start = variations.variations_of, 1
    if s["mode"] == "light":
        cells, closer = variations.light_cells(s["seed"], bases), variations.relatives
    elif subjects:
        cells = variations.colour_cells(s["seed"], bases, light, subjects)
    else:
        cells, start = variations.yours(bases, light, s["seed"]), 2  # variations of yours are one step in already
    yield
    for i, pick in enumerate(path_of(s, bases)):
        if pick <= len(cells):
            cells = closer(cells[pick - 1], start + i, s["seed"] + i + 1)
        yield
    out = []
    for c in cells:
        out.append((c, variations.steps_of_cell(c, like)))
        yield
    return out


def palette_of(name, cell, like, was):
    """A cell as a palette of ramps; a colour that changed is named for what it is now."""
    keep = cell.kind in ("light", "picture")
    rows = []
    for i, b in enumerate(cell.bases):
        same = i < len(was) and hex_of(was[i].base) == hex_of(b.base)
        rows.append(ramp_row(variations.ramp_for(b, cell.light, like), b.name if keep or same else None))
    return new_palette(name, rows)


# ── files ───────────────────────────────────────────────────────────────────────────────────────

IMAGES = ("png", "jpg", "jpeg", "webp", "gif", "bmp")
IMAGE_COLOURS = (3, 4, 5, 6, 8, 10, 12, 16)  # how many colours a picture may give
TEXTS = ("json", "css", "txt")


def extension(file):
    return file.rsplit(".", 1)[-1].lower() if "." in file else ""


def stem(file):
    return re.split(r"[\\/]", file)[-1].rsplit(".", 1)[0] or "Palette"


def file_name(name, ext):
    return (re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name).strip() or "Palette") + "." + ext


def from_text(text):
    """Colours written out in any of the ways people paste them, as a row; ValueError when there are none."""
    got = parse.parse_colours(text)
    if not got.colours:
        raise ValueError("No colours in the text")
    return colour_row(got.colours, "Colours", [n or "" for n in got.names])


def read_file(file, data):
    """A palette or text file as a palette; ValueError says what is wrong. The readers write a file's groups into the names
    ("Skin / Light"), so each group is a row again. (A picture goes through extract.py.)"""
    ext, name = extension(file), stem(file)
    if ext not in palread.EXTENSIONS:
        return new_palette(name, [from_text(data.decode("utf-8-sig", "replace"))])
    name, found = palread.read(ext, data, name)
    rows = {}
    for n, o in found:
        group, cut, rest = n.partition(" / ")
        if not cut or not group:
            group, rest = "Colours", n
        colours, names = rows.setdefault(group, ([], []))
        colours.append(o)
        names.append(rest)
    return new_palette(name, [colour_row(colours, group, names) for group, (colours, names) in rows.items()])


def limited_set(kind, hue, like):
    """One of the limited sets round a hue, as a palette of ramps."""
    s = next(x for x in scene.SETS if x.id == kind)
    return new_palette(s.label, [ramp_row({**like, "base": c, "material": "cloth", "edits": {}}) for c in s.make(hue)])


GREY_18 = to_oklch(*(linear_to_srgb(0.18),) * 3, 0)  # the photographer's grey card


def surround_of(kind, p):
    """What the palette's swatches sit on, to judge them by: "grey", or "ground", its darkest colour. None for the docker."""
    if kind == "grey":
        return GREY_18
    return min((s.oklch for s in swatches_of(p)), key=lambda o: o[0], default=None) if kind == "ground" else None
