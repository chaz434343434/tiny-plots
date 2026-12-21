"""Opened by clicking a production building: what it does, and which recipe to use."""

from game.core.production import Recipe
from game.core.sim import Simulation
from game.core.tasks import TaskType
from game.render.palette import CLAY, WOOD
from game.ui.art import UiArt
from game.ui.goals_menu import Bar
from game.ui.widgets import Button, Icon, Label, Panel, Row, ScrollList

BONUS_NAMES = {TaskType.PLANT: "planting", TaskType.WATER: "watering", TaskType.WEED: "weeding",
               TaskType.HARVEST: "harvesting", TaskType.CARRY: "carrying",
               TaskType.FEED: "supplying", TaskType.COLLECT: "collecting"}
LINE = 11


def bonus_text(kind) -> str:
    """What makes a fella type special, for tooltips."""
    lines = [f"{share:.0%} speed at {BONUS_NAMES[job]}" for job, share in kind.task_bonus.items()]
    if kind.speed != 1:
        lines.append(f"Walks at {kind.speed:.0%} speed")
    return "\n".join(lines) or "Good at a bit of everything"


class MakeMenu(Panel):
    def __init__(self, offset, size, sim: Simulation, art: UiArt, on_close):
        super().__init__(offset, size, lambda: self.building.type.name if self.building else "",
                         on_close)
        self.sim, self.art = sim, art
        self.building_id: str | None = None
        width, height = size
        inner = width - 2 * self.PAD
        self.list = ScrollList((self.PAD, 62), (inner, height - 69))
        self.set_children([
            Label((self.PAD, 22), lambda: sim.production_status(self.building_id), WOOD[1]),
            Bar((self.PAD, 33), (inner, 4), lambda: self.production.share_done),
            Button((self.PAD, 42), (45, 14), "Pause", lambda: self._choose(None),
                   active=lambda: self.production.active is None, tip="Stop after this batch"),
            Button((self.PAD + 47, 42), (inner - 47, 14), "Supply this first", self._first,
                   active=lambda: self.production.first,
                   tip="Fellas bring goods here before\nany other work, and before\n"
                       "other buildings get them"),
            self.list])

    @property
    def building(self):
        return self.sim.world.buildings.get(self.building_id)

    @property
    def production(self):
        return self.sim.production[self.building_id]

    def show(self, building_id: str) -> None:
        self.building_id = building_id
        recipes = self.production.recipes
        self.recipe_rows = [self._row(i, r) for i, r in enumerate(recipes)]
        made = [row for row, r in zip(self.recipe_rows, recipes) if not r.fella]
        crafted = [row for row, r in zip(self.recipe_rows, recipes) if r.fella]
        goods = self._ingredients([r for r in recipes if not r.fella])
        others = [i for i in self._ingredients(recipes) if i not in goods]
        self.list.set_rows([*made, *map(self._ingredient_row, goods), *crafted,
                            *map(self._ingredient_row, others)])
        self.list.scroll_to(0)

    def _ingredients(self, recipes: list[Recipe]) -> list[str]:
        """Everything they need that could also be sold."""
        items = self.sim.economy.items
        return list(dict.fromkeys(i for r in recipes for i in r.inputs if items[i].price))

    def _ingredient_row(self, item_id: str) -> Row:
        economy, name = self.sim.economy, self.sim.economy.items[item_id].name

        def use() -> tuple[str, str]:
            if economy.only.get(item_id) == self.building_id:
                return "Only here", "Never sold, and no other\nbuilding gets any"
            if item_id in economy.only:
                return "Elsewhere", "Another building has them all\nfor itself. Click to change"
            if economy.is_kept(item_id):
                return "Don't sell", "Never sold. All buildings\ncan use it"
            return "Sell extra", "Sold when no building\nneeds it"

        return Row(18, [
            Icon((4, 2), (20, 14), self.art.items[item_id]), Label((28, 5), name),
            Button((self.list.view.width - 63, 2), (60, 14), lambda: use()[0],
                   lambda: economy.next_use(item_id, self.building_id),
                   active=lambda: economy.is_kept(item_id), tip=lambda: use()[1])])

    def _first(self) -> None:
        self.production.first = not self.production.first

    def _choose(self, index: int | None) -> None:
        self.sim.choose_recipe(self.building_id, index)

    def _row(self, index: int, recipe: Recipe) -> Row:
        sim, items = self.sim, self.sim.economy.items
        if recipe.fella:
            kind = sim.fella_types[recipe.fella]
            image, name, about = self.art.fellas[kind.hat], kind.name, bonus_text(kind)
        else:
            item = items[next(iter(recipe.outputs))]
            image, name = self.art.items[item.id], item.name
            about = f"Sells for {item.price} gold" if item.price else "Needed to make fellas"

        def tip() -> str:
            kept = [f"{self.production.stored[i]} kept in here" for i in recipe.outputs
                    if i in self.production.keeps]
            return sim.why_not_choose(self.building_id, index) or "\n".join([about, *kept])

        def title() -> str:
            inside = sum(self.production.stored[i] for i in recipe.outputs)
            return f"{name} x{inside}" if inside else name

        def need(item_id: str, n: int):
            def have() -> int:
                return sim.economy.storage[item_id] + self.production.have(item_id)
            return (lambda: f"{items[item_id].name} {min(have(), n)}/{n}",
                    lambda: WOOD[1] if have() >= n else CLAY[0])

        lines = [Label((28, 15 + i * LINE), *need(item_id, n))
                 for i, (item_id, n) in enumerate(recipe.inputs.items())]
        lines = lines or [Label((28, 15), "Needs nothing", WOOD[1])]
        height = 17 + LINE * len(lines)
        return Row(height, [
            Icon((4, 2), (20, height - 4), image), Label((28, 4), title),
            Label((0, 4), f"{recipe.seconds:g}s", WOOD[1], right=self.list.view.width - 5),
            *lines], lambda: self._choose(index), lambda: self.production.active == index, tip)
