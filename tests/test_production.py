import pygame
import pytest

from game.core.buildings import load_all_building_types
from game.core.economy import Inventory, load_items
from game.core.crop import load_crops
from game.core.fella import load_fella_types
from game.core.production import KEEP_LIMIT, OUTPUT_LIMIT, Production, Recipe
from game.core.sim import Simulation
from game.core.tasks import JOBS, TaskType
from game.render.camera import Camera
from game.render.fella_view import FellaView
from game.render.renderer import Renderer
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import WorldView, load_item_sprites
from game.ui.root import GameUi
from game.ui.widgets import Button, Label, Row

JAM = Recipe({"berry": 3}, {"jam": 1}, 2)


def run(sim, seconds):
    for _ in range(int(seconds * 20)):
        sim.tick()


def make_sim(*buildings, gold=5000):
    """Starter farm plus these buildings on the free bottom rows."""
    sim = Simulation()
    sim.economy.gold = gold
    sim.economy.auto_sell = False
    ids = []
    for i, kind in enumerate(buildings):
        assert sim.build(kind, 17 + 2 * i, 21)
        ids.append(list(sim.world.buildings)[-1])
    return sim, *ids


# The building itself

def test_recipe_runs_and_uses_its_inputs():
    p = Production([JAM], 0)
    assert p.tick() is None and p.missing() == {"berry": 3}
    hands = Inventory()
    hands.add("berry", 5)
    hands.add("wheat", 1)
    assert p.load(hands) == 3 and (hands["berry"], hands["wheat"]) == (2, 1)
    results = [p.tick() for _ in range(41)]
    assert results[:40] == [None] * 40 and results[40] is JAM
    assert p.output["jam"] == 1 and p.inputs.total == 0


def test_building_pauses_when_full():
    p = Production([Recipe({}, {"honey": 1}, 0.05)], 0)
    for _ in range(100):
        p.tick()
    assert p.output["honey"] == OUTPUT_LIMIT and p.running is None


def test_switching_recipes_gives_loaded_items_back():
    p = Production([JAM, Recipe({"berry": 1, "carrot": 1}, {"wine": 1}, 5)], 0)
    p.inputs.add("berry", 2)
    p.choose(1)
    assert p.inputs["berry"] == 1 and p.output["berry"] == 1
    p.choose(None)
    assert p.inputs.total == 0 and p.output["berry"] == 2 and p.missing() == {}


def test_data_is_consistent():
    items = load_items(load_crops())
    makes = set()
    for kind in load_all_building_types().values():
        for data in kind.recipes:
            recipe = Recipe.from_json(data)
            assert set(recipe.inputs) | set(recipe.outputs) <= set(items)
            makes |= set(recipe.outputs)
            worth = sum(items[i].price * n for i, n in recipe.outputs.items())
            cost = sum(items[i].price * n for i, n in recipe.inputs.items())
            assert worth > cost or not worth       # cooking always pays, parts are priceless
    assert makes == {i for i in items if i not in load_crops()}     # everything can be made
    for kind in load_fella_types().values():
        assert set(kind.craft) <= set(items)
        assert sorted(kind.priority, key=str) == sorted(JOBS, key=str)
    with pytest.raises(ValueError):
        Recipe.from_json({"in": {}, "out": {}, "seconds": 3})


# Chains

def test_berries_become_jam_and_gold_unattended():
    sim, press = make_sim("jam_press")
    sim.unlocked.add("berry")
    sim.economy.auto_sell = True
    for x in range(17, 23):
        sim.world.set_plot(x, 19, "berry")
    jam_sold = 0
    for _ in range(20 * 60 * 12):
        before = sim.economy.storage["jam"]
        sim.tick()
        jam_sold += max(0, before - sim.economy.storage["jam"])
    assert sim.progress.counters["products_made"] > 3 and jam_sold > 2


