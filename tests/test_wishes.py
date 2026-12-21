"""What the player wants done with goods, and soil that sprinklers keep wet."""

import json

import pygame

from game.core.offline import catch_up
from game.core.save import dump, restore
from game.core.sim import Simulation
from game.core.tasks import TaskType
from game.render.camera import Camera
from game.render.renderer import Renderer
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import WorldView, load_item_sprites
from game.ui.root import GameUi


def run(sim, seconds):
    for _ in range(int(seconds * 20)):
        sim.tick()


def make_sim(*buildings):
    sim = Simulation()
    sim.economy.gold = 5000
    sim.economy.auto_sell = False
    ids = []
    for i, kind in enumerate(buildings):
        assert sim.build(kind, 17 + 2 * i, 21)
        ids.append(list(sim.world.buildings)[-1])
    return sim, *ids


def test_kept_goods_are_never_sold():
    sim, = make_sim()
    economy = sim.economy
    economy.storage.add("carrot", 50)
    economy.storage.add("wheat", 5)
    economy.toggle_kept("carrot")
    economy.auto_sell = True
    run(sim, 30)
    sim.sell_all()
    assert economy.storage["carrot"] == 50 and economy.storage["wheat"] == 0
    economy.toggle_kept("carrot")
    sim.sell_all()
    assert economy.storage["carrot"] == 0


def test_only_here_keeps_other_buildings_away():
    sim, shop, cellar = make_sim("workshop", "cellar")
    economy = sim.economy
    economy.next_use("carrot", shop)
    assert economy.is_kept("carrot") and "carrot" not in economy.only
    economy.next_use("carrot", shop)
    assert economy.only == {"carrot": shop}
    economy.storage.add("carrot", 40)          # but no wheat, so the workshop only fills up
    run(sim, 60)
    assert sim.production[cellar].inputs.total == 0 and not sim.production[cellar].running
    assert sim.production[shop].inputs["carrot"] == 8 and economy.storage["carrot"] == 32
    economy.next_use("carrot", cellar)         # now the cellar has them
    assert economy.only == {"carrot": cellar}
    economy.next_use("carrot", cellar)
    assert not economy.is_kept("carrot")


def test_demolishing_ends_only_here():
    sim, shop = make_sim("workshop")
    sim.economy.only["carrot"] = shop
    sim.demolish(shop)
    run(sim, 1.1)
    assert not sim.economy.only


def test_the_first_building_gets_scarce_goods():
    for favorite in (0, 1):
        sim, *ids = make_sim("mill", "mill")
        sim.production[ids[favorite]].first = True
        sim.economy.storage.add("wheat", 3)
        for _ in range(20 * 40):
            sim.tick()
            if any(sim.production[i].running for i in ids):
                break
        assert sim.production[ids[favorite]].running
        assert not sim.production[ids[1 - favorite]].inputs.total


def test_supplies_for_it_come_before_other_work():
    def first_job(first):
        sim, mill = make_sim("mill")
        del sim.fellas[1:]
        fella = sim.fellas[0]
        fella.priority = [k for k in fella.priority if k is not TaskType.FEED] + [TaskType.FEED]
        for x in range(17, 23):
            sim.world.set_plot(x, 19, "carrot")
        sim.production[mill].first = first
        sim.economy.storage.add("wheat", 3)
        while sim.fellas[0].task is None:
            sim.tick()
        return sim.fellas[0].task.type
    assert first_job(True) is TaskType.FEED and first_job(False) is not TaskType.FEED


def test_a_fella_who_does_not_supply_is_not_asked():
    sim, mill = make_sim("mill")
    sim.production[mill].first = True
    sim.economy.storage.add("wheat", 3)
    for fella in sim.fellas:
        fella.enabled.discard(TaskType.FEED)
    run(sim, 20)
    assert sim.economy.storage["wheat"] == 3


def test_wishes_also_count_while_away():
    sim, shop, cellar = make_sim("workshop", "cellar")
    sim.economy.auto_sell = True
    sim.economy.only["carrot"] = shop
    sim.economy.storage.add("carrot", 60)
    catch_up(sim, 3600)
    assert sim.economy.storage["pickles"] == 0 == sim.economy.sold["pickles"]
    assert sim.economy.sold["carrot"] == 0


def test_wishes_are_saved_and_old_saves_load():
    sim, shop = make_sim("workshop")
    sim.economy.kept.add("wheat")
    sim.economy.only["carrot"] = shop
    sim.production[shop].first = True
    data = json.loads(json.dumps(dump(sim)))
    again = restore(json.loads(json.dumps(data)))
    assert again.economy.kept == {"wheat"} and again.economy.only == {"carrot": shop}
    assert again.production[shop].first and again.board.only is again.economy.only
    del data["economy"]["kept"], data["economy"]["only"], data["production"][shop]["first"]
    old = restore(data)
    assert not old.economy.kept and not old.economy.only and not old.production[shop].first


