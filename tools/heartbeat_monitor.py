import os, sys
from colorama import Fore, init
init(autoreset=True)

# Ensure project root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game
from config import MAP_REGISTRY

def run_sim(ticks=50):
    print(Fore.CYAN + f"--- STARTING STABILITY HEARTBEAT ({ticks} TICKS) ---")
    game = Game()
    
    for i in range(ticks):
        game.tick() # This handles the engine.tick() and increments the turn
        pop = len(game.engine.npcs)
        
        if (i + 1) % 10 == 0:
            active_maps = list(MAP_REGISTRY.keys())
            print(Fore.YELLOW + f"TICK {i+1:03} | Pop: {pop} | Active Maps: {active_maps}")
            
    print(Fore.GREEN + "\n--- SIMULATION COMPLETE ---")
    print(f"Final Global Population: {len(game.engine.npcs)}")
    print(Fore.WHITE + "Latest PDA Activity:")
    # Show the last 10 entries regardless of level for the heartbeat test
    for line in game.engine.pda.feed[-10:]:
        print(f"  {line}")

if __name__ == "__main__":
    run_sim()