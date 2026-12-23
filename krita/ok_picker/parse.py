"""Reading colours from text: any CSS colour syntax, the app's own copy formats, and pasted lists.

`parse_css` is Design Tools' parseCss (a port of culori 4.0.2's parser: hex 3/4/6/8, rgb(), hsl(), hwb(), lab(),
lch(), oklab(), oklch(), color(srgb | srgb-linear | display-p3 ...), the 148 keywords). `parse_colours` is
src/shared/palette/paste.ts: one colour per line or comma outside parentheses, names, JSON, plain number
triples. `parse_one` is what a colour field does with typed text: the first colour a paste holds wins.

Colours come out as OKLCH triples (L, C, H); a grey takes hue 0 unless a hue is given. Wide-gamut colours stay wide.
Known gaps against culori: color() profiles other than srgb, srgb-linear and display-p3 (a98-rgb, prophoto-rgb,
rec2020, xyz*) read as invalid; `none` channels read as 0; a unit culori cannot tokenise ("10px") reads as invalid
where culori itself throws.
"""

import json
import math
import re
from collections import namedtuple

from . import okcolor
from .colornames import NAMED
from .jsnum import WS as _WS, js_str
from .models import hex_to_oklch, keep_hue
from .okcolor import clamp01, norm_hue


# ---- culori's tokenizer ----

_FUNCTION, _IDENT, _NUMBER, _PERCENT, _CLOSE, _NONE, _HUE, _ALPHA = (
    "function",
    "ident",
    "number",
    "percentage",
    ")",
    "none",
    "hue",
    "alpha",
)
_HUE_UNITS = {"deg": 1, "rad": 180 / math.pi, "grad": 9 / 10, "turn": 360}
_IDENT_START = re.compile(r"[^\x00-\x7F]|[a-zA-Z_]")
_IDENT_CP = re.compile(r"[^\x00-\x7F]|[-A-Za-z0-9_]")


class _Bad(Exception):
    """Text culori's tokenizer would crash on: read as not a colour."""


def _digit(c):
    return c != "" and c in "0123456789"


class _Lexer:
    def __init__(self, s):
        self.s = s
        self.i = 0

    def ch(self, k=0):
        j = self.i + k
        return self.s[j] if 0 <= j < len(self.s) else ""

    def is_num(self):
        c, c1 = self.ch(), self.ch(1)
        if c in ("-", "+"):
            return _digit(c1) or (c1 == "." and _digit(self.ch(2)))
        if c == ".":
            return _digit(c1)
        return _digit(c)

    def is_ident(self):
        if self.i >= len(self.s):
            return False
        c = self.ch()
        if _IDENT_START.match(c):
            return True
        if c == "-":
            if len(self.s) - self.i < 2:
                return False
            c1 = self.ch(1)
            return c1 == "-" or bool(_IDENT_START.match(c1))
        return False

    def digits(self):
        v = ""
        while _digit(self.ch()):
            v += self.ch()
            self.i += 1
        return v

    def ident(self):
        v = ""
        while self.i < len(self.s) and _IDENT_CP.match(self.ch()):
            v += self.ch()
            self.i += 1
        return v

    def num(self):
        value = ""
        if self.ch() in ("-", "+"):
            value += self.ch()
            self.i += 1
        value += self.digits()
        if self.ch() == "." and _digit(self.ch(1)):
            value += self.ch()
            self.i += 1
            value += self.digits()
        if self.ch() in ("e", "E"):
            if self.ch(1) in ("-", "+") and _digit(self.ch(2)):
                value += self.ch() + self.ch(1)
                self.i += 2
                value += self.digits()
            elif _digit(self.ch(1)):
                value += self.ch()
                self.i += 1
                value += self.digits()
        if self.is_ident():
            unit = self.ident()
            if unit in _HUE_UNITS:
                return (_HUE, float(value) * _HUE_UNITS[unit])
            raise _Bad
        if self.ch() == "%":
            self.i += 1
            return (_PERCENT, float(value))
        return (_NUMBER, float(value))

    def identlike(self):
        v = self.ident()
        if self.ch() == "(":
            self.i += 1
            return (_FUNCTION, v)
        if v == "none":
            return (_NONE, None)
        return (_IDENT, v)

    def skip_space(self):
        while self.i < len(self.s) and self.ch() in "\n\t ":
            self.i += 1


