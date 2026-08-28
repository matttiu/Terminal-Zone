"""Engine exception types.

Content problems must fail loudly with a path the author can act on, which is
why :class:`ContentError` always carries the JSON location that broke.
"""
from __future__ import annotations


class ZoneError(Exception):
    """Base class for every error the engine raises deliberately."""


class ContentError(ZoneError):
    """A content pack is malformed, incomplete, or references something missing.

    Args:
        message: What is wrong, phrased for a content author rather than a
            Python developer.
        path: Dotted location inside the pack, e.g. ``maps/cordon.json:
            locations[2].links[0]``.
    """

    def __init__(self, message: str, path: str = "") -> None:
        self.path = path
        super().__init__(f"{path}: {message}" if path else message)


class ContentNotFound(ContentError):
    """A referenced id does not exist in any loaded pack."""


class CommandError(ZoneError):
    """A player command could not be carried out; the message is shown as-is."""
