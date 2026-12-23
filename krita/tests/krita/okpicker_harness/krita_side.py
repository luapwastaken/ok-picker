"""Krita's side of a check: its documents and its colour, read without the plugin's own kritaio."""

from krita import ManagedColor
from . import live, oracle
from .report import K, R, wait, wait_until


SRGB = "sRGB-elle-V2-srgbtrc.icc"


LINEAR = "sRGB-elle-V2-g10.icc"


def fg_native():
    c = live.VIEW.foregroundColor()
    return None if c is None else (c.colorModel(), c.colorDepth(), c.colorProfile())


def fg_srgb():
    """Krita's foreground as sRGB floats 0..1 via U16: [r, g, b], or None."""
    c = live.VIEW.foregroundColor()
    if c is None or not c.setColorSpace("RGBA", "U16", SRGB):
        return None
    r, g, b, _ = c.componentsOrdered()
    return r, g, b


def q16(rgb):
    return tuple(round(min(1.0, max(0.0, v)) * 65535) for v in rgb)


def mc_u8(rgb8):
    c = ManagedColor("RGBA", "U8", SRGB)
    r, g, b = rgb8
    c.setComponents([(b + 0.5) / 255, (g + 0.5) / 255, (r + 0.5) / 255, 1.0])  # U8 stores BGRA; setComponents truncates
    return c


def set_external(rgb8):
    live.VIEW.setForeGroundColor(mc_u8(rgb8))
    wait(20)


def new_doc(model, depth, profile, name):
    doc = K.createDocument(256, 256, name, model, depth, profile, 72.0)
    view = live.WIN.addView(doc)
    ok = wait_until(lambda: live.D._view is not None and live.D.controls.isEnabled(), 8)
    live.VIEW = live.WIN.activeView()
    return doc, view, ok


def close_doc(doc):
    doc.setModified(False)
    doc.close()
    wait(500)


def get_docker():
    for d in K.dockers():
        if d.objectName() == "ok_picker":
            return d


def doc_matrix():
    cmyk = (K.profiles("CMYKA", "U8") or [""])[0]
    grays = K.profiles("GRAYA", "U8")
    gray = next(
        (g for g in ("Gray-D50-elle-V2-srgbtrc.icc", "Gray-D50-elle-V2-g22.icc") if g in grays), grays[0]
    )  # not 'Black & White', which paints mid greys as black
    docs = [
        ("RGBA U8 sRGB", "RGBA", "U8", SRGB),
        ("RGBA U16 sRGB", "RGBA", "U16", SRGB),
        ("RGBA F32 linear", "RGBA", "F32", LINEAR),
        ("CMYKA U8", "CMYKA", "U8", cmyk),
        ("GRAYA U8", "GRAYA", "U8", gray),
    ]
    u8, u16 = K.profiles("RGBA", "U8"), K.profiles("RGBA", "U16")
    if "ClayRGB-elle-V2-g22.icc" in u8:
        docs.append(("RGBA U8 ClayRGB (wide gamut)", "RGBA", "U8", "ClayRGB-elle-V2-g22.icc"))
    if "Rec2020-elle-V4-g10.icc" in u16:
        docs.append(("RGBA U16 Rec2020 linear", "RGBA", "U16", "Rec2020-elle-V4-g10.icc"))
    R["facts"]["docs_tested"] = [(d[0], d[3]) for d in docs]
    return docs


def kvalue():
    """The value (Rec. 709 luma of gamma sRGB) of Krita's foreground, through the harness's own reads."""
    r, g, b = fg_srgb()
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def value_rgb(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def krita_rgb16():
    return q16(fg_srgb())


def gap16(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def in_gamut_krita():
    """Is Krita's foreground inside sRGB as the harness's own maths sees the docker's colour? (Always: 16-bit sRGB.)"""
    return True


def oklch_of_krita():
    return oracle.srgb_to_oklch(fg_srgb())
