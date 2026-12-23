"""What Check finds in a palette, and the smallest moves that put it right (Design Tools' renderer/tools/common/adjust.ts and
the panel's model/checks.ts). A fix moves value, the grey a colour becomes: hue stays, and chroma gives way only at the edge
of sRGB. Swatches are palwrite.Swatch with ids. The generators yield while they work."""

import math
from collections import namedtuple

from . import fast
from .checks import VISIONS, closest_steps, simulate, value_collisions
from .okcolor import in_srgb_oklch
from .delta_e import delta_e
from .value import hold_value, value_of

SLACK = 0.005  # a value fix goes this far past the least difference


def _with_v(o, v):
    if in_srgb_oklch(o):
        return hold_value(v, o[1], o[2])
    return fast.bisect_root(lambda l: value_of((l, o[1], o[2])) - v, 32), o[1], o[2]


def spread_vs(colours, gap, others=(), held=()):
    """The colours `gap` apart in value, in the order their values have now. Of three placements (around where they sit, the
    lightest staying, the darkest staying) the one furthest from `others`. `held` ones never move: the rest make room round
    them, or `colours` comes back when there is none."""
    vs = [value_of(o) for o in colours]
    order = sorted(range(len(vs)), key=lambda i: (vs[i], colours[i][2]))
    if any(held):
        return _spread_held(colours, vs, order, gap, held)
    span = (len(colours) - 1) * gap

    def fit(start):
        return min(max(start, 0), max(0, 1 - span))

    def clearance(start):
        return min((abs(o - start - k * gap) for o in others for k in range(len(order))), default=math.inf)

    best = None
    for start in (
        fit(sum(vs[i] - k * gap for k, i in enumerate(order)) / len(order)),
        fit(vs[order[-1]] - span),
        fit(vs[order[0]]),
    ):
        if best is None or clearance(start) > clearance(best) + 1e-6:
            best = start
    out = list(colours)
    for k, i in enumerate(order):
        out[i] = _with_v(colours[i], best + k * gap)
    return out


def _spread_held(colours, vs, order, gap, held):
    """Each run of free colours between two held values packs in as near where it sits as it fits."""
    out, run, start, fits = list(colours), [], 0, True

    def flush(end):
        nonlocal fits
        pos = []
        for i in run:
            pos.append(max(vs[i], pos[-1] + gap if pos else start))
        if run:
            pos[-1] = min(pos[-1], end)
        for k in range(len(run) - 2, -1, -1):
            pos[k] = min(pos[k], pos[k + 1] - gap)
        if run and pos[0] < start - 1e-9:
            fits = False
        for i, p in zip(run, pos):
            out[i] = _with_v(colours[i], p)
        run.clear()

    for i in order:
        if held[i]:
            flush(vs[i] - gap)
            start = vs[i] + gap
        else:
            run.append(i)
    flush(1)
    return out if fits else list(colours)


def _cvd_steps(a, b, kind, least, others, held):
    """The smallest spread in value that parts two colours for this vision, or None."""
    gap = abs(value_of(a) - value_of(b)) + 0.01
    while gap <= 1:
        x, y = spread_vs([a, b], gap, others, held)
        if delta_e(simulate(x, kind), simulate(y, kind)) >= least:
            return x, y
        gap += 0.01
        yield
    return None


def _leap_steps(stay, free, kinds, least, others):
    """`free` at the nearest value on either side of `stay` that parts them for every vision in `kinds`, or None."""
    sv, now = value_of(stay), value_of(free)
    gap = 0.01
    while gap <= 1:
        for v in sorted((x for x in (sv + gap, sv - gap) if 0 <= x <= 1), key=lambda x: abs(x - now)):
            new = _with_v(free, v)
            if all(delta_e(simulate(stay, k), simulate(new, k)) >= least for k in kinds) and all(
                abs(o - v) >= 0.02 for o in others
            ):
                return new
        gap += 0.01
        yield
    return None


def _rank(w):
    """A step moves before a base, which takes its ramp with it."""
    return 0 if w.step else 1


