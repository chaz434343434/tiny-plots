"""Player preferences. Kept in their own file, apart from the farm."""

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from game.core.save import write_safely

# Places are shares of the room beside the farm; on the desktop they may lie far outside it.
FAR = 40

MENU_SIZES = ("Large", "Medium", "Small")
AUTOSAVE_CHOICES = (30, 60, 120, 300)      # seconds
DESKTOP_SIZES = ("Large", "Medium", "Small")
CHOICES = {"menu_size": MENU_SIZES, "autosave": AUTOSAVE_CHOICES, "desktop_size": DESKTOP_SIZES}


@dataclass
class Settings:
    master: float = 0.8                    # volumes, 0 to 1
    music: float = 0.5
    sfx: float = 0.7
    fullscreen: bool = False
    menu_size: str = "Large"
    autosave: int = 60
    reduced_motion: bool = False
    hints: bool = True
    desktop: bool = True                   # no window, just the farm (see game/desktop.py)
    on_top: bool = True
    auto_update: bool = True               # look for new versions, see game/updates.py
    desktop_size: str = "Medium"
    desktop_spot: list | None = None       # middle of the farm on the desktop
    layout: dict = field(default_factory=dict)     # where menus were dragged to, see ui/movable.py

    def __post_init__(self):
        """Anything odd in the file goes back to its default."""
        layout = self.layout if isinstance(self.layout, dict) else {}
        self.layout = {name: spot for name, spot in layout.items()
                       if isinstance(spot, list) and len(spot) == 2
                       and all(type(n) in (int, float) and -FAR <= n <= FAR for n in spot)}
        for entry in fields(self):
            if entry.name == "layout":
                continue
            value = getattr(self, entry.name)
            if entry.type in (float, "float"):
                fine = isinstance(value, (int, float)) and not isinstance(value, bool) \
                    and 0 <= value <= 1
            elif entry.type in (bool, "bool"):
                fine = isinstance(value, bool)
            elif entry.name == "desktop_spot":
                fine = value is None or (isinstance(value, list) and len(value) == 2
                                         and all(type(n) is int and abs(n) < 10**6 for n in value))
            else:
                fine = not isinstance(value, bool) and value in CHOICES[entry.name]
            if not fine:
                setattr(self, entry.name, entry.default)


class SettingsFile:
    def __init__(self, folder: Path):
        self.path = Path(folder) / "settings.json"

    def load(self) -> Settings:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            known = {field.name for field in fields(Settings)}
            return Settings(**{k: v for k, v in data.items() if k in known})
        except (OSError, ValueError, AttributeError):
            return Settings()

    def _unknown(self) -> dict:
        """What a newer version wrote. It stays, for when that one is played again."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        known = {field.name for field in fields(Settings)}
        return {k: v for k, v in data.items() if k not in known} if isinstance(data, dict) else {}

    def save(self, settings: Settings) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_safely(self.path, json.dumps(self._unknown() | asdict(settings), indent=2))
        except OSError:
            return False
        return True
