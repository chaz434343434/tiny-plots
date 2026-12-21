"""Pick what to grow."""

from collections.abc import Callable

from game.core.sim import Simulation
from game.render.palette import INK, WOOD
from game.ui.art import UiArt
from game.ui.tools import Tool, WorldTools
from game.ui.widgets import Button, Checkbox, Icon, Label, Panel, Row, ScrollList


class SeedMenu(Panel):
    def __init__(self, offset, size, sim: Simulation, tools: WorldTools, art: UiArt,
                 open_shop: Callable[[], object], on_close):
        super().__init__(offset, size, "Seeds", on_close)
        self.sim, self.tools, self.art, self.open_shop = sim, tools, art, open_shop
        width, height = size
        inner = width - 2 * self.PAD
        self.list = ScrollList((self.PAD, 53), (inner, height - 60))
        self.set_children([
            Checkbox((self.PAD, 22), "Replant after harvest", lambda: tools.replant, self._replant,
                     inner, tip="Off: new plots turn back to\ngrass after one harvest"),
            Button((self.PAD, 36), (inner, 14), "Clear plots", lambda: tools.pick(Tool.CLEAR),
                   active=lambda: tools.tool is Tool.CLEAR,
                   tip="Turn plots back into grass.\nWhatever grows there is lost."),
            self.list])
        self.list.set_rows([self._row(crop) for crop in sim.world.crops.values()])

    def _replant(self) -> None:
        self.tools.replant = not self.tools.replant

    def _row(self, crop) -> Row:
        def locked() -> bool:
            return crop.id not in self.sim.unlocked

        def click() -> None:
            if locked():
                self.open_shop()
            else:
                self.tools.pick(Tool.SEED, crop.id)

        def tip() -> str:
            text = (f"Grows in {crop.grow_seconds:g} s, {crop.water_needed} waterings\n"
                    f"Seed {crop.seed_cost} gold, sells for {crop.sell_price}")
            return text + ("\nLocked: click to open the shop" if locked() else "")

        return Row(20, [Icon((3, 2), (16, 16), self.art.items[crop.id]),
                        Label((23, 6), crop.name, lambda: WOOD[2] if locked() else INK),
                        Label((0, 6), lambda: "Locked" if locked() else f"{crop.seed_cost} gold",
                              WOOD[1], right=self.list.view.width - 5)],
                   click, lambda: (self.tools.tool, self.tools.choice) == (Tool.SEED, crop.id), tip)
