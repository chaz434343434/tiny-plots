"""Gives a new version to everyone: tests, builds, and makes a release on GitHub.

Before: raise game/version.py, describe it in CHANGELOG.md, commit.
Run:    .venv/Scripts/python tools/publish.py
Needs the GitHub program `gh`, logged in. Every copy of the game then updates itself.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from game.version import VERSION


def output(*command: str) -> str:
    return subprocess.run(command, cwd=ROOT, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def notes(version: str = VERSION) -> str:
    """What CHANGELOG.md says about this version."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    return re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)[1].strip()


def latest(exe: Path, version: str = VERSION) -> dict:
    """What the game reads to find out about a new version (game/updates.py)."""
    data = exe.read_bytes()
    return {"version": version, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main() -> None:
    tag = f"v{VERSION}"
    if output("git", "status", "--porcelain"):
        raise SystemExit("Commit everything first.")
    if output("git", "ls-remote", "--tags", "origin", tag):
        raise SystemExit(f"{tag} is out already. Raise game/version.py.")
    text = notes()
    subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, check=True)
    import build_release
    build_release.build()
    build_release.check()
    archive = build_release.pack()
    info = build_release.DIST / "latest.json"
    info.write_text(json.dumps(latest(build_release.EXE), indent=2), encoding="utf-8")
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=ROOT, check=True)
    # Nobody sees the release before all files are there: gh keeps it a draft until then.
    print(output("gh", "release", "create", tag, str(build_release.EXE), str(archive), str(info),
                 "--target", output("git", "rev-parse", "HEAD"),
                 "--title", f"Tiny Plots {VERSION}", "--notes", text))


if __name__ == "__main__":
    main()
