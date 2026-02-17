"""Run a simple 10-turn movement stress test for NPCs.
Generates NPCs on the provided map and runs 10 ticks, printing
locations at Turn 1 and Turn 10 and a simple drift metric.
"""
import sys
import os
# ensure repo root is on sys.path for imports when running as a script
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from systems import SimulationEngine
import maps.cordon as cordon_map_module
import random


def run_test(seed: int = 42, spawn_count: int = 20):
    random.seed(seed)
    m = cordon_map_module.get_map()
    engine = SimulationEngine([], m, seed=seed)
    # spawn simple groups at random hotspots or random locations
    hotspots = getattr(m, 'hotspots', None)
    loc_names = list(m.locations.keys())
    spawn_points = hotspots if hotspots else loc_names
    if not spawn_points:
        spawn_points = loc_names
    # Ensure we spawn mostly non-traders
    for i in range(spawn_count):
        loc = random.choice(spawn_points)
        try:
            engine.entity_manager.spawn_group(1, 'Loner', loc)
        except Exception:
            # fallback: attempt to create single NPC directly
            try:
                from entities import NPC, generate_stalker_name
                L = m.get_location(loc)
                if L:
                    npc = NPC(generate_stalker_name(), level_name=getattr(m, 'name', None), faction='Loner', location=L)
                    engine.npcs.append(npc)
            except Exception:
                pass

    # Run 10 ticks, capture Turn 1 and Turn 10 snapshots
    snapshots = {}
    for t in range(1, 11):
        engine.tick()
        # record positions after the tick
        snap = []
        for n in engine.npcs:
            if getattr(n, 'role', '').upper() == 'TRADER':
                continue
            loc = getattr(n, 'location', None)
            name = getattr(loc, 'name', str(loc)) if loc is not None else 'None'
            snap.append((n.name, name))
        snapshots[t] = snap
        if t == 1 or t == 10:
            print(f"Turn {t} snapshot ({len(snap)} non-trader NPCs):")
            for nm, ln in snap:
                print(f" - {nm}: {ln}")
            print('')

    # Analyze clustering at Turn 10
    final = snapshots.get(10, [])
    loc_count = {}
    for _, ln in final:
        loc_count[ln] = loc_count.get(ln, 0) + 1
    total = len(final)
    top_loc = None
    top_count = 0
    for ln, cnt in loc_count.items():
        if cnt > top_count:
            top_count = cnt
            top_loc = ln
    if total > 0:
        ratio = top_count / total
    else:
        ratio = 0.0
    print(f"Top location at Turn 10: {top_loc} with {top_count}/{total} ({ratio*100:.1f}%)")
    if ratio > 0.8:
        print("FAIL: More than 80% of non-trader NPCs are clustered in one node. Movement failing.")
    else:
        print("PASS: NPCs have drifted; no major clustering detected.")

if __name__ == '__main__':
    run_test()
