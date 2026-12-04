"""A-Life must stay stable and reproducible over long runs."""
from __future__ import annotations

import pytest

from engine.sim.engine import SimulationEngine

from .conftest import load_pack


def _fingerprint(engine: SimulationEngine) -> tuple:
    npcs = tuple(
        sorted((npc.name, npc.faction, npc.location_id or "", npc.health) for npc in engine.npcs)
    )
    return engine.turn, npcs, engine.player.health, len(engine.pda)


@pytest.mark.parametrize("pack", ["core", "dark_valley", "hollow"])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_long_run_is_stable(pack, seed):
    engine = SimulationEngine(load_pack(pack), seed=seed)
    engine.start()
    start = len(engine.npcs)
    for _ in range(400):
        engine.tick()
    assert engine.npcs, "the Zone emptied out"
    living = [npc for npc in engine.npcs if npc.alive]
    assert len(living) <= max(engine.balance.world.max_global_npcs, start)
    for npc in living:
        assert npc.location is not None
        assert npc.location.id in engine.content.maps[npc.map_id].locations


def test_same_seed_same_world():
    runs = []
    for _ in range(2):
        engine = SimulationEngine(load_pack("core"), seed=42)
        engine.start()
        for _ in range(150):
            engine.tick()
        runs.append(_fingerprint(engine))
    assert runs[0] == runs[1]
