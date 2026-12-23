"""Shared by the v2 tests: the fixtures from Design Tools, and a recursive comparison."""

import base64
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

FIXTURES = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))


def rows(name):
    """A table section's rows."""
    return FIXTURES[name]["rows"]


def section(name):
    return FIXTURES[name]


def unb64(s):
    return base64.b64decode(s)


def differ(a, b, tol=1e-9):
    """None when a and b agree (numbers within `tol`, everything else equal, tuples and lists alike), else a note."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str) or isinstance(b, str):
        return None if a == b else f"{a!r} != {b!r}"
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)) or len(a) != len(b):
            return f"{a!r} != {b!r}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = differ(x, y, tol)
            if d:
                return f"[{i}] {d}"
        return None
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return f"keys {sorted(a)} != {sorted(b)}"
        for k in a:
            d = differ(a[k], b[k], tol)
            if d:
                return f"{k}: {d}"
        return None
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return None
    return None if abs(a - b) <= tol else f"{a!r} vs {b!r} (off by {abs(a - b):.3g})"


class Misses:
    """Collects the cases that disagree, so one run shows how many and the first few."""

    def __init__(self):
        self.n = 0
        self.total = 0
        self.first = []

    def check(self, case, a, b, tol=1e-9):
        self.total += 1
        d = differ(a, b, tol)
        if d:
            self.n += 1
            if len(self.first) < 5:
                self.first.append(f"{case}: {d}")

    def report(self):
        return f"{self.n} of {self.total} differ; first: " + " | ".join(self.first)
