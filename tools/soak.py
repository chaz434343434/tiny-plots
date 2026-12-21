"""Plays 2 hours of farm time as fast as possible and looks for anything stuck or impossible.

Run: python tools/soak.py [hours]
"""

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game.core.fella import FellaState
from game.core.save import dump, restore
from game.stress import stress_farm

STUCK_SECONDS = 120        # longer in the same busy state on the same spot is a bug


def check(sim) -> None:
    stocks = [sim.economy.storage, *sim.world.piles.values(), *(f.carrying for f in sim.fellas)]
    stocks += [s for p in sim.production.values() for s in (p.inputs, p.output)]
    assert all(n >= 0 for stock in stocks for _, n in stock.items()), "negative stock"
    assert sim.economy.gold >= 0, "negative gold"
    assert all(f.carrying.total <= f.rules.carry_limit for f in sim.fellas), "too much in hand"
    held = {fella_id for _, fella_id in sim.board.claims.values()}
    assert held <= {f.id for f in sim.fellas if f.task}, "claimed job that nobody does"


def soak(hours: float) -> None:
    sim, rng, start = stress_farm(14, 220), random.Random(5), time.perf_counter()
    since: dict[int, tuple] = {}
    changes = 0
    for second in range(int(hours * 3600)):
        for _ in range(20):
            sim.tick()
        check(sim)
        for f in sim.fellas:
            busy = f.state not in (FellaState.IDLE, FellaState.RELAX)
            now = (f.state, f.task, f.x, f.y) if busy else None
            if since.get(f.id, (None,))[0] != now:
                since[f.id] = now, second
            assert now is None or second - since[f.id][1] < STUCK_SECONDS, f"{f.name} is stuck: {now}"
        if second % 20 == 0:                   # a restless player
            changes += 1
            tile, world = rng.choice(sim.world.tiles), sim.world
            building = world.building_at(tile.x, tile.y)
            if building:
                (sim.demolish(building.id) if rng.random() < 0.5 else
                 sim.move_building(building.id, rng.randrange(40), rng.randrange(40),
                                   rng.choice((None, 0, 1, 2, 3))))
            elif tile.planned:
                world.clear_plot(tile.x, tile.y)
            elif rng.random() < 0.5:
                sim.build(rng.choice(list(world.building_types)), tile.x, tile.y)
            else:
                world.set_plot(tile.x, tile.y, rng.choice(list(world.crops)))
            rng.choice(sim.fellas).toggle(rng.choice(list(sim.fellas[0].priority)))
        if second % 1800 == 1799:
            sim = restore(dump(sim))
            since.clear()
    print(f"{hours:g} hours in {time.perf_counter() - start:.0f} s: "
          f"{sim.progress.counters['harvested']} harvests, "
          f"{sim.progress.counters['products_made']} products, {len(sim.fellas)} fellas, "
          f"{changes} changes, nothing stuck")


if __name__ == "__main__":
    soak(float(sys.argv[1]) if len(sys.argv) > 1 else 2)
