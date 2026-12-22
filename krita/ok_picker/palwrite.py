"""Palette writers (Design Tools' src/shared/palette/writers.ts and sheet.ts). Every format carries the sRGB colour a screen
shows, except CSS oklch(), which keeps colours wider than sRGB. Each writer takes a name and `Swatch`es and gives bytes."""
import io
import json
import math
import re
import struct
import unicodedata
import zipfile
from collections import namedtuple

from . import okcolor
from .jsnum import js_str, num, to_fixed
from .models import cmyk_of

# group: the ramp a swatch belongs to (None: none); step: where in it, 0 the base, minus lighter
Swatch = namedtuple("Swatch", "name oklch group step", defaults=(None, 0))


def _label(s):
    return s.name.strip() or okcolor.to_hex(s.oklch)


def _one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def _sets(title, swatches):
    """Each ramp a set named after its base, in the order they appear; the colours in no ramp under the palette's name."""
    by = {}
    for s in swatches:
        by.setdefault(s.group, []).append(s)
    return [(title if g is None else _label(next((s for s in group if s.step == 0), group[0])), group) for g, group in by.items()]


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
        blocks += [block(1, text(_label(s)) + b"RGB " + struct.pack(">3fH", *(v / 255 for v in okcolor.rgb255(s.oklch)), 2)) for s in group]
        blocks.append(block(0xC002))
    return b"ASEF" + struct.pack(">HHI", 1, 0, len(blocks)) + b"".join(blocks)


