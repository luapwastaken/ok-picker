"""Colours from text, as OKLCH triples (L, C, H): the way in to the files that do it.

`parse_css` reads one colour in any CSS syntax (css_colour.py, css_syntax.py). `parse_colours` reads a pasted list and
`parse_one` what was typed in a colour field (paste.py). `delta_e` says how far apart two colours look (delta_e.py)."""

from .css_colour import parse_css, parse_hex, to_oklch
from .delta_e import ciede2000, delta_e, lab65
from .paste import parse_colours, parse_one

__all__ = ["ciede2000", "delta_e", "lab65", "parse_colours", "parse_css", "parse_hex", "parse_one", "to_oklch"]
