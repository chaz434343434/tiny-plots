"""Pictures for the menus, taken from the same stacks the world uses."""

import pygame

from game.core.sim import Simulation
from game.render.stack import ASSETS, StackSprite


class UiArt:
    def __init__(self, sim: Simulation, item_sprites: dict[str, StackSprite]):
        self.items = {item_id: sprite.bake()[0] for item_id, sprite in item_sprites.items()}
        self.buildings = {kind.id: StackSprite.load(kind.stack).bake()[0]
                          for kind in sim.world.building_types.values()}
        self.land = StackSprite.load("grass_1").bake()[0]
        self.fellas = {kind.hat: StackSprite.load(f"fella_{kind.hat}").bake()[0]
                       for kind in sim.fella_types.values()}
        self.coin = pygame.image.load(ASSETS / "ui" / "coin.png")
