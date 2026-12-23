"""How far apart two colours look: CIEDE2000."""

import math
from . import okcolor


_K = 29**3 / 3**3


_E = 6**3 / 29**3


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
