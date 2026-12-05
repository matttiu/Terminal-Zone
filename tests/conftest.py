"""Shared fixtures.

Content objects carry runtime state (node resources, corpses, reputation), so
every test loads its own copy rather than sharing one across the session.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Saves and history go to a throwaway folder, never the player's real one.
os.environ["TZ_HOME"] = tempfile.mkdtemp(prefix="tz-tests-")

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.content import loader  # noqa: E402

CONTENT = ROOT / "content"


def load_pack(name: str):
    return loader.load(CONTENT / name)


@pytest.fixture
def core():
    return load_pack("core")


@pytest.fixture
def dark_valley():
    return load_pack("dark_valley")