# Screen

def test_by_mouse():
    sim, shop = make_sim("workshop")
    sim.economy.storage.add("carrot", 9)
    sim.economy.storage.add("fella_part", 2)
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    ui.update(0)
    carrots, parts = ui.hud.panel.children[-2:]
    assert ui.grab(carrots.rect.center)        # the panel can also be dragged from here
    ui.drop()
    assert "carrot" in sim.economy.kept and "not for sale" in carrots.tip_at(carrots.rect.center)
    ui.click(parts.rect.center)
    assert sim.economy.kept == {"carrot"}
    ui.click(carrots.rect.center)
    assert not sim.economy.kept
    ui.open_building(shop)
    ui.update(0)
    boxes = {}
    for widget, rect in ui.menus["Make"].hit_boxes():
        text = getattr(widget, "text", "")
        boxes.setdefault(text() if callable(text) else text, (widget, rect.center))
    ui.click(boxes["Supply this first"][1])
    assert sim.production[shop].first
    button, spot = boxes["Sell extra"]
    seen = []
    for _ in range(3):
        ui.click(spot)
        seen.append(button.text())
        assert ui.skin.font.width(button.text()) <= button.rect.width - 4
        ui.draw(pygame.Surface(INTERNAL_SIZE), spot, None)
    assert seen == ["Don't sell", "Only here", "Sell extra"]


# Sprinklers

def test_plants_next_to_a_sprinkler_start_wet():
    sim, _ = make_sim("sprinkler")
    world, near, far = sim.world, (18, 20), (21, 20)
    for cell in (near, far):
        world.set_plot(*cell, "carrot")
        world.plant(*cell, "carrot")
    assert world.get(*near).wet and not world.get(*far).wet
    sprinkler = list(world.buildings)[-1]
    world.remove_building(sprinkler)
    assert not world.sprinkled


def test_empty_soil_next_to_a_sprinkler_looks_wet():
    sim, _ = make_sim("sprinkler")
    for cell in ((18, 20), (21, 20)):
        sim.world.set_plot(*cell, "carrot")
    view = WorldView(sim.world)
    view.queue(Renderer(Camera(320, 320, zoom=2)))
    looks = {(p.tile.x, p.tile.y): p.ground for p in view.scene.plots}
    assert looks[18, 20] is view.soil[1] and looks[21, 20] is view.soil[0]


def test_only_the_next_batch_is_kept_back():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 5)
    sim.scan()
    sim.sell_all()
    assert sim.economy.storage["wheat"] == 3                  # what the mill misses
    sim.production[mill].inputs.add("wheat", 3)               # loaded: nothing is missing
    sim.scan()
    sim.sell_all()
    assert sim.economy.storage["wheat"] == 0


def test_the_player_is_told_what_is_kept():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 5)
    sim.scan()
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    ui.update(0)
    wheat = ui.hud.panel.children[-1]
    assert "3 kept for your buildings" in wheat.tip_at(wheat.rect.center)
    sell = ui.hud.sell_button
    assert "3 Wheat" in sell.tip_at(sell.rect.center)


# Parts stay in the workshop

def test_parts_stay_in_the_workshop_and_make_fellas_there():
    sim, shop = make_sim("workshop")
    workshop = sim.production[shop]
    sim.economy.storage.add("carrot", 8)
    sim.economy.storage.add("wheat", 24)
    run(sim, 90)
    assert workshop.stored["fella_part"] == 1 and sim.economy.storage["fella_part"] == 0
    assert sim.owned("fella_part") == 1
    gardener = next(i for i, r in enumerate(workshop.recipes) if r.fella == "gardener")
    assert sim.choose_recipe(shop, gardener)
    run(sim, 80)
    assert len(sim.fellas) == 3 and workshop.stored["fella_part"] == 0
    assert sim.economy.storage["wheat"] == 0


def test_kept_parts_are_saved_and_given_back():
    sim, shop = make_sim("workshop")
    sim.production[shop].stored.add("fella_part", 4)
    again = restore(json.loads(json.dumps(dump(sim))))
    assert again.production[shop].stored["fella_part"] == 4
    again.demolish(shop)
    assert again.economy.storage["fella_part"] == 4


def test_parts_in_the_crate_are_still_used():
    sim, shop = make_sim("workshop")
    sim.economy.storage.add("fella_part", 1)
    sim.economy.storage.add("wheat", 20)
    gardener = next(i for i, r in enumerate(sim.production[shop].recipes) if r.fella == "gardener")
    assert sim.choose_recipe(shop, gardener)
    run(sim, 80)
    assert len(sim.fellas) == 3
