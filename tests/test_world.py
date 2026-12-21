import pytest

from game.core.world import World


def test_starts_with_a_centered_6x6_farm():
    world = World()
    owned = [(t.x, t.y) for t in world.tiles if t.owned]
    assert len(world.tiles) == 1600 and len(owned) == 36
    assert min(owned) == (17, 17) and max(owned) == (22, 22)


def test_get_matches_coordinates_on_a_non_square_world():
    world = World(7, 4, start_size=2)
    for y in range(4):
        for x in range(7):
            assert (world.get(x, y).x, world.get(x, y).y) == (x, y)


@pytest.mark.parametrize("x, y, inside", [
    (0, 0, True), (6, 3, True), (-1, 0, False), (0, -1, False), (7, 0, False), (0, 4, False)])
def test_in_bounds(x, y, inside):
    world = World(7, 4, start_size=2)
    assert world.in_bounds(x, y) is inside
    assert (world.get(x, y) is not None) is inside


def test_neighbors():
    world = World(5, 5, start_size=1)

    def around(x, y):
        return {(t.x, t.y) for t in world.neighbors(x, y)}

    assert around(2, 2) == {(2, 1), (3, 2), (2, 3), (1, 2)}
    assert around(0, 0) == {(1, 0), (0, 1)}
    assert around(4, 2) == {(4, 1), (4, 3), (3, 2)}


def test_walkable():
    world = World()
    assert world.is_walkable(17, 17)
    assert not world.is_walkable(16, 17)        # locked
    assert not world.is_walkable(-1, 0)
    world.get(17, 17).crop = "carrot"
    assert world.is_walkable(17, 17)            # fellas can cross crops
    world.get(17, 17).occupant = "crate"
    assert not world.is_walkable(17, 17)


def test_can_place():
    world = World()
    assert world.can_place(17, 17, 6, 6)
    assert not world.can_place(17, 17, 7, 1)    # sticks out into locked land
    assert not world.can_place(39, 39, 2, 2)    # sticks out of the world
    world.get(18, 18).crop = "carrot"
    assert not world.can_place(17, 17, 2, 2)
    assert world.can_place(19, 17, 2, 2)
    world.get(20, 17).occupant = "crate"
    assert not world.can_place(19, 17, 2, 2)
