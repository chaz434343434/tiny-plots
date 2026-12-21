"""Window, main loop and state wiring."""

import os
import time

# Without this, Windows display scaling (125%, 150%...) stretches and blurs the window.
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")

import pygame

from game.core.clock import NS_PER_SECOND, TICK_RATE, FixedClock
from game.core.offline import catch_up
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.render.camera import PAN_SPEED, ZOOMS, Camera
from game.render.daylight import NightLight, day_share, sun_shear
from game.render.fella_view import FellaView
from game.render.palette import CREAM, INK, VOID
from game.render.particles import Particles
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE, fit, present, window_to_internal
from game.render.world_view import WorldView, load_item_sprites
from game.ui.game_menu import SaveInfo
from game.ui.root import MENU_WIDTH, MENUS, GameUi
from game.ui.tools import Tool

TITLE = "Tiny Plots"
WINDOW_SIZE = (1280, 720)
SLOW_TICK_MS = 0.5 * 1000 / TICK_RATE     # half the time there is for one tick
WARN_EVERY = 60 * TICK_RATE
AUTOSAVE_SECONDS = 60
MAX_FPS = 120  # rendering cap; logic speed does not depend on it

ZOOM_KEYS = {pygame.K_EQUALS: 1, pygame.K_PLUS: 1, pygame.K_KP_PLUS: 1,
             pygame.K_MINUS: -1, pygame.K_KP_MINUS: -1}
