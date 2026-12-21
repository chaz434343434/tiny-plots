"""Window, main loop and state wiring."""

import os
import time

# Without this, Windows display scaling (125%, 150%...) stretches and blurs the window.
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")

import pygame

from game.core.clock import NS_PER_SECOND, FixedClock
from game.core.sim import Simulation
from game.render.camera import PAN_SPEED, Camera
from game.render.fella_view import FellaView
from game.render.palette import CREAM, INK, VOID
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE, fit, present, window_to_internal
from game.render.world_view import WorldView, load_item_sprites
from game.ui.hud import Hud

TITLE = "Tiny Plots"
WINDOW_SIZE = (1280, 720)
MAX_FPS = 120  # rendering cap; logic speed does not depend on it

ZOOM_KEYS = {pygame.K_EQUALS: 1, pygame.K_PLUS: 1, pygame.K_KP_PLUS: 1,
             pygame.K_MINUS: -1, pygame.K_KP_MINUS: -1}

# Temporary farm controls, until the UI in Phase 7.
SET_PLOT, CLEAR_PLOT = pygame.BUTTON_LEFT, pygame.BUTTON_RIGHT


class RateMeter:
    """Counts events and reports how many happened in each full second."""

    def __init__(self, now_ns: int):
        self.start_ns = now_ns
        self.count = 0
        self.rate = 0.0

    def add(self, n: int, now_ns: int) -> None:
        self.count += n
        span = now_ns - self.start_ns
        if span >= NS_PER_SECOND:
            self.rate = self.count * NS_PER_SECOND / span
            self.start_ns = now_ns
            self.count = 0


