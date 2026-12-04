"""The crash bot, run small enough to sit in the normal test suite."""
from __future__ import annotations

import pytest

from tools.monkey import play


@pytest.mark.parametrize("pack", ["core", "dark_valley"])
@pytest.mark.parametrize("seed", range(6))
def test_random_play_never_crashes(pack, seed):
    history = play(pack, seed, steps=250)
    assert history is None, "\n".join(history[-12:])
