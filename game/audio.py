"""Plays effects and music. Two buses, sfx and music, both under one master volume.

Everything still works, silently, when there is no sound device.
"""

import json
import time
from pathlib import Path

import pygame

from game.core.paths import resource_path
from game.settings import Settings

AUDIO = resource_path("assets", "audio")
SONGS = ("music_day", "music_night")
FADE_SECONDS = 4.0
# Shortest time between two plays of the same effect, so a busy farm is not a racket.
GAPS = {"plant": 0.12, "harvest": 0.1, "coin": 1.0, "click": 0.03, "build": 0.05}
LEVELS = {"plant": 0.5, "harvest": 0.6, "coin": 0.6}     # things that happen all the time


def load_loop(path: Path, seconds: float) -> pygame.mixer.Sound:
    """Cut a song at its exact end, so it repeats without a gap or a click."""
    rate, bits, channels = pygame.mixer.get_init()
    raw = pygame.mixer.Sound(path).get_raw()
    return pygame.mixer.Sound(buffer=raw[:round(seconds * rate) * channels * abs(bits) // 8])


class Audio:
    def __init__(self, settings: Settings, enabled: bool = True):
        self.settings = settings
        self.effects: dict[str, list[pygame.mixer.Sound]] = {}
        self.songs: dict[str, pygame.mixer.Sound] = {}
        self.levels = dict.fromkeys(SONGS, 0.0)        # crossfade, 0 to 1
        self.song = SONGS[0]
        self._played: dict[str, float] = {}
        self._turn = 0
        self.on = enabled and self._start()

    def _start(self) -> bool:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.set_num_channels(16)
            pygame.mixer.set_reserved(len(SONGS))
            for path in sorted(AUDIO.glob("*.ogg")):
                if path.stem not in SONGS:
                    name = path.stem.rstrip("0123456789").rstrip("_")
                    self.effects.setdefault(name, []).append(pygame.mixer.Sound(path))
            lengths = json.loads((AUDIO / "songs.json").read_text(encoding="utf-8"))
            for i, song in enumerate(SONGS):
                self.songs[song] = sound = load_loop(AUDIO / f"{song}.ogg", lengths[song])
                sound.set_volume(0)
                pygame.mixer.Channel(i).play(sound, loops=-1)
        except (pygame.error, FileNotFoundError, NotImplementedError):
            return False
        return True

    def play(self, name: str) -> bool:
        """Play an effect; takes turns when there are several versions of it."""
        now = time.monotonic()
        if not self.on or now - self._played.get(name, -9.0) < GAPS.get(name, 0.0):
            return False
        volume = self.settings.master * self.settings.sfx * LEVELS.get(name, 1.0)
        versions = self.effects.get(name)
        if not versions or volume <= 0:
            return False
        self._played[name] = now
        self._turn += 1
        sound = versions[self._turn % len(versions)]
        sound.set_volume(volume)
        return sound.play() is not None        # None when all channels are busy

    def update(self, seconds: float, night: bool) -> None:
        """Fade toward the song that fits the time of day."""
        self.song = SONGS[night]
        for name, level in self.levels.items():
            step = seconds / FADE_SECONDS * (1 if name == self.song else -1)
            self.levels[name] = max(0.0, min(1.0, level + step))
            if self.on:
                self.songs[name].set_volume(
                    self.levels[name] * self.settings.music * self.settings.master)

    def stop(self) -> None:
        if self.on:
            if pygame.mixer.get_init():     # another App may have closed it
                pygame.mixer.stop()
            self.on = False
