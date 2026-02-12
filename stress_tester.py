import multiprocessing
import traceback

def run_session(session_id: int):
    """Run a single simulation session for 500 ticks and write logs to a file.

    Produces: stress_test_sim_{session_id}.txt
    """
    try:
        # Local imports so each process has its own interpreter state
        from systems import SimulationEngine
        from world import ZoneMap
        import importlib
        import spawns
        # load maps
        cordon = importlib.import_module('maps.cordon').get_map()
        garbage = importlib.import_module('maps.garbage').get_map()

        # create engine and seed both maps
        engine = SimulationEngine([], None)
        try:
            spawns.seed(engine, cordon, 'cordon')
        except Exception as e:
            print(f"DEBUG ERROR: [stress.seed-cordon] {e}")
        try:
            spawns.seed(engine, garbage, 'garbage')
        except Exception as e:
            print(f"DEBUG ERROR: [stress.seed-garbage] {e}")

        # attach active zone_map to cordon for PopulationManager
        try:
            engine.zone_map = cordon
            try:
                from systems import PopulationManager
                engine.pop_manager = PopulationManager(engine, engine.zone_map)
            except Exception as e:
                print(f"DEBUG ERROR: [stress.pop-manager-init] {e}")
        except Exception:
            print(f"DEBUG ERROR: [stress.assign-zone-map] failed to attach cordon: {cordon}")

        log_path = f'stress_test_sim_{session_id}.txt'
        f = open(log_path, 'w', encoding='utf-8')

        # tracker for migration movements
        last_loc = {}

        TICKS = 500
        for t in range(1, TICKS + 1):
            # advance the world
            try:
                engine.tick()
            except Exception:
                # fallback: increment turn
                try:
                    engine.turn = getattr(engine, 'turn', 0) + 1
                except Exception:
                    print(f"DEBUG ERROR: [stress.tick-fallback] could not increment turn")

            # record migration movement events
            try:
                for npc in list(getattr(engine, 'npcs', [])):
                    uid = getattr(npc, 'uid', None) or id(npc)
                    prev = last_loc.get(uid)
                    cur = getattr(getattr(npc, 'location', None), 'name', None)
                    # if npc has migration goal and moved
                    try:
                        cg = getattr(npc, 'current_goal', None)
                        if isinstance(cg, dict) and cg.get('type') == 'migration' and cur is not None and prev is not None and cur != prev:
                            # Log movement
                            target = cg.get('target', 'unknown')
                            f.write(f"T{t}: MIGRATION MOVE: {npc.name} ({npc.faction}) moved to {cur} Goal: migration->{target}\n")
                    except Exception as e:
                        print(f"DEBUG ERROR: [stress.migration-log] {e}")
                    last_loc[uid] = cur
            except Exception as e:
                print(f"DEBUG ERROR: [stress.migration-loop] {e}")

            # Census every 50 ticks
            if t % 50 == 0:
                try:
                    # Count per level and faction
                    cordon_counts = {'Loner': 0, 'Bandit': 0, 'Military': 0}
                    garbage_counts = {'Loner': 0, 'Bandit': 0, 'Military': 0}
                    for npc in getattr(engine, 'npcs', []):
                        lvl = getattr(npc, 'level_name', '').lower() if getattr(npc, 'level_name', None) else ''
                        fac = getattr(npc, 'faction', None)
                        if lvl == 'cordon':
                            if fac in cordon_counts:
                                cordon_counts[fac] += 1
                        elif lvl == 'garbage':
                            if fac in garbage_counts:
                                garbage_counts[fac] += 1
                    # count traders too for the snapshot
                    try:
                        traders = sum(1 for npc in getattr(engine, 'npcs', []) if getattr(npc, 'is_trader', False) and getattr(npc, 'location', None) and npc.location.name in getattr(engine, 'zone_map').locations)
                    except Exception:
                        traders = 0
                    # lost/unassigned
                    try:
                        lost = sum(1 for npc in getattr(engine, 'npcs', []) if (getattr(npc, 'level_name', '') or '').lower() not in ('cordon','garbage'))
                    except Exception:
                        lost = 0
                    f.write(f"[T{t}] CENSUS: CORDON [L:{cordon_counts['Loner']} B:{cordon_counts['Bandit']} M:{cordon_counts['Military']} T:{traders}] | GARBAGE [L:{garbage_counts['Loner']} B:{garbage_counts['Bandit']} M:{garbage_counts['Military']}] | LOST:{lost}\n")
                except Exception as e:
                    print(f"DEBUG ERROR: [stress.census] {e}")

        # Final snapshot at T500
        try:
            f.write('\nFINAL SNAPSHOT T500:\n')
            for npc in getattr(engine, 'npcs', []):
                try:
                    if getattr(npc, 'health', 0) <= 0:
                        continue
                    loc = getattr(getattr(npc, 'location', None), 'name', 'unknown')
                    hp = getattr(npc, 'health', 0)
                    items = ', '.join([getattr(it, 'name', str(it)) for it in getattr(npc, 'inventory', {}).items]) if getattr(npc, 'inventory', None) else ''
                    f.write(f"{npc.name} | Faction: {getattr(npc, 'faction', 'unknown')} | Node: {loc} | HP: {hp} | Items: {items}\n")
                except Exception as e:
                    print(f"DEBUG ERROR: [stress.final-snapshot-item] {e}")
        except Exception:
            print(f"DEBUG ERROR: [stress.final-snapshot] {session_id}")

        f.close()
    except Exception:
        # ensure errors are visible in the output file
        try:
            with open(f'stress_test_sim_{session_id}_error.txt', 'w', encoding='utf-8') as ef:
                ef.write(traceback.format_exc())
        except Exception:
                print(f"DEBUG ERROR: [stress.write-error-file] failed to write error file")


if __name__ == '__main__':
    # Spawn 5 parallel processes, one per session
    procs = []
    for i in range(1, 6):
        p = multiprocessing.Process(target=run_session, args=(i,))
        p.start()
        procs.append(p)

    for p in procs:
        p.join()

    print('Stress test runs complete. Check stress_test_sim_*.txt for results.')