@pytest.mark.parametrize("kind, item", [("beehive", "honey"), ("tree_tap", "syrup")])
def test_beehive_and_tap_need_nothing(kind, item):
    sim, _ = make_sim(kind)
    run(sim, 200)
    assert sim.economy.storage[item] >= 2


def test_items_are_never_lost_or_made_up():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 20)

    def wheat():
        p = sim.production[mill]
        flour = (sim.economy.storage["flour"] + p.output["flour"]
                 + sum(f.carrying["flour"] for f in sim.fellas))
        return (sim.economy.storage["wheat"] + p.inputs["wheat"] + 3 * bool(p.running)
                + sum(f.carrying["wheat"] for f in sim.fellas) + 3 * flour)
    for _ in range(20 * 200):
        sim.tick()
        assert wheat() == 20
    assert sim.economy.storage["flour"] == 6 and sim.production_status(mill) == "Needs 1 Wheat"


def test_demolishing_returns_what_was_inside():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 3)
    while not sim.production[mill].running:
        sim.tick()
    sim.demolish(mill)
    assert sim.economy.storage["wheat"] == 3 and mill not in sim.production
    run(sim, 5)


def test_demolish_while_a_fella_brings_ingredients():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 3)
    while not any(f.fetched for f in sim.fellas):
        sim.tick()
    sim.demolish(mill)
    run(sim, 10)
    assert sim.economy.storage["wheat"] == 3 and all(f.task is None for f in sim.fellas)


def test_moving_keeps_what_was_inside():
    sim, mill = make_sim("mill")
    sim.production[mill].inputs.add("wheat", 2)
    assert sim.move_building(mill, 22, 19)
    sim.tick()
    assert sim.production[mill].inputs["wheat"] == 2


def test_selling_keeps_ingredients():
    sim, mill = make_sim("mill")
    sim.economy.storage.add("wheat", 10)
    sim.economy.storage.add("fella_part", 2)
    sim.scan()
    sim.sell_all()
    assert sim.economy.storage["wheat"] == 3 and sim.economy.storage["fella_part"] == 2
    sim.choose_recipe(mill, None)
    sim.scan()
    sim.sell_all()
    assert sim.economy.storage["wheat"] == 0


# Sprinkler

def test_sprinkler_replaces_watering():
    sim, _ = make_sim("sprinkler")
    near, far = [(16, 20), (17, 20), (18, 20)], (22, 19)
    for cell in (*near[1:], far):
        sim.world.set_plot(*cell, "carrot")
        sim.world.plant(*cell, "carrot")
    for fella in sim.fellas:
        fella.enabled.clear()
    run(sim, 100)
    assert sim.world.get(17, 20).crop.water > 0 or sim.world.get(17, 20).crop.ready
    assert sim.world.get(*far).crop.thirsty
    assert not any(t.type is TaskType.WATER and t.cell != far for t in sim.board.tasks)


# Fellas

def test_workshop_makes_parts_up_to_a_limit():
    sim, _ = make_sim("workshop")
    sim.economy.storage.add("carrot", 200)
    sim.economy.storage.add("wheat", 100)
    run(sim, 60 * 10)
    parts = sim.production[_].stored["fella_part"]
    assert sim.economy.storage["fella_part"] == 0        # never carried to the crate
    assert KEEP_LIMIT <= parts <= KEEP_LIMIT + 2


def test_crafted_fella_spawns_and_works():
    sim, shop = make_sim("workshop")
    p = sim.production[shop]
    index = next(i for i, r in enumerate(p.recipes) if r.fella == "gardener")
    assert "First make 1 Fella Part" in sim.why_not_choose(shop, index)
    assert not sim.choose_recipe(shop, index)
    sim.economy.storage.add("fella_part", 1)
    sim.economy.storage.add("wheat", 20)
    assert sim.choose_recipe(shop, index)
    for _ in range(20 * 180):
        sim.tick()
        if len(sim.fellas) == 3:
            break
    new = sim.fellas[2]
    assert new.type.id == "gardener" and new.name == "Bean" and p.active == 0
    assert new.cell in sim.world.access_cells(sim.world.buildings[shop])
    assert sim.economy.storage["wheat"] == sim.economy.storage["fella_part"] == 0
    assert new.work_speed(TaskType.WEED) == 1.6 and new.priority[0] is TaskType.WEED
    for x in range(17, 23):
        sim.world.set_plot(x, 19, "carrot")
    run(sim, 60)
    assert sum(new.xp.values()) > 0