class App:
    def __init__(self, max_fps: int = MAX_FPS, hidden: bool = False):
        pygame.init()
        self.window = pygame.Window(TITLE, WINDOW_SIZE, resizable=True, hidden=hidden)
        self.window.minimum_size = INTERNAL_SIZE
        self.internal = pygame.Surface(INTERNAL_SIZE)
        self.font = pygame.font.Font(None, 16)
        self.clock = FixedClock()
        self.sim = Simulation()
        self.world = self.sim.world
        items = load_item_sprites(self.sim.economy.items)
        self.view = WorldView(self.world, items)
        self.fella_view = FellaView(self.sim, items)
        self.hud = Hud(self.sim, self.font, items)
        self.painting = 0          # mouse button that is marking plots while held
        self.camera = Camera(self.view.bounds[0] / 2, self.view.bounds[1] / 2, zoom=2)
        self.renderer = Renderer(self.camera)
        self.hovered = None        # the Tile under the mouse, if any
        self.draw_ms = 0.0
        self.max_fps = max_fps
        self.seed = next(iter(self.world.crops))    # crop id that a click assigns
        self.show_debug = False
        self.running = True
        self.frames = 0

    def handle_event(self, event: pygame.Event) -> None:
        if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
            self.running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
            self.show_debug = not self.show_debug
        elif event.type == pygame.KEYDOWN and event.key in ZOOM_KEYS:
            self.camera.step_zoom(ZOOM_KEYS[event.key])
        elif event.type == pygame.KEYDOWN and pygame.K_1 <= event.key <= pygame.K_9:
            choice = event.key - pygame.K_1
            if choice < len(self.world.crops):
                self.seed = list(self.world.crops)[choice]
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (SET_PLOT, CLEAR_PLOT):
            # The HUD gets the click first. Only clicks it leaves alone reach the world.
            pos = self.mouse_pos()
            if self.hud.contains(pos):
                if event.button == SET_PLOT:
                    self.hud.click(pos)
            else:
                self.painting = event.button
                self.update_hover()
                self.farm(event.button)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == self.painting:
            self.painting = 0
        elif event.type == pygame.MOUSEWHEEL:
            self.camera.step_zoom(event.y, self.mouse_pos())
        elif event.type == pygame.MOUSEMOTION and event.buttons[1]:
            scale, _ = fit(self.window.size)
            self.camera.pan(-event.rel[0] / scale, -event.rel[1] / scale)

    def farm(self, button: int) -> None:
        """Mark or clear a plot under the mouse. The fellas do the actual work."""
        if self.hovered is None:
            return
        spot = self.hovered.x, self.hovered.y
        if button == SET_PLOT:
            self.world.set_plot(*spot, self.seed)
        else:
            self.world.clear_plot(*spot)

    def update_hover(self) -> None:
        """Find the tile under the mouse. A held button acts on each new tile."""
        before = self.hovered
        pos = self.mouse_pos()
        self.hovered = None if self.hud.contains(pos) else self.view.tile_at(self.camera, pos)
        if self.painting and self.hovered is not before:
            self.farm(self.painting)

    def mouse_pos(self) -> tuple[int, int] | None:
        """Mouse position on the internal surface, or None when it is elsewhere."""
        if not pygame.mouse.get_focused():
            return None
        return window_to_internal(pygame.mouse.get_pos(), self.window.size)

    def pan_with_keys(self, seconds: float) -> None:
        keys = pygame.key.get_pressed()
        move = pygame.Vector2(keys[pygame.K_d] - keys[pygame.K_a],
                              keys[pygame.K_s] - keys[pygame.K_w])
        if move:
            move.scale_to_length(PAN_SPEED * min(seconds, 0.1))
            self.camera.pan(move.x, move.y)

    def tick(self) -> None:
        """One 20 Hz logic step."""
        self.sim.tick()

    def draw(self, alpha: float) -> None:
        """Draw one frame. `alpha` blends moving things between two ticks."""
        start = time.perf_counter()
        self.internal.fill(VOID)
        self.view.queue(self.renderer, self.hovered)
        self.fella_view.queue(self.renderer, alpha)
        self.renderer.flush(self.internal)
        self.draw_ms += ((time.perf_counter() - start) * 1000 - self.draw_ms) * 0.05
        self.draw_farm_help()
        self.hud.draw(self.internal, self.mouse_pos())
        if self.show_debug:
            scale, _ = fit(self.window.size)
            lines = (
                f"FPS {self.fps.rate:.0f}",
                f"Ticks/s {self.tps.rate:.1f}  total {self.clock.total_ticks}",
                f"Scale {scale}x  zoom {self.camera.zoom}x",
                f"Sprites {self.renderer.drawn}  draw {self.draw_ms:.2f} ms",
                f"Bake cache {self.cache_rate():.2f}% hits, {StackSprite.misses} baked",
            )
            for fella in self.sim.fellas:
                job = f" {fella.task.type.value}" if fella.task else ""
                levels = " ".join(f"{k.value}:{fella.level(k)}" for k in fella.priority)
                lines += (f"{fella.name} {fella.state.value}{job}  ({levels})",)
            tile = self.hovered
            if tile:
                state = "owned" if tile.owned else "locked"
                lines += (f"Tile {tile.x},{tile.y}  {tile.ground_type}, {state}",)
            for i, line in enumerate(lines):
                self.internal.blit(self.font.render(line, False, CREAM, INK), (4, 4 + i * 12))

    def draw_farm_help(self) -> None:
        """Temporary text for the temporary controls."""
        lines = [f"1-{len(self.world.crops)} seed: {self.world.crops[self.seed].name}   "
                 "Click: farm here   Right-click: clear"]
        crop = self.hovered.crop if self.hovered else None
        building = self.world.building_at(self.hovered.x, self.hovered.y) if self.hovered else None
        if building:
            lines.insert(0, building.type.name)
        if self.hovered and self.hovered.planned and not crop:
            lines.insert(0, f"{self.world.crops[self.hovered.planned].name}, waiting to be planted")
        if crop:
            notes = [f"{crop.type.name} {100 * crop.progress // crop.type.grow_ticks}%"]
            notes += ["ready"] * crop.ready + ["needs water"] * crop.thirsty + ["weeds"] * crop.weeds
            lines.insert(0, ", ".join(notes))
        y = INTERNAL_SIZE[1] - 4 - 12 * len(lines)
        for i, line in enumerate(lines):
            self.internal.blit(self.font.render(line, False, CREAM, INK), (4, y + i * 12))

    @staticmethod
    def cache_rate() -> float:
        return 100 * StackSprite.hits / max(1, StackSprite.hits + StackSprite.misses)

    def run(self, seconds: float | None = None) -> None:
        """Run until the window closes, or for `seconds` when given."""
        limiter = pygame.time.Clock()
        start = last = time.perf_counter_ns()
        self.fps, self.tps = RateMeter(start), RateMeter(start)
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)

            now = time.perf_counter_ns()
            ticks = self.clock.advance(now - last)
            self.pan_with_keys((now - last) / NS_PER_SECOND)
            self.camera.clamp(self.view.bounds)
            self.update_hover()
            self.hud.update((now - last) / NS_PER_SECOND)
            last = now
            for _ in range(ticks):
                self.tick()

            self.draw(self.clock.alpha)
            present(self.internal, self.window.get_surface(), INK)
            self.window.flip()

            self.frames += 1
            self.fps.add(1, now)
            self.tps.add(ticks, now)
            if seconds is not None and now - start >= seconds * NS_PER_SECOND:
                self.running = False
            limiter.tick(self.max_fps)  # 0 means no cap

    def close(self) -> None:
        self.window.destroy()
        pygame.quit()
