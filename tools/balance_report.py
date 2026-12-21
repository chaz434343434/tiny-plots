"""Prints how the numbers in data/ play out: python tools/balance_report.py [--minutes 60]

1. Gold per minute for each crop, for several fella counts, after seed costs.
2. What land costs as the farm grows.
3. What each production recipe adds per minute.
4. A simple robot player's first hour, to see whether progress feels smooth.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game.core.clock import TICK_RATE
from game.core.sim import Simulation
from game.core.world import World

MINUTE = 60 * TICK_RATE
PLOTS_PER_FELLA = 8


def run(sim: Simulation, minutes: float) -> None:
    for _ in range(round(minutes * MINUTE)):
        sim.tick()


def free_cells(sim: Simulation) -> list[tuple[int, int]]:
    """Owned tiles without a plot or building, nearest to the crate first."""
    crate = sim.world.storages()[0]
    cells = [(t.x, t.y) for t in sim.world.tiles
             if t.owned and t.occupant is None and t.planned is None]
    return sorted(cells, key=lambda c: (abs(c[0] - crate.x) + abs(c[1] - crate.y), c))


def income(crop_id: str, fellas: int, plots: int, minutes: float = 15) -> float:
    """Average gold per minute after seeds, once the farm is running."""
    sim = Simulation(World(start_size=12))
    while len(sim.fellas) < fellas:
        sim.add_fella("Extra", sim.fellas[0].cell, sim.rules.starters[len(sim.fellas) % 2][1])
    sim.economy.gold = 10**6
    for cell in free_cells(sim)[:plots]:
        sim.world.set_plot(*cell, crop_id)
    run(sim, sim.world.crops[crop_id].grow_seconds / 60 * 2)
    items = sim.economy.items
    before = sum(n * items[i].price for i, n in sim.harvested.items()) - sim.economy.spent
    run(sim, minutes)
    after = sum(n * items[i].price for i, n in sim.harvested.items()) - sim.economy.spent
    return (after - before) / minutes


def print_income(fella_counts=(1, 2, 4, 8)) -> None:
    crops = Simulation().world.crops
    print(f"Gold per minute after seeds, {PLOTS_PER_FELLA} plots per fella")
    print(f"{'crop':<10}{'per plot max':>13}" + "".join(f"{f'{n} fellas':>11}" for n in fella_counts))
    for crop in crops.values():
        best = (crop.sell_price - crop.seed_cost) * 60 / crop.grow_seconds
        cells = "".join(f"{income(crop.id, n, n * PLOTS_PER_FELLA):>11.1f}" for n in fella_counts)
        print(f"{crop.name:<10}{best:>13.2f}{cells}")


def print_land() -> None:
    sim = Simulation()
    start = sim.world.owned_count
    print("\nPrice of the next land tile")
    for bought in (0, 10, 25, 50, 75, 100, 150):
        price = sim.land_base * sim.land_growth ** (start + bought)
        print(f"  after buying {bought:>3}: {price:>8.0f} gold")


def print_recipes() -> None:
    sim = Simulation()
    items = sim.economy.items
    print("\nProduction, running nonstop")
    print(f"{'building':<16}{'makes':<12}{'cost':>5}{'gold/min added':>16}{'payback min':>13}")
    for kind in sim.world.building_types.values():
        for data in kind.recipes:
            item = items[next(iter(data["out"]))]
            if item.price:
                gain = (item.price - sum(items[i].price * n for i, n in data["in"].items())) \
                    * 60 / data["seconds"]
                print(f"{kind.name:<16}{item.name:<12}{kind.cost:>5}{gain:>16.1f}"
                      f"{kind.cost / gain:>13.0f}")


# What the robot builds, in order, once the crop it needs is unlocked.
BUILD_ORDER = (("workshop", "tomato"), ("mill", "wheat"), ("cottage", "tomato"),
               ("jam_press", "berry"), ("sprinkler", "wheat"), ("beehive", "berry"),
               ("cellar", "berry"), ("cottage", "berry"), ("tree_tap", "pumpkin"),
               ("jam_press", "pumpkin"), ("cottage", "pumpkin"), ("beehive", "pumpkin"))
PLOTS_PER_INPUT = 4


class Robot:
    """Plays sensibly but not cleverly: unlock when possible, then expand."""

    def __init__(self, sim: Simulation):
        self.sim = sim
        self.log: list[tuple[float, str]] = []
        self.to_build = list(BUILD_ORDER)
        self.fellas = len(sim.fellas)

    def note(self, text: str) -> None:
        self.log.append((self.sim.ticks / MINUTE, text))

    def next_crop(self):
        """The cheapest locked crop, if any."""
        crops = self.sim.world.crops.values()
        return min((c for c in crops if c.id not in self.sim.unlocked),
                   key=lambda c: c.unlock_cost, default=None)

    def wanted_crop(self) -> str:
        """What the next unlock still asks for, else the most valuable seed."""
        target = self.next_crop()
        missing = target and self.sim.missing_harvests(target.id)
        if missing and missing[0] in self.sim.unlocked:
            return missing[0]
        return max(self.sim.unlocked, key=lambda c: self.sim.world.crops[c].sell_price)

    def crop_mix(self) -> list[str]:
        """Crops the buildings need, a few plots each."""
        needed = [i for p in self.sim.production.values() if p.recipe
                  for i in p.recipe.inputs if i in self.sim.unlocked]
        return [crop for crop in needed for _ in range(PLOTS_PER_INPUT)]

    def craft(self) -> None:
        sim = self.sim
        if len(sim.fellas) > self.fellas:
            self.fellas = len(sim.fellas)
            self.note(f"{sim.fellas[-1].type.name.lower()} (fella {self.fellas})")
        for building_id, p in sim.production.items():
            if p.running and p.running.fella or p.recipe and p.recipe.fella:
                continue
            for index, recipe in enumerate(p.recipes):
                crops = set(recipe.inputs) & set(sim.world.crops)
                if recipe.fella and crops <= sim.unlocked and sim.choose_recipe(building_id, index):
                    break

    def build_next(self) -> bool:
        """Build when affordable. Returns whether it is worth saving for."""
        sim = self.sim
        if not self.to_build or self.to_build[0][1] not in sim.unlocked:
            return False
        type_id = self.to_build[0][0]
        for cell in reversed(free_cells(sim)):
            if not sim.why_not_build(type_id, *cell):
                sim.build(type_id, *cell)
                self.to_build.pop(0)
                self.note(f"built {type_id}")
                return False
        return True

    def act(self) -> None:
        sim, world = self.sim, self.sim.world
        self.craft()
        building = self.build_next()
        target = self.next_crop()
        if target and sim.unlock_crop(target.id):
            self.note(f"unlocked {target.name}")
        crop = self.wanted_crop()
        mix = self.crop_mix()
        for i, (x, y) in enumerate(list(world.plots)):
            wanted = mix[i] if i < len(mix) else crop
            if world.get(x, y).planned != wanted:
                world.set_plot(x, y, wanted)
        limit = PLOTS_PER_FELLA * len(sim.fellas)
        # Leave the farthest tiles free for the next building.
        for cell in free_cells(sim)[:-4][:max(0, limit - len(world.plots))]:
            world.set_plot(*cell, crop)
        # Keep saving for the next crop, but let spare gold go into land.
        saving = target.unlock_cost if target and not sim.missing_harvests(target.id) else 0
        if building:
            saving = max(saving, world.building_types[self.to_build[0][0]].cost)
        if sim.economy.gold >= saving + 3 * sim.land_price:
            spots = [t for t in world.tiles if not t.owned and world.touches_owned(t.x, t.y)]
            middle = (world.width - 1) / 2, (world.height - 1) / 2
            spot = min(spots, key=lambda t: max(abs(t.x - middle[0]), abs(t.y - middle[1])),
                       default=None)
            if spot:
                sim.buy_land(spot.x, spot.y)


def play(minutes: int = 60, sim: Simulation | None = None, echo=print) -> Robot:
    robot = Robot(sim or Simulation())
    sim = robot.sim
    echo(f"\nRobot player, {len(sim.fellas)} fellas")
    echo(f"{'minute':>6}{'gold':>7}{'earned/min':>12}{'plots':>7}{'land':>6}{'fellas':>8}{'goals':>7}  events")
    earned = shown = 0
    for second in range(minutes * 60):
        if second % 5 == 0:
            robot.act()
        run(sim, 1 / 60)
        if (second + 1) % 300 == 0:
            rate = (sim.economy.earned - earned) / 5
            earned = sim.economy.earned
            events = ", ".join(f"{text} at {when:.0f}" for when, text in robot.log[shown:])
            shown = len(robot.log)
            echo(f"{(second + 1) // 60:>6}{sim.economy.gold:>7}{rate:>12.1f}{len(sim.world.plots):>7}"
                 f"{sim.world.owned_count:>6}{len(sim.fellas):>8}{len(sim.progress.done):>7}  {events}")
    return robot


def main() -> None:
    parser = argparse.ArgumentParser(description="Tiny Plots balance report")
    parser.add_argument("--minutes", type=int, default=60, help="how long the robot plays")
    args = parser.parse_args()
    print_income()
    print_land()
    print_recipes()
    play(args.minutes)


if __name__ == "__main__":
    main()