def test_fella_limit_grows_with_cottages():
    sim, shop, _ = make_sim("workshop", "beehive")
    sim.economy.storage.add("fella_part", 9)
    while len(sim.fellas) < sim.fella_limit:
        sim.add_fella("Extra", (20, 20))
    assert "cottage" in sim.why_not_choose(shop, 1)
    assert sim.build("cottage", 21, 21)
    assert sim.fella_limit == sim.rules.limit + 3 and not sim.why_not_choose(shop, 1)


def test_two_workshops_cannot_overbook_the_last_bed():
    sim, a, b = make_sim("workshop", "workshop")
    sim.economy.storage.add("fella_part", 9)
    while len(sim.fellas) < sim.fella_limit - 1:
        sim.add_fella("Extra", (20, 20))
    assert sim.choose_recipe(a, 1) and "cottage" in sim.why_not_choose(b, 1)


def test_runner_is_faster():
    sim = Simulation()
    slow, fast = sim.add_fella("A", (18, 20)), sim.add_fella("B", (18, 20), type_id="runner")
    assert fast.type.speed > slow.type.speed == 1


# Screen

def test_recipe_menu_by_mouse():
    sim, shop, cellar = make_sim("workshop", "cellar")
    sim.economy.storage.add("fella_part", 5)
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    surface = pygame.Surface(INTERNAL_SIZE)
    for building_id in (shop, cellar):
        ui.open_building(building_id)
        ui.update(0)
        menu = ui.menus["Make"]
        for scroll in range(0, menu.list.max_scroll + 1, 9):
            menu.list.scroll_to(scroll)
            boxes = [r for layer in ui.layers for _, r in layer.hit_boxes()]
            assert all(not a.colliderect(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
            for _, rect in menu.hit_boxes():
                ui.draw(surface, rect.center, None)
        for row in menu.list.rows:
            for label in row.children:
                if isinstance(label, Label) and label.right is None:
                    text = label.text() if callable(label.text) else label.text
                    assert ui.skin.font.width(text) + label.offset[0] < row.rect.width
        menu.list.scroll_to(0)
        menu.list.scroll_to(menu.recipe_rows[1].rect.y - menu.list.rect.y)
        ui.click(menu.recipe_rows[1].rect.midtop)
        assert sim.production[building_id].active == 1
        pause = next(r for w, r in menu.hit_boxes()
                     if isinstance(w, Button) and w.text == "Pause")
        ui.click(pause.center)
        assert sim.production[building_id].active is None
    assert any(isinstance(w, Row) for w, _ in menu.hit_boxes())
    sim.demolish(cellar)
    ui.update(0)
    assert ui.menu is None
    ui.open_building(next(iter(sim.world.buildings)))
    assert ui.menu == "Build"


def test_new_things_draw():
    sim, shop = make_sim("workshop")
    items = load_item_sprites(sim.economy.items)
    view, fellas = WorldView(sim.world, items, sim.production), FellaView(sim, items)
    for kind in sim.fella_types:
        sim.add_fella(kind, (20, 20), type_id=kind)
    sim.production[shop].output.add("fella_part", 4)
    renderer = Renderer(Camera(320, 320, zoom=2))
    view.queue(renderer)
    before = len(renderer.queue)
    fellas.queue(renderer, 0.5)
    assert len(renderer.queue) >= before + 7
    renderer.flush(pygame.Surface(INTERNAL_SIZE))
