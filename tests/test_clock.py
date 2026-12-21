import random
import subprocess
import sys
from pathlib import Path

import pytest

from game.core.clock import NS_PER_SECOND, FixedClock


@pytest.mark.parametrize("fps", [7, 20, 30, 59, 60, 144, 1000])
def test_exactly_20_ticks_every_second_at_any_fps(fps):
    clock = FixedClock()
    for second in range(1, 61):
        for i in range(fps):
            # Frame lengths that add up to exactly one second.
            clock.advance(NS_PER_SECOND * (i + 1) // fps - NS_PER_SECOND * i // fps)
        assert clock.total_ticks == 20 * second


def test_irregular_frames_lose_no_time():
    rng = random.Random(1)
    clock = FixedClock()
    elapsed = 0
    for _ in range(10_000):
        frame = rng.randrange(0, 200_000_000)
        elapsed += frame
        clock.advance(frame)
        assert 0 <= clock.alpha < 1
    assert clock.total_ticks == elapsed // clock.tick_ns


def test_alpha_is_the_fraction_of_the_next_tick():
    clock = FixedClock()
    assert clock.advance(75_000_000) == 1
    assert clock.alpha == 0.5


def test_long_stall_is_clamped():
    clock = FixedClock()
    assert clock.advance(60 * NS_PER_SECOND) == 5
    assert clock.advance(-1) == 0


def test_uneven_tick_rate_is_rejected():
    for rate in (0, -20, 3):
        with pytest.raises(ValueError):
            FixedClock(rate)


def test_core_does_not_import_pygame():
    code = ("import importlib, pkgutil, sys, game.core as c\n"
            "for m in pkgutil.iter_modules(c.__path__): importlib.import_module('game.core.' + m.name)\n"
            "sys.exit('pygame' in sys.modules)")
    root = Path(__file__).resolve().parents[1]  # so it works from any folder
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0
