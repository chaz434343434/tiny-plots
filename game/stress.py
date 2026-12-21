"""A huge farm for performance checks: python main.py --stress"""

from game.core.sim import Simulation
from game.core.world import World

FELLAS, PLOTS = 50, 1000
SPACING = 8                # one group of buildings per this many tiles


def stress_farm(fellas: int = FELLAS, plots: int = PLOTS) -> Simulation:
    """All land owned, with everything the game has, spread out evenly."""
    sim = Simulation(World(start_size=40))
    world = sim.world
    sim.economy.gold = 10**7
    sim.unlocked |= set(world.crops)
    kinds = sorted(world.building_types.values(), key=lambda kind: kind.id)
    useful = [kind.id for kind in kinds if not kind.decoration]
    pretty = [kind.id for kind in kinds if kind.decoration]
    n = 0
    for top in range(2, world.height - 3, SPACING):
        for left in range(2, world.width - 3, SPACING):
            for type_id, dx, dy in ((useful[n % len(useful)], 0, 0), ("crate", 3, 0),
                                    ("sprinkler", 0, 3), ("cottage", 3, 3),
                                    (pretty[n % len(pretty)], 5, 5),
                                    (pretty[(n + 3) % len(pretty)], 5, 1)):
                world.add_building(type_id, left + dx, top + dy)
            n += 1
    crops = list(world.crops)
    free = [tile for tile in world.tiles if tile.occupant is None]
    for i, tile in enumerate(free[:plots]):
        world.set_plot(tile.x, tile.y, crops[(tile.x // 4 + tile.y // 4) % len(crops)])
    for i, tile in enumerate(free[plots:]):
        if i % 3 == 0:
            world.add_building(pretty[i % len(pretty)], tile.x, tile.y)
    for building in list(world.buildings.values()):
        if building.type.recipes:
            sim._sync_production()
            sim.choose_recipe(building.id, 0)
    types = list(sim.fella_types)
    while len(sim.fellas) < fellas:
        i = len(sim.fellas)
        spot = free[i * 31 % plots]
        sim.add_fella(f"F{i}", (spot.x, spot.y), type_id=types[i % len(types)])
    return sim
