"""Palette readers (Design Tools' src/shared/color/palette-readers.ts): Adobe .ase, Photoshop .aco, GIMP .gpl, Krita .kpl,
Procreate .swatches and .hex lists. Each gives (name, [(swatch name, OKLCH)]); where a file has several groups, a swatch is
named "Group / Name". A ValueError says in words what is wrong with a file."""

import io
import json
import math
import re
import struct
import zipfile
import zlib

from .css_colour import to_oklch


def read(ext, data, fallback):
    """The palette in `data`, named `fallback` where the file has no name of its own."""
    name, swatches = _READERS[ext](data, fallback)
    if not swatches:
        raise ValueError("No colours in this file.")
    return name, swatches


def _rgb(r, g, b):
    return to_oklch({"mode": "rgb", "r": r, "g": g, "b": b})


def _cmyk(c, m, y, k):
    return _rgb((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))


def _lab(l, a, b):
    return to_oklch({"mode": "lab", "l": l, "a": a, "b": b})


def _hsv(h, s, v):
    def f(n):
        k = math.fmod(n + h / 60, 6)
        return v - v * s * max(0, min(k, 4 - k, 1))

    return f(5), f(3), f(1)


def _several(rows):
    """(group, name, colour) rows as swatches: the group is told only where there are several to tell apart."""
    tell = len({g for g, _, _ in rows if g}) > 1
    return [(f"{g} / {n}" if tell and g else n, o) for g, n, o in rows]


class _Bytes:
    """Big-endian reads that advance through the bytes; EOFError past the end."""

    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, n):
        self.at += n
        if self.at > len(self.data) or n < 0:
            raise EOFError
        return self.data[self.at - n : self.at]

    def unpack(self, fmt):
        return struct.unpack(">" + fmt, self.take(struct.calcsize(">" + fmt)))

    def u16(self):
        return self.unpack("H")[0]

    def utf16(self, n):
        return self.take(2 * n).decode("utf-16-be", "replace").rstrip("\0")


def _ase(data, fallback):
    c = _Bytes(data)
    if len(data) < 12 or c.take(4) != b"ASEF":
        raise ValueError("This isn't an Adobe swatch exchange (.ase) file.")
    c.take(4)
    models = {
        b"RGB ": ("3f", _rgb),
        b"CMYK": ("4f", _cmyk),
        b"LAB ": ("3f", lambda l, a, b: _lab(l * 100, a, b)),
        b"Gray": ("f", lambda g: _rgb(g, g, g)),
    }
    rows, group = [], ""
    try:
        for _ in range(c.unpack("I")[0]):
            kind, size = c.unpack("HI")
            end = c.at + size
            if kind == 0xC001:
                group = c.utf16(c.u16())
            elif kind == 0xC002:
                group = ""
            elif kind == 1:
                name, model = c.utf16(c.u16()), c.take(4)
                if model in models:
                    fmt, make = models[model]
                    rows.append((group, name, make(*c.unpack(fmt))))
            c.at = end
    except EOFError:
        pass  # a file cut short keeps the colours before that
    return fallback, _several(rows)


def _aco(data, fallback):
    c = _Bytes(data)
    version = c.u16() if len(data) >= 4 else 0
    if version not in (1, 2):
        raise ValueError("This isn't a Photoshop swatches (.aco) file.")
    found = {1: [], 2: []}

    def section(v):
        for _ in range(c.u16()):
            entry = c.unpack("5H")
            found[v].append((entry, c.utf16(c.unpack("I")[0]) if v == 2 else ""))

    try:
        section(version)
        if version == 1 and c.at < len(data) and c.u16() == 2:  # the same colours again, with names
            section(2)
    except EOFError:
        pass

    def signed(v):
        return v - 65536 if v > 32767 else v

    make = {
        0: lambda a, b, c, d: _rgb(a / 65535, b / 65535, c / 65535),
        1: lambda a, b, c, d: _rgb(*_hsv(a / 65535 * 360, b / 65535, c / 65535)),
        2: lambda *v: _cmyk(*(1 - x / 65535 for x in v)),
        7: lambda a, b, c, d: _lab(a / 100, signed(b) / 100, signed(c) / 100),
        8: lambda a, b, c, d: _rgb(*(1 - a / 10000,) * 3),
    }
    best = found[2] if len(found[2]) >= len(found[1]) else found[1]
    return fallback, [(name, make[space](*v)) for (space, *v), name in best if space in make]


def _text(data):
    return re.split(r"\r?\n", data.decode("utf-8-sig", "replace"))


