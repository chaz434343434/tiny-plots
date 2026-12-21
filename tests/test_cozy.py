import math

import pygame
import pytest

from game.core.economy import Economy, Item
from game.core.fella import FellaState
from game.core.sim import Simulation
from game.render.camera import ZOOMS, Camera
from game.render.daylight import SUNSET, WHITE, NightLight, day_share, sky_color, sun_shear
from game.render.fella_view import FellaView
from game.render.critters import Critters
from game.render.particles import MAX_PARTICLES, Particles
from game.render.renderer import Renderer
from game.render.stack import ANGLE_STEPS, StackSprite
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import WorldView, load_item_sprites


def run(sim, seconds):
    for _ in range(int(seconds * 20)):
        sim.tick()


def rich_sim():
    sim = Simulation()
    sim.economy.gold = 5000
    return sim


# Coziness

def test_coziness_rewards_variety():
    sim = rich_sim()
    for x in range(17, 23):
        assert sim.build("hedge", x, 22)
    assert sim.coziness == sim.cozy_repeats
    sim.build("statue", 17, 21)
    assert sim.coziness == sim.cozy_repeats + 3
    sim.cozy_max = 4
    assert sim.coziness == 4


def test_price_bonus_loses_no_fractions():
    economy = Economy({"carrot": Item("carrot", "Carrot", 3, "")})
    economy.bonus = 10
    economy.storage.add("carrot", 100)
    assert sum(economy.sell("carrot") for _ in range(100)) == 330 == economy.gold == economy.earned


# Idle fellas

def test_idle_fellas_sit_on_a_bench_and_get_up_for_work():
    sim = rich_sim()
    sim.build("bench", 18, 22)
    run(sim, 14)
    assert [f.leisure for f in sim.fellas] == ["sit", "sit"]
    assert all(f.state is FellaState.RELAX for f in sim.fellas)
    assert len({f.seat[:2] for f in sim.fellas}) == 2       # one seat each
    for x in range(17, 23):
        sim.world.set_plot(x, 19, "carrot")
    run(sim, 3)
    assert all(not f.leisure and f.seat is None for f in sim.fellas)
    run(sim, 10)
    assert sim.world.planted


@pytest.mark.parametrize("change", ["move", "demolish"])
def test_changing_the_bench_makes_them_stand_up(change):
    sim = rich_sim()
    sim.build("bench", 18, 22)
    bench = list(sim.world.buildings)[-1]
    run(sim, 14)
    if change == "move":
        assert sim.move_building(bench, 21, 21)
    else:
        assert sim.demolish(bench)
    run(sim, 1.1)
    assert all(f.seat is None or f.seat[2] == (21, 21) for f in sim.fellas)
    run(sim, 30)


def test_idle_fellas_chat_without_a_bench():
    sim = rich_sim()
    seen = set()
    for _ in range(60):
        run(sim, 1)
        seen |= {f.leisure for f in sim.fellas}
    assert "chat" in seen and "sit" not in seen


# Camera

@pytest.mark.parametrize("zoom", ZOOMS)
def test_round_trip_at_every_angle(zoom):
    camera = Camera(37.3, -81.9, zoom)
    for _ in range(ANGLE_STEPS):
        camera.rotate(1)
        for point in ((0, 0), (240, 135), (479, 269)):
            assert camera.world_to_screen(*camera.screen_to_world(*point)) == point
    assert camera.turn == 0


