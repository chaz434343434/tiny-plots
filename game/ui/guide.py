"""The in-game guide. Everything but the controls comes from the data files."""

from game.core.production import Recipe
from game.core.sim import Simulation
from game.render.palette import WOOD
from game.ui.art import UiArt
from game.ui.make_menu import bonus_text
from game.ui.widgets import Button, Heading, Icon, Label, Panel, Row, ScrollList

WIDTH, HEIGHT = 300, 236
TABS = ("Crops", "Recipes", "Fellas", "Controls")
CONTROLS = (("Left click", "Use, pick, build"), ("Right click", "Put away, close"),
            ("Esc", "The same, or pause"), ("W A S D", "Move the view"),
            ("Middle mouse drag", "Move the view"), ("Mouse wheel, + -", "Zoom"),
            ("Q E", "Turn the view"), ("R", "Rotate a building"),
            ("1 to 6", "Open the menus"), ("G", "This guide"),
            ("F11", "Full screen"), ("F3", "Speed info"))


class GuidePanel(Panel):
    def __init__(self, sim: Simulation, art: UiArt, on_close):
        super().__init__((0, 0), (WIDTH, HEIGHT), "Guide", on_close)
        self.sim, self.art, self.tab = sim, art, TABS[0]
        inner = WIDTH - 2 * self.PAD
        width = (inner - 2 * (len(TABS) - 1)) // len(TABS)
        self.list = ScrollList((self.PAD, 41), (inner, HEIGHT - 48))
        self.set_children([
            *(Button((self.PAD + i * (width + 2), 22), (width, 15), name,
                     lambda n=name: self.show(n), active=lambda n=name: self.tab == n)
              for i, name in enumerate(TABS)), self.list])
        self.show(self.tab)

    def show(self, tab: str) -> None:
        self.tab = tab
        self.list.set_rows(getattr(self, f"_{tab.lower()}")())
        self.list.scroll_to(0)

    def _stock(self, stock: dict[str, int]) -> str:
        items = self.sim.economy.items
        return ", ".join(f"{n} {items[item_id].name}" for item_id, n in stock.items())

    def _entry(self, image, name: str, right, lines: list[str]) -> Row:
        height = 17 + 11 * len(lines)
        return Row(height, [Icon((4, 2), (22, height - 4), image), Label((30, 4), name),
                            Label((0, 4), right, WOOD[1], right=self.list.view.width - 5),
                            *(Label((30, 15 + 11 * i), line, WOOD[1])
                              for i, line in enumerate(lines))])

    def _crops(self) -> list[Row]:
        rows, crops = [], self.sim.world.crops
        for crop in crops.values():
            lines = [f"Grows in {crop.grow_seconds:g} s, needs {crop.water_needed} waterings",
                     f"Seed costs {crop.seed_cost}, sells for {crop.sell_price} gold"]
            if crop.unlock_cost:
                needs = ", ".join(f"{n} {crops[i].name} harvests"
                                  for i, n in (crop.unlock_requires or {}).items())
                lines.append(f"Unlock: {crop.unlock_cost} gold" + (f" and {needs}" if needs else ""))
            rows.append(self._entry(self.art.items[crop.id], crop.name,
                                    lambda i=crop.id: "Yours" if i in self.sim.unlocked else "Locked",
                                    lines))
        return rows

    def _recipes(self) -> list[Row]:
        rows, items = [], self.sim.economy.items
        for kind in self.sim.world.building_types.values():
            recipes = [r for r in map(Recipe.from_json, kind.recipes) if not r.fella]
            if recipes:
                rows.append(Heading(f"{kind.name}, {kind.cost} gold"))
            for recipe in recipes:
                worth = sum(items[i].price * n for i, n in recipe.outputs.items())
                raw = sum(items[i].price * n for i, n in recipe.inputs.items())
                lines = [f"From {self._stock(recipe.inputs)}" if raw else "Needs nothing"]
                if worth:
                    lines.append(f"Sells for {worth} gold"
                                 + (f", ingredients for {raw}" if raw else ""))
                else:
                    lines.append("Needed to make new fellas")
                rows.append(self._entry(self.art.items[next(iter(recipe.outputs))],
                                        self._stock(recipe.outputs), f"{recipe.seconds:g} s", lines))
        return rows

    def _fellas(self) -> list[Row]:
        rows = [Heading("Made in a Workshop. Each new fella needs a bed.")]
        for kind in self.sim.fella_types.values():
            rows.append(self._entry(self.art.fellas[kind.hat], kind.name, "",
                                    [f"From {self._stock(kind.craft)}",
                                     *bonus_text(kind).split("\n")]))
        return rows

    def _controls(self) -> list[Row]:
        return [Row(16, [Label((6, 5), keys), Label((130, 5), what, WOOD[1])])
                for keys, what in CONTROLS]
