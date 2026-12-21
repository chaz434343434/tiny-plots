"""Buy land, unlock crops, buy decorations."""

from game.core.sim import Simulation
from game.render.palette import WOOD
from game.ui.art import UiArt
from game.ui.build_menu import building_row
from game.ui.tools import Tool, WorldTools
from game.ui.widgets import Button, Heading, Icon, Label, Panel, Row, ScrollList


class Shop(Panel):
    def __init__(self, offset, size, sim: Simulation, tools: WorldTools, art: UiArt, on_close):
        super().__init__(offset, size, "Shop", on_close)
        self.sim, self.tools, self.art = sim, tools, art
        width, height = size
        self.list = ScrollList((self.PAD, 22), (width - 2 * self.PAD, height - 29))
        self.set_children([self.list])
        self.list.set_rows([
            Heading("Land"), self._land_row(),
            Heading("Crops"),
            *(self._crop_row(crop) for crop in sim.world.crops.values() if crop.unlock_cost),
            Heading(lambda: f"Decorations, prices +{sim.coziness}%"),
            *(building_row(kind, sim, tools, art)
              for kind in sim.world.building_types.values() if kind.decoration)])

    def _land_row(self) -> Row:
        return Row(20, [Icon((3, 3), (16, 14), self.art.land),
                        Label((23, 6), "Land tile"),
                        Label((0, 6), lambda: f"{self.sim.land_price} gold", WOOD[1],
                              right=self.list.view.width - 5)],
                   lambda: self.tools.pick(Tool.LAND), lambda: self.tools.tool is Tool.LAND,
                   "Click, then pick tiles that\ntouch your farm")

    def _crop_row(self, crop) -> Row:
        sim = self.sim

        def price() -> str:
            if crop.id in sim.unlocked:
                return "Owned"
            missing = sim.missing_harvests(crop.id)
            if missing:
                other, have, need = missing
                return f"{sim.world.crops[other].name} {have}/{need}"
            return f"{crop.unlock_cost} gold"

        def tip() -> str:
            reason = sim.why_not_unlock(crop.id)
            cost = "" if crop.id in sim.unlocked else f", unlocks for {crop.unlock_cost}"
            return (reason or "Unlock this seed") + f"\nSells for {crop.sell_price} gold{cost}"

        return Row(20, [Icon((3, 2), (16, 16), self.art.items[crop.id]),
                        Label((23, 6), crop.name),
                        Button((self.list.view.width - 77, 3), (74, 14), price,
                               lambda: sim.unlock_crop(crop.id),
                               lambda: not sim.why_not_unlock(crop.id))], tip=tip)
