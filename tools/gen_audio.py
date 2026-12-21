"""Makes every sound and song from scratch: python tools/gen_audio.py

Original music and effects, so there is nothing to license. Needs ffmpeg for the .ogg files.
Songs wrap around: notes that ring past the end are mixed into the start. Encoders pad the end
of a file, so songs run on for OVERRUN seconds and songs.json says where the game cuts them.
"""

import json
import math
import random
import subprocess
import sys
import tempfile
import wave
from array import array
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

AUDIO = Path(__file__).resolve().parents[1] / "assets" / "audio"
RATE = 22050
OVERRUN = 0.5
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def pitch(name: str) -> float:
    """Frequency of a note such as A4 or F#3."""
    sharp = "#" in name
    return 440 * 2 ** ((STEPS[name[0]] + sharp + 12 * int(name[-1]) - 57) / 12)


class Track:
    def __init__(self, seconds: float, loop: bool = False):
        self.length, self.loop = round(seconds * RATE), loop
        self.left, self.right = array("d", bytes(8 * self.length)), array("d", bytes(8 * self.length))

    def add(self, start: float, samples, gain: float = 1.0, pan: float = 0.0) -> None:
        """Mix samples in. pan runs from -1 (left) to 1 (right)."""
        at, a, b = round(start * RATE), gain * (1 - max(0, pan)), gain * (1 + min(0, pan))
        for i, value in enumerate(samples, at):
            if i >= self.length:
                if not self.loop:
                    break
                i %= self.length
            self.left[i] += a * value
            self.right[i] += b * value

    def echo(self, delays) -> None:
        for side, other in ((self.left, self.right), (self.right, self.left)):
            dry = side[:]
            for seconds, gain in delays:
                shift = round(seconds * RATE)
                for i in range(0 if self.loop else shift, self.length):
                    other[i] += gain * dry[i - shift]          # negative wraps, as it should

    def soften(self, amount: float) -> None:
        """A gentle low-pass filter."""
        for side in (self.left, self.right):
            last = side[-1] if self.loop else 0.0
            for i, value in enumerate(side):
                last += (value - last) * amount
                side[i] = last

    def save(self, name: str, peak: float) -> None:
        top = max(max(map(abs, self.left)), max(map(abs, self.right)))
        scale = 32767 * peak / top
        data = array("h", (round(v * scale) for pair in zip(self.left, self.right) for v in pair))
        if self.loop:
            data += data[:2 * round(OVERRUN * RATE)]
        AUDIO.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            wav = Path(folder) / f"{name}.wav"
            with wave.open(str(wav), "wb") as file:
                file.setnchannels(2)
                file.setsampwidth(2)
                file.setframerate(RATE)
                file.writeframes(data.tobytes())
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-map_metadata",
                            "-1", "-c:a", "libvorbis", "-q:a", "3", str(AUDIO / f"{name}.ogg")], check=True)


# Instruments: each returns a list of samples.

def pluck(freq: float, seconds: float, partials=((1, 1.0, 1.0), (3.0, 0.22, 3.0), (6.1, 0.05, 7.0)),
          fade: float = 3.2) -> list[float]:
    """Kalimba: a few sine waves that die out, the higher ones faster."""
    count = round(seconds * RATE)
    out = [0.0] * count
    for ratio, level, speed in partials:
        turn = math.tau * freq * ratio / RATE
        if turn > 2.6:
            continue
        shrink = math.exp(-fade * speed / RATE)
        a, b = 2 * shrink * math.cos(turn), -shrink * shrink
        now, before = shrink * math.sin(turn) * level, 0.0
        for i in range(1, count):
            out[i] += now
            now, before = a * now + b * before, now
    for i in range(min(60, count)):            # no click at the start or the end
        out[i] *= i / 60
        out[-1 - i] *= i / 60
    return out


