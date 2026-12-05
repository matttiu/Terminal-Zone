"""The crash bot, run small enough to sit in the normal test suite."""
from __future__ import annotations

from pathlib import Path

import pytest

from tools.monkey import play


SYSTEMS = str(Path(__file__).parent / "packs" / "systems")


@pytest.mark.parametrize("pack", ["core", "dark_valley", "hollow", SYSTEMS])
@pytest.mark.parametrize("seed", range(6))
def test_random_play_never_crashes(pack, seed):
    history = play(pack, seed, steps=250)
    assert history is None, "\n".join(history[-12:])
