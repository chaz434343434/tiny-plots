"""Player preferences. Kept in their own file, apart from the farm."""

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from game.core.save import write_safely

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
    desktop_size: str = "Medium"
    desktop_spot: list | None = None       # middle of the farm on the desktop

    def __post_init__(self):
        """Anything odd in the file goes back to its default."""
        for field in fields(self):
            value = getattr(self, field.name)
            if field.type in (float, "float"):
                fine = isinstance(value, (int, float)) and not isinstance(value, bool) \
                    and 0 <= value <= 1
            elif field.type in (bool, "bool"):
                fine = isinstance(value, bool)
            elif field.name == "desktop_spot":
                fine = value is None or (isinstance(value, list) and len(value) == 2
                                         and all(type(n) is int and abs(n) < 10**6 for n in value))
            else:
                fine = not isinstance(value, bool) and value in CHOICES[field.name]
            if not fine:
                setattr(self, field.name, field.default)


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

    def save(self, settings: Settings) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_safely(self.path, json.dumps(asdict(settings), indent=2))
        except OSError:
            return False
        return True
