from main import Game
from colorama import Fore, Style, init

init(autoreset=True)

if __name__ == '__main__':
    game = Game()
    engine = game.engine
    TICKS = 50
    
    print(f'\n{Fore.CYAN}{Style.BRIGHT}--- STALKER A-LIFE V2: DIPLOMACY & PATROLS ---')
    print(f'{Fore.WHITE}New Features: Neutrality, Rest Timers, Goals, and Checkpoints\n')

    last_printed_idx = 0

    for i in range(1, TICKS + 1):
        # 1. Capture State for Delta Tracking
        pre_states = {n.name: {"loc": n.location.name, "hp": n.health, "goal": getattr(n, 'current_goal', 'None')} for n in engine.npcs}
        
        engine.tick()

        all_logs = engine.pda.dump()
        new_logs = all_logs[last_printed_idx:]
        
        print(f"\n{Fore.YELLOW}--- TICK {i} ---")
        
        # 2. Show the "Gears" of the new Logic
        for n in engine.npcs:
            if n.health <= 0: continue
            
            # Show Rest/Patrol Status
            rest = getattr(n, 'rest_timer', 0)
            if rest > 0:
                print(f"{Fore.BLUE}[RESTING] {n.name} at {n.location.name} ({rest} ticks left)")
            
            # Show Goal Persistence
            old_goal = pre_states[n.name]['goal']
            new_goal = getattr(n, 'current_goal', 'None')
            if old_goal != new_goal:
                print(f"{Fore.MAGENTA}[NEW GOAL] {n.name}: {new_goal}")

        # 3. Enhanced PDA Output
        for line in new_logs:
            if "neutral" in line.lower() or "ignored" in line.lower():
                print(f"{Fore.WHITE}{Style.DIM}{line}") # See the diplomacy working
            elif "bolt" in line.lower():
                print(f"{Fore.CYAN}{line}") # See the anomaly detection
            elif "skirmish" in line.lower():
                print(f"{Fore.RED}{line}")
            elif "found" in line.lower():
                print(f"{Fore.GREEN}{line}")
            else:
                print(line)

        last_printed_idx = len(all_logs)

    # FINAL AUDIT (Keep your existing world wealth/kill logic here)
    print(f"\n{Fore.YELLOW}=== SIMULATION COMPLETE ===")
    input("Press ENTER to review the final data...")