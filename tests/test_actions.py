import pytest

from game.core.sim import Simulation
from game.core.tasks import TaskType


@pytest.fixture
def sim():
    sim = Simulation()
    sim.economy.gold = 1000
    return sim


def test_unlocking_crops(sim):
    assert sim.unlocked == {"carrot"}
    cost = sim.world.crops["wheat"].unlock_cost
    assert sim.unlock_crop("wheat") and sim.economy.gold == 1000 - cost
    assert not sim.unlock_crop("wheat") and sim.economy.gold == 1000 - cost
    sim.harvested["carrot"] = need = sim.world.crops["tomato"].unlock_requires["carrot"]
    sim.economy.gold = 3
    assert "Costs" in sim.why_not_unlock("tomato") and not sim.unlock_crop("tomato")
    sim.economy.gold = 1000
    sim.harvested["carrot"] = need - 1
    assert sim.missing_harvests("tomato") == ("carrot", need - 1, need)
    assert "First harvest" in sim.why_not_unlock("tomato") and not sim.unlock_crop("tomato")
    sim.harvested["carrot"] = need
    assert sim.unlock_crop("tomato")


def test_buying_land(sim):
    assert sim.why_not_buy_land(18, 18) == "You own this"
    assert "touch" in sim.why_not_buy_land(10, 10)
    assert sim.why_not_buy_land(-1, 0)
    version = sim.world.walk_version
    price = sim.land_price
    assert price == round(sim.land_base * sim.land_growth ** 36)
    assert sim.buy_land(16, 18) and sim.world.is_walkable(16, 18)
    assert sim.economy.gold == 1000 - price and sim.world.walk_version > version
    assert sim.buy_land(15, 18)                         # now touches the new tile
    sim.economy.gold = 0
    assert not sim.buy_land(14, 18)


def test_building_costs_gold_and_avoids_fellas(sim):
    fella = sim.fellas[0]
    assert "in the way" in sim.why_not_build("crate", *fella.cell)
    assert sim.build("crate", 17, 21) and sim.economy.gold == 980
    assert not sim.build("crate", 17, 21)
    sim.world.set_plot(18, 21, "carrot")
    assert sim.why_not_build("crate", 18, 21)           # plots are not built over


def test_moving_is_free_and_may_overlap_itself(sim):
    stall = next(b for b in sim.world.buildings.values() if b.type.sells)
    assert sim.move_building(stall.id, stall.x + 1, stall.y)
    moved = sim.world.buildings[stall.id]
    assert moved.x == stall.x + 1 and sim.economy.gold == 1000
    assert sim.world.building_at(stall.x, stall.y) is None
    assert all(sim.world.building_at(*cell) is moved for cell in moved.cells)
    assert not sim.move_building(stall.id, 0, 0)
    assert sim.world.buildings[stall.id] is moved


def test_demolishing_refunds_but_keeps_the_last_crate_and_stall(sim):
    for building in list(sim.world.buildings.values()):
        assert "at least one" in sim.why_not_demolish(building.id)
        assert not sim.demolish(building.id)
    sim.build("crate", 17, 21)
    extra = sim.world.building_at(17, 21)
    assert sim.demolish(extra.id) and sim.economy.gold == 1000 - 20 + 10


def test_planting_charges_for_seeds(sim):
    sim.world.set_plot(18, 20, "pumpkin")
    while not sim.world.planted:
        sim.tick()
    assert sim.economy.gold == 1000 - sim.world.crops["pumpkin"].seed_cost


def test_no_gold_still_plants_carrots_but_nothing_else():
    sim = Simulation()
    sim.economy.gold = 0
    sim.world.set_plot(18, 20, "carrot")
    sim.world.set_plot(20, 20, "wheat")
    for _ in range(600):
        sim.tick()
    assert sim.world.get(18, 20).crop and not sim.world.get(20, 20).crop
    assert sim.economy.gold == 0


def test_gold_never_goes_negative_with_many_planters():
    sim = Simulation()
    sim.economy.gold = 5
    for i in range(6):
        sim.world.set_plot(17 + i, 21, "wheat")
        sim.add_fella(str(i), (17 + i, 20))
    for _ in range(300):
        sim.tick()
        assert sim.economy.gold >= 0
    assert len(sim.world.planted) == 2


def test_plot_without_replant_turns_back_to_grass(sim):
    sim.world.set_plot(18, 20, "carrot", replant=False)
    sim.world.plant(18, 20, "carrot")
    assert not sim.world.get(18, 20).replant
    sim.world.harvest(18, 20, force=True)
    assert sim.world.get(18, 20).ground_type == "grass" and not sim.world.plots


def test_priority_and_toggles(sim):
    fella = sim.fellas[0]
    order = list(fella.priority)
    fella.move_priority(order[0], -1)
    assert fella.priority == order
    fella.move_priority(order[0], 1)
    assert fella.priority[:2] == [order[1], order[0]]
    fella.toggle(TaskType.WATER)
    assert TaskType.WATER not in fella.enabled
    fella.toggle(TaskType.WATER)
    assert TaskType.WATER in fella.enabled
    assert fella.xp_for_next(TaskType.WATER) == 5
    fella.xp[TaskType.WATER] = 5
    assert fella.xp_for_next(TaskType.WATER) == 15
