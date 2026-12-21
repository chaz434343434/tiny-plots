import json
from random import Random

import pytest

from game.core.crop import Crop, CropState, CropType, load_crops
from game.core.world import World

SPOT = (18, 18)


def crop_type(**changes):
    fields = dict(id="test", name="Test", stages=4, grow_seconds=30, water_needed=2, weed_chance=0,
                  sell_price=1, seed_cost=1, unlock_cost=0, unlock_requires=None, stack="s")
    return CropType(**(fields | changes))


def world_with(**changes):
    world = World(crops={"test": crop_type(**changes)})
    assert world.plant(*SPOT, "test")
    return world, world.get(*SPOT)


def run(world, seconds):
    for _ in range(round(seconds * 20)):
        world.tick()


def test_well_watered_crop_takes_exactly_grow_seconds():
    world, tile = world_with()
    world.water(*SPOT)
    run(world, 15)
    assert tile.crop.thirsty and tile.crop.progress == 300
    world.water(*SPOT)
    for _ in range(299):
        world.tick()
    assert tile.crop_state is CropState.GROWING
    world.tick()
    assert tile.crop_state is CropState.READY


@pytest.mark.parametrize("crop", load_crops().values(), ids=lambda c: c.id)
def test_every_crop_needs_exactly_water_needed_waterings(crop):
    plant, rng, waterings = Crop(crop), Random(1), 0
    while not plant.ready:
        if plant.thirsty:
            plant.water = crop.water_ticks
            waterings += 1
        plant.weeds = False
        plant.tick(rng)
    assert waterings == crop.water_needed
    assert plant.age == plant.progress == crop.grow_seconds * 20


def test_states_and_stages():
    world, tile = world_with(water_needed=1)
    assert tile.crop_state is CropState.PLANTED and tile.crop.stage == 0
    world.water(*SPOT)
    seen = [tile.crop.stage]
    while not tile.crop.ready:
        world.tick()
        if tile.crop.stage != seen[-1]:
            seen.append(tile.crop.stage)
            assert tile.crop.progress == 200 * tile.crop.stage
        assert (tile.crop.stage == 3) == tile.crop.ready     # last look only when ready
    assert seen == [0, 1, 2, 3]
    run(world, 60)
    assert tile.crop.stage == 3


def test_dry_crop_does_not_grow():
    world, tile = world_with()
    run(world, 100)
    assert tile.crop_state is CropState.PLANTED and not tile.wet


def test_watering_rules():
    world, tile = world_with()
    assert world.water(*SPOT) and tile.wet
    assert not world.water(*SPOT)                            # already full
    run(world, 5)
    assert world.water(*SPOT) and tile.crop.water == 300     # tops up, does not stack
    assert not world.water(19, 19)                           # nothing planted


def test_weeds_stop_growth_until_pulled():
    world, tile = world_with(water_needed=1)
    world.water(*SPOT)
    run(world, 5)
    tile.crop.weeds = True
    run(world, 5)
    assert tile.crop.progress == 100 and tile.crop.water == 400    # water still drains
    assert world.pull_weeds(*SPOT) and not world.pull_weeds(*SPOT)
    run(world, 5)
    assert tile.crop.progress == 200


def test_weed_chance_is_per_second():
    always, never = Crop(crop_type(weed_chance=1)), Crop(crop_type())
    rng = Random(1)
    for _ in range(19):
        always.tick(rng)
    assert not always.weeds
    always.tick(rng)
    assert always.weeds
    for _ in range(2000):
        never.tick(rng)
    assert not never.weeds

    weedy = 0
    for _ in range(4000):
        crop = Crop(crop_type(weed_chance=0.1))
        for _ in range(20 * 5):
            crop.tick(rng)
        weedy += crop.weeds
    assert weedy / 4000 == pytest.approx(1 - 0.9 ** 5, abs=0.03)


def test_ready_crops_get_no_weeds():
    crop = Crop(crop_type(weed_chance=1), progress=600)
    for _ in range(100):
        crop.tick(Random(1))
    assert not crop.weeds


def test_harvest():
    world, tile = world_with()
    assert world.harvest(*SPOT) is None                      # not ready
    tile.crop.progress = 600
    assert world.harvest(*SPOT) == "test"
    assert tile.crop_state is CropState.EMPTY and tile.ground_type == "soil"
    assert world.harvest(*SPOT) is None
    assert world.plant(*SPOT, "test")
    assert world.harvest(*SPOT, force=True) == "test" and not world.planted


def test_planting_rules():
    world, _ = world_with()
    assert not world.plant(*SPOT, "test")                    # taken
    assert not world.plant(0, 0, "test")                     # locked
    assert not world.plant(-1, 0, "test")


def test_same_seed_grows_the_same_farm():
    def grow():
        world = World(seed=7)
        for x in range(17, 23):
            world.plant(x, 17, "carrot")
        run(world, 200)
        return [(t.crop.weeds, t.crop.age) for t in world.planted.values()]

    assert grow() == grow()


def test_data_file_is_consistent():
    crops = load_crops()
    assert len(crops) == 5
    for crop in crops.values():
        assert crop.sell_price > crop.seed_cost
        assert set(crop.unlock_requires or {}) <= set(crops)


def test_bad_data_is_rejected(tmp_path):
    fields = {k: getattr(crop_type(), k) for k in
              ("name", "grow_seconds", "water_needed", "weed_chance", "sell_price", "seed_cost",
               "unlock_cost", "unlock_requires", "stack")}
    path = tmp_path / "crops.json"
    path.write_text(json.dumps({"bad": fields | {"stages": 1}}))
    with pytest.raises(ValueError, match="bad"):
        load_crops(path)