def pad(freq: float, seconds: float, attack: float = 0.9, release: float = 1.2) -> list[float]:
    """Slow warm chord tone, two slightly detuned voices."""
    count, rise, fall = round(seconds * RATE), attack * RATE, release * RATE
    turns = [math.tau * freq * r / RATE for r in (0.9985, 1.0015)]
    high = 2 * turns[0]
    out = []
    for i in range(count):
        level = min(1.0, i / rise, (count - i) / fall)
        out.append(level * level * (math.sin(turns[0] * i) + math.sin(turns[1] * i)
                                    + 0.18 * math.sin(high * i)))
    return out


def noise(seconds: float, fade: float, soft: float, seed: int = 1) -> list[float]:
    rng, last, out = random.Random(seed), 0.0, []
    count = round(seconds * RATE)
    for i in range(count):
        last += (rng.uniform(-1, 1) - last) * soft
        out.append(last * math.exp(-fade * i / RATE) * min(1, i / 20, (count - i) / 60))
    return out


def slide(start: float, end: float, seconds: float, fade: float) -> list[float]:
    """A tone that glides, for pops and thuds."""
    count, phase, out = round(seconds * RATE), 0.0, []
    for i in range(count):
        phase += math.tau * (start + (end - start) * i / count) / RATE
        out.append(math.sin(phase) * math.exp(-fade * i / RATE) * min(1, i / 40, (count - i) / 60))
    return out


# Songs: one string per bar, eight slots each; "-" keeps ringing.

DAY = {
    "tempo": 82, "ring": 2.4, "pad": 0.10, "arp": 0.26,
    "chords": ("C3 E4 G4", "G2 D4 G4", "A2 C4 E4", "F2 C4 A4", "C3 E4 G4", "E2 B3 G4",
               "F2 A3 C4", "G2 B3 D4", "C3 E4 G4", "G2 D4 B4", "A2 E4 C4", "F2 A3 C4",
               "D3 F4 A4", "G2 B3 F4", "C3 G4 E4", "C3 E4 G4"),
    "melody": ("E5 - G5 - C6 - - G5", "D5 - G5 - B5 - - -", "C5 - E5 - A5 - G5 E5",
               "F5 - - A5 - - G5 -", "E5 - - G5 - C5 - -", "B4 - E5 - G5 - - -",
               "A4 - C5 - F5 - E5 -", "D5 - - - - - G5 -", "E5 - G5 - C6 - D6 -",
               "B5 - - G5 - - D5 -", "C5 - E5 - A5 - B5 -", "C6 - - A5 - - F5 -",
               "A5 - F5 - D5 - F5 -", "E5 - D5 - B4 - D5 -", "C5 - - - - - G4 -",
               "C5 - - - - - - -")}
NIGHT = {
    "tempo": 60, "ring": 3.6, "pad": 0.17, "arp": 0.13,
    "chords": ("A2 E4 C4", "F2 C4 A3", "C3 G3 E4", "G2 D4 B3", "A2 C4 G4", "F2 A3 E4",
               "D3 A3 F4", "E2 B3 G3", "F2 C4 A3", "G2 D4 B3", "C3 E4 G3", "A2 E4 C4"),
    "melody": ("- - E5 - - - - -", "- - C5 - - - A4 -", "- - - - G4 - - -", "- - D5 - - - B4 -",
               "- - C5 - E5 - - -", "- - - - A5 - G5 -", "- - F5 - - - - -", "- - E5 - B4 - - -",
               "- - - - C5 - A4 -", "- - B4 - D5 - - -", "- - G5 - - - E5 -", "- - - - - - - -")}


