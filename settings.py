"""The few choices Studio remembers between sessions."""

import json
import os
from pathlib import Path

DEFAULTS = {"font_size": 12, "splash": True, "hologram": True}


def location() -> Path:
    if local := os.environ.get("LOCALAPPDATA"):
        return Path(local) / "ANAKIN" / "settings.json"
    return Path.home() / ".anakin_studio.json"


def load(path: Path | None = None) -> dict:
    """Saved values over the defaults. A damaged file is simply ignored."""
    values = dict(DEFAULTS)
    try:
        saved = json.loads((path or location()).read_text(encoding="utf-8"))
        for key, default in DEFAULTS.items():
            if type(saved.get(key)) is type(default):
                values[key] = saved[key]
    except (OSError, ValueError, AttributeError):
        pass
    values["font_size"] = min(28, max(8, values["font_size"]))
    return values


def save(values: dict, path: Path | None = None) -> None:
    path = path or location()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values), encoding="utf-8")
    except OSError:
        pass  # forgetting a preference is not worth an error
