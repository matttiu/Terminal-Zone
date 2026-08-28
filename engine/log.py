"""Engine logging.

Debug output goes to a file, never to the player's terminal. The old codebase
printed ``DEBUG ERROR`` lines into the middle of the game; anything that wants
to say something to the player now goes through the UI layer instead.
"""
from __future__ import annotations

import logging
import os

LOG_FILE = os.environ.get("TZ_LOG_FILE", "tz_debug.log")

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