def _tokenize(text):
    lx = _Lexer(text.strip(_WS))
    tokens = []
    while lx.i < len(lx.s):
        ch = lx.ch()
        lx.i += 1
        if ch in "\n\t ":
            lx.skip_space()
            continue
        if ch == ",":
            return None
        if ch == ")":
            tokens.append((_CLOSE, None))
        elif ch in "+-.":
            lx.i -= 1
            if lx.is_num():
                tokens.append(lx.num())
            elif ch == "-" and lx.is_ident():
                tokens.append((_IDENT, lx.ident()))
            else:
                return None
        elif ch == "/":
            lx.skip_space()
            if lx.is_num():
                alpha = lx.num()
                if alpha[0] != _HUE:
                    tokens.append((_ALPHA, alpha))
                    continue
            if lx.is_ident():
                if lx.ident() == "none":
                    tokens.append((_ALPHA, (_NONE, None)))
                    continue
            return None
        elif ch in "0123456789":
            lx.i -= 1
            tokens.append(lx.num())
        elif _IDENT_START.match(ch):
            lx.i -= 1
            tokens.append(lx.identlike())
        else:
            return None
    return tokens


def _consume_coords(tokens, at, include_hue):
    coords = []
    while at < len(tokens):
        tok = tokens[at]
        at += 1
        t = tok[0]
        if t in (_NONE, _NUMBER, _ALPHA, _PERCENT) or (include_hue and t == _HUE):
            coords.append(tok)
            continue
        if t == _CLOSE:
            if at < len(tokens):
                return None
            continue
        return None
    if len(coords) < 3 or len(coords) > 4:
        return None
    if len(coords) == 4:
        if coords[3][0] != _ALPHA:
            return None
        coords[3] = coords[3][1]
    else:
        coords.append((_NONE, None))
    return coords if all(c[0] != _ALPHA for c in coords) else None


def _modern(tokens, include_hue):
    if not tokens or tokens[0][0] != _FUNCTION:
        return None
    coords = _consume_coords(tokens, 1, include_hue)
    return None if coords is None else (tokens[0][1], coords)


def _alpha_of(tok):
    return min(1.0, max(0.0, tok[1] if tok[0] == _NUMBER else tok[1] / 100))


def _opt(tok, f):
    """A channel from a token, or None for `none`."""
    return None if tok[0] == _NONE else f(tok)


# ---- the parsers: each returns a colour {mode, channels..., alpha} or None ----