TURN_KEYS = {pygame.K_q: 1, pygame.K_e: -1}
TURN_DELAY, TURN_REPEAT = 0.25, 0.07       # seconds, while a turn key is held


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
    def __init__(self, max_fps: int = MAX_FPS, hidden: bool = False,
                 store: SaveStore | None = None):
        """Without a store the game starts fresh and never touches the disk."""
        pygame.init()
        self.window = pygame.Window(TITLE, WINDOW_SIZE, resizable=True, hidden=hidden)
        self.window.minimum_size = INTERNAL_SIZE
        self.internal = pygame.Surface(INTERNAL_SIZE)
        self.clock = FixedClock()
        self.store = store
        self.sim, extra, summary, note = self.load()
        items = load_item_sprites(self.sim.economy.items)
        self.view = WorldView(self.sim.world, items, self.sim.production)
        self.fella_view = FellaView(self.sim, items)
        self.saving = SaveInfo(store.folder if store else None, self.save)
        self.save_in = AUTOSAVE_SECONDS
        self.ui = GameUi(self.sim, items, self.saving)
        if summary:
            self.ui.show_away(summary)
        if note:
            for line in reversed(note.split("\n")):
                self.ui.hud.say(line, 12)
        # A little left of center, so an open menu does not cover the first farm.
        self.camera = Camera(self.view.bounds[0] / 2 - 18, self.view.bounds[1] / 2, zoom=2)
        self.restore_view(extra.get("view"))
        self.renderer = Renderer(self.camera)
        self.particles = Particles(self.sim)
        self.night = NightLight(INTERNAL_SIZE)
        self.turn_wait = 0.0       # seconds until a held Q or E turns the view again
        self.hovered = None        # the Tile under the mouse, if any
        self.dragging = False      # a tool is being dragged across the world
        self.draw_ms = 0.0
        self.tick_ms = 0.0         # smoothed time of one logic step
        self.warn_at = 0           # earliest tick for the next slowness warning
        self.max_fps = max_fps
        self.show_debug = False
        self.running = True
        self.frames = 0

    # Saving

    def load(self) -> tuple:
        """(simulation, extra data, offline summary or None, note for the player)"""
        loaded, note = self.store.load() if self.store else (None, "")
        if loaded is None:
            return Simulation(), {}, None, note
        summary = catch_up(loaded.sim, time.time() - loaded.saved_at)
        return loaded.sim, loaded.extra, summary, note

    def save(self) -> bool:
        if self.store is None:
            return False
        self.save_in = AUTOSAVE_SECONDS
        view = [self.camera.x, self.camera.y, self.camera.zoom, self.camera.turn]
        try:
            self.store.save(self.sim, {"view": view})
        except OSError as error:               # full or missing disk: keep playing
            self.saving.problem = str(error)
            self.ui.hud.say("Could not save the farm!", 8)
            return False
        self.saving.saved_at, self.saving.problem = time.time(), ""
        return True

    def restore_view(self, view) -> None:
        try:
            x, y, zoom, turn = view
            if zoom in ZOOMS:
                self.camera.x, self.camera.y, self.camera.zoom = float(x), float(y), zoom
                self.camera.rotate(int(turn))
        except (TypeError, ValueError):
            pass                               # a nicety, not worth losing a farm over

    # Input

    def handle_event(self, event: pygame.Event) -> None:
        if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
            self.running = False
        elif event.type == pygame.KEYDOWN:
            self.handle_key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == pygame.BUTTON_LEFT:
            self.press(self.mouse_pos())
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == pygame.BUTTON_RIGHT:
            self.ui.back()
        elif event.type == pygame.MOUSEBUTTONUP and event.button == pygame.BUTTON_LEFT:
            self.dragging = False
            self.ui.release()
        elif event.type == pygame.MOUSEWHEEL:
            pos = self.mouse_pos()
            if not self.ui.wheel(pos, event.y):
                self.camera.step_zoom(event.y, pos)
        elif event.type == pygame.MOUSEMOTION and event.buttons[1]:
            scale, _ = fit(self.window.size)
            self.camera.pan(-event.rel[0] / scale, -event.rel[1] / scale)

    def handle_key(self, key: int) -> None:
        if key == pygame.K_F3:
            self.show_debug = not self.show_debug
        elif key == pygame.K_ESCAPE:
            self.ui.back()
        elif key in ZOOM_KEYS:
            self.camera.step_zoom(ZOOM_KEYS[key])
        elif key in TURN_KEYS:
            self.camera.rotate(TURN_KEYS[key])
            self.turn_wait = TURN_DELAY
        elif 0 <= key - pygame.K_1 < len(MENUS):
            self.ui.toggle(MENUS[key - pygame.K_1])

    def press(self, pos: tuple[int, int] | None) -> None:
        """A left click. The UI gets it first; only clicks it leaves reach the world."""
        if pos is None or self.ui.click(pos):
            return
        self.update_hover()
        if self.ui.tools.tool is not Tool.NONE:
            if self.hovered:
                self.dragging = True
                self.ui.tools.use(self.hovered)
            return
        fella = self.fella_view.fella_at(self.camera, pos)
        if fella:
            self.ui.open_fella(fella.id)
        elif self.hovered and self.hovered.planned:
            self.ui.open("Seeds")
        elif self.hovered and self.hovered.occupant:
            self.ui.open_building(self.hovered.occupant)

    def update_hover(self) -> None:
        """Find the tile under the mouse. A dragged tool acts on each new tile."""
        before = self.hovered
        pos = self.mouse_pos()
        self.ui.drag(pos)
        self.hovered = None if self.ui.contains(pos) else self.view.tile_at(self.camera, pos)
        if self.dragging and self.hovered and self.hovered is not before:
            self.ui.tools.use(self.hovered, dragging=True)

    def mouse_pos(self) -> tuple[int, int] | None:
        """Mouse position on the internal surface, or None when it is elsewhere."""
        if not pygame.mouse.get_focused():
            return None
        return window_to_internal(pygame.mouse.get_pos(), self.window.size)

    def move_with_keys(self, seconds: float) -> None:
        keys = pygame.key.get_pressed()
        move = pygame.Vector2(keys[pygame.K_d] - keys[pygame.K_a],
                              keys[pygame.K_s] - keys[pygame.K_w])
        if move:
            move.scale_to_length(PAN_SPEED * min(seconds, 0.1))
            self.camera.pan(move.x, move.y)
        turn = keys[pygame.K_q] - keys[pygame.K_e]
        self.turn_wait -= seconds
        if turn and self.turn_wait <= 0:
            self.camera.rotate(turn)
            self.turn_wait = TURN_REPEAT

    # Frame

    def tick(self) -> None:
        """One 20 Hz logic step."""
        start = time.perf_counter()
        self.sim.tick()
        self.tick_ms += ((time.perf_counter() - start) * 1000 - self.tick_ms) * 0.02
        if self.tick_ms > SLOW_TICK_MS and self.sim.ticks >= self.warn_at:
            self.warn_at = self.sim.ticks + WARN_EVERY
            self.ui.hud.say(f"{len(self.sim.fellas)} fellas slow this PC down", 5)

    def draw(self, alpha: float) -> None:
        """Draw one frame. `alpha` blends moving things between two ticks."""
        start = time.perf_counter()
        self.internal.fill(VOID)
        tools = self.ui.tools
        ok = None
        if self.hovered and tools.tool is not Tool.NONE:
            ok = not tools.why_not(self.hovered)
        time_of_day = day_share(self.sim.ticks / TICK_RATE)
        self.view.sun = sun_shear(time_of_day)
        self.view.queue(self.renderer, self.hovered, ok, tools.ghost)
        self.fella_view.queue(self.renderer, alpha, self.view.sun)
        self.renderer.flush(self.internal)
        self.particles.draw(self.internal, self.camera)
        self.night.apply(self.internal, time_of_day, self.view.lamps(self.camera),
                         self.camera.zoom)
        self.ui.draw(self.internal, self.mouse_pos(), self.hovered)
        self.draw_ms += ((time.perf_counter() - start) * 1000 - self.draw_ms) * 0.05
        if self.show_debug:
            self.draw_debug()

    def draw_debug(self) -> None:
        scale, _ = fit(self.window.size)
        lines = [f"FPS {self.fps.rate:.0f}",
                 f"Ticks/s {self.tps.rate:.1f}, total {self.clock.total_ticks}",
                 f"Scale {scale}x, zoom {self.camera.zoom}x",
                 f"Sprites {self.renderer.drawn}, draw {self.draw_ms:.2f} ms, tick {self.tick_ms:.2f} ms",
                 f"Bake cache {self.cache_rate():.2f}% hits, {StackSprite.misses} baked"]
        for fella in self.sim.fellas[:8]:
            job = f" {fella.task.type.value}" if fella.task else ""
            lines.append(f"{fella.name}: {fella.state.value}{job}")
        if self.hovered:
            tile = self.hovered
            lines.append(f"Tile {tile.x},{tile.y} {tile.ground_type}, "
                         f"{'owned' if tile.owned else 'locked'}")
        image = self.ui.skin.font.render("\n".join(lines), CREAM)
        x = MENU_WIDTH + 8 if self.ui.menu else 4
        self.internal.fill(INK, (x, 30, image.get_width() + 6, image.get_height() + 6))
        self.internal.blit(image, (x + 3, 33))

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
            elapsed = (now - last) / NS_PER_SECOND
            last = now
            self.move_with_keys(elapsed)
            self.camera.clamp(self.view.bounds)
            self.update_hover()
            for _ in range(ticks):
                self.tick()
            self.view.update(elapsed)
            self.particles.update(elapsed)
            self.ui.update(elapsed)
            self.save_in -= elapsed
            if self.save_in <= 0:
                self.save()

            self.draw(self.clock.alpha)
            present(self.internal, self.window.get_surface(), INK)
            self.window.flip()

            self.frames += 1
            self.fps.add(1, now)
            self.tps.add(ticks, now)
            if seconds is not None and now - start >= seconds * NS_PER_SECOND:
                self.running = False
            limiter.tick(self.max_fps)  # 0 means no cap
        self.save()                     # not after a crash: the last autosave is safer then

    def close(self) -> None:
        self.window.destroy()
        pygame.quit()
