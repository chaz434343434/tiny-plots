"""Window, main loop and state wiring."""

import os
import time

# Without this, Windows display scaling (125%, 150%...) stretches and blurs the window.
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")

import pygame

from game.core.clock import NS_PER_SECOND, FixedClock
from game.render.viewport import INTERNAL_SIZE, fit, present

TITLE = "Tiny Plots"
WINDOW_SIZE = (1280, 720)
MAX_FPS = 120  # rendering cap; logic speed does not depend on it

SKY = (139, 178, 142)
BARS = (43, 38, 48)
TEXT = (255, 246, 224)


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
        self.max_fps = max_fps
        self.show_debug = False
        self.running = True
        self.frames = 0

    def handle_event(self, event: pygame.Event) -> None:
        if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
            self.running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
            self.show_debug = not self.show_debug

    def tick(self) -> None:
        """One 20 Hz logic step. The world updates here from Phase 3 on."""

    def draw(self, alpha: float) -> None:
        """Draw one frame. `alpha` blends moving things between two ticks."""
        self.internal.fill(SKY)
        if self.show_debug:
            scale, _ = fit(self.window.size)
            lines = (
                f"FPS {self.fps.rate:.0f}",
                f"Ticks/s {self.tps.rate:.1f}  total {self.clock.total_ticks}",
                f"Scale {scale}x",
            )
            for i, line in enumerate(lines):
                self.internal.blit(self.font.render(line, False, TEXT), (4, 4 + i * 12))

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
            last = now
            for _ in range(ticks):
                self.tick()

            self.draw(self.clock.alpha)
            present(self.internal, self.window.get_surface(), BARS)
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