def aco(_, swatches):
    """A version 1 section (every Photoshop reads it), then the same colours as version 2, which adds names."""

    def colour(s):
        return struct.pack(">5H", 0, *(v * 257 for v in okcolor.rgb255(s.oklch)), 0)

    def named(s):
        z = _utf16z(_label(s))
        return colour(s) + struct.pack(">I", len(z) // 2) + z

    return b"".join(struct.pack(">HH", v, len(swatches)) + b"".join(map(f, swatches)) for v, f in ((1, colour), (2, named)))


# ── text ────────────────────────────────────────────────────────────────────────────────────────


def gpl(name, swatches):
    rows = [" ".join(str(v).rjust(3) for v in okcolor.rgb255(s.oklch)) + "\t" + _one_line(_label(s)) for s in swatches]
    return "\n".join(["GIMP Palette", f"Name: {_one_line(name) or 'Palette'}", "#", *rows, ""]).encode()


def hex_list(_, swatches):
    return ("\n".join(okcolor.to_hex(s.oklch)[1:] for s in swatches) + "\n").encode()


def _slug(s):
    s = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", s)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def css_names(swatches):
    """Property names from the swatches' names, numbered where two would meet (counting each one's `-hex` twin)."""
    used, out = set(), []
    for s in swatches:
        base = _slug(s.name) or "colour"
        key, n = base, 2
        while key in used or f"{key}-hex" in used:
            key, n = f"{base}-{n}", n + 1
        used |= {key, f"{key}-hex"}
        out.append(key)
    return out


def _oklch_css(o):
    # 5 decimals: 4 can move a colour one 8-bit step off its hex
    return f"oklch({num(o[0], 5)} {num(o[1], 5)} {num(o[2], 3)})"


def css(_, swatches):
    lines = [f"  --{k}: {_oklch_css(s.oklch)};\n  --{k}-hex: {okcolor.to_hex(s.oklch)};" for k, s in zip(css_names(swatches), swatches)]
    return (":root {\n" + "\n".join(lines) + "\n}\n").encode()


def tailwind4(_, swatches):
    lines = [f"  --color-{k}: {_oklch_css(s.oklch)};" for k, s in zip(css_names(swatches), swatches)]
    return ("@theme {\n" + "\n".join(lines) + "\n}\n").encode()


def _json(v, pad=""):
    """JSON.stringify(v, null, 2): numbers print as JavaScript prints them."""
    if isinstance(v, (dict, list, tuple)):
        inner = pad + "  "
        if isinstance(v, dict):
            items, ends = [f"{json.dumps(k, ensure_ascii=False)}: {_json(x, inner)}" for k, x in v.items()], "{}"
        else:
            items, ends = [_json(x, inner) for x in v], "[]"
        return ends[0] + ("\n" + ",\n".join(inner + i for i in items) + "\n" + pad if items else "") + ends[1]
    return js_str(v) if isinstance(v, (int, float)) else json.dumps(v, ensure_ascii=False)


def json_list(name, swatches):
    rows = [{"name": s.name, "role": None, "type": "process", "hex": okcolor.to_hex(s.oklch), "oklch": s.oklch,
             **({} if s.group is None else {"group": s.group, "step": s.step})} for s in swatches]
    return (_json({"name": name, "swatches": rows}) + "\n").encode()


TOKENS_NAMESPACE = "com.designtools"  # what Design Tools reads back from a token's $extensions


def tokens(_, swatches):
    """A design tokens file (W3C format): the hex a screen shows, and the full OKLCH under `$extensions`."""
    color = {}
    for k, s in zip(css_names(swatches), swatches):
        mine = {"oklch": [float(to_fixed(v, dp)) for v, dp in zip(s.oklch, (5, 5, 3))]}
        if s.name.strip():
            mine["name"] = s.name.strip()
        color[k] = {"$type": "color", "$value": okcolor.to_hex(s.oklch), "$extensions": {TOKENS_NAMESPACE: mine}}
    return (_json({"color": color}) + "\n").encode()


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

    palettes = [{"name": f"{title} {i + 1}" if i else title, "swatches": [entry(s) for s in page]} for i, page in enumerate(pages)]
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
    """Each ramp a group laid out light to dark; the colours in no ramp fill the palette's own group. Krita looks for the
    mimetype in the raw bytes, so that entry comes first and stored; it drops swatches where a group has no `rows`, and
    refuses the file on an empty profiles.xml."""
    loose = [s for s in swatches if s.group is None]
    ramps = _sets(name, [s for s in swatches if s.group is not None])
    columns = min(4096, max(1, min(_ROW, len(loose)), *(len(g) for _, g in ramps)))

    def entries(group, width, pad):
        for i, s in enumerate(group):
            r, g, b = (js_str(v / 255) for v in okcolor.rgb255(s.oklch))
            yield f'{pad}<ColorSetEntry spot="false" name="{_attr(_label(s))}" id="" bitdepth="U8">'
            yield f'{pad} <RGB r="{r}" g="{g}" b="{b}" space="{_SPACE}"/>'
            yield f'{pad} <Position row="{i // width}" column="{i % width}"/>'
            yield f"{pad}</ColorSetEntry>"

    lines = [f'<ColorSet version="2.0" name="{_attr(name.strip() or "Palette")}" comment="" columns="{columns}" rows="{math.ceil(len(loose) / _ROW)}">',
             *entries(loose, _ROW, " ")]
    taken = set()
    for title, group in ramps:
        base = unique = _xml_text(title) or "Ramp"
        n = 2
        while unique in taken:  # Krita merges groups of one name
            unique, n = f"{base} {n}", n + 1
        taken.add(unique)
        lines.append(f' <Group name="{_attr(unique)}" rows="{math.ceil(len(group) / columns)}">')
        lines += entries(sorted(group, key=lambda s: s.step), columns, "  ")
        lines.append(" </Group>")
    xml = "\n".join([*lines, "</ColorSet>", ""])
    return _zip([("mimetype", b"application/x-krita-palette", zipfile.ZIP_STORED), ("colorset.xml", xml.encode(), zipfile.ZIP_DEFLATED),
                 ("profiles.xml", b"<Profiles/>\n", zipfile.ZIP_DEFLATED)])


# ── the colour sheet ────────────────────────────────────────────────────────────────────────────

_SANS = "Archivo, 'Archivo Variable', 'Helvetica Neue', Arial, sans-serif"
_MONO = "'IBM Plex Mono', Consolas, ui-monospace, monospace"
_INK, _DIM = "#141414", "#6e6e6e"
_PAD, _GAP, _CELL, _CHIP, _HEAD, _META = 48, 24, 216, 144, 96, 128


def _esc(s):
    return re.sub("[&<>\"']", lambda m: f"&#{ord(m.group())};", s)


def svg(name, swatches):
    """A specimen page of the palette, four to a row."""
    cols = max(1, min(4, len(swatches) or 1))
    rows = math.ceil(len(swatches) / cols)
    width = _PAD * 2 + cols * _CELL + (cols - 1) * _GAP
    height = _PAD * 2 + _HEAD + rows * (_CHIP + _META) + max(0, rows - 1) * _GAP
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{_PAD}" y="{_PAD + 26}" font-family="{_SANS}" font-size="28" font-weight="600" fill="{_INK}">{_esc(name.strip() or "Palette")}</text>',
        f'<text x="{_PAD}" y="{_PAD + 52}" font-family="{_MONO}" font-size="11" letter-spacing="1" fill="{_DIM}">{len(swatches)} COLOUR{"" if len(swatches) == 1 else "S"}</text>',
    ]
    out += [_cell(s, _PAD + i % cols * (_CELL + _GAP), _PAD + _HEAD + i // cols * (_CHIP + _META + _GAP)) for i, s in enumerate(swatches)]
    return "\n".join([*out, "</svg>", ""]).encode()


def _cell(s, x, y):
    hex6 = okcolor.to_hex(s.oklch)
    l, c, h = s.oklch
    rows = (("HEX", hex6.upper(), "" if okcolor.in_srgb_oklch(s.oklch) else "outside sRGB"), ("OKLCH", f"{to_fixed(l, 3)} {to_fixed(c, 3)} {to_fixed(h, 1)}", ""),
            ("RGB", " ".join(map(str, okcolor.rgb255(s.oklch))), ""), ("≈CMYK", " ".join(js_str(v) for v in cmyk_of(s.oklch)), ""))
    top = y + _CHIP
    out = [
        "<g>",
        f'<rect x="{x}" y="{y}" width="{_CELL}" height="{_CHIP}" rx="3" fill="{hex6}"/>',
        f'<rect x="{x + 0.5}" y="{y + 0.5}" width="{_CELL - 1}" height="{_CHIP - 1}" rx="2.5" fill="none" stroke="#000000" stroke-opacity="0.1"/>',
        f'<text x="{x}" y="{top + 22}" font-family="{_MONO}" font-size="10" letter-spacing="1" fill="{_DIM}"></text>',
        f'<text x="{x}" y="{top + 42}" font-family="{_SANS}" font-size="16" font-weight="600" fill="{_INK}">{_esc(s.name.strip() or hex6.upper())}</text>',
    ]
    for i, (k, v, note) in enumerate(rows):
        after = f'<tspan dx="8" fill="{_DIM}">{_esc(note)}</tspan>' if note else ""
        out.append(f'<text x="{x}" y="{top + 66 + i * 16}" font-family="{_MONO}" font-size="11"><tspan fill="{_DIM}">{_esc(k)}</tspan>'
                   f'<tspan x="{x + 52}" fill="{_INK}">{_esc(v)}</tspan>{after}</text>')
    return "\n".join([*out, "</g>"])


# extension, label, writer
FORMATS = (
    ("kpl", "Krita (.kpl)", kpl),
    ("aco", "Clip Studio, Photoshop (.aco)", aco),
    ("ase", "Illustrator, InDesign (.ase)", ase),
    ("gpl", "GIMP, Inkscape (.gpl)", gpl),
    ("swatches", "Procreate (.swatches)", swatches_zip),
    ("hex", "Hex list (.hex)", hex_list),
    ("css", "CSS variables (.css)", css),
    ("theme.css", "Tailwind theme (.css)", tailwind4),
    ("json", "JSON (.json)", json_list),
    ("tokens.json", "Design tokens (.json)", tokens),
    ("svg", "Colour sheet (.svg)", svg),
)
