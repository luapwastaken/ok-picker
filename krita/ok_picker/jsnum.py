"""JavaScript's number rounding and printing, so text and rounded values match Design Tools to the character."""

import math
from decimal import ROUND_HALF_UP, Decimal

# JavaScript's whitespace (what \s and trim() see), as plain characters: usable in str.strip and in a [...] class
WS = "\t\n\v\f\r   " + "".join(chr(c) for c in range(0x2000, 0x200B)) + "    　﻿"


def to_fixed(v, dp):
    """Number.prototype.toFixed: exact decimal value, halves away from zero (-0 prints as "0.0" like JS)."""
    if v != v:
        return "NaN"
    if math.isinf(v):
        return "Infinity" if v > 0 else "-Infinity"
    if abs(v) >= 1e21:
        return js_str(v)
    d = Decimal(v).quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_UP)
    s = format(d, "f")
    # JS keeps the sign of a negative that rounds to zero ("-0.00"), but not of -0 itself
    if s.startswith("-") and not (v < 0):
        s = s[1:]
    return s


def fixed(v, dp):
    """`+v.toFixed(dp)`: the number after rounding to dp places."""
    return float(to_fixed(v, dp))


def js_str(x):
    """String(x) for a number: the shortest digits that read back, in JavaScript's layout."""
    if x != x:
        return "NaN"
    if x == 0:
        return "0"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    sign = "-" if x < 0 else ""
    r = repr(abs(float(x)))
    if "e" in r or "E" in r:
        mant, exp = r.lower().split("e")
        exp = int(exp)
    else:
        mant, exp = r, 0
    if "." in mant:
        ip, fp = mant.split(".")
    else:
        ip, fp = mant, ""
    digits = (ip + fp).lstrip("0")
    # position of the decimal point relative to the start of `digits`
    point = len(ip) + exp - (len(ip + fp) - len((ip + fp).lstrip("0")))
    digits = digits.rstrip("0") or "0"
    k, n = len(digits), point
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        es = ("+" if e >= 0 else "-") + str(abs(e))
        out = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + es
    return sign + out


def num(v, dp):
    """formats.ts `num`: String(+v.toFixed(dp) || 0)."""
    f = fixed(v, dp)
    return js_str(f or 0)
