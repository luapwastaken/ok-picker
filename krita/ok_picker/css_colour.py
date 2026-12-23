"""One colour in CSS syntax (css_syntax.py) as an OKLCH triple: Design Tools' parseCss. A grey takes hue 0 unless a hue is
given; wide-gamut colours stay wide."""

import math
import re
from . import okcolor
from .jsnum import WS as _WS
from .css_syntax import parse
from .delta_e import _E, _K


# ---- to OKLCH ----

_D50 = (0.3457 / 0.3585, 1.0, (1 - 0.3457 - 0.3585) / 0.3585)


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
