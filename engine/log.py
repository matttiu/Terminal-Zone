"""Engine logging.

Debug output goes to a file, never to the player's terminal. The old codebase
printed ``DEBUG ERROR`` lines into the middle of the game; anything that wants
to say something to the player now goes through the UI layer instead.
"""
from __future__ import annotations

import logging
import os

from pathlib import Path


def _default_log_file() -> str:
    """Next to the saves in ~/.terminal_zone, not in whatever folder the game was started from."""
    folder = Path(os.environ.get("TZ_HOME", Path.home() / ".terminal_zone"))
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return "tz_debug.log"
    return str(folder / "tz_debug.log")


LOG_FILE = os.environ.get("TZ_LOG_FILE") or _default_log_file()

_logger = logging.getLogger("terminal_zone")


def configure(level: int = logging.INFO, log_file: str | None = None) -> logging.Logger:
    """Attach a file handler once and return the engine logger."""
    if _logger.handlers:
        return _logger
    _logger.setLevel(level)
    _logger.propagate = False
    try:
        handler = logging.FileHandler(log_file or LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)
    return _logger


def get() -> logging.Logger:
    return configure()
