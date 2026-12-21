"""Window, main loop and state wiring."""

import os
import time
from dataclasses import replace

# Without this, Windows display scaling (125%, 150%...) stretches and blurs the window.
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")

import pygame

from game.audio import Audio
from game.core.clock import NS_PER_SECOND, TICK_RATE, FixedClock
from game.core.hints import Hints
from game.core.offline import catch_up
from game.core.paths import resource_path
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.render.camera import PAN_SPEED, ZOOMS, Camera
from game.render.daylight import NightLight, day_share, sun_shear
from game.render.fella_view import FellaView
from game.render.palette import CREAM, INK, VOID
from game.render.particles import Particles
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import (INTERNAL_SIZE, fit, present, ui_layout, window_to_internal,
                                  window_to_ui)
from game.render.world_view import WorldView, load_item_sprites
from game.report import open_report, write_report
from game.settings import MENU_SIZES, Settings, SettingsFile
from game.ui.game_menu import SaveInfo
from game.ui.root import MENU_WIDTH, MENUS, GameUi
from game.ui.screens import Actions
from game.ui.tools import Tool

TITLE = "Tiny Plots"
WINDOW_SIZE = (1280, 720)
SLOW_TICK_MS = 0.5 * 1000 / TICK_RATE     # half the time there is for one tick
WARN_EVERY = 60 * TICK_RATE
EVENING, MORNING = 0.68, 0.98             # shares of the day between which night music plays
MAX_FPS = 120  # rendering cap; logic speed does not depend on it

ZOOM_KEYS = {pygame.K_EQUALS: 1, pygame.K_PLUS: 1, pygame.K_KP_PLUS: 1,
             pygame.K_MINUS: -1, pygame.K_KP_MINUS: -1}
TURN_KEYS = {pygame.K_q: 1, pygame.K_e: -1}
TURN_DELAY, TURN_REPEAT = 0.25, 0.07       # seconds, while a turn key is held


