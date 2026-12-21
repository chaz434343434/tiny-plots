"""Tiny short-lived squares: harvest sparkles, dust, falling leaves, sprinkler drops,
chimney smoke."""

import math
import random
from collections.abc import Callable

import pygame

from game.core.fella import FellaState
from game.core.sim import Simulation
from game.render.camera import Camera
from game.render.palette import BLUE, CREAM, LEAF, ORANGE, SKIN, STRAW
from game.render.world_view import TILE

MAX_PARTICLES = 250
GRAVITY = 60               # pixels per second squared


class Particle:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "weight", "left", "color", "flutter")

    def __init__(self, x, y, z, vx, vy, vz, weight, left, color, flutter=False):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.weight, self.left, self.color, self.flutter = weight, left, color, flutter


class Particles:
    def __init__(self, sim: Simulation, listen: Callable[[str], object] = lambda kind: None):
        """`listen` hears about every event too, for sounds."""
        self.sim, self.listen = sim, listen
        self.still = False         # reduced motion: no particles at all
        self.rng = random.Random(1)
        self.items: list[Particle] = []

    def _add(self, *args, **kwargs) -> None:
        if len(self.items) < MAX_PARTICLES and not self.still:
            self.items.append(Particle(*args, **kwargs))

    def _burst(self, x, y, n, colors, speed, rise, left, weight=1.0) -> None:
        rng = self.rng
        for _ in range(n):
            turn = rng.uniform(0, math.tau)
            pace = speed * rng.uniform(0.4, 1)
            self._add(x, y, 4, math.cos(turn) * pace, math.sin(turn) * pace,
                      rise * rng.uniform(0.5, 1), weight, left * rng.uniform(0.6, 1),
                      rng.choice(colors))

    def update(self, seconds: float) -> None:
        seconds = min(seconds, 0.1)
        self._emit(seconds)
        for p in self.items:
            p.left -= seconds
            p.vz -= GRAVITY * p.weight * seconds
            p.x += (p.vx + (12 * math.sin(p.left * 5) if p.flutter else 0)) * seconds
            p.y += p.vy * seconds
            p.z += p.vz * seconds
        self.items = [p for p in self.items if p.left > 0 and p.z > 0]

    def _emit(self, seconds: float) -> None:
        sim, rng = self.sim, self.rng
        while sim.events:
            kind, tx, ty = sim.events.popleft()
            self.listen(kind)
            x, y = (tx + 0.5) * TILE, (ty + 0.5) * TILE
            if kind == "harvest":
                self._burst(x, y, 9, (CREAM, STRAW[2], ORANGE), 16, 38, 0.8)
            elif kind in ("build", "demolish"):
                self._burst(x, y + 5, 10, (SKIN[2], SKIN[1]), 26, 10, 0.5, 0.3)
            elif kind == "fella":
                self._burst(x, y, 24, (CREAM, STRAW[2], LEAF[3], BLUE[2]), 26, 55, 1.1)
        for fella in sim.fellas:
            if fella.state in (FellaState.WALK, FellaState.STROLL) and rng.random() < 5 * seconds:
                self._add((fella.x + 0.5) * TILE, (fella.y + 0.5) * TILE + 5, 1,
                          rng.uniform(-6, 6), 0, 8, 0.2, 0.4, SKIN[1])
        for building in sim.world.buildings.values():
            kind = building.type
            if kind.leaves and rng.random() < 0.35 * seconds:
                self._add((building.x + rng.random()) * TILE, (building.y + rng.random()) * TILE,
                          13, 6, 2, -4, 0.0, 4, LEAF[rng.randint(1, 3)], flutter=True)
            if kind.smoke and rng.random() < 2 * seconds:
                x, y, z = kind.smoke
                x, y = building.spot(x / TILE, y / TILE)
                self._add(x * TILE, y * TILE, z, 3, 0, 9, 0.0,
                          rng.uniform(1.4, 2.6), rng.choice((CREAM, SKIN[2])), flutter=True)
            if kind.aura and rng.random() < 16 * seconds:
                turn = rng.uniform(0, math.tau)
                self._add((building.x + 0.5) * TILE, (building.y + 0.5) * TILE, 10,
                          math.cos(turn) * 24, math.sin(turn) * 24, 16, 1.0, 1.2,
                          rng.choice((BLUE[2], CREAM)))

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        zoom = camera.zoom
        for p in self.items:
            x, y = camera.world_to_screen(p.x, p.y)
            surface.fill(p.color, (x, y - round(p.z * zoom), zoom, zoom))
