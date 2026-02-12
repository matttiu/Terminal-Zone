import sys
import pathlib
import datetime
# Ensure project root (parent of `tools/`) is on sys.path so `main` can be imported
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from main import Game
from world import ZoneMap
import maps.cordon as cordon_mod
import maps.garbage as garbage_mod
from systems import SimulationEngine
import spawns
from colorama import Fore, Style, init

init(autoreset=True)

def run_deep_audit(ticks=200):
    # Build two independent engines for cross-level audit
    cordon_map = cordon_mod.get_map()
    garbage_map = garbage_mod.get_map()

    engine_cordon = SimulationEngine([], cordon_map)
    engine_garbage = SimulationEngine([], garbage_map)

    # seed static spawns
    try:
        spawns.seed(engine_cordon, cordon_map, 'cordon')
    except Exception as e:
        print(f"DEBUG ERROR: [seed-cordon] {e}")
    try:
        spawns.seed(engine_garbage, garbage_map, 'garbage')
    except Exception as e:
        print(f"DEBUG ERROR: [seed-garbage] {e}")

    pda_c = engine_cordon.pda
    pda_g = engine_garbage.pda
    
    # Generate a unique filename using the current time
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"zone_audit_{timestamp}.txt"
    
    try:
        with open(log_file, "w", encoding="utf-8") as f:
            header = [
                "="*60,
                f"ZONE BLACK BOX: {ticks} TICK DEEP SIMULATION",
                f"FILE: {log_file}",
                f"INITIAL STALKER COUNT: {len(engine_cordon.npcs) + len(engine_garbage.npcs)}",
                "="*60,
                "\n"
            ]
            
            for line in header:
                print(Fore.CYAN + line)
                f.write(line + "\n")

            for i in range(1, ticks + 1):
                # advance both engines
                engine_cordon.tick()
                engine_garbage.tick()
                current_tick_prefix = f"T{i}:"

                # census header
                def census_counts(engine):
                    lc = sum(1 for n in engine.npcs if getattr(n, 'faction', None) == 'Loner' and getattr(n, 'location', None) and n.location.name in engine.zone_map.locations)
                    bc = sum(1 for n in engine.npcs if getattr(n, 'faction', None) == 'Bandit' and getattr(n, 'location', None) and n.location.name in engine.zone_map.locations)
                    mc = sum(1 for n in engine.npcs if getattr(n, 'faction', None) == 'Military' and getattr(n, 'location', None) and n.location.name in engine.zone_map.locations)
                    tc = sum(1 for n in engine.npcs if getattr(n, 'is_trader', False) and getattr(n, 'location', None) and n.location.name in engine.zone_map.locations)
                    # LOST/UNASSIGNED: NPCs whose level_name doesn't match this engine's map
                    lost = sum(1 for n in engine.npcs if (getattr(n, 'level_name', '') or '').lower() != getattr(engine.zone_map, 'name', '').lower())
                    return (lc, bc, mc, tc, lost)

                lc, bc, mc, tc_c, lost_c = census_counts(engine_cordon)
                lg, bg, mg, tc_g, lost_g = census_counts(engine_garbage)
                header_line = f"\n[T{i:03}] --- CENSUS: CORDON [L:{lc} B:{bc} M:{mc} T:{tc_c}] | GARBAGE [L:{lg} B:{bg} M:{mg} T:{tc_g}] | LOST [C:{lost_c} G:{lost_g}] ---\n"
                print(Fore.YELLOW + header_line)
                f.write(header_line)
                
                # 1. POPULATION SNAPSHOT (Every 25 Ticks)
                if i % 25 == 0 or i == 1:
                    # combine both engines for snapshot
                    alive = [n for n in list(engine_cordon.npcs) + list(engine_garbage.npcs) if getattr(n, 'health', 0) > 0]
                    status_header = f"\n[T{i:03}] --- STATUS: {len(alive)} STALKERS ACTIVE ---\n"
                    print(Fore.YELLOW + status_header)
                    f.write(status_header)
                    for n in alive:
                        loc = getattr(n.location, 'name', 'Unknown')
                        goal = getattr(n, 'current_goal', getattr(n, 'goal_node', 'Idle'))
                        lvl = getattr(n, 'level_name', 'unknown')
                        n_line = f"  > [{lvl.upper()}] {n.name:<18} | {n.faction:<8} | @ {loc:<12} | Goal: {goal}\n"
                        print(n_line, end="")
                        f.write(n_line)

                # 2. CAPTURE LOGS FROM each engine PDA, prefixing with level name
                for lvl, pda in (('CORDON', pda_c), ('GARBAGE', pda_g)):
                    if hasattr(pda, 'feed'):
                        this_tick_logs = [line for line in pda.feed if line.startswith(current_tick_prefix)]
                        for log in this_tick_logs:
                            pref = f"[{lvl}] {log}"
                            f.write(f"[LOG] {pref}\n")
                            if any(x in log.lower() for x in ["skirmish", "retaliates", "shoots", "fires"]):
                                print(Fore.RED + f"  [COMBAT] {pref}")
                            elif "found a" in log.lower():
                                print(Fore.GREEN + f"  [LOOT]   {pref}")
                            elif "died" in log.lower():
                                print(Fore.MAGENTA + f"  [DEATH]  {pref}")
                            else:
                                print(Style.DIM + f"           {pref}")

            # --- FINAL POST-MORTEM ---
            footer = "\n" + "="*60 + "\nFINAL ZONE SUMMARY\n" + "="*60 + "\n"
            print(Fore.CYAN + footer)
            f.write(footer)
            
            survivors = [n for n in list(engine_cordon.npcs) + list(engine_garbage.npcs) if getattr(n, 'health', 0) > 0]
            for s in survivors:
                inv = [it.name for it in s.inventory.items] if hasattr(s, 'inventory') else ["Empty"]
                s_detail = f"SURVIVOR: {s.name:<18} | HP: {s.health:<3} | Gear: {', '.join(inv)}\n"
                print(Fore.GREEN + s_detail, end="")
                f.write(s_detail)

        print(f"\n{Fore.YELLOW}AUDIT COMPLETE. Saved to: {log_file}")
        input("Press ENTER to close the terminal.")

    except PermissionError:
        print(f"\n{Fore.RED}CRITICAL: Access Denied. Is '{log_file}' open in another app?")
        input("Close the file and press ENTER to try again...")
    except Exception as e:
        print(f"\n{Fore.RED}UNEXPECTED ERROR: {e}")
        input("Press ENTER to exit...")

if __name__ == '__main__':
    run_deep_audit(200)