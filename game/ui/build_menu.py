"""Place, move, rotate and demolish buildings and decorations."""

from game.core.sim import Simulation
from game.render.palette import CLAY, WOOD
from game.ui.art import UiArt
from game.ui.tools import Tool, WorldTools
from game.ui.widgets import Button, Icon, Label, Panel, Row, ScrollList

ROW_HEIGHT = 44


def decoration_text(kind, sim: Simulation) -> str:
    lines = [kind.text, f"Cozy: +{kind.cozy}% on all prices", f"(the first {sim.cozy_repeats} count)"]
    return "\n".join(line for line in lines if line)


def building_row(kind, sim: Simulation, tools: WorldTools, art: UiArt) -> Row:
    """A row that picks a building or decoration to place. Also used by the shop."""
    w, h = kind.size
    return Row(ROW_HEIGHT, [
        Icon((3, 2), (38, ROW_HEIGHT - 4), art.buildings[kind.id]),
        Label((46, 13), kind.name),
        Label((46, 25), f"{kind.cost} gold",
              lambda: WOOD[1] if kind.cost <= sim.economy.gold else CLAY[0])],
        lambda: tools.pick(Tool.BUILD, kind.id),
        lambda: (tools.tool, tools.choice) == (Tool.BUILD, kind.id),
        f"{w}x{h} tiles\n" + (decoration_text(kind, sim) if kind.decoration else kind.text))


class BuildMenu(Panel):
    def __init__(self, offset, size, sim: Simulation, tools: WorldTools, art: UiArt, on_close):
        super().__init__(offset, size, "Build", on_close)
        width, height = size
        inner = width - 2 * self.PAD
        third = (inner - 4) // 3
        self.list = ScrollList((self.PAD, 40), (inner, height - 47))
        self.set_children([
            Button((self.PAD, 22), (third, 14), "Move", lambda: tools.pick(Tool.MOVE),
                   active=lambda: tools.tool is Tool.MOVE, tip="Moving is free"),
            Button((self.PAD + third + 2, 22), (third, 14), "Rotate", lambda: tools.pick(Tool.TURN),
                   active=lambda: tools.tool is Tool.TURN,
                   tip="Turns a building. Or point\nat it and press R"),
            Button((self.PAD + inner - third, 22), (third, 14), "Demolish",
                   lambda: tools.pick(Tool.DEMOLISH), active=lambda: tools.tool is Tool.DEMOLISH,
                   tip=f"Gives back {sim.refund_share:.0%} of the price"),
            self.list])
        self.list.set_rows([building_row(kind, sim, tools, art)
                            for kind in sim.world.building_types.values()])
