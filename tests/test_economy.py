from collections import Counter

import pytest

from game.core.crop import load_crops
from game.core.economy import Economy, Inventory, load_items
from game.core.fella import FellaState
from game.core.sim import Simulation
from game.core.tasks import TaskType
from game.core.world import World


def economy(gold=0):
    return Economy(load_items(load_crops()), gold)


def test_inventory_math():
    box = Inventory()
    box.add("carrot", 5)
    box.add("wheat")
    assert (box["carrot"], box["wheat"], box["jam"], box.total) == (5, 1, 0, 6)
    assert box.take("carrot", 2) == 2 and box["carrot"] == 3
    assert box.take("carrot", 99) == 3 and box["carrot"] == 0      # never negative
    assert box.take("jam") == 0
    assert box.items() == [("wheat", 1)]
    for bad in (box.add, box.take):
        with pytest.raises(ValueError):
            bad("wheat", -1)


def test_moving_between_inventories_keeps_every_item():
    a, b = Inventory(), Inventory()
    a.add("carrot", 3)
    a.add("wheat", 3)
    assert a.move_to(b, 4) == 4
    assert (a.total, b.total) == (2, 4)
    assert a.move_to(b) == 2
    assert sorted(b.items()) == [("carrot", 3), ("wheat", 3)]
    assert a.move_to(b, 0) == 0


def test_prices_of_crops_come_from_crops_json():
    crops = load_crops()
    items = load_items(crops)
    for crop in crops.values():
        assert (items[crop.id].price, items[crop.id].name) == (crop.sell_price, crop.name)
    assert items["jam"].price > 3 * items["berry"].price           # processing pays


def test_selling():
    shop = economy(gold=10)
    shop.storage.add("carrot", 5)
    shop.storage.add("wheat", 2)
    assert shop.sell("carrot", 2) == 6
    assert (shop.gold, shop.earned, shop.storage["carrot"]) == (16, 6, 3)
    assert shop.sell("jam") == 0 and shop.gold == 16
    assert shop.sell_all() == 3 * 3 + 2 * 5
    assert shop.storage.total == 0 and shop.sold == {"carrot": 5, "wheat": 2, "jam": 0}


def test_stall_sells_on_its_timer_from_the_biggest_pile():
    sim = Simulation()
    sim.fellas.clear()
    sim.economy.storage.add("carrot", 9)
    sim.economy.storage.add("wheat", 2)
    start = sim.economy.gold
    for _ in range(199):
        sim.tick()
    assert sim.economy.gold == start
    sim.tick()                                                     # 10 seconds are up
    assert sim.economy.sold == {"carrot": 5} and sim.economy.gold == start + 15
    sim.economy.auto_sell = False
    for _ in range(1000):
        sim.tick()
    assert sim.economy.gold == start + 15


def test_sell_all_needs_a_stall():
    sim = Simulation(starter_buildings=False)
    sim.economy.storage.add("carrot", 2)
    assert sim.sell_all() == 0
    sim.world.add_building("market_stall", 17, 17)
    assert sim.sell_all() == 6


def test_buildings_take_their_whole_footprint():
    world = World()
    stall = world.add_building("market_stall", 17, 17)
    assert world.building_at(17, 17) is world.building_at(18, 17) is stall
    assert world.add_building("crate", 18, 17) is None
    assert world.add_building("market_stall", 22, 17) is None      # sticks out of owned land
    assert set(world.access_cells(stall)) == {(19, 17), (17, 18), (18, 18)}
    world.remove_building(stall.id)
    assert world.is_walkable(18, 17) and not world.buildings


def farm(*cells, crate=(22, 17), **kwargs):
    """One fella and ripe carrots on the given cells."""
    sim = Simulation(starter_buildings=False)
    sim.fellas.clear()
    fella = sim.add_fella("Test", (17, 17), **kwargs)
    if crate:
        sim.world.add_building("crate", *crate)
    for cell in cells:
        sim.world.plant(*cell, "carrot")
        sim.world.get(*cell).crop.progress = 10**6
    return sim, fella


