"""A palette from a picture: weighted k-means++ in OKLab over the distinct colours of a subsample (Design Tools'
src/shared/palette/extract.ts). `extract_steps` is a generator that yields while it works."""

import math

from .okcolor import fit_chroma, linear_to_oklab, srgb_to_linear
from .space import finish, from_oklab, random

MAX_SAMPLES, MAX_ROUNDS = 40_000, 30
# the small bright colour k-means folds into its neighbours: this chromatic, this far from every centre, this share
_ACCENT_CHROMA, _ACCENT_APART, _ACCENT_SHARE = 0.12, 0.07, 0.005
_CHUNK = 64


def _nearest(p, centres):
    a, b, c = p
    index, best = 0, math.inf
    for i, (x, y, z) in enumerate(centres):
        d = (a - x) ** 2 + (b - y) ** 2 + (c - z) ** 2
        if d < best:
            index, best = i, d
    return index, best


def _sample(rgba, pixels):
    """Every few opaque pixels, merged into distinct colours with their counts."""
    step = max(1, math.ceil(pixels / MAX_SAMPLES))
    counts = {}
    for i in range(0, pixels * 4, step * 4):
        if rgba[i + 3] >= 128:
            key = bytes(rgba[i : i + 3])
            counts[key] = counts.get(key, 0) + 1
    lin = [srgb_to_linear(v / 255) for v in range(256)]
    points, weights = [], []
    for key, n in counts.items():
        if len(points) % _CHUNK == 0:
            yield
        L, a, b = linear_to_oklab(lin[key[0]], lin[key[1]], lin[key[2]])
        points.append((L, 0.0, 0.0) if key[0] == key[1] == key[2] else (L, a, b))
        weights.append(n)
    return points, weights


def _draw(odds, rnd):
    r = rnd() * sum(odds)
    for i, o in enumerate(odds):
        r -= o
        if r < 0:
            return i
    return max((i for i, o in enumerate(odds) if o > 0), default=-1)


def extract_steps(rgba, w, h, k, seed=1):
    """Up to `k` (colour, share of the pixels), heaviest first, of w x h RGBA bytes."""
    points, weights = yield from _sample(rgba, w * h)
    n = min(max(1, math.floor(k)), len(points))
    if not n:
        return []
    rnd = random(seed)

    def spread(centres):
        out = []
        for i, p in enumerate(points):
            out.append(_nearest(p, centres))
            if i % _CHUNK == 0:
                yield
        return out

    centres = [points[_draw(weights, rnd)]]
    while len(centres) < n:
        odds = [m * d for m, (_, d) in zip(weights, (yield from spread(centres)))]
        if not any(o > 0 for o in odds):
            break
        centres.append(points[_draw(odds, rnd)])

    owner = None
    for round_ in range(MAX_ROUNDS + 1):
        now = [i for i, _ in (yield from spread(centres))]
        if now == owner or round_ == MAX_ROUNDS:
            owner = now
            break
        owner = now
        sums = [[0, 0, 0, 0] for _ in centres]
        for p, m, c in zip(points, weights, owner):
            s = sums[c]
            s[0] += p[0] * m
            s[1] += p[1] * m
            s[2] += p[2] * m
            s[3] += m
        centres = [(s[0] / s[3], s[1] / s[3], s[2] / s[3]) if s[3] else c for s, c in zip(sums, centres)]

    total = sum(weights)
    if n > 1:
        # an accent takes the place of the lightest-weighing centre, and keeps the place it is given
        apart = [
            math.hypot(p[1], p[2]) > _ACCENT_CHROMA and d > _ACCENT_APART**2
            for p, (_, d) in zip(points, (yield from spread(centres)))
        ]
        far = [i for i, x in enumerate(apart) if x]
        if far:
            top = points[max(far, key=lambda i: math.hypot(points[i][1], points[i][2]))]
            near = [i for i in far if math.dist(points[i], top) <= _ACCENT_APART / 2]
            mass = sum(weights[i] for i in near)
            if mass / total >= _ACCENT_SHARE:
                held = [0] * len(centres)
                for c, m in zip(owner, weights):
                    held[c] += m
                centres[held.index(min(held))] = tuple(
                    sum(points[i][d] * weights[i] for i in near) / mass for d in range(3)
                )
                owner = [i for i, _ in (yield from spread(centres))]
    mass = [0] * len(centres)
    for c, m in zip(owner, weights):
        mass[c] += m
    out = [(fit_chroma(from_oklab(c)), m / total) for c, m in zip(centres, mass) if m > 0]
    return sorted(out, key=lambda x: -x[1])


def extract(rgba, w, h, k, seed=1):
    return finish(extract_steps(rgba, w, h, k, seed))
