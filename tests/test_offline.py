import pytest

from game.core.offline import catch_up
from game.core.save import dump, restore
from game.core.sim import Simulation
from game.core.tasks import TaskType
from tools import balance_report


def farm(plots, crop="carrot", gold=5000):
    sim = Simulation()
    sim.economy.gold = gold
    for cell in balance_report.free_cells(sim)[:plots]:
        sim.world.set_plot(*cell, crop)
    for _ in range(20 * 60):
        sim.tick()
    return sim


def test_short_breaks_change_nothing():
    sim = farm(6)
    before = dump(sim)
    assert catch_up(sim, 30) is None and catch_up(sim, -500) is None
    assert dump(sim) == before


@pytest.mark.parametrize("make", [
    lambda: farm(8), lambda: farm(20), lambda: farm(12, "tomato"),
    lambda: balance_report.play(45, echo=lambda text: None).sim],
    ids=["small", "too much work", "tomato", "grown farm"])
def test_offline_earns_about_as_much_as_playing(make):
    sim = make()
    data, minutes = dump(sim), 15
    played, away = restore(data), restore(data)
    for _ in range(minutes * 60 * 20):
        played.tick()
    catch_up(away, minutes * 60)
    def gained(s):
        return s.economy.earned - sim.economy.earned
    assert 0.75 < gained(away) / gained(played) < 1.2


def test_capped_at_eight_hours_and_summary_adds_up():
    data = dump(farm(12))
    day, week = restore(data), restore(data)
    a, b = catch_up(day, 8 * 3600), catch_up(week, 7 * 86400)
    assert dump(day) == dump(week) and (a.counted, b.counted) == (28800, 28800)
    assert b.seconds == 7 * 86400
    assert a.gold == day.economy.gold - data["economy"]["gold"] > 0
    assert a.items["carrot"] == day.harvested["carrot"] - data["harvested"].get("carrot", 0) > 500
    assert "Green Thumb" in a.goals
    money = day.economy
    assert money.gold == 5000 + money.earned - money.spent       # starting gold was overwritten
    assert day.progress.counters["harvested"] == pytest.approx(sum(day.harvested.values()), abs=1)


def test_the_farm_runs_on_normally_afterwards():
    sim = farm(12)
    sim.economy.auto_sell = False
    catch_up(sim, 3600)
    before = sum(sim.harvested.values())
    for _ in range(20 * 120):
        sim.tick()
    assert sum(sim.harvested.values()) > before
    assert all(tile.crop.progress <= tile.crop.type.grow_ticks + 1
               for tile in sim.world.planted.values())


def test_disabled_jobs_stop_the_work():
    sim = farm(8)
    for fella in sim.fellas:
        fella.enabled -= {TaskType.WATER}
    before = sum(sim.harvested.values())
    catch_up(sim, 4 * 3600)
    assert sum(sim.harvested.values()) == before


def test_no_replant_means_one_harvest():
    sim = Simulation()
    for cell in balance_report.free_cells(sim)[:5]:
        sim.world.set_plot(*cell, "carrot", replant=False)
    catch_up(sim, 3600)
    assert sim.harvested["carrot"] == 5 and not sim.world.plots


def test_running_out_of_money_does_not_go_negative():
    sim = farm(12, "berry", gold=0)
    sim.economy.auto_sell = False
    catch_up(sim, 3600)
    assert sim.economy.gold >= 0


def test_buildings_work_too():
    sim = Simulation()
    sim.economy.gold = 5000
    sim.economy.auto_sell = False
    for kind, x in (("beehive", 17), ("mill", 18), ("workshop", 19)):
        assert sim.build(kind, x, 22)
    sim.economy.storage.add("wheat", 100)
    sim.economy.storage.add("carrot", 100)
    sim.economy.storage.add("fella_part", 1)
    workshop = list(sim.production)[-1]
    assert sim.choose_recipe(workshop, 1)
    summary = catch_up(sim, 3600)
    assert summary.items["honey"] > 30 and summary.items["flour"] > 5
    assert summary.fellas == ["Bean"] and len(sim.fellas) == 3
    storage = sim.economy.storage
    parts = sum(p.stored["fella_part"] for p in sim.production.values())
    assert parts == 6 and storage["fella_part"] == 0              # stops at the limit, kept inside
    assert 100 == storage["wheat"] + 3 * storage["flour"] + 4 * summary.items["fella_part"]
