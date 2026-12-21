import pygame
import pytest

from game.render.camera import ZOOMS, Camera
from game.render.renderer import GROUND, Renderer
from game.render.stack import ANGLE_STEPS, StackSprite, angle_index
from tools import gen_stacks


def solid(color, slices=8, size=16):
    piece = pygame.Surface((size, size), pygame.SRCALPHA)
    piece.fill(color)
    return StackSprite([piece] * slices)


@pytest.mark.parametrize("name, count", [("cube", 8), ("tree", 14), ("fella", 12), ("plot", 3)])
def test_generated_stacks_load(tmp_path, name, count):
    gen_stacks.main(tmp_path, tmp_path / "ui")
    assert len(StackSprite.load(name, tmp_path).slices) == count
    # The committed art matches what the generator makes.
    assert len(StackSprite.load(name).slices) == count


def test_missing_stack_says_what_to_do(tmp_path):
    with pytest.raises(FileNotFoundError, match="gen_stacks"):
        StackSprite.load("nope", tmp_path)


def test_bake_size_and_pivot():
    image, px, py = solid("red").bake()
    assert image.get_size() == (16, 12 + 7)     # tilted footprint plus the rise
    assert (px, py) == (8, 7 + 6)               # middle of the bottom slice


def test_tilt_keeps_both_outer_rows():
    piece = pygame.Surface((16, 16), pygame.SRCALPHA)
    piece.fill("red")
    piece.fill("blue", (0, 0, 16, 1))
    piece.fill("green", (0, 15, 16, 1))
    image, _, _ = StackSprite([piece]).bake()
    assert image.get_at((8, 0)) == pygame.Color("blue")
    assert image.get_at((8, 11)) == pygame.Color("green")


def test_each_angle_is_baked_once():
    sprite = solid("red")
    StackSprite.hits = StackSprite.misses = 0
    for _ in range(3):
        for step in range(ANGLE_STEPS):
            sprite.bake(step * 360 / ANGLE_STEPS)
    assert (StackSprite.misses, StackSprite.hits) == (ANGLE_STEPS, 2 * ANGLE_STEPS)


def test_angles_snap_and_wrap():
    assert angle_index(0) == angle_index(360) == angle_index(-360) == angle_index(4) == 0
    assert angle_index(-11.25) == ANGLE_STEPS - 1


def test_zoom_scales_image_and_pivot():
    sprite = solid("red")
    one, x1, y1 = sprite.bake()
    three, x3, y3 = sprite.bake(zoom=3)
    assert three.get_size() == (one.get_width() * 3, one.get_height() * 3)
    assert (x3, y3) == (x1 * 3, y1 * 3)


def test_nearer_object_covers_farther_one_in_any_add_order():
    red, blue = solid("red"), solid("blue")
    for order in ((0, 1), (1, 0)):
        surface = pygame.Surface((480, 270))
        renderer = Renderer(Camera())
        things = [(red, 0, 0), (blue, 0, 6)]    # blue is nearer (larger y)
        for i in order:
            renderer.add(*things[i])
        renderer.flush(surface)
        assert surface.get_at((240, 135)) == pygame.Color("blue")


def test_ground_goes_under_objects():
    surface = pygame.Surface((480, 270))
    renderer = Renderer(Camera())
    renderer.add(solid("red"), 0, 0)
    renderer.add(solid("green", 1), 0, 5, layer=GROUND)
    renderer.flush(surface)
    assert surface.get_at((240, 137)) == pygame.Color("red")


def test_offscreen_sprites_are_skipped():
    renderer = Renderer(Camera())
    renderer.add(solid("red"), 5000, 0)
    renderer.add(solid("red"), 0, 0)
    renderer.flush(pygame.Surface((480, 270)))
    assert renderer.drawn == 1


@pytest.mark.parametrize("zoom", ZOOMS)
def test_camera_round_trip(zoom):
    camera = Camera(37.3, -81.9, zoom)
    for point in ((0, 0), (240, 135), (479, 269)):
        assert camera.world_to_screen(*camera.screen_to_world(*point)) == point


def test_panning_never_shifts_objects_against_each_other():
    camera = Camera()
    gaps = set()
    for _ in range(200):
        camera.pan(0.37, 0.23)
        (ax, ay), (bx, by) = camera.world_to_screen(3.3, 9.1), camera.world_to_screen(20.7, 31.4)
        gaps.add((bx - ax, by - ay))
    assert len(gaps) == 1


def test_zoom_stops_at_the_ends():
    camera = Camera()
    camera.step_zoom(-1)
    assert camera.zoom == ZOOMS[0]
    for _ in range(9):
        camera.step_zoom(1)
    assert camera.zoom == ZOOMS[-1]


def test_lean_moves_the_top_but_not_the_base():
    sprite = solid("red")
    straight, px, _ = sprite.bake()
    for lean in (-2, 2):
        image, leaning_px, _ = sprite.bake(lean=lean)
        assert image.get_width() == straight.get_width() + 2
        top = next(x for x in range(image.get_width()) if image.get_at((x, 0)).a)
        bottom = next(x for x in range(image.get_width())
                      if image.get_at((x, image.get_height() - 1)).a)
        assert top - bottom == lean
        assert leaning_px - bottom == px


def test_flip_mirrors_image_and_pivot():
    piece = pygame.Surface((16, 16), pygame.SRCALPHA)
    piece.fill("red", (0, 0, 8, 16))
    piece.fill("blue", (8, 0, 4, 16))
    sprite = StackSprite([piece], pivot=(4, 8))
    image, px, _ = sprite.bake()
    mirrored, flipped_px, _ = sprite.bake(flip=True)
    assert mirrored.get_at((0, 0)) == pygame.Color("blue")
    assert image.get_at((0, 0)) == pygame.Color("red")
    assert flipped_px == image.get_width() - px