def test_pan_follows_the_screen_when_turned():
    camera = Camera(100, 100)
    camera.rotate(ANGLE_STEPS // 4)
    before = camera.world_to_screen(100, 100)
    camera.pan(10, 0)
    after = camera.world_to_screen(100, 100)
    assert (after[0] - before[0], after[1] - before[1]) == (-10, 0)


def test_sprites_turn_the_same_way_as_the_land():
    """A mark on the east edge of a sprite must stay over the land east of it."""
    piece = pygame.Surface((16, 16), pygame.SRCALPHA)
    piece.fill("red", (13, 6, 3, 4))
    sprite = StackSprite([piece])
    camera = Camera()
    for _ in range(ANGLE_STEPS):
        camera.rotate(1)
        image, px, py = sprite.bake(camera.degrees)
        cx, cy = camera.world_to_screen(0, 0)
        ex, ey = camera.world_to_screen(6.5, 0)
        middle = (cx - px + image.get_width() / 2, cy - py + image.get_height() / 2)
        assert math.dist(middle, (ex, ey)) < 2


@pytest.mark.parametrize("turn", range(0, ANGLE_STEPS, 3))
def test_turned_ground_has_no_gaps_and_picks_the_right_tile(turn):
    sim = Simulation()
    view, camera = WorldView(sim.world), Camera(320, 320, 2)
    camera.rotate(turn)
    view.tufts.clear()
    surface = pygame.Surface(INTERNAL_SIZE)
    surface.fill("magenta")
    renderer = Renderer(camera)
    view.queue(renderer)
    renderer.flush(surface)
    holes = pygame.mask.from_threshold(surface, "magenta", (1, 1, 1, 255)).count()
    assert holes == 0
    for x, y in ((17, 18), (22, 22), (20, 20)):
        spot = camera.world_to_screen((x + 0.5) * 16, (y + 0.5) * 16)
        tile = view.tile_at(camera, spot)
        assert (tile.x, tile.y) == (x, y)


# Light, wind and water

def test_day_goes_around():
    assert sky_color(day_share(0)) == WHITE
    assert sum(sky_color(0.85)) < sum(sky_color(0.7)) < sum(WHITE)
    shears = [sun_shear(i / 100) for i in range(100)]
    assert shears[0][0] < 0 < shears[60][0] and shears[80] is None
    assert len(set(shears)) == 10 and sun_shear(SUNSET) is None


def test_lamps_only_brighten_the_dark():
    night, lamp = NightLight(INTERNAL_SIZE), [(240, 135, 60)]
    surface = pygame.Surface(INTERNAL_SIZE)
    surface.fill("white")
    night.apply(surface, 0.3, lamp)
    assert surface.get_at((10, 10))[:3] == WHITE
    night.apply(surface, 0.85, lamp)
    assert sum(surface.get_at((240, 135))[:3]) > sum(surface.get_at((10, 10))[:3]) + 150


@pytest.mark.parametrize("zoom", ZOOMS)
def test_lamp_light_is_made_of_sprite_sized_pixels(zoom):
    glow = NightLight(INTERNAL_SIZE)._glow(40, zoom)
    small = pygame.transform.scale_by(glow, 1 / zoom)
    assert small.get_size() == (80, 60)
    assert pygame.image.tobytes(pygame.transform.scale_by(small, zoom), "RGB") \
        == pygame.image.tobytes(glow, "RGB")


def test_shadow_falls_away_from_the_sun():
    sprite = StackSprite.load("deco_statue")
    east, px, _ = sprite.shadow((0.75, 0)).bake()
    west, qx, _ = sprite.shadow((-0.75, 0)).bake()
    assert east.get_width() - px > px and west.get_width() - qx < qx
    assert sprite.shadow((0.75, 0)) is sprite.shadow((0.75, 0))
    assert 0 < max(east.get_at((x, 5)).a for x in range(east.get_width())) < 100


def test_pond_ripples_and_solid_things_do_not():
    pond, crate = StackSprite.load("deco_pond"), StackSprite.load("bld_crate")
    looks = {pygame.image.tobytes(pond.bake(wave=w)[0], "RGBA") for w in range(8)}
    assert len(looks) >= 4
    assert crate.bake(wave=1) is crate.bake(wave=5)


def test_wind_moves_tops_a_little():
    view = WorldView(Simulation().world)
    leans = set()
    for _ in range(300):
        view.update(0.05)
        leans.add(view.wind(300, 300, 2))
    assert {-1, 0, 1} <= leans <= {-2, -1, 0, 1, 2}


def test_fences_join_their_neighbors():
    sim = rich_sim()
    for x in (17, 18, 19):
        sim.build("fence", x, 22)
    view = WorldView(sim.world)
    left, middle, right = list(sim.world.buildings.values())[-3:]
    shapes = view.joined["fence"]
    assert view._stack_of(left) is shapes[2] and view._stack_of(middle) is shapes[10]
    sim.demolish(middle.id)
    assert view._stack_of(right) is shapes[0]


# Particles

def test_events_become_particles_that_fade():
    sim = Simulation()
    particles = Particles(sim)
    sim.events.append(("harvest", 20, 20))
    particles.update(0.01)
    assert len(particles.items) == 9 and not sim.events
    for _ in range(200):
        sim.events.append(("fella", 20, 20))
    particles.update(0.01)
    assert len(particles.items) <= MAX_PARTICLES
    for _ in range(100):
        particles.update(0.05)
    assert not particles.items


def test_everything_draws_at_any_angle():
    sim = rich_sim()
    for i, kind in enumerate(("fence", "tree", "lantern", "statue", "hedge", "flowerbed")):
        sim.build(kind, 17 + i, 22)
    sim.build("bench", 17, 21)
    items = load_item_sprites(sim.economy.items)
    view, fellas = WorldView(sim.world, items, sim.production), FellaView(sim, items)
    renderer, surface = Renderer(Camera(320, 320, 2)), pygame.Surface(INTERNAL_SIZE)
    sim.fellas[0].relax("wave", 500)
    run(sim, 14)
    for _ in range(8):
        renderer.camera.rotate(4)
        view.queue(renderer, sim.world.get(20, 20), True, "bench")
        fellas.queue(renderer, 0.5, view.sun)
        renderer.flush(surface)
        for fella in sim.fellas:
            wx, wy, high = fellas._spot(renderer.camera, fella, fella.x, fella.y)
            x, y = renderer.camera.world_to_screen(wx, wy)
            assert fellas.fella_at(renderer.camera, (x, y - 2 * high - 8)) is not None
    assert view.lamps(renderer.camera)


# Small animals and grass

DAY, EVENING, NIGHT_TIME = 0.3, 0.645, 0.8


def lively_sim():
    sim = rich_sim()
    for i, kind in enumerate(("lantern", "flowerbed", "tree", "hedge")):
        assert sim.build(kind, 17 + i, 22)
    return sim


def test_animals_keep_their_hours():
    view = WorldView(lively_sim().world)
    critters, camera = Critters(view), Camera(320, 320, 2)

    def seen(share):
        changed = []
        for draw in (critters.draw, critters.draw_glowing):
            pixels = 0
            for _ in range(40):
                view.update(0.2)
                surface = pygame.Surface(INTERNAL_SIZE)
                draw(surface, camera, share)
                pixels += pygame.mask.from_threshold(surface, (0, 0, 0), (1, 1, 1, 255)).count()
            changed.append(pixels < 40 * INTERNAL_SIZE[0] * INTERNAL_SIZE[1])
        return changed

    assert seen(DAY) == [True, False] and seen(EVENING) == [False, False]
    assert seen(NIGHT_TIME) == [True, True]
    view.still = True                          # reduced motion
    assert seen(DAY) == seen(NIGHT_TIME) == [False, False]


def test_moths_stay_at_their_lantern_and_move():
    view = WorldView(lively_sim().world)
    critters, camera = Critters(view), Camera(320, 320, 2)
    lamp = camera.world_to_screen(17.5 * 16, 22.5 * 16)
    spots = set()
    for _ in range(300):
        view.update(0.1)
        moths = list(critters._spots(camera, "moths", 1.0))
        assert len(moths) == 3
        for x, y, *_ in moths:
            assert math.dist((x, y), (lamp[0], lamp[1] - 28)) < 40
            spots.add((x, y))
    assert len(spots) > 150


def test_animals_move_out_with_their_home():
    sim = lively_sim()
    view = WorldView(sim.world)
    critters = Critters(view)
    critters._look()
    assert len(critters.homes["moths"]) == 3
    lantern = next(b for b in sim.world.buildings.values() if b.type.glow)
    sim.demolish(lantern.id)
    view.update(5)
    list(critters._spots(Camera(320, 320), "moths", 1.0))
    assert not critters.homes["moths"]


def test_a_new_farm_already_has_some_animals():
    critters = Critters(WorldView(Simulation().world))
    critters._look()
    assert critters.homes["butterflies"] and critters.homes["fireflies"]


def test_grass_sways_and_bends_around_feet():
    view, renderer = WorldView(Simulation().world), Renderer(Camera(320, 320, 2))
    spot, (_, dx, dy) = next((s, t) for s, t in view.tufts.items() if 18 <= s[0] <= 21
                             and 18 <= s[1] <= 21 and view.world.get(*s).occupant is None)

    def lean():
        view.scene.show(renderer)
        return next(p for p in view.scene.plots if (p.tile.x, p.tile.y) == spot).tuft_key[1]

    leans = set()
    for _ in range(200):
        view.update(0.1)
        leans.add(lean())
    assert leans >= {-1, 0, 1} and max(leans) == 2 and min(leans) == -2
    x, y = spot[0] * 16 + dx, spot[1] * 16 + dy
    view.feet = {spot: (x - 4, y)}
    assert lean() == 3
    view.feet = {spot: (x + 4, y)}
    assert lean() == -3
    view.still = True
    assert lean() == 0


def test_cottages_smoke():
    sim = rich_sim()
    assert sim.build("cottage", 17, 20)
    particles = Particles(sim)
    sim.events.clear()
    sim.fellas.clear()
    for _ in range(60):
        particles.update(0.05)
    assert particles.items and all(p.z >= 18 for p in particles.items)