def part_steps(a, b, kinds, least, swatches):
    """id -> colour, parting two swatches for every vision in `kinds`; None when nothing does."""
    others = [value_of(w.oklch) for w in swatches if w.id not in (a.id, b.id)]
    ra, rb = _rank(a), _rank(b)
    # one side stays first, and only then are both free
    for held in ([(ra > rb, rb > ra)] if ra != rb else []) + [(False, False)]:
        x, y = a.oklch, b.oklch
        for k in kinds:
            x, y = (yield from _cvd_steps(x, y, k, least, others, held)) or (x, y)
        if x is not a.oklch or y is not b.oklch:
            return {a.id: x, b.id: y}
        if any(held):  # no room on its side: the free colour may cross to the other side of the held one
            stay, move = (a, b) if held[0] else (b, a)
            crossed = yield from _leap_steps(stay.oklch, move.oklch, kinds, least, others)
            if crossed:
                return {stay.id: stay.oklch, move.id: crossed}
    return None


def spread_cluster(cluster, least, others):
    """id -> colour, spacing a run of swatches that read as one grey."""
    gap = min(1 / max(1, len(cluster) - 1), least + SLACK)
    top = max(map(_rank, cluster))
    first = [_rank(w) == top for w in cluster]
    for held in ([] if all(first) else [first]) + [()]:
        new = spread_vs([w.oklch for w in cluster], gap, others, held)
        if any(n is not w.oklch for n, w in zip(new, cluster)):
            return {w.id: c for w, c in zip(cluster, new)}
    return None


# ── what Check shows ────────────────────────────────────────────────────────────────────────────

# swatches: those it is about; fix: id -> colour, or None; pairs: the keys Ignore keeps
Problem = namedtuple("Problem", "swatches words fix pairs")


def pair_key(a, b):
    return "|".join(sorted((a.id, b.id)))


def _runs(pairs):
    """Pairs that chain into one grey, joined; each run darkest first."""
    runs = []
    for a, b in pairs:
        hit = [r for r in runs if a.id in r or b.id in r]
        joined = {a.id: a, b.id: b}
        for r in hit:
            joined.update({k: v for k, v in r.items() if k not in joined})
        runs = [r for r in runs if r not in hit] + [joined]
    return [sorted(r.values(), key=lambda w: value_of(w.oklch)) for r in runs]


def check_steps(swatches, flag_e=10, flag_v=6, ignored=()):
    """(the grey problems, {vision: problem or None})."""
    least = flag_v / 100
    bases = [w for w in swatches if w.group is None or w.step == 0]

    found = value_collisions([w.oklch for w in bases], least, lambda a, b: pair_key(bases[a], bases[b]) in ignored)
    grey = []
    for run in _runs([(bases[a], bases[b]) for a, b, _ in found]):
        ids = {w.id for w in run}
        rest = [value_of(w.oklch) for w in bases if w.id not in ids]
        grey.append(
            Problem(
                run,
                "Same grey",
                spread_cluster(run, least, rest),
                [pair_key(a, b) for i, a in enumerate(run) for b in run[i + 1 :]],
            )
        )
        yield
    groups = {}
    for w in swatches:
        if w.group is not None:
            groups.setdefault(w.group, []).append(w)
    for steps in groups.values():
        for a, b in zip(steps, steps[1:]):
            if abs(value_of(a.oklch) - value_of(b.oklch)) < least and pair_key(a, b) not in ignored:
                grey.append(Problem([a, b], "Steps too close", None, [pair_key(a, b)]))
                break

    def meant(a, b):
        return swatches[a].group is not None and swatches[a].group == swatches[b].group

    close = {}
    for kind, _ in VISIONS[1:]:
        c = yield from closest_steps([w.oklch for w in swatches], kind, flag_e, meant)
        close[kind] = c if c and c[3] else None
    vision, parted = {}, {}
    for kind, c in close.items():
        if c is None:
            vision[kind] = None
            continue
        at = c[:2]
        if at not in parted:  # a pair that several kinds of vision merge is parted for all of them at once
            parted[at] = yield from part_steps(
                swatches[at[0]], swatches[at[1]], [k for k, x in close.items() if x and x[:2] == at], flag_e, swatches
            )
        vision[kind] = Problem([swatches[at[0]], swatches[at[1]]], f"Look alike, ΔE {c[2]:.1f}", parted[at], [])
    return grey, vision
