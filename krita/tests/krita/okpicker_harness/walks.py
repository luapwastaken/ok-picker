"""Phase 3: the docker worked by a hand (hand.py). A walk is a function that takes the hand; OKH_WALKS names the ones to run."""

import os
import time
import traceback

from . import (
    walk_crawl,
    walk_drags,
    walk_fields,
    walk_files,
    walk_menus,
    walk_messages,
    walk_place,
    walk_random,
    walk_tools,
    walk_usable,
)
from .bench import lend_clipboard
from .report import R, check, log, save


WALKS = {
    "numbers": walk_fields.run_numbers,
    "tool-numbers": walk_fields.run_tool_numbers,
    "clicks": walk_fields.run_clicks,
    "leaving": walk_fields.run_leaving,
    "presses": walk_fields.run_presses_after_typing,
    "colour": walk_fields.run_colour_field,
    "field-menus": walk_fields.run_field_menus,
    "arrows": walk_fields.run_arrows,
    "wheel": walk_fields.run_wheel,
    "surfaces": walk_drags.run_surfaces,
    "edges": walk_drags.run_edges,
    "buttons": walk_drags.run_buttons,
    "quick": walk_drags.run_quick,
    "taken": walk_drags.run_taken_away,
    "alt": walk_drags.run_alt,
    "krita": walk_drags.run_krita_colours,
    "menus": walk_menus.run_toggle,
    "menus-other": walk_menus.run_other_button,
    "menus-slide": walk_menus.run_slide,
    "menus-corners": walk_menus.run_corners,
    "menus-keys": walk_menus.run_keys,
    "undo": walk_messages.run_undo,
    "undo-late": walk_messages.run_undo_late,
    "message": walk_messages.run_message,
    "parts": walk_tools.run_parts,
    "mix": walk_tools.run_mix,
    "curves": walk_tools.run_curves,
    "usable": walk_usable.run_usable,
    "words": walk_usable.run_words,
    "widths": walk_usable.run_widths,
    "documents": walk_place.run_documents,
    "document-types": walk_place.run_document_types,
    "second-window": walk_place.run_second_window,
    "shortcuts": walk_place.run_shortcuts,
    "files": walk_files.run_files,
    "drops": walk_place.run_drops,
    "rest": walk_place.run_rest,
    "still": walk_place.run_still,
    "reach": walk_place.run_reach,
    "room": walk_place.run_room,
    "opened": walk_place.run_opened,
    "crawl-picker": walk_crawl.crawl(("square", "wheel", "sliders", "oklch")),
    "crawl-ramp": walk_crawl.crawl(("ramp", "ramp curves", "ramp same value")),
    "crawl-mix": walk_crawl.crawl(("mix", "mix paints", "harmony")),
    "crawl-light": walk_crawl.crawl(("light", "light object", "light cloth")),
    "crawl-palette": walk_crawl.crawl(("palette", "palette suggest")),
    "crawl-check": walk_crawl.crawl(("check", "check ignored", "check print", "layers")),
    "crawl-vary": walk_crawl.crawl(("vary", "vary subjects", "vary locks", "vary light")),
    "crawl-parts": walk_crawl.crawl(("parts",)),
    "random-1": walk_random.wander(1),
    "random-2": walk_random.wander(2),
    "random-3": walk_random.wander(3),
    "floating-240": walk_crawl.at_width(240, False),
    "floating-620": walk_crawl.at_width(620, False),
    "docked-240": walk_crawl.at_width(240, True),
    "docked-400": walk_crawl.at_width(400, True),
}


def run_walks(hand):
    """In the hand's thread: every walk asked for, one after another."""
    hand.on_gui(lend_clipboard)
    wanted = [n for n in os.environ.get("OKH_WALKS", "").split(",") if n] or list(WALKS)
    for name in wanted:
        log("=== walk", name)
        began = time.time()
        try:
            hand.on_gui(walk_crawl.base_state)
            data = WALKS[name](hand)
            R["sections"][name] = {"ok": True, "data": data, "seconds": round(time.time() - began, 2)}
        except Exception:
            R["sections"][name] = {"ok": False, "error": traceback.format_exc()}
            check("walk %s ran to the end" % name, False, traceback.format_exc().splitlines()[-1])
            log(traceback.format_exc())
        hand.on_gui(save)
