"""How do I mix this? Which of your paints make a colour (Design Tools' src/shared/paint/recipe.ts): every paint alone, in
pairs and in threes at whole parts; a pale tint is a little colour in a lot of white, so the white goes up a ladder."""

import itertools
import math
from collections import namedtuple

from .km import colour_of, colour_of_ks, mix_curves, paint_of
from .delta_e import delta_e
from .space import finish, to_oklab

Recipe = namedtuple("Recipe", "parts result delta_e")  # parts: (pigment, whole parts), most first
_PARTS = (1, 2, 3, 4, 5, 6)
_LADDER = (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, 40, 50, 64, 80, 100, 128)
_COARSE, _COARSE_WHITE = (1, 3, 6), (1, 3, 6, 12, 24, 50, 100)
_SIMPLER = 1  # a recipe with more paints is only listed when it beats its simpler versions by more than this
_PER_PART = 0.03  # near a tie, fewer parts in all wins
_REFINE = 12  # this many of the closest threes are refined


def _ratios(lists):
    return [r for r in itertools.product(*lists) if math.gcd(*r) == 1]  # 2:2 is 1:1


def recipes_steps(target, owned, most, count=4):
    """The closest mixes, closest first: a generator that yields while it works and returns the list."""
    paints = [paint_of(p.oklch, p.tint, p.opacity) for p in owned]
    goal = to_oklab(target)
    white = -1
    if owned:
        i = max(range(len(owned)), key=lambda k: owned[k].oklch[0])
        if owned[i].oklch[0] >= 0.9 and owned[i].oklch[1] < 0.04:
            white = i

    def score(chosen, parts):
        # K/S is a ratio, so the parts go in unnormalised
        curves = [paints[i] for i in chosen]
        if len(parts) == 1:
            K, S = curves[0]
        elif len(parts) == 2:
            a, b = parts
            K = [a * x + b * y for x, y in zip(curves[0].K, curves[1].K)]
            S = [a * x + b * y for x, y in zip(curves[0].S, curves[1].S)]
        else:
            a, b, c = parts
            K = [a * x + b * y + c * z for x, y, z in zip(curves[0].K, curves[1].K, curves[2].K)]
            S = [a * x + b * y + c * z for x, y, z in zip(curves[0].S, curves[1].S, curves[2].S)]
        l, a, b = to_oklab(colour_of_ks(K, S))
        return math.hypot(l - goal[0], a - goal[1], b - goal[2]) * 100 + _PER_PART * sum(min(p, 6) for p in parts)

    def best_of(chosen, tries):
        scored = min(((score(chosen, p), i) for i, p in enumerate(tries)))
        return chosen, tries[scored[1]], scored[0]

    levels = lambda chosen: [_LADDER if p == white else _PARTS for p in chosen]
    coarse = lambda chosen: [_COARSE_WHITE if p == white else _COARSE for p in chosen]
    pairs_at, threes_at = {}, {}  # the ratio lists, by where the white is
    found, threes = [], []
    n = len(paints)
    for i in range(n):
        found.append(best_of((i,), [(1,)]))
        for j in range(i + 1, n if most >= 2 else 0):
            key = (i == white, j == white)
            if key not in pairs_at:
                pairs_at[key] = _ratios(levels((i, j)))
            found.append(best_of((i, j), pairs_at[key]))
            yield
            for k in range(j + 1, n if most >= 3 else 0):
                key = (i == white, j == white, k == white)
                if key not in threes_at:
                    threes_at[key] = _ratios(coarse((i, j, k)))
                threes.append(best_of((i, j, k), threes_at[key]))
                yield
    threes.sort(key=lambda f: f[2])
    for f in threes[:_REFINE]:
        found.append((yield from _climb(f, levels(f[0]), score)))
    found += threes[_REFINE:]

    made = []
    for chosen, parts, _ in found:
        result = colour_of(mix_curves([(paints[p], a) for p, a in zip(chosen, parts)]))
        named = sorted(((owned[p], a) for p, a in zip(chosen, parts)), key=lambda x: -x[1])
        made.append((frozenset(chosen), Recipe(named, result, delta_e(target, result))))
        yield
    by_size = {}
    for c, r in made:
        by_size.setdefault(len(c), {})[c] = r.delta_e

    def simpler_wins(chosen, r):
        subsets = (frozenset(s) for k in range(1, len(chosen)) for s in itertools.combinations(chosen, k))
        return any(by_size[len(s)][s] <= r.delta_e + _SIMPLER for s in subsets)

    return sorted((r for c, r in made if not simpler_wins(c, r)), key=lambda r: r.delta_e)[: max(0, count)]


def _climb(start, levels, score):
    """Greedy descent, one rung up or down each paint's own list of parts at a time."""
    chosen, parts, best = start
    moves = [m for m in itertools.product((-1, 0, 1), repeat=len(parts)) if any(m)]
    rungs = tuple(levels[i].index(p) for i, p in enumerate(parts))
    moved = True
    while moved:
        moved = False
        frm = rungs
        for move in moves:
            nxt = tuple(r + m for r, m in zip(frm, move))
            if any(r < 0 or r >= len(levels[i]) for i, r in enumerate(nxt)):
                continue
            p = tuple(levels[i][r] for i, r in enumerate(nxt))
            if math.gcd(*p) != 1:
                continue
            s = score(chosen, p)
            if s < best:
                parts, best, rungs, moved = p, s, nxt, True
        yield
    return chosen, parts, best


def recipes(target, owned, most, count=4):
    return finish(recipes_steps(target, owned, most, count))
