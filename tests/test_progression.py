import json

import pytest

from game.core.progression import COUNTERS, Achievement, Progression, load_achievements
from game.core.sim import Simulation
from game.render.camera import Camera
from game.render.renderer import Renderer
from game.render.world_view import REVEAL_SECONDS, WorldView, load_item_sprites
from game.ui.root import GameUi
from tools import balance_report


def goals(*pairs):
    return {str(i): Achievement(str(i), "Name", "Text", counter, goal)
            for i, (counter, goal) in enumerate(pairs)}


def test_achievement_is_reached_once_and_stays():
    p = Progression(goals(("harvested", 3), ("harvested", 5), ("land_bought", 1)))
    p.add("harvested", 2)
    assert p.done == [] and p.progress(p.achievements["0"]) == 2
    p.add("harvested")
    p.add("harvested")
    assert p.done == ["0"] and p.progress(p.achievements["0"]) == 3
    p.set("harvested", 0)
    assert p.done == ["0"] and p.progress(p.achievements["0"]) == 3
    p.add("harvested", 100)
    assert p.done == ["0", "1"]


def test_unknown_counters_are_rejected(tmp_path):
    with pytest.raises(KeyError):
        Progression({}).add("typo")
    path = tmp_path / "a.json"
    path.write_text(json.dumps({"x": {"name": "", "text": "", "counter": "typo", "goal": 1}}))
    with pytest.raises(ValueError, match="x"):
        load_achievements(path)


def test_every_counter_has_a_goal_and_moves_in_a_real_game():
    assert {a.counter for a in load_achievements().values()} == set(COUNTERS)
    sim = Simulation()
    sim.economy.gold = 10_000
    sim.unlock_crop("wheat")
    sim.buy_land(16, 18)
    sim.build("lantern", 22, 22)
    sim.build("crate", 21, 22)                  # not a decoration
    sim.build("beehive", 17, 22)
    for i in range(6):
        sim.world.set_plot(17 + i, 19, "carrot")
    for _ in range(20 * 60 * 6):
        sim.tick()
    c = sim.progress.counters
    assert (c["crops_unlocked"], c["land_bought"], c["decorations_placed"], c["fellas_owned"]) \
        == (2, 1, 1, 2)
    assert c["harvested"] == sum(sim.harvested.values()) > 0
    assert c["gold_earned"] == sim.economy.earned > 0 and c["weeds_pulled"] > 0
    assert c["products_made"] > 0
    assert {"first_harvest", "land_1", "decor_1"} <= set(sim.progress.done)


def test_goal_toast_and_menu():
    sim = Simulation()
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    ui.open("Goals")
    menu = ui.menus["Goals"]
    first = menu.list.rows[0].children[0].text
    assert first == "First Bite"
    sim.progress.add("harvested")
    ui.update(0.1)
    assert ui.hud.toasts[-1][0] == "Goal reached: First Bite"
    assert menu.list.rows[-1].children[0].text == first     # done goals move to the end
    ui.update(0.1)
    assert len(ui.hud.toasts) == 1


def test_new_land_is_revealed_once():
    sim = Simulation()
    sim.economy.gold = 1000
    view, renderer = WorldView(sim.world), Renderer(Camera(320, 320))
    view.update(0.1)
    assert not view.reveals                     # the starting farm does not animate
    sim.buy_land(16, 18)
    view.update(0.1)
    index = 18 * 40 + 16
    assert list(view.reveals) == [index]
    for _ in range(50):
        view.queue(renderer)
        renderer.queue.clear()
        view.update(REVEAL_SECONDS / 45)
    assert not view.reveals


def test_better_crops_earn_more_and_robot_makes_progress():
    rates = [balance_report.income(c, 2, 16, minutes=8) for c in ("carrot", "tomato", "pumpkin")]
    assert 0 < rates[0] < rates[1] < rates[2]
    robot = balance_report.play(15, echo=lambda text: None)
    assert {"wheat", "tomato"} <= robot.sim.unlocked
    assert robot.sim.economy.gold >= 0
