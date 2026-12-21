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
            Button((self.PAD, 42), (inner, 14), "Pause", lambda: self._choose(None),
                   active=lambda: self.production.active is None, tip="Stop after this batch"),
            self.list])

    @property
    def building(self):
        return self.sim.world.buildings.get(self.building_id)

    @property
    def production(self):
        return self.sim.production[self.building_id]

    def show(self, building_id: str) -> None:
        self.building_id = building_id
        self.list.set_rows([self._row(i, r) for i, r in enumerate(self.production.recipes)])
        self.list.scroll_to(0)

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
            return sim.why_not_choose(self.building_id, index) or about

        def need(item_id: str, n: int):
            def have() -> int:
                return sim.economy.storage[item_id] + self.production.inputs[item_id]
            return (lambda: f"{items[item_id].name} {min(have(), n)}/{n}",
                    lambda: WOOD[1] if have() >= n else CLAY[0])

        lines = [Label((28, 15 + i * LINE), *need(item_id, n))
                 for i, (item_id, n) in enumerate(recipe.inputs.items())]
        lines = lines or [Label((28, 15), "Needs nothing", WOOD[1])]
        height = 17 + LINE * len(lines)
        return Row(height, [
            Icon((4, 2), (20, height - 4), image), Label((28, 4), name),
            Label((0, 4), f"{recipe.seconds:g}s", WOOD[1], right=self.list.view.width - 5),
            *lines], lambda: self._choose(index), lambda: self.production.active == index, tip)
