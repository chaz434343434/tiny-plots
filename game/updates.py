"""The packaged game replaces itself with the newest release from GitHub.

tools/publish.py puts three files into every release: the program, the zip for new players, and
latest.json with the version, size and SHA-256 of the program. The download happens in the
background, next to the program. It only takes its place after the game has closed, because a
running program still reads from its own file.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from game.core.paths import FROZEN
from game.version import UPDATE_URL, VERSION

CHECK_EVERY = 6 * 3600     # seconds; a farm on the desktop may run for days
TIMEOUT = 20
MOST = 300 * 2**20         # bytes; anything bigger is a mistake
IDLE, CHECKING, LOADING, READY, NEWEST, FAILED = range(6)


def numbers(version: str) -> tuple[int, ...]:
    """1.10.0 is newer than 1.9.0."""
    if not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version):
        raise ValueError(f"not a version: {version!r}")
    return tuple(map(int, version.split(".")))


class Updater:
    def __init__(self, exe: Path, base: str = UPDATE_URL, version: str = VERSION):
        self.exe, self.base, self.version = Path(exe), base, version
        self.new = self.exe.with_name(self.exe.name + ".new")
        self.old = self.exe.with_name(self.exe.name + ".old")
        self.state, self.share = IDLE, 0.0     # share of the download that is done
        self.found = ""                        # the version that is ready
        self.problem = ""
        self.next_check = 0.0
        self.thread: threading.Thread | None = None
        self.just_updated = self.old.exists()

    # Looking for a new version

    def check(self) -> None:
        """Look for a newer version and download it, without holding up the game."""
        if self.state in (CHECKING, LOADING, READY):
            return
        self.state = CHECKING
        self.next_check = time.monotonic() + CHECK_EVERY
        self.thread = threading.Thread(target=self._check, daemon=True)
        self.thread.start()

    def poll(self, automatic: bool) -> None:
        """Call this often: it checks when it is time to."""
        if automatic and time.monotonic() >= self.next_check:
            self.check()

    def wait(self, seconds: float) -> bool:
        """Give a running check this long. True if an update is ready."""
        if self.thread:
            self.thread.join(seconds)
        return self.state == READY

    def _open(self, path: str):
        request = urllib.request.Request(f"{self.base}/{path}",
                                         headers={"User-Agent": "TinyPlots"})
        return urllib.request.urlopen(request, timeout=TIMEOUT)

    def _check(self) -> None:
        try:
            self._forget_old()
            with self._open("latest/download/latest.json") as answer:
                latest = json.loads(answer.read(10_000))
            version, size, digest = latest["version"], latest["size"], latest["sha256"]
            if numbers(version) <= numbers(self.version):
                self.state = NEWEST
                return
            if type(size) is not int or not 0 < size <= MOST:
                raise ValueError(f"odd size: {size!r}")
            self.share, self.state = 0.0, LOADING
            self._download(f"download/v{version}/TinyPlots.exe", size, digest)
            self.found, self.state = version, READY
        except Exception as error:             # no internet, a full disk, a broken file: play on
            self.problem, self.state = str(error), FAILED

    def _download(self, path: str, size: int, digest: str) -> None:
        done, sha = 0, hashlib.sha256()
        try:
            with self._open(path) as answer, open(self.new, "wb") as file:
                while piece := answer.read(2**16):
                    done += len(piece)
                    if done > size:
                        break
                    sha.update(piece)
                    file.write(piece)
                    self.share = done / size
            if done != size or sha.hexdigest() != digest:
                raise ValueError("the download is damaged")
        except BaseException:
            self.new.unlink(missing_ok=True)
            raise

    def _forget_old(self) -> None:
        """The version before this one. It was kept until this one ran."""
        for _ in range(20):                    # it may still be closing
            try:
                self.old.unlink(missing_ok=True)
                return
            except OSError:
                time.sleep(0.5)

    # Taking its place

    def install(self) -> bool:
        """Swap the files. Only call this when the game is about to end."""
        if self.state != READY:
            return False
        try:
            os.replace(self.exe, self.old)     # Windows allows this while it runs
        except OSError as error:
            self.problem, self.state = str(error), FAILED
            return False
        try:
            os.replace(self.new, self.exe)
        except OSError as error:
            os.replace(self.old, self.exe)     # as it was
            self.problem, self.state = str(error), FAILED
            return False
        self.state = NEWEST
        return True

    def launch(self, arguments: list[str]) -> None:
        # Without this, the new program would use the unpacked files of the old one.
        environment = os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}
        subprocess.Popen([self.exe, *arguments], env=environment, close_fds=True)

    # For the menu

    @property
    def text(self) -> str:
        return {IDLE: "Check for updates", CHECKING: "Checking...",
                LOADING: f"Downloading {self.share:.0%}", READY: "Restart to update",
                NEWEST: f"Up to date ({self.version})",
                FAILED: "Update failed, retry"}[self.state]

    @property
    def can_press(self) -> bool:
        return self.state not in (CHECKING, LOADING)


def packaged_updater() -> Updater | None:
    """Only the packaged program can replace itself; from source there is git."""
    return Updater(Path(sys.executable)) if FROZEN else None