def make_song(name: str, song: dict) -> float:
    """Returns the length of the loop in seconds."""
    beat = 60 / song["tempo"]
    bar, slot = 4 * beat, beat / 2
    track = Track(bar * len(song["chords"]), loop=True)
    rng = random.Random(name)
    cache: dict[str, list[float]] = {}

    def tone(note: str) -> list[float]:
        if note not in cache:
            cache[note] = pluck(pitch(note), song["ring"])
        return cache[note]

    for i, (chord, melody) in enumerate(zip(song["chords"], song["melody"], strict=True)):
        start, notes = i * bar, chord.split()
        for note in notes[1:]:
            track.add(start - 0.2 if i else start, pad(pitch(note), bar + 1.0), song["pad"])
        track.add(start, pluck(pitch(notes[0]), bar, ((1, 1.0, 0.5), (2, 0.25, 1.2))), 0.42)
        for j, note in enumerate((notes[1], notes[2], notes[1], notes[2])):
            track.add(start + (2 * j + 1) * slot, tone(note), song["arp"] * rng.uniform(0.7, 1), 0.35)
        for j, note in enumerate(melody.split()):
            if note != "-":
                late = rng.uniform(0, 0.018)   # a touch of human timing
                track.add(start + j * slot + late, tone(note), rng.uniform(0.5, 0.66), -0.2)
    track.echo(((0.31, 0.22), (0.53, 0.12)))
    track.soften(0.55)
    track.save(name, 0.62)
    return track.length / RATE


# Effects

def make_effects() -> None:
    def effect(name, seconds, *parts, peak=0.7):
        track = Track(seconds)
        for start, samples, gain in parts:
            track.add(start, samples, gain)
        track.save(name, peak)

    effect("click", 0.07, (0, slide(900, 520, 0.05, 70), 1), (0, noise(0.02, 200, 0.6), 0.4), peak=0.35)
    effect("nope", 0.24, (0, pluck(196, 0.12, fade=20), 1), (0.1, pluck(165, 0.14, fade=20), 1),
           peak=0.45)
    for i, base in enumerate((150, 170, 135)):
        effect(f"plant_{i}", 0.2, (0, slide(base * 1.6, base * 0.7, 0.14, 26), 1),
               (0.01, noise(0.12, 45, 0.25, i), 1.6), peak=0.55)
    for i, (low, high) in enumerate((("G5", "C6"), ("A5", "D6"), ("E5", "A5"))):
        effect(f"harvest_{i}", 0.42, (0, slide(300, 720, 0.06, 30), 0.6),
               (0.03, pluck(pitch(low), 0.3, fade=12), 0.7), (0.09, pluck(pitch(high), 0.33, fade=11), 0.8),
               peak=0.5)
    bell = ((1, 1.0, 1.0), (2.76, 0.35, 1.6), (5.4, 0.12, 3.0))
    effect("coin", 0.55, (0, pluck(pitch("B5"), 0.2, bell, 14), 0.7),
           (0.07, pluck(pitch("E6"), 0.48, bell, 8), 1), peak=0.42)
    knock = ((1, 1.0, 1.0), (2.3, 0.5, 1.7), (3.9, 0.25, 2.5))
    effect("build", 0.4, (0, pluck(210, 0.12, knock, 38), 1), (0, noise(0.04, 90, 0.5), 0.8),
           (0.14, pluck(260, 0.2, knock, 34), 1), (0.14, noise(0.04, 90, 0.5, 2), 0.8), peak=0.7)
    effect("demolish", 0.5, *((t, noise(0.2, 24, s, i), 1.4) for i, (t, s) in
                              enumerate(((0, 0.2), (0.07, 0.35), (0.16, 0.15)))),
           (0, slide(170, 60, 0.3, 14), 0.8), peak=0.6)
    effect("goal", 1.5, *((0.11 * i, pluck(pitch(n), 1.0, fade=5), 0.8)
                          for i, n in enumerate(("C5", "E5", "G5", "C6"))),
           (0.44, pluck(pitch("E6"), 1.0, fade=4.5), 0.6), peak=0.55)
    effect("fella", 0.7, *((0.08 * i, pluck(pitch(n), 0.4, fade=9), 0.9)
                           for i, n in enumerate(("G5", "B5", "D6", "G6"))), peak=0.5)


def main() -> None:
    with ProcessPoolExecutor(3) as pool:
        songs = {name: pool.submit(make_song, name, song)
                 for name, song in (("music_day", DAY), ("music_night", NIGHT))}
        pool.submit(make_effects).result()
        lengths = {name: job.result() for name, job in songs.items()}
    (AUDIO / "songs.json").write_text(json.dumps(lengths, indent=2) + "\n", encoding="utf-8")
    for path in sorted(AUDIO.glob("*.ogg")):
        print(f"{path.name}: {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