def run_until(sim, condition, limit=3000):
    for _ in range(limit):
        if condition():
            return
        sim.tick()
    pytest.fail("condition never became true")


def test_harvest_goes_to_hands_then_storage():
    sim, fella = farm((18, 18))
    run_until(sim, lambda: fella.carrying.total)
    assert sim.economy.storage.total == 0
    run_until(sim, lambda: sim.economy.storage["carrot"] == 1)
    assert fella.carrying.total == 0 and fella.xp[TaskType.CARRY] == 1


def test_fella_fills_up_before_delivering_but_not_past_the_limit():
    sim, fella = farm(*[(17 + i, 19) for i in range(6)])
    most = 0

    def delivered():
        nonlocal most
        most = max(most, fella.carrying.total)
        return sim.economy.storage.total

    run_until(sim, delivered)
    assert most == sim.economy.storage.total == fella.rules.carry_limit == 4


def test_non_carrier_leaves_a_pile_and_a_carrier_fetches_it():
    no_carry = (TaskType.HARVEST,)
    sim, fella = farm((20, 20), priority=no_carry)
    run_until(sim, lambda: sim.world.piles)
    assert sim.world.piles[20, 20]["carrot"] == 1 and fella.carrying.total == 0
    assert not sim.world.can_place(20, 20)                         # no building on top
    sim.add_fella("Carrier", (17, 17), (TaskType.CARRY,))
    run_until(sim, lambda: sim.economy.storage["carrot"] == 1)
    assert not sim.world.piles and not sim.board.claims


def test_big_pile_takes_several_trips():
    sim, _ = farm()
    goods = Inventory()
    goods.add("wheat", 9)
    sim.world.drop((18, 20), goods)
    run_until(sim, lambda: sim.economy.storage["wheat"] == 9)
    assert not sim.world.piles


@pytest.mark.parametrize("crate", [None, (22, 22)])
def test_without_reachable_storage_items_wait_on_the_ground(crate):
    sim, fella = farm((18, 18), (19, 18), crate=crate)
    if crate:
        for wall in ((21, 22), (22, 21)):
            sim.world.set_occupant(*wall, "wall")
    for _ in range(1500):
        sim.tick()
    assert sum(p.total for p in sim.world.piles.values()) >= 2
    assert fella.xp[TaskType.CARRY] == 0                           # no pick up and drop loop
    sim.world.add_building("crate", 17, 20)
    run_until(sim, lambda: sim.economy.storage.total >= 2)


def test_storage_removed_during_delivery():
    sim, fella = farm((18, 18))
    run_until(sim, lambda: fella.task and fella.task.deliver and fella.state is FellaState.WALK)
    sim.world.remove_building(next(iter(sim.world.buildings)))
    run_until(sim, lambda: sim.world.piles)
    assert fella.carrying.total == 0


def test_full_loop_makes_gold_and_loses_nothing():
    """The Phase 6 acceptance check: plant, grow, harvest, carry, sell."""
    sim = Simulation()
    crops = list(sim.world.crops)
    for i in range(12):
        assert sim.world.set_plot(17 + i % 6, 18 + i // 6 * 2, crops[i % 3])
    start = sim.economy.gold
    for tick in range(10 * 60 * 20):
        sim.tick()
        if tick % 50 == 0:
            places = [sim.economy.storage, *(f.carrying for f in sim.fellas),
                      *sim.world.piles.values()]
            everything = Counter(sim.economy.sold)
            for place in places:
                everything.update(dict(place.items()))
            assert +everything == +sim.harvested
    print(sim.economy.gold, sim.harvested)
    shop = sim.economy
    assert shop.earned == sum(n * shop.items[i].price for i, n in shop.sold.items())
    assert shop.gold == start + shop.earned - shop.spent and shop.spent > 0
    assert shop.gold > 150