_NUM = r"([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)"
_PER = _NUM + "%"
_NUM_PER = rf"(?:{_NUM}%|{_NUM})"
_C = r"\s*,\s*"
_HUE_RX = rf"(?:{_NUM}(deg|grad|rad|turn)|{_NUM})"
_RGB_NUM_OLD = re.compile(rf"^rgba?\(\s*{_NUM}{_C}{_NUM}{_C}{_NUM}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)
_RGB_PER_OLD = re.compile(rf"^rgba?\(\s*{_PER}{_C}{_PER}{_C}{_PER}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)
_HSL_OLD = re.compile(rf"^hsla?\(\s*{_HUE_RX}{_C}{_PER}{_C}{_PER}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)
_HEX = re.compile(r"^#?([0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{4}|[0-9a-f]{3})$", re.I)


def _parse_rgb(parsed):
    if not parsed or parsed[0] not in ("rgb", "rgba"):
        return None
    r, g, b, a = parsed[1]
    if _HUE in (r[0], g[0], b[0]):
        return None
    res = {"mode": "rgb"}
    for k, t in (("r", r), ("g", g), ("b", b)):
        if t[0] != _NONE:
            res[k] = t[1] / 255 if t[0] == _NUMBER else t[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_hex(color):
    m = _HEX.match(color)
    if not m:
        return None
    d = m.group(1)
    n = int(d, 16)
    k = len(d)
    if k == 3:
        return {
            "mode": "rgb",
            "r": (((n >> 8) & 0xF) | ((n >> 4) & 0xF0)) / 255,
            "g": (((n >> 4) & 0xF) | (n & 0xF0)) / 255,
            "b": ((n & 0xF) | ((n << 4) & 0xF0)) / 255,
        }
    if k == 4:
        return {
            "mode": "rgb",
            "r": (((n >> 12) & 0xF) | ((n >> 8) & 0xF0)) / 255,
            "g": (((n >> 8) & 0xF) | ((n >> 4) & 0xF0)) / 255,
            "b": (((n >> 4) & 0xF) | (n & 0xF0)) / 255,
            "alpha": ((n & 0xF) | ((n << 4) & 0xF0)) / 255,
        }
    if k == 6:
        return {"mode": "rgb", "r": ((n >> 16) & 0xFF) / 255, "g": ((n >> 8) & 0xFF) / 255, "b": (n & 0xFF) / 255}
    return {
        "mode": "rgb",
        "r": ((n >> 24) & 0xFF) / 255,
        "g": ((n >> 16) & 0xFF) / 255,
        "b": ((n >> 8) & 0xFF) / 255,
        "alpha": (n & 0xFF) / 255,
    }


def _alpha_legacy(m, i):
    if m.group(i) is not None:
        return max(0.0, min(1.0, float(m.group(i)) / 100))
    if m.group(i + 1) is not None:
        return max(0.0, min(1.0, float(m.group(i + 1))))
    return None


def _parse_rgb_legacy(color):
    res = {"mode": "rgb"}
    m = _RGB_NUM_OLD.match(color)
    div = 255
    if not m:
        m = _RGB_PER_OLD.match(color)
        div = 100
    if not m:
        return None
    for k, i in (("r", 1), ("g", 2), ("b", 3)):
        res[k] = float(m.group(i)) / div
    a = _alpha_legacy(m, 4)
    if a is not None:
        res["alpha"] = a
    return res


def _parse_named(color):
    n = NAMED.get(color.lower())
    return (
        None
        if n is None
        else {"mode": "rgb", "r": ((n >> 16) & 0xFF) / 255, "g": ((n >> 8) & 0xFF) / 255, "b": (n & 0xFF) / 255}
    )


def _parse_hsl(parsed):
    if not parsed or parsed[0] not in ("hsl", "hsla"):
        return None
    h, s, l, a = parsed[1]
    res = {"mode": "hsl"}
    if h[0] != _NONE:
        if h[0] == _PERCENT:
            return None
        res["h"] = h[1]
    if s[0] != _NONE:
        if s[0] == _HUE:
            return None
        res["s"] = s[1] / 100
    if l[0] != _NONE:
        if l[0] == _HUE:
            return None
        res["l"] = l[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_hsl_legacy(color):
    m = _HSL_OLD.match(color)
    if not m:
        return None
    res = {"mode": "hsl"}
    if m.group(3) is not None:
        res["h"] = float(m.group(3))
    elif m.group(1) is not None and m.group(2) is not None:
        v, unit = float(m.group(1)), m.group(2)
        res["h"] = {"deg": v, "rad": v / math.pi * 180, "grad": v / 10 * 9, "turn": v * 360}[unit]
    if m.group(4) is not None:
        res["s"] = min(max(0.0, float(m.group(4)) / 100), 1.0)
    if m.group(5) is not None:
        res["l"] = min(max(0.0, float(m.group(5)) / 100), 1.0)
    a = _alpha_legacy(m, 6)
    if a is not None:
        res["alpha"] = a
    return res


def _parse_hwb(parsed):
    if not parsed or parsed[0] != "hwb":
        return None
    h, w, b, a = parsed[1]
    res = {"mode": "hwb"}
    if h[0] != _NONE:
        if h[0] == _PERCENT:
            return None
        res["h"] = h[1]
    for k, t in (("w", w), ("b", b)):
        if t[0] != _NONE:
            if t[0] == _HUE:
                return None
            res[k] = t[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_lab_like(parsed, name, scale_ab, lch):
    """lab(), oklab(), lch(), oklch(): scale_ab is what 100% means for a and b (or for chroma)."""
    if not parsed or parsed[0] != name:
        return None
    l, a, b, alpha = parsed[1]
    ok = name.startswith("ok")
    res = {"mode": name}
    if lch:
        if l[0] != _NONE:
            if l[0] == _HUE:
                return None
            lv = l[1] if l[0] == _NUMBER else (l[1] / 100 if ok else l[1])
            res["l"] = min(max(0, lv), 1) if ok else min(max(0, l[1]), 100)
        if a[0] != _NONE:
            res["c"] = max(0, a[1] if a[0] == _NUMBER else a[1] * scale_ab / 100)
        if b[0] != _NONE:
            if b[0] == _PERCENT:
                return None
            res["h"] = b[1]
    else:
        if _HUE in (l[0], a[0], b[0]):
            return None
        if l[0] != _NONE:
            lv = l[1] if l[0] == _NUMBER else l[1] / 100
            res["l"] = min(max(0, lv), 1) if ok else min(max(0, l[1]), 100)
        if a[0] != _NONE:
            res["a"] = a[1] if a[0] == _NUMBER else a[1] * scale_ab / 100
        if b[0] != _NONE:
            res["b"] = b[1] if b[0] == _NUMBER else b[1] * scale_ab / 100
    if alpha[0] != _NONE:
        res["alpha"] = _alpha_of(alpha)
    return res


_PROFILES = {"srgb": "rgb", "srgb-linear": "lrgb", "display-p3": "p3"}


def _parse_color_syntax(tokens):
    if not tokens or tokens[0] != (_FUNCTION, "color"):
        return None
    if len(tokens) < 2:
        raise _Bad
    if tokens[1][0] != _IDENT:
        return None
    mode = _PROFILES.get(tokens[1][1])
    if not mode:
        return None
    coords = _consume_coords(tokens, 2, False)
    if not coords:
        return None
    res = {"mode": mode}
    for ch, c in zip(("r", "g", "b", "alpha"), coords):
        if c[0] != _NONE:
            res[ch] = c[1] if c[0] == _NUMBER else c[1] / 100
            if ch == "alpha":
                res[ch] = max(0.0, min(1.0, res[ch]))
    return res


def parse(text):
    """culori's parse(): a colour dict {mode, channels, alpha?} or None."""
    try:
        tokens = _tokenize(text)
        parsed = _modern(tokens, True) if tokens else None
        for f in (
            lambda: _parse_hsl(parsed),
            lambda: _parse_hsl_legacy(text),
            lambda: _parse_hwb(parsed),
            lambda: _parse_lab_like(parsed, "lab", 125, False),
            lambda: _parse_lab_like(parsed, "lch", 150, True),
            lambda: _parse_lab_like(parsed, "oklab", 0.4, False),
            lambda: _parse_lab_like(parsed, "oklch", 0.4, True),
            lambda: _parse_rgb(parsed),
            lambda: _parse_hex(text),
            lambda: _parse_rgb_legacy(text),
            lambda: _parse_named(text),
            lambda: {"mode": "rgb", "r": 0, "g": 0, "b": 0, "alpha": 0} if text == "transparent" else None,
        ):
            res = f()
            if res is not None:
                return res
        return _parse_color_syntax(tokens) if tokens else None
    except _Bad:
        return None


# ---- to OKLCH ----

_D50 = (0.3457 / 0.3585, 1.0, (1 - 0.3457 - 0.3585) / 0.3585)
_K = 29**3 / 3**3
_E = 6**3 / 29**3


def _lab_to_rgb(l, a, b):
    """CIE Lab (D50) to gamma-encoded sRGB, as culori does it."""
    fy = (l + 16) / 116
    fx = a / 500 + fy
    fz = fy - b / 200

    def fn(v):
        return v**3 if v**3 > _E else (116 * v - 16) / _K

    x, y, z = fn(fx) * _D50[0], fn(fy) * _D50[1], fn(fz) * _D50[2]
    lin = (
        x * 3.1341359569958707 - y * 1.6173863321612538 - 0.4906619460083532 * z,
        x * -0.978795502912089 + y * 1.916254567259524 + 0.03344273116131949 * z,
        x * 0.07195537988411677 - y * 0.2289768264158322 + 1.405386058324125 * z,
    )
    return tuple(okcolor.linear_to_srgb(v) for v in lin)


def _p3_to_rgb(r, g, b):
    lin = tuple(okcolor.srgb_to_linear(v) for v in (r, g, b))
    x = 0.486570948648216 * lin[0] + 0.265667693169093 * lin[1] + 0.1982172852343625 * lin[2]
    y = 0.2289745640697487 * lin[0] + 0.6917385218365062 * lin[1] + 0.079286914093745 * lin[2]
    z = 0.0 * lin[0] + 0.0451133818589026 * lin[1] + 1.043944368900976 * lin[2]
    return tuple(
        okcolor.linear_to_srgb(v)
        for v in (
            x * 3.2409699419045226 - y * 1.5373831775700939 - 0.4986107602930034 * z,
            x * -0.9692436362808796 + y * 1.8759675015077204 + 0.0415550574071756 * z,
            x * 0.0556300796969936 - y * 0.2039769588889765 + 1.0569715142428784 * z,
        )
    )


def to_oklch(color, hue=0.0):
    """Design Tools' toOklch of a parsed colour: L held to 0..1; a colour with no chroma takes `hue`."""
    g = color.get
    m = color["mode"]
    if m == "oklch":
        return (min(1.0, max(0.0, g("l", 0))), g("c", 0), g("h", hue))
    if m == "oklab":
        l, c, h = okcolor.oklab_to_oklch(g("l", 0), g("a", 0), g("b", 0), hue)
        return (min(1.0, max(0.0, l)), c, h)
    if m == "rgb":
        rgb = (g("r", 0), g("g", 0), g("b", 0))
    elif m == "lrgb":
        rgb = tuple(okcolor.linear_to_srgb(g(k, 0)) for k in "rgb")
    elif m == "hsl":
        rgb = okcolor.hsl_to_rgb(g("h"), g("s", 0), g("l", 0))
    elif m == "hwb":
        rgb = okcolor.hwb_to_rgb(g("h"), g("w", 0), g("b", 0))
    elif m == "lab":
        rgb = _lab_to_rgb(g("l", 0), g("a", 0), g("b", 0))
    elif m == "lch":
        c = g("c", 0)
        h = g("h", 0)
        rgb = _lab_to_rgb(
            g("l", 0), c * math.cos(h / 180 * math.pi) if c else 0, c * math.sin(h / 180 * math.pi) if c else 0
        )
    else:  # p3
        rgb = _p3_to_rgb(g("r", 0), g("g", 0), g("b", 0))
    return okcolor.to_oklch(*rgb, hue)


def parse_css(text):
    """Any CSS colour to OKLCH; None for anything else, and for a fully transparent one."""
    # culori also reads "beef" as a hex colour; CSS needs the "#"
    if re.fullmatch(r"[0-9a-fA-F]+", text.strip(_WS)):
        return None
    c = parse(text.strip(_WS))
    return to_oklch(c) if c and c.get("alpha") != 0 else None


def parse_hex(s):
    """'#abc', 'abc', '#aabbcc' or 'aabbcc' to '#aabbcc'; None for anything else."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", s.strip(_WS))
    if not m:
        return None
    d = m.group(1).lower()
    return "#" + ("".join(ch * 2 for ch in d) if len(d) == 3 else d)


# ---- CIEDE2000, for telling two pasted colours apart ----

_D65 = (0.3127 / 0.329, 1.0, (1 - 0.3127 - 0.329) / 0.329)


def lab65(o):
    """CIE Lab (D65, culori's lab65) of an OKLCH colour."""
    r, g, b = okcolor.oklch_to_rgb(*o)
    lr, lg, lb = okcolor.srgb_to_linear(r), okcolor.srgb_to_linear(g), okcolor.srgb_to_linear(b)
    m = okcolor._XYZ_OF_LRGB
    xyz = tuple(m[i][0] * lr + m[i][1] * lg + m[i][2] * lb for i in range(3))

    def f(v):
        return math.cbrt(v) if v > _E else (_K * v + 16) / 116

    f0, f1, f2 = f(xyz[0] / _D65[0]), f(xyz[1] / _D65[1]), f(xyz[2] / _D65[2])
    a, bb = 500 * (f0 - f1), 200 * (f1 - f2)
    if r == g == b:
        a = bb = 0.0
    return 116 * f1 - 16, a, bb


def delta_e(o1, o2):
    """CIEDE2000 between two OKLCH colours, 0 (same) to ~100 (black against white)."""
    return ciede2000(lab65(o1), lab65(o2))


def ciede2000(p, q):
    """CIEDE2000 between two `lab65` colours: for comparing one with many."""
    l1, a1, b1 = p
    l2, a2, b2 = q
    c1, c2 = math.sqrt(a1 * a1 + b1 * b1), math.sqrt(a2 * a2 + b2 * b2)
    cavg = (c1 + c2) / 2
    G = 0.5 * (1 - math.sqrt(cavg**7 / (cavg**7 + 25**7)))
    ap1, ap2 = a1 * (1 + G), a2 * (1 + G)
    cp1, cp2 = math.sqrt(ap1 * ap1 + b1 * b1), math.sqrt(ap2 * ap2 + b2 * b2)
    hp1 = 0 if abs(ap1) + abs(b1) == 0 else math.atan2(b1, ap1)
    hp1 += (hp1 < 0) * 2 * math.pi
    hp2 = 0 if abs(ap2) + abs(b2) == 0 else math.atan2(b2, ap2)
    hp2 += (hp2 < 0) * 2 * math.pi
    dL, dC = l2 - l1, cp2 - cp1
    dhp = 0 if cp1 * cp2 == 0 else hp2 - hp1
    dhp -= (dhp > math.pi) * 2 * math.pi
    dhp += (dhp < -math.pi) * 2 * math.pi
    dH = 2 * math.sqrt(cp1 * cp2) * math.sin(dhp / 2)
    Lp, Cp = (l1 + l2) / 2, (cp1 + cp2) / 2
    if cp1 * cp2 == 0:
        hp = hp1 + hp2
    else:
        hp = (hp1 + hp2) / 2
        hp -= (abs(hp1 - hp2) > math.pi) * math.pi
        hp += (hp < 0) * 2 * math.pi
    lpm50 = (Lp - 50) ** 2
    T = (
        1
        - 0.17 * math.cos(hp - math.pi / 6)
        + 0.24 * math.cos(2 * hp)
        + 0.32 * math.cos(3 * hp + math.pi / 30)
        - 0.2 * math.cos(4 * hp - (63 * math.pi) / 180)
    )
    Sl = 1 + (0.015 * lpm50) / math.sqrt(20 + lpm50)
    Sc = 1 + 0.045 * Cp
    Sh = 1 + 0.015 * Cp * T
    dtheta = ((30 * math.pi) / 180) * math.exp(-1 * (((180 / math.pi) * hp - 275) / 25) ** 2)
    Rc = 2 * math.sqrt(Cp**7 / (Cp**7 + 25**7))
    Rt = -1 * math.sin(2 * dtheta) * Rc
    return math.sqrt((dL / Sl) ** 2 + (dC / Sc) ** 2 + (dH / Sh) ** 2 + (((Rt * dC) / Sc) * dH) / Sh)


# ---- pasted colour lists (paste.ts) ----

# names: what the text called each colour (None: nothing); hints: the property or token key it sat under
Pasted = namedtuple("Pasted", "colours names hints rejected notes")

_PUNCT_CLASS = "[" + _WS + r"\"'`:=;,\-*\[\]{}()" + "]+"
_PUNCT = re.compile(rf"^{_PUNCT_CLASS}|{_PUNCT_CLASS}$")
_FN = re.compile(r"\b(rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\(([^()]*)\)", re.I | re.A)
_HASH_HEX = re.compile(r"#([0-9a-f]{3,8})\b", re.I | re.A)
_BARE_HEX = re.compile(r"^(?:(.*?)\s*[:=]\s*)?((?:0x)?(?:[0-9a-f]{3}|[0-9a-f]{6}))$", re.I | re.A)
_KEYWORD = re.compile(r"^(?:(.*?)\s*[:=]\s*)?([a-z]+)$", re.I | re.A)
_COMMENT = re.compile(rf"/\*.*?\*/|(?:^|[{_WS}])//.*$")
_N = r"[+-]?(?:\d+\.?\d*|\.\d+)"
_NUMBERS = re.compile(
    rf"^(\[)?\s*({_N})(?:\s*,\s*|\s+)({_N})(?:\s*,\s*|\s+)({_N})(?:(?:\s*,\s*|\s+)({_N}))?\s*\]?$", re.A
)
_ALPHA_NOTE = "Alpha is ignored"
_ALPHA = re.compile(r"#(?:[0-9a-f]{4}|[0-9a-f]{8})\b|\b(?:rgba|hsla)\(|/\s*[\d.]+%?\s*\)", re.I | re.A)
_ARG = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(%|deg|rad|grad|turn)?$", re.I | re.A)
_PERCENT_OF = {
    "rgb": (255, 255, 255),
    "hsl": ("hue", 100, 100),
    "oklch": (1, 0.4, "hue"),
    "oklab": (1, 0.4, 0.4),
    "lab": (100, 125, 125),
}
_TO_DEG = {"": 1, "deg": 1, "rad": 180 / math.pi, "grad": 0.9, "turn": 360}


def _from_numbers(item):
    """Colours as plain numbers. Any above 1, or whole numbers: RGB 0-255 (Photoshop, Krita, Cinema 4D).
    Fractions up to 1 (or only 0s and 1s): in brackets sRGB 0-1 (an After Effects array, 4th is alpha), else this
    tool's own "Linear RGB 0-1" copy. None when it isn't numbers, or they fit neither."""
    m = _NUMBERS.match(item.strip(_WS))
    if not m:
        return None
    v = [float(m.group(2)), float(m.group(3)), float(m.group(4))]
    alpha = m.group(5) is not None
    unit = all(0 <= x <= 1 for x in v) and (any(not x.is_integer() for x in v) or 1 in v)
    if unit:
        return to_oklch({"mode": "rgb" if m.group(1) else "lrgb", "r": v[0], "g": v[1], "b": v[2]}), alpha
    if any(not x.is_integer() or x < 0 or x > 255 for x in v):
        return None
    return to_oklch({"mode": "rgb", "r": v[0] / 255, "g": v[1] / 255, "b": v[2] / 255}), alpha


def _clean_name(n):
    return re.sub(r"^colou?r[-_.]+(?=\S)", "", n, flags=re.I)


def _split_outside_parens(line):
    items, depth, cur = [], 0, ""
    for ch in line:
        depth += 1 if ch == "(" else -1 if ch == ")" else 0
        if ch != "," or depth > 0:
            cur += ch
        else:
            items.append(cur)
            cur = ""
    items.append(cur)
    return [s for s in (x.strip(_WS) for x in items) if s]


def _arg(s):
    if s.lower() == "none":
        return (0.0, "")
    m = _ARG.match(s)
    return (float(m.group(1)), (m.group(2) or "").lower()) if m else None


def _value(a, percent):
    n, unit = a
    if percent == "hue":
        d = _TO_DEG.get(unit)
        return math.nan if d is None else n * d
    return n / 100 * percent if unit == "%" else n if unit == "" else math.nan


def _from_function(name, body, whole):
    """CSS colour functions, legacy (commas) and modern (spaces, "/ alpha") syntax; alpha is ignored. hwb(),
    lch() and color() go through the CSS parser."""
    fn = "rgb" if name == "rgba" else "hsl" if name == "hsla" else name
    if fn not in _PERCENT_OF:
        return parse_css(whole)
    args = [_arg(s) for s in re.split(r"[\s,]+", re.split(rf"[{_WS}]*/[{_WS}]*", body.strip(_WS))[0]) if s]
    if len(args) < 3 or len(args) > 4 or any(a is None for a in args):
        return None
    x, y, z = (_value(a, _PERCENT_OF[fn][i]) for i, a in enumerate(args[:3]))
    if not all(math.isfinite(v) for v in (x, y, z)):
        return None
    if fn == "rgb":
        return to_oklch({"mode": "rgb", "r": clamp01(x / 255), "g": clamp01(y / 255), "b": clamp01(z / 255)})
    if fn == "hsl":
        return to_oklch({"mode": "hsl", "h": x, "s": clamp01(y / 100), "l": clamp01(z / 100)})
    if fn == "oklch":
        return (clamp01(x), max(0.0, y), norm_hue(z))
    if fn == "oklab":
        return to_oklch({"mode": "oklab", "l": clamp01(x), "a": y, "b": z})
    return to_oklch({"mode": "lab", "l": min(100.0, max(0.0, x)), "a": y, "b": z})  # lab, D50 as in CSS


def _from_hex_digits(digits):
    """3, 4, 6 or 8 digits; the alpha digits of 4 and 8 are dropped (palettes are opaque)."""
    n = len(digits)
    hex6 = parse_hex(digits[: n - n // 4] if n in (4, 8) else digits)
    return hex_to_oklch(hex6) if hex6 else None


def _find_colours(item):
    """The colours written in one item, each with its source text; None when there is none."""
    found = [
        (m.start(), m.group(0), _from_function(m.group(1).lower(), m.group(2), m.group(0))) for m in _FN.finditer(item)
    ]
    found += [(m.start(), m.group(0), _from_hex_digits(m.group(1))) for m in _HASH_HEX.finditer(item)]
    found.sort(key=lambda f: f[0])
    if found:
        return [(t, o) for _, t, o in found]
    bare = _BARE_HEX.match(item)
    if bare:
        return [(bare.group(2), _from_hex_digits(re.sub(r"^0x", "", bare.group(2), flags=re.I)))]
    word = _KEYWORD.match(item)
    named = parse_css(word.group(2)) if word else None
    return [(word.group(2), named)] if named else None


_DERIVED_NOTE = "Skipped the hex twins and the on-primary colour, which are worked out from the colours"
_DECL = re.compile(r"--([\w-]+)\s*:[^;\n}]*;?", re.A)  # a custom property
_BLOCK_LINE = re.compile(
    r"^\s*(?:[:@.#\w-]+(?:\s+\w+)?\s*)?\{\s*$|^\s*\}\s*$", re.M
)  # a rule's opening or closing line
_NAMED_DECL = re.compile(r"^\s*--([\w-]+)\s*:\s*([^;]*?)\s*;\s*/\*\s*(.*?)\s*\*/\s*$")
_ON_PRIMARY = re.compile(r"(?:color-)?on-primary(?:-hex)?")


def _without_derived(text, notes):
    """The text without the helpers Design Tools' own CSS adds (a colour's `-hex` twin, `--on-primary`), and without a
    stylesheet's braces, so pasting an export back brings in the palette and not its twins."""
    if not re.search(r"--[\w-]+\s*:", text, re.A):
        return text
    declared = {m.group(1) for m in _DECL.finditer(text)}

    def keep(m):
        prop = m.group(1)
        twin = prop.endswith("-hex") and prop[:-4] in declared
        return "" if twin or _ON_PRIMARY.fullmatch(prop) else m.group(0)

    kept = _DECL.sub(keep, text)
    if kept != text:
        notes.append(_DERIVED_NOTE)
    return _BLOCK_LINE.sub("", kept)


def _css_line(line):
    """(text, hint) without its comment; `--ember: oklch(...); /* Ember */` keeps the comment as the name."""
    m = _NAMED_DECL.match(line)
    if m and m.group(3):
        return f"{m.group(3)}: {m.group(2)}", m.group(1)
    m = re.match(r"\s*--([\w-]+)\s*:", line, re.A)
    return _COMMENT.sub("", line), m.group(1) if m else None


def _token_value(v):
    """A design token's colour value ({colorSpace, components, hex}) as text."""
    if isinstance(v.get("hex"), str):
        return v["hex"]
    c = [0 if x == "none" else x for x in v["components"]] if isinstance(v.get("components"), list) else []
    if len(c) != 3 or not all(_is_number(x) for x in c):
        return None
    numbers, space = " ".join(js_str(x) for x in c), v.get("colorSpace")
    return (
        f"{space}({numbers})"
        if space in ("oklch", "oklab")
        else f"color({space} {numbers})"
        if space in ("srgb", "display-p3")
        else None
    )


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name):
    raise ValueError(name)


def _json_lines(text):
    """A JSON paste as ("name: colour", hint) lines, keeping only strings that are colours; None when it isn't JSON."""
    t = text.strip(_WS)
    if not t or t[0] not in "[{":
        return None
    try:
        data = json.loads(t, parse_constant=_reject_constant)
    except ValueError:
        return None
    lines = []

    def add(colour, name, hint=None):
        if isinstance(colour, str) and _find_colours(colour):
            lines.append((f"{name}: {colour}" if isinstance(name, str) and name else colour, hint or None))

    def first(*found):
        return next((x for x in found if x is not None), None)

    def full(o):
        ok = o.get("oklch")
        return (
            f"oklch({' '.join(js_str(x) for x in ok)})"
            if isinstance(ok, list) and len(ok) == 3 and all(_is_number(x) for x in ok)
            else None
        )

    def walk(v, key):
        if isinstance(v, list):
            for x in v:
                walk(x, "")
            return
        if not isinstance(v, dict):
            return add(v, key)
        # Design Tools' JSON keeps full-precision OKLCH beside the hex; its tokens file keeps it under $extensions
        ext = v.get("$extensions")
        mine = ext.get("com.designtools") if isinstance(ext, dict) else None
        mine = mine if isinstance(mine, dict) else {}
        value = v.get("$value")
        colour = (
            full(v)
            or full(mine)
            or first(
                _token_value(value) if isinstance(value, dict) else None,
                v.get("hex"),
                value,
                v.get("value"),
                v.get("color"),
                v.get("colour"),
            )
        )
        if isinstance(colour, str):
            role = mine.get("role")
            add(colour, first(mine.get("name"), v.get("name"), key), role if isinstance(role, str) else key)
        else:
            for k, x in v.items():
                if not k.startswith("$"):  # $type, $description and $extensions describe a token
                    walk(x, k)

    # a bare array of three or four numbers (an After Effects colour) is one colour, read as it is
    if isinstance(data, list) and 3 <= len(data) <= 4 and all(_is_number(x) for x in data):
        return [("[" + ", ".join(js_str(x) for x in data) + "]", None)]
    walk(data, "")
    return lines


def parse_colours(text):
    """Pasted colours: one per line, or separated by commas outside parentheses. Text around a colour is its name
    ("Ember: #e8643c"). A JSON paste (a list, a tokens object) is read for its name and colour pairs.
    Returns Pasted(colours, names, hints, rejected, notes); the first colour is what a colour field takes."""
    colours, names, hints, rejected, notes = [], [], [], [], []
    lines = _json_lines(text)
    if lines is None:
        lines = [_css_line(line) for line in re.split(r"\r?\n", _without_derived(text, notes))]
    items = []

    def add(oklch, name, hint):
        # the same colour written two ways (0-1 floats are not exact bytes) is one colour: closer than one 8-bit step
        for i, c in enumerate(colours):
            if delta_e(c, oklch) < 0.5:
                if names[i] is None:
                    names[i] = name  # "#abc, Ember: #aabbcc": one colour, and it keeps the name
                if hints[i] is None:
                    hints[i] = hint
                return
        colours.append(oklch)
        names.append(name)
        hints.append(hint)

    for line, hint in lines:
        parts = _split_outside_parens(line)
        # numbers alone are one colour (0-255, or 0-1): "250, 250, 250" is a grey, not three 3-digit hexes
        numbers = _from_numbers(line)
        if numbers:
            if numbers[1] and _ALPHA_NOTE not in notes:
                notes.append(_ALPHA_NOTE)
            add(numbers[0], None, hint)
        elif len(parts) > 1 and all(re.fullmatch(r"[0-9]{1,3}", p) for p in parts):
            rejected.append(line.strip(_WS))
        else:
            items.extend((p, hint if len(parts) == 1 else None) for p in parts)
    for item, hint in items:
        found = _find_colours(item)
        if not found or any(o is None for _, o in found):
            rejected.append(item)
            continue
        rest = item
        for text_, _ in found:
            rest = rest.replace(text_, " ", 1)
        rest = _PUNCT.sub("", rest).strip(_WS)
        # a token written out ("accent": { "$value": "#e8643c" }) is called by its key
        if "$value" in rest:
            rest = _PUNCT.sub("", re.split(rf"[\"']?[{_WS}]*:", rest)[0])
        if _ALPHA.search(item) and _ALPHA_NOTE not in notes:
            notes.append(_ALPHA_NOTE)
        # a list number ("1.") or a lone bracket isn't a name
        name = _clean_name(rest) if len(found) == 1 and any(ch.isalpha() for ch in rest) else None
        for _, o in found:
            add(o, name, hint if len(found) == 1 else None)
    return Pasted(colours, names, hints, rejected, notes)


def parse_one(text, hue=0.0):
    """What a colour field makes of typed text: a hex as ever, otherwise the first colour a paste holds (an RGB, HSL
    or OKLCH code, a name, "Ember: #e8643c", the app's copy formats ...). A grey keeps `hue`. None when the text
    is no colour."""
    hex6 = parse_hex(text)
    if hex6:
        return keep_hue(hex_to_oklch(hex6), hue)
    first = parse_colours(text).colours
    return keep_hue(first[0], hue) if first else None
