"""Palette writers (Design Tools' src/shared/palette/writers.ts). Every format carries the sRGB colour a screen shows. Each
writer takes a name and `Swatch`es and gives bytes."""

import io
import itertools
import json
import math
import re
import struct
import zipfile
from collections import namedtuple

from . import okcolor
from .jsnum import js_str

# group: the ramp a swatch belongs to (None: none); step: where in it, 0 the base, minus lighter; id: what a tool calls it by
Swatch = namedtuple("Swatch", "name oklch group step id", defaults=(None, 0, ""))


def _label(s):
    return s.name.strip() or okcolor.to_hex(s.oklch)


def _one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def _sets(title, swatches):
    """Each ramp a set named after its base, in the order they appear; the colours in no ramp under the palette's name."""
    by = {}
    for s in swatches:
        by.setdefault(s.group, []).append(s)
    return [
        (title if g is None else _label(next((s for s in group if s.step == 0), group[0])), group)
        for g, group in by.items()
    ]


def _utf16z(s):
    return s.encode("utf-16-be", "surrogatepass") + b"\0\0"


def _zip(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data, method in files:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = method
            z.writestr(info, data)
    return out.getvalue()


# ── Adobe ───────────────────────────────────────────────────────────────────────────────────────


def ase(name, swatches):
    def block(kind, body=b""):
        return struct.pack(">HI", kind, len(body)) + body

    def text(s):
        z = _utf16z(s)
        return struct.pack(">H", len(z) // 2) + z

    blocks = []
    for title, group in _sets(name.strip() or "Palette", swatches):
        blocks.append(block(0xC001, text(title)))
        blocks += [
            block(1, text(_label(s)) + b"RGB " + struct.pack(">3fH", *(v / 255 for v in okcolor.rgb255(s.oklch)), 2))
            for s in group
        ]
        blocks.append(block(0xC002))
    return b"ASEF" + struct.pack(">HHI", 1, 0, len(blocks)) + b"".join(blocks)


def aco(_, swatches):
    """A version 1 section (every Photoshop reads it), then the same colours as version 2, which adds names."""

    def colour(s):
        return struct.pack(">5H", 0, *(v * 257 for v in okcolor.rgb255(s.oklch)), 0)

    def named(s):
        z = _utf16z(_label(s))
        return colour(s) + struct.pack(">I", len(z) // 2) + z

    return b"".join(
        struct.pack(">HH", v, len(swatches)) + b"".join(map(f, swatches)) for v, f in ((1, colour), (2, named))
    )


# ── text ────────────────────────────────────────────────────────────────────────────────────────


def gpl(name, swatches):
    rows = [" ".join(str(v).rjust(3) for v in okcolor.rgb255(s.oklch)) + "\t" + _one_line(_label(s)) for s in swatches]
    return "\n".join(["GIMP Palette", f"Name: {_one_line(name) or 'Palette'}", "#", *rows, ""]).encode()


def hex_list(_, swatches):
    return ("\n".join(okcolor.to_hex(s.oklch)[1:] for s in swatches) + "\n").encode()


# ── Procreate ───────────────────────────────────────────────────────────────────────────────────

_PAGE = 30  # a Procreate palette holds this many: longer ones go on as "Name 2", breaking between ramps


def swatches_zip(name, swatches):
    title = name.strip() or "Palette"
    pages = [[]]
    for _, group in _sets(title, swatches):
        for i in range(0, len(group), _PAGE):
            part = group[i : i + _PAGE]
            if len(pages[-1]) + len(part) > _PAGE:
                pages.append([])
            pages[-1] += part

    def entry(s):
        h, sat, v = okcolor.rgb_to_hsv(*(x / 255 for x in okcolor.rgb255(s.oklch)))
        return {"hue": (h or 0) / 360, "saturation": sat, "brightness": v, "alpha": 1, "colorSpace": 0}

    palettes = [
        {"name": f"{title} {i + 1}" if i else title, "swatches": [entry(s) for s in page]}
        for i, page in enumerate(pages)
    ]
    return _zip([("Swatches.json", json.dumps(palettes, ensure_ascii=False).encode(), zipfile.ZIP_DEFLATED)])


# ── Krita ───────────────────────────────────────────────────────────────────────────────────────

_ROW = 16  # the colours in no ramp fill the palette's own group this many to a row
_SPACE = "sRGB-elle-V2-srgbtrc.icc"  # every Krita ships this profile
_ILLEGAL = re.compile("[\\x00-\\x08\\x0e-\\x1f\\x7f-\\x9f\\ufffe\\uffff]")


def _xml_text(s):
    return _one_line(_ILLEGAL.sub("", s))


def _attr(s):
    return _xml_text(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def kpl(name, swatches):
    """Each ramp a group laid out light to dark; the colours in no ramp fill the palette's own group. That one has no name,
    and Krita shows it first; it is written where its first colour stands, so that the file opens in the same order here.
    Krita looks for the mimetype in the raw bytes, so that entry comes first and stored; it drops swatches where a group has
    no `rows`, and refuses the file on an empty profiles.xml."""
    loose = [s for s in swatches if s.group is None]
    before_loose = {s.group for s in itertools.takewhile(lambda s: s.group is not None, swatches)}
    ramps = _sets(name, [s for s in swatches if s.group is not None])
    columns = min(4096, max(1, min(_ROW, len(loose)), *(len(g) for _, g in ramps)))

    def entries(group, width, pad):
        for i, s in enumerate(group):
            r, g, b = (js_str(v / 255) for v in okcolor.rgb255(s.oklch))
            yield f'{pad}<ColorSetEntry spot="false" name="{_attr(_label(s))}" id="" bitdepth="U8">'
            yield f'{pad} <RGB r="{r}" g="{g}" b="{b}" space="{_SPACE}"/>'
            yield f'{pad} <Position row="{i // width}" column="{i % width}"/>'
            yield f"{pad}</ColorSetEntry>"

    parts = []
    taken = set()
    for title, group in ramps:
        base = unique = _xml_text(title) or "Ramp"
        n = 2
        while unique in taken:  # Krita merges groups of one name
            unique, n = f"{base} {n}", n + 1
        taken.add(unique)
        start = f' <Group name="{_attr(unique)}" rows="{math.ceil(len(group) / columns)}">'
        parts.append([start, *entries(sorted(group, key=lambda s: s.step), columns, "  "), " </Group>"])
    parts.insert(len(before_loose), entries(loose, _ROW, " "))
    head = (
        f'<ColorSet version="2.0" name="{_attr(name.strip() or "Palette")}" comment="" columns="{columns}" '
        f'rows="{math.ceil(len(loose) / _ROW)}">'
    )
    xml = "\n".join([head, *itertools.chain(*parts), "</ColorSet>", ""])
    return _zip(
        [
            ("mimetype", b"application/x-krita-palette", zipfile.ZIP_STORED),
            ("colorset.xml", xml.encode(), zipfile.ZIP_DEFLATED),
            ("profiles.xml", b"<Profiles/>\n", zipfile.ZIP_DEFLATED),
        ]
    )


# extension, label, writer
FORMATS = (
    ("kpl", "Krita (.kpl)", kpl),
    ("aco", "Clip Studio, Photoshop (.aco)", aco),
    ("ase", "Illustrator, InDesign (.ase)", ase),
    ("gpl", "GIMP, Inkscape (.gpl)", gpl),
    ("swatches", "Procreate (.swatches)", swatches_zip),
    ("hex", "Hex list (.hex)", hex_list),
)
