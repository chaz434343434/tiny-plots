"""Finds the files that come with the game, from source and in the packaged program."""

import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
# A one-file program unpacks its files into a temporary folder named by PyInstaller.
ROOT = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    return ROOT.joinpath(*parts)