def busy_parts(image: pygame.Surface) -> list[pygame.Rect]:
    """The used areas of the menu surface, looked for in 16 parts. Most of it is empty,
    and scaling and blending all of it would be slow."""
    width, height = image.get_size()
    w, h = -(-width // 4), -(-height // 4)
    parts = []
    for x in range(0, width, w):
        for y in range(0, height, h):
            cell = pygame.Rect(x, y, w, h).clip(image.get_rect())
            used = image.subsurface(cell).get_bounding_rect()
            if used:
                parts.append(used.move(cell.topleft))
    return parts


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
                 store: SaveStore | None = None, settings_file: SettingsFile | None = None,
                 title: bool = False, sim: Simulation | None = None):
        """Without a store the game starts fresh (or with `sim`) and never touches the disk."""
        pygame.init()
        self.window = pygame.Window(TITLE, WINDOW_SIZE, resizable=True, hidden=hidden)
        self.window.minimum_size = INTERNAL_SIZE
        self.window.set_icon(pygame.image.load(resource_path("assets", "ui", "icon.png")))
        self.hidden = hidden
        self.internal = pygame.Surface(INTERNAL_SIZE)
        self.menus_image: pygame.Surface | None = None     # only when menus are smaller
        self.clock = FixedClock()
        self.alpha = 0.0           # how far between two ticks; stands still while paused
        self.store, self.settings_file = store, settings_file
        self.settings = settings_file.load() if settings_file else Settings()
        self.settings_applied = Settings()
        self.settings_written = replace(self.settings)
        self.audio = Audio(self.settings, enabled=not hidden
                           or os.environ.get("SDL_AUDIODRIVER") == "dummy")
        self.night = NightLight(INTERNAL_SIZE)
        self.turn_wait = 0.0       # seconds until a held Q or E turns the view again
        self.draw_ms = 0.0
        self.tick_ms = 0.0         # smoothed time of one logic step
        self.max_fps = max_fps
        self.show_debug = False
        self.running = True
        self.frames = 0

        loaded, self.note = store.load() if store else (None, "")
        self.away_since = loaded.saved_at if loaded else None      # the farm rests since then
        self.start(loaded.sim if loaded else sim or Simulation(), loaded.extra if loaded else {})
        if title:
            self.ui.show_title(loaded is not None)
        else:
            self.play()

    def start(self, sim: Simulation, extra: dict) -> None:
        """Show this farm."""
        self.sim = sim
        items = load_item_sprites(sim.economy.items)
        self.view = WorldView(sim.world, items, sim.production)
        self.view.poll_seconds = 1 / TICK_RATE
        self.fella_view = FellaView(sim, items)
        self.saving = SaveInfo(self.store.folder if self.store else None, self.save)
        self.save_in = self.settings.autosave
        self.hints = Hints(sim, extra.get("hint"), extra.get("hint_base"))
        self.ui = GameUi(sim, items, self.saving, self.settings,
                         Actions(self.play, self.new_farm, self.to_title, self.quit, self.report_bug),
                         self.hints, self.audio.play)
        # A little off center, so neither an open menu nor a hint covers the first farm.
        self.camera = Camera(self.view.bounds[0] / 2 - 18, self.view.bounds[1] / 2 + 12, zoom=2)
        self.restore_view(extra.get("view"))
        self.renderer = Renderer(self.camera)
        self.particles = Particles(sim, self.audio.play)
        self.hovered = None        # the Tile under the mouse, if any
        self.dragging = False      # a tool is being dragged across the world
        self.warn_at = 0           # earliest tick for the next slowness warning
        self.apply_settings()

    # Title screen and settings

    def play(self) -> None:
        """Leave the title screen. The time since the farm was last played counts as away."""
        self.ui.close_popups()
        if self.away_since is not None:
            summary = catch_up(self.sim, time.time() - self.away_since)
            self.away_since = None
            self.ui.hud.catch_up()
            if summary:
                self.ui.show_away(summary)
        if self.note:
            for line in reversed(self.note.split("\n")):
                self.ui.hud.say(line, 12)
            self.note = ""

    def new_farm(self) -> None:
        """Keep the old farm in a folder of its own and begin again."""
        try:
            if self.store:
                self.store.set_aside()
        except OSError:
            self.ui.show_title(True, "Could not move the old farm, so nothing was changed.")
            return
        self.away_since, self.note = None, ""
        self.start(Simulation(), {})
        self.save()

    def to_title(self) -> None:
        if self.store and not self.save():     # stay, or quitting there would lose the farm
            self.ui.close_popups()
            return
        self.away_since = time.time()
        self.ui.show_title(True)

    def quit(self) -> None:
        self.running = False

    def report_bug(self) -> None:
        """Write the report and open it for the player to fill in."""
        if self.store is None:
            self.ui.hud.say("Not while saving is off", 4)
            return
        try:
            open_report(write_report(self.store.folder, self.sim, self.settings,
                                     self.window.size, self.tick_ms, self.draw_ms))
        except OSError:
            self.ui.hud.say("Could not write the report!", 6)

    def apply_settings(self) -> None:
        """Whatever changed takes effect at once. Audio and menus read the settings directly."""
        settings = self.settings
        self.view.still = self.particles.still = settings.reduced_motion
        self.save_in = min(self.save_in, settings.autosave)
        if settings.fullscreen != self.settings_applied.fullscreen and not self.hidden:
            if settings.fullscreen:
                self.window.set_fullscreen(True)
            else:
                self.window.set_windowed()
        self.settings_applied = replace(settings)

    def write_settings(self) -> None:
        if self.settings_file and self.settings != self.settings_written:
            self.settings_file.save(self.settings)
            self.settings_written = replace(self.settings)

    # Saving

    def save(self) -> bool:
        if self.store is None:
            return False
        self.save_in = self.settings.autosave
        view = [self.camera.x, self.camera.y, self.camera.zoom, self.camera.turn]
        try:
            self.store.save(self.sim, {"view": view, "hint": self.hints.step,
                                       "hint_base": self.hints.base})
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
            self.press()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == pygame.BUTTON_RIGHT:
            self.ui.back()
        elif event.type == pygame.MOUSEBUTTONUP and event.button == pygame.BUTTON_LEFT:
            self.dragging = False
            self.ui.release()
        elif event.type == pygame.MOUSEWHEEL:
            if not self.ui.wheel(self.ui_mouse(), event.y) and not self.ui.popup:
                self.camera.step_zoom(event.y, self.mouse_pos())
        elif event.type == pygame.MOUSEMOTION and event.buttons[1] and not self.ui.popup:
            scale, _ = fit(self.window.size)
            self.camera.pan(-event.rel[0] / scale, -event.rel[1] / scale)

    def handle_key(self, key: int) -> None:
        if key == pygame.K_F3:
            self.show_debug = not self.show_debug
        elif key == pygame.K_F11:
            self.settings.fullscreen = not self.settings.fullscreen
        elif key == pygame.K_ESCAPE:
            if not self.ui.back():
                self.ui.show_pause()
        elif self.ui.popup:
            return
        elif key == pygame.K_g:
            self.ui.show_guide()
        elif key in ZOOM_KEYS:
            self.camera.step_zoom(ZOOM_KEYS[key])
        elif key in TURN_KEYS:
            self.camera.rotate(TURN_KEYS[key])
            self.turn_wait = TURN_DELAY
        elif 0 <= key - pygame.K_1 < len(MENUS):
            self.ui.toggle(MENUS[key - pygame.K_1])

    def press(self) -> None:
        """A left click. The UI gets it first; only clicks it leaves reach the world."""
        pos = self.mouse_pos()
        if pos is None or self.ui.click(self.ui_mouse()):
            return
        self.update_hover()
        if self.ui.tools.tool is not Tool.NONE:
            if self.hovered:
                self.dragging = True
                self.use_tool()
            return
        fella = self.fella_view.fella_at(self.camera, pos)
        if fella:
            self.ui.open_fella(fella.id)
        elif self.hovered and self.hovered.planned:
            self.ui.open("Seeds")
        elif self.hovered and self.hovered.occupant:
            self.ui.open_building(self.hovered.occupant)

    def use_tool(self, dragging: bool = False) -> None:
        """Building and demolishing are heard through Simulation.events instead."""
        tool = self.ui.tools.tool
        if not self.ui.tools.use(self.hovered, dragging):
            if not dragging:
                self.audio.play("nope")
        elif tool not in (Tool.BUILD, Tool.DEMOLISH):
            self.audio.play("build" if tool is Tool.LAND else "click")

    def update_hover(self) -> None:
        """Find the tile under the mouse. A dragged tool acts on each new tile."""
        before = self.hovered
        pos, over = self.mouse_pos(), self.ui_mouse()
        self.ui.drag(over)
        self.hovered = None if self.ui.contains(over) else self.view.tile_at(self.camera, pos)
        if self.dragging and self.hovered and self.hovered is not before:
            self.use_tool(dragging=True)

    def mouse_pos(self) -> tuple[int, int] | None:
        """Mouse position on the internal surface, or None when it is elsewhere."""
        if not pygame.mouse.get_focused():
            return None
        return window_to_internal(pygame.mouse.get_pos(), self.window.size)

    @property
    def smaller(self) -> int:
        """How many whole steps smaller than the world the menus are drawn."""
        return MENU_SIZES.index(self.settings.menu_size)

    def ui_mouse(self) -> tuple[int, int] | None:
        """Mouse position in menu pixels, or None when it is elsewhere."""
        if not pygame.mouse.get_focused():
            return None
        return window_to_ui(pygame.mouse.get_pos(), self.window.size, self.smaller)

    def move_with_keys(self, seconds: float) -> None:
        if self.ui.popup:
            return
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
        self.draw_menus()
        self.draw_ms += ((time.perf_counter() - start) * 1000 - self.draw_ms) * 0.05
        if self.show_debug:
            self.draw_debug()

    def draw_menus(self) -> None:
        """Right onto the world image, or onto a finer one when the menus are smaller."""
        size = ui_layout(self.window.size, self.smaller)[1]
        if size != self.ui.size:
            self.ui.resize(size)
            self.ui.update(0)
        if size == INTERNAL_SIZE:
            self.menus_image, target = None, self.internal
        else:
            if self.menus_image is None or self.menus_image.get_size() != size:
                self.menus_image = pygame.Surface(size, pygame.SRCALPHA)
            target = self.menus_image
            target.fill((0, 0, 0, 0))
        self.ui.draw(target, self.ui_mouse(), self.hovered)

    def show(self, target: pygame.Surface) -> None:
        """Put the finished frame on the window."""
        present(self.internal, target, INK)
        if self.menus_image:
            scale, _ = ui_layout(target.get_size(), self.smaller)
            left, top = fit(target.get_size())[1].topleft
            for part in busy_parts(self.menus_image):
                image = pygame.transform.scale_by(self.menus_image.subsurface(part), scale)
                target.blit(image, (left + part.x * scale, top + part.y * scale))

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
            if not self.ui.paused:
                for _ in range(ticks):
                    self.tick()
                self.alpha = self.clock.alpha
                self.particles.update(elapsed)
            self.view.update(elapsed)
            self.ui.update(elapsed)
            if self.settings != self.settings_applied:
                self.apply_settings()
            if not pygame.mouse.get_pressed()[0]:              # not at every step of a slider
                self.write_settings()
            share = day_share(self.sim.ticks / TICK_RATE)
            self.audio.update(elapsed, EVENING <= share < MORNING)
            if not self.ui.on_title:
                self.save_in -= elapsed
                if self.save_in <= 0:
                    self.save()

            self.draw(self.alpha)
            self.show(self.window.get_surface())
            self.window.flip()

            self.frames += 1
            self.fps.add(1, now)
            self.tps.add(ticks, now)
            if seconds is not None and now - start >= seconds * NS_PER_SECOND:
                self.running = False
            limiter.tick(self.max_fps)  # 0 means no cap
        self.write_settings()
        if not self.ui.on_title:        # there the farm is saved already, and rests since then
            self.save()                 # not after a crash: the last autosave is safer then

    def close(self) -> None:
        self.audio.stop()
        self.window.destroy()
        pygame.quit()
