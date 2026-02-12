import sys
import os
from datetime import datetime
from colorama import Fore, init

# Initialize colorama for terminal output
init(autoreset=True)

# Ensure the script can see your local files in the root directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game

def run_longevity_test(ticks=100):
    print(Fore.CYAN + f"Starting A-Life Longevity Test: {ticks} Ticks...")
    
    # Initialize the full game engine
    game = Game()
    
    # Create log filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_file = f"alife_sim_log_{timestamp}.txt"
    
    try:
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"--- S.T.A.L.K.E.R. TERMINAL ZONE SIMULATION LOG ---\n")
            f.write(f"Date: {datetime.now()}\n")
            f.write(f"Ticks: {ticks}\n")
            f.write("-" * 50 + "\n\n")

            for t in range(1, ticks + 1):
                # Update the turn counter for the PDA
                game.engine.pda._turn = t
                
                # CORRECTED: Use .tick() instead of .update()
                game.engine.tick()
                
                # Record current state for this turn
                f.write(f"TURN {t} | Global Pop: {len(game.engine.npcs)}\n")
                
                # Capture the latest entries from the PDA feed for this turn
                # We filter for entries ending in "TX" where X is the current turn
                turn_tag = f"T{t}"
                turn_logs = [entry for entry in game.engine.pda.feed if entry.endswith(turn_tag)]
                
                if turn_logs:
                    for entry in turn_logs:
                        f.write(f"  {entry}\n")
                else:
                    f.write("  [No significant A-Life movements this turn]\n")
                
                f.write("-" * 30 + "\n")
                
                # Progress bar for the console
                if t % 10 == 0:
                    print(Fore.YELLOW + f"Simulated {t}/{ticks} ticks...")

        print(Fore.GREEN + f"\nSuccess! 100-turn simulation saved to: {log_file}")
        
    except Exception as e:
        print(Fore.RED + f"Simulation Failed: {e}")

if __name__ == "__main__":
    run_longevity_test(100)