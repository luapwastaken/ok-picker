"""Palette: ramps and loose colours kept by name, opened from and saved to files, and Suggest."""

import os
from krita import Krita
from . import generate, palwrite, registry, scene, toolstate, variations
from .extract import extract_steps
from .qt import (
    QApplication,
    QColor,
    QFileDialog,
    QImage,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPalette,
    Qt,
    QVBoxLayout,
    QWidget,
)
from .toolkit import Chips, Item, Pick, Words, button, columns, flow, menu_button, qcolour
from .value import value_of
from .widgets import NumField
from .tool_base import Tool


class PaletteRow(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.row = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self.name = Words()
        self.more = menu_button("⋯", lambda: tool.row_menu(self.row), "Row options")
        self.more.setAutoRaise(True)
        self.chips = Chips(24)
        self.chips.picked.connect(lambda i: tool.host.pick(self.chips.cells[i]))
        col.addWidget(columns(self.name, self.more, stretch=(1, 0)))
        col.addWidget(self.chips)
        self.tool = tool

    def show_row(self, row, p, current):
        self.row = row
        self.name.setText(("★ " if row.get("hero") else "") + row["name"])
        loose = "ramp" not in row
        self.chips.widest = 46 if loose else 0
        self.chips.menu = (lambda i: self.tool.chip_menu(row, i)) if loose else None
        self.chips.show_chips(toolstate.colours_of(p, row), current, row.get("names"))


class Surround(QWidget):
    """What the palette's rows sit on: the docker, or a colour to judge them by, with the names in black or white over it."""

    def show_surround(self, c):
        edge = 6 if c else 0
        self.layout().setContentsMargins(edge, edge, edge, edge)
        self.setAutoFillBackground(bool(c))
        pal = QPalette(self.parentWidget().palette())
        if c:
            ink = QColor("#000000" if value_of(c) > 0.5 else "#ffffff")
            pal.setColor(QPalette.ColorRole.Window, qcolour(c))
            for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText, QPalette.ColorRole.Text):
                pal.setColor(role, ink)
        self.setPalette(pal)


class PaletteTool(Tool):
    def build(self, add):
        self.pick = Pick("Palette", self._choose)
        self.save = menu_button(
            "Save as",
            lambda: [Item(label, lambda f=(ext, label, make): self._save(f)) for ext, label, make in palwrite.FORMATS],
        )
        add(
            columns(
                self.pick,
                button("Open", self._open, tip="Open a palette, text or picture"),
                self.save,
                menu_button("⋯", self._more, "Palette options"),
                stretch=(1,),
            )
        )
        self.none = QLabel("No colours yet")
        add(self.none)
        self.rows, self.box = [], Surround()
        self.list = QVBoxLayout(self.box)
        self.list.setSpacing(6)
        add(self.box)
        self.suggest_button = self.section("suggest", "Suggest")
        add(flow([button("Add colour", lambda: self.state.add_colour(self.host.value())), self.suggest_button]))
        self._build_suggest(add)

    def _build_suggest(self, add):
        state = self.state

        def pick(label, key, options):
            return Pick(
                label,
                lambda: [
                    Item(name, lambda v=v: state.set("suggest", **{key: v}), v == state.suggest[key])
                    for v, name in options
                ],
            )

        def keep():
            found = self.found.cells
            state.add_row(toolstate.colour_row(found, "Suggested"))
            self.host.say(f"{len(found)} colours added to {state.palette['name']}")

        self.style_ = pick("Style", "style", [(x.id, x.label) for x in generate.STYLES])
        self.hues = pick("Hues from", "from", (("all", "Palette"), ("current", "Current colour")))
        self.count = pick("Colours", "count", [(n, str(n)) for n in range(2, 13)])
        self.found = Chips(
            24, menu=lambda i: [Item("Add to palette", lambda c=self.found.cells[i]: state.add_colour(c))]
        )
        self.found.picked.connect(lambda i: self.host.pick(self.found.cells[i]))
        self.seed = NumField(0, 999999, 1, 0)
        self.seed.setToolTip("Seed")
        self.seed.setFixedWidth(self.seed.sizeHint().width())
        self.seed.committed.connect(lambda v: state.set("suggest", seed=round(v)))
        self.suggest = QWidget()
        col = QVBoxLayout(self.suggest)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        col.addWidget(columns(self.style_, self.hues, self.count, stretch=(3, 3, 2)))
        col.addWidget(self.found)
        col.addWidget(
            flow(
                [
                    button("New", lambda: state.set("suggest", seed=variations.next_seed(state.suggest["seed"]))),
                    self.seed,
                    button("Add all", keep),
                ],
                push=True,
            )
        )
        add(self.suggest)

    def _show_suggest(self):
        s, value = self.state.suggest, self.host.value()
        opened = self.opened == "suggest"
        self.suggest_button.setChecked(opened)
        self.suggest.setVisible(opened)
        if not opened:
            return
        self.style_.show_value(next(x.label for x in generate.STYLES if x.id == s["style"]))
        self.hues.show_value("Palette" if s["from"] == "all" else "Current")
        self.count.show_value(str(s["count"]))
        self.seed.set_value(s["seed"])
        self.found.show_chips(self.state.suggested(value), value)

    def refresh(self):
        self._show_suggest()
        p = self.state.palette
        around = toolstate.surround_of(self.state.palview["surround"], p)
        self.box.show_surround(around)
        self.pick.show_value(p["name"])
        self.save.setEnabled(bool(p["rows"]))
        self.none.setVisible(not p["rows"])
        self.box.setVisible(bool(p["rows"]))
        while len(self.rows) < len(p["rows"]):
            self.rows.append(PaletteRow(self))
            self.list.addWidget(self.rows[-1])
        for i, w in enumerate(self.rows):
            if i < len(p["rows"]):
                w.show_row(p["rows"][i], p, self.host.value())
            w.setVisible(i < len(p["rows"]))

    # ---- menus ----

    def _choose(self):
        state, hue = self.state, self.host.value()[2]
        like = {k: v for k, v in state.ramp.items() if k != "follow"}
        return [
            *(
                Item(
                    p["name"],
                    lambda i=p["id"]: state.set("palettes", at=i),
                    p is state.palette,
                    [c for r in p["rows"] for c in toolstate.colours_of(p, r)][:8] or None,
                )
                for p in state.palettes["list"]
            ),
            None,
            Item("New palette", lambda: state.add_palette(toolstate.new_palette(state.free_name()))),
            Item(
                "New from current colour",
                sub=[
                    Item(
                        s.label,
                        lambda i=s.id: state.add_palette(toolstate.limited_set(i, hue, like)),
                        colours=s.make(hue),
                    )
                    for s in scene.SETS
                ],
            ),
        ]

    def _more(self):
        state = self.state
        return [
            Item("Rename", lambda: self._rename("Palette name", state.palette["name"], state.rename_palette)),
            Item("Paste colours", self._paste),
            Item(
                "Surround",
                sub=[
                    Item(name, lambda v=v: state.set("palview", surround=v), v == state.palview["surround"])
                    for v, name in (("plain", "Panel"), ("grey", "18% grey"), ("ground", "Palette background"))
                ],
            ),
            Item(
                "Colours from an image",
                sub=[
                    Item(str(n), lambda n=n: state.set("palview", colours=n), n == state.palview["colours"])
                    for n in toolstate.IMAGE_COLOURS
                ],
            ),
            Item(
                "Light on every ramp",
                enabled=bool(state.ramps()),
                sub=[
                    Item(x.label, lambda x=x: state.set_light(x.light, x.shadow), colours=[x.light, x.shadow])
                    for x in scene.LIGHTS
                ],
            ),
            None,
            Item("Remove palette", lambda: self._removing(state.palette["name"], state.remove_palette)),
        ]

    def row_menu(self, row):
        state, rid = self.state, row["id"]
        ids = [r["id"] for r in state.palette["rows"]]
        ramp_lines = [
            Item("Edit in Ramp", lambda: (state.set("ramp", **row["ramp"], follow=False), state.open_tool("ramp"))),
            Item(
                "Replace with current ramp",
                lambda r=self.host.ramp(): state.change_row(rid, ramp={k: v for k, v in r.items() if k != "follow"}),
            ),
            Item("Hero ramp", lambda: state.set_hero(rid, not row.get("hero")), bool(row.get("hero"))),
            None,
        ]
        return [
            *(ramp_lines if "ramp" in row else ()),
            Item("Rename", lambda: self._rename("Row name", row["name"], lambda n: state.change_row(rid, name=n))),
            Item("Duplicate", lambda: state.duplicate_row(rid)),
            Item("Move up", lambda: state.move_row(rid, -1), enabled=ids[0] != rid),
            Item("Move down", lambda: state.move_row(rid, 1), enabled=ids[-1] != rid),
            None,
            Item("Remove", lambda: self._removing(row["name"], lambda: state.remove_row(rid))),
        ]

    def chip_menu(self, row, i):
        name = (row.get("names") or {i: ""})[i]
        return [
            Item("Set to current colour", lambda c=self.host.value(): self.state.set_colour(row["id"], i, c)),
            Item(
                "Rename", lambda: self._rename("Colour name", name, lambda n: self.state.name_colour(row["id"], i, n))
            ),
            Item("Remove", lambda: self._removing("Colour", lambda: self.state.remove_colour(row["id"], i))),
        ]

    def _removing(self, what, fn):
        was = self.state.palettes
        fn()
        self.host.say(f"{what} removed", lambda: self.state.set("palettes", **was))

    def _rename(self, title, now, fn):
        name, ok = QInputDialog.getText(self, title, title, QLineEdit.EchoMode.Normal, now)
        if ok and name.strip():
            fn(name.strip())

    # ---- files ----

    def _paste(self):
        try:
            self.state.add_row(toolstate.from_text(QApplication.clipboard().text()))
        except ValueError as e:
            self.host.say(str(e))

    def _open(self):
        kinds = (*toolstate.palread.EXTENSIONS, *toolstate.TEXTS, *toolstate.IMAGES)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open",
            registry.TOOLS.get("folder", ""),
            f"Palettes, text and pictures ({' '.join('*.' + k for k in kinds)});;All files (*)",
        )
        if path:
            registry.TOOLS["folder"] = os.path.dirname(path)
            self.open_path(path)

    def open_path(self, path):
        try:
            if toolstate.extension(path) in toolstate.IMAGES:
                return self._open_picture(path)
            with open(path, "rb") as f:
                self._opened(toolstate.read_file(path, f.read()))
        except (ValueError, OSError) as e:
            self.host.say(e.strerror if isinstance(e, OSError) and e.strerror else str(e))

    def _opened(self, p):
        self.state.add_palette(p)
        self.host.say(f"{p['name']} opened")

    def _open_picture(self, path):
        img = QImage(path)
        if img.isNull():
            raise ValueError("Krita can't open this picture")
        if max(img.width(), img.height()) > 200:
            img = img.scaled(200, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img = img.convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = img.width(), img.height()
        bits = img.constBits()
        bits.setsize(w * h * 4)
        px = bytes(bits)
        self.host.say("Reading the picture")

        def done(found):
            if found:
                self._opened(toolstate.new_palette(toolstate.stem(path), [toolstate.colour_row([o for o, _ in found])]))
            else:
                self.host.say("No colours in the picture")
            self.host.jobs.drop("picture")

        count = self.state.palview["colours"]
        self.host.jobs.run("picture", path, lambda: extract_steps(px, w, h, count), done)

    def _save(self, fmt):
        ext, label, _ = fmt
        name = toolstate.file_name(self.state.palette["name"], ext)
        folder = registry.TOOLS.get("folder", "")
        if ext == "kpl":  # where Krita keeps its palettes: one saved there is in the Palette docker from the next start
            data = getattr(Krita, "getAppDataLocation", None)
            own = os.path.join(data(), "palettes") if data else ""
            folder = own if os.path.isdir(own) else folder
        path, _ = QFileDialog.getSaveFileName(
            self, "Save as", os.path.join(folder, name), f"{label.rsplit(' (', 1)[0]} (*.{ext})"
        )
        if path:
            if ext != "kpl":
                registry.TOOLS["folder"] = os.path.dirname(path)
            self.save_path(path, fmt)

    def save_path(self, path, fmt):
        ext, _, make = fmt
        if not path.lower().endswith("." + ext):
            path += "." + ext
        p = self.state.palette
        try:
            with open(path, "wb") as f:
                f.write(make(p["name"], toolstate.swatches_of(p)))
        except OSError as e:
            return self.host.say(e.strerror or str(e))
        self.host.say(f"Saved {os.path.basename(path)}")