def _gpl(data, fallback):
    first, *lines = _text(data)
    if first.strip() != "GIMP Palette":
        raise ValueError("This isn't a GIMP palette (.gpl) file.")
    name, channels, out = fallback, 3, []
    for line in map(str.strip, lines):
        if not line or line.startswith("#"):
            continue
        header = re.match(r"([A-Za-z]+):\s*(.*)$", line)
        if header:
            key, value = header.group(1).lower(), header.group(2).strip()
            if key == "name" and value:
                name = value
            elif key == "channels":  # Aseprite writes RGBA: alpha follows blue
                channels = 4 if value.upper() == "RGBA" else 3
            continue
        m = re.match(r"([0-9]{1,3})" + r"\s+([0-9]{1,3})" * (channels - 1) + r"(?:\s+(.*))?$", line)
        v = [int(x) for x in m.groups()[:channels]] if m else []
        if v and max(v) <= 255 and (channels == 3 or v[3]):  # a fully transparent one is an empty slot
            out.append(((m.group(channels + 1) or "").strip(), _rgb(*(x / 255 for x in v[:3]))))
    return name, out


def _in_zip(data, name, wrong):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.read(name).decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError, EOFError, OSError, ValueError, zlib.error):
        raise ValueError(wrong) from None


# Krita's colorset.xml is elements and quoted attributes, no text between
_TAG = re.compile(r'<(/)?([A-Za-z][\w:-]*)((?:\s+[\w:-]+\s*=\s*"[^"]*")*)\s*(/)?>')
_ATTR = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')
_ENTITY = re.compile(r"&(?:(amp|lt|gt|quot|apos)|#([0-9]+)|#x([0-9a-f]+));", re.I)
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


def _unescape(m):
    if m.group(1):
        return _NAMED[m.group(1).lower()]
    code = int(m.group(2)) if m.group(2) else int(m.group(3), 16)
    return chr(code) if code < 0x110000 else "\ufffd"


def _number(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return math.nan


def _unit(x):
    return min(1, max(0, x))


def _kpl(data, fallback):
    xml = _in_zip(data, "colorset.xml", "This isn't a Krita palette (.kpl) file.")
    name, group, entry, groups = fallback, "", None, {}
    for closing, tag, attrs, closed in _TAG.findall(xml):
        a = {k: _ENTITY.sub(_unescape, v) for k, v in _ATTR.findall(attrs)}
        if tag == "ColorSet" and not closing:
            name = a.get("name", "").strip() or name
        elif tag == "Group":
            group = "" if closing or closed else a.get("name", "")
        elif tag == "ColorSetEntry":
            entry = None
            if not closing:
                e = {"name": a.get("name", ""), "at": (0, 0), "colour": None}
                groups.setdefault(group, []).append(e)
                entry = None if closed else e
        elif entry and not closing:
            if tag == "Position":
                r, c = _number(a.get("row")), _number(a.get("column"))
                entry["at"] = (0 if r != r else r, 0 if c != c else c)
            elif not entry["colour"]:
                entry["colour"] = (tag, a)
    make = {"RGB": ("rgb", _rgb), "Gray": ("g", lambda g: _rgb(g, g, g)), "CMYK": ("cmyk", _cmyk)}
    rows = []
    for g, group in groups.items():
        for e in sorted(group, key=lambda e: e["at"]):  # as Krita shows them: by row, then column
            tag, a = e["colour"] or ("", {})
            if tag in make:
                v = [_number(a.get(k)) for k in make[tag][0]]
                if all(math.isfinite(x) for x in v):
                    rows.append((g, e["name"], make[tag][1](*map(_unit, v))))
    # a group whose colours could not be read still counts as one to tell apart
    if len({g for g in groups if g}) > 1:
        return name, [(f"{g} / {n}" if g else n, o) for g, n, o in rows]
    return name, [(n, o) for _, n, o in rows]


def _procreate(data, fallback):
    wrong = "This isn't a Procreate swatches file."
    try:
        palettes = json.loads(_in_zip(data, "Swatches.json", wrong))
    except ValueError:
        raise ValueError(wrong) from None
    if not isinstance(palettes, list):
        raise ValueError(wrong)
    pages = [p if isinstance(p, dict) else {} for p in palettes]
    title = pages[0].get("name") if pages else None
    out = []
    for p in pages:
        for w in p["swatches"] if isinstance(p.get("swatches"), list) else []:
            if not isinstance(w, dict):
                continue  # an empty slot is null
            v = [_number(w.get(k)) for k in ("hue", "saturation", "brightness")]
            if all(math.isfinite(x) for x in v):
                r, g, b = _hsv(_unit(v[0]) * 360, _unit(v[1]), _unit(v[2]))
                out.append(
                    ("", to_oklch({"mode": "p3" if w.get("colorSpace") == 1 else "rgb", "r": r, "g": g, "b": b}))
                )
    return title.strip() if isinstance(title, str) and title.strip() else fallback, out


def _hex(data, fallback):
    found = (re.fullmatch(r"#?([0-9a-f]{6})", line.strip(), re.I) for line in _text(data))
    return fallback, [("", _rgb(*(v / 255 for v in bytes.fromhex(m.group(1))))) for m in found if m]


_READERS = {"ase": _ase, "aco": _aco, "gpl": _gpl, "kpl": _kpl, "swatches": _procreate, "hex": _hex}
EXTENSIONS = tuple(_READERS)
