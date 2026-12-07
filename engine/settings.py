"""Player preferences that outlive a single game, in ~/.terminal_zone/settings.json.

Unknown keys are ignored and missing ones take defaults, so an old or
hand-edited file never stops the game from starting.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULTS = {
    "hints": True,    # one-time tips the first time something happens
    "ascii": False,   # same as --ascii
    "plain": False,   # same as --plain
    "pda_popups": True,  # show new radio messages in the log as they come in
}


def _path() -> Path:
    from .save import home

    return home() / "settings.json"


def load() -> dict:
    settings = dict(DEFAULTS)
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    if isinstance(data, dict):
        for key, default in DEFAULTS.items():
            if isinstance(data.get(key), type(default)):
                settings[key] = data[key]
    return settings


def save(settings: dict) -> None:
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({k: settings.get(k, v) for k, v in DEFAULTS.items()}, indent=2), encoding="utf-8")
    except OSError:
        pass  # Preferences are a convenience; failing to store them is not an error.


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def put(key: str, value) -> None:
    settings = load()
    settings[key] = value
    save(settings)
