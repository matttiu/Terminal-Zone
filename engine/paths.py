"""Where the game's shipped files live, however it was started.

Three layouts have to work:

* a git checkout            ``<repo>/content``
* ``pip install`` / pipx    ``<site-packages>/content`` (installed alongside ``engine``)
* the Windows exe build     ``<folder with TerminalZone.exe>/content``

In the exe build ``content/`` sits next to the exe on purpose, not hidden in
PyInstaller's internals, so players can open the JSON, edit it, and drop their
own packs beside the stock ones.
"""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when running from a PyInstaller build rather than plain Python."""
    return bool(getattr(sys, "frozen", False))


def install_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


CONTENT_ROOT = install_root() / "content"
DEFAULT_PACK = CONTENT_ROOT / "hollow"
