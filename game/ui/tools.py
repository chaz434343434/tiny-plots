"""What a click on the world does: plant, clear, build, move, demolish or buy land."""

from collections.abc import Callable
from enum import Enum

from game.core.sim import Simulation
from game.core.tile import Tile


class Tool(Enum):
    NONE = "none"
    SEED = "seed"
    CLEAR = "clear"
    BUILD = "build"
    MOVE = "move"
    DEMOLISH = "demolish"
    LAND = "land"


DRAGGABLE = {Tool.SEED, Tool.CLEAR, Tool.LAND}


class WorldTools:
    def __init__(self, sim: Simulation, say: Callable[[str], None]):
        self.sim, self.say = sim, say
        self.tool = Tool.NONE
        self.choice = ""                       # crop id for SEED, building type for BUILD
        self.replant = True
        self.moving: str | None = None         # building picked up with MOVE

    def pick(self, tool: Tool, choice: str = "") -> None:
        """Hold a tool. Picking the one already held puts it away."""
        if (tool, choice) == (self.tool, self.choice):
            tool, choice = Tool.NONE, ""
        self.tool, self.choice, self.moving = tool, choice, None

    def cancel(self) -> bool:
        """Put down what is held, one step at a time. False if nothing was held."""
        if self.moving:
            self.moving = None
            return True
        held = self.tool is not Tool.NONE
        self.tool, self.choice = Tool.NONE, ""
        return held

    @property
    def status(self) -> str:
        world = self.sim.world
        if self.tool is Tool.SEED:
            crop = world.crops[self.choice]
            return f"Planting {crop.name}, {crop.seed_cost} gold a seed"
        if self.tool is Tool.BUILD:
            kind = world.building_types[self.choice]
            return f"Placing {kind.name}, {kind.cost} gold"
        if self.tool is Tool.MOVE:
            if self.moving:
                return f"Moving {world.buildings[self.moving].type.name}: click a new spot"
            return "Move: click a building"
        return {Tool.NONE: "", Tool.CLEAR: "Clearing plots",
                Tool.DEMOLISH: "Demolish: click a building",
                Tool.LAND: f"Buying land, {self.sim.land_price} gold a tile"}[self.tool]

    def why_not(self, tile: Tile) -> str:
        """Why a click here would fail, or "" if it would work."""
        sim, x, y = self.sim, tile.x, tile.y
        building = sim.world.building_at(x, y)
        if self.tool is Tool.SEED:
            if not tile.owned:
                return "Buy this land first"
            return "" if tile.occupant is None else "Something is built here"
        if self.tool is Tool.CLEAR:
            return "" if tile.planned else "No plot here"
        if self.tool is Tool.BUILD:
            return sim.why_not_build(self.choice, x, y)
        if self.tool is Tool.MOVE:
            if self.moving:
                kind = sim.world.buildings[self.moving].type
                return sim.why_not_build(kind.id, x, y, moving=self.moving)
            return "" if building else "No building here"
        if self.tool is Tool.DEMOLISH:
            return sim.why_not_demolish(building.id) if building else "No building here"
        if self.tool is Tool.LAND:
            return sim.why_not_buy_land(x, y)
        return ""

    def use(self, tile: Tile, dragging: bool = False) -> bool:
        """Apply the held tool. While dragging, failures stay quiet."""
        if self.tool is Tool.NONE or (dragging and self.tool not in DRAGGABLE):
            return False
        reason = self.why_not(tile)
        if reason:
            if not dragging:
                self.say(reason)
            return False
        sim, x, y = self.sim, tile.x, tile.y
        if self.tool is Tool.SEED:
            sim.world.set_plot(x, y, self.choice, self.replant)
            sim.progress.add("plots_marked")
        elif self.tool is Tool.CLEAR:
            sim.world.clear_plot(x, y)
        elif self.tool is Tool.BUILD:
            sim.build(self.choice, x, y)
        elif self.tool is Tool.LAND:
            sim.buy_land(x, y)
        elif self.tool is Tool.DEMOLISH:
            building = sim.world.building_at(x, y)
            self.say(f"+{sim.refund(building.id)} gold back")
            sim.demolish(building.id)
        elif self.moving:
            sim.move_building(self.moving, x, y)
            self.moving = None
        else:
            self.moving = sim.world.building_at(x, y).id
        return True

    @property
    def ghost(self) -> str | None:
        """Type of the building to preview under the mouse, if any."""
        if self.tool is Tool.BUILD:
            return self.choice
        if self.moving:
            return self.sim.world.buildings[self.moving].type.id
        return None
