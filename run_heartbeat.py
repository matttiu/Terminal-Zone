import sys
import datetime
from main import Game
from colorama import Fore, Style, init

init(autoreset=True)

def run_deep_audit(ticks=200):
    game = Game()
    engine = game.engine
    pda = engine.pda
    
    # Generate a unique filename using the current time
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"zone_audit_{timestamp}.txt"
    
    try:
        with open(log_file, "w", encoding="utf-8") as f:
            header = [
                "="*60,
                f"ZONE BLACK BOX: {ticks} TICK DEEP SIMULATION",
                f"FILE: {log_file}",
                f"INITIAL STALKER COUNT: {len(engine.npcs)}",
                "="*60,
                "\n"
            ]
            
            for line in header:
                print(Fore.CYAN + line)
                f.write(line + "\n")

            for i in range(1, ticks + 1):
                engine.tick()
                current_tick_prefix = f"T{i}:"
                
                # 1. POPULATION SNAPSHOT (Every 25 Ticks)
                if i % 25 == 0 or i == 1:
                    alive = [n for n in engine.npcs if getattr(n, 'health', 0) > 0]
                    status_header = f"\n[T{i:03}] --- STATUS: {len(alive)} STALKERS ACTIVE ---\n"
                    print(Fore.YELLOW + status_header)
                    f.write(status_header)
                    
                    for n in alive:
                        loc = getattr(n.location, 'name', 'Unknown')
                        goal = getattr(n, 'current_goal', 'Idle')
                        n_line = f"  > {n.name:<18} | {n.faction:<8} | @ {loc:<12} | Goal: {goal}\n"
                        print(n_line, end="")
                        f.write(n_line)

                # 2. CAPTURE LOGS FROM pda.feed
                if hasattr(pda, 'feed'):
                    this_tick_logs = [line for line in pda.feed if line.startswith(current_tick_prefix)]
                    for log in this_tick_logs:
                        f.write(f"[LOG] {log}\n")
                        
                        if any(x in log.lower() for x in ["skirmish", "retaliates", "shoots", "fires"]):
                            print(Fore.RED + f"  [COMBAT] {log}")
                        elif "found a" in log.lower():
                            print(Fore.GREEN + f"  [LOOT]   {log}")
                        elif "died" in log.lower():
                            print(Fore.MAGENTA + f"  [DEATH]  {log}")
                        else:
                            print(Style.DIM + f"           {log}")

            # --- FINAL POST-MORTEM ---
            footer = "\n" + "="*60 + "\nFINAL ZONE SUMMARY\n" + "="*60 + "\n"
            print(Fore.CYAN + footer)
            f.write(footer)
            
            survivors = [n for n in engine.npcs if getattr(n, 'health', 0) > 0]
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