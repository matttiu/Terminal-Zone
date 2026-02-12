import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game
from colorama import Fore

def test_transitions():
    g = Game()
    print(f"Starting at: {g.player.location.name} in {g.player.level_name}")
    
    # Path to the Garbage transition
    path = ['Mill', 'Bridge', 'Farm', 'Factory', 'Checkpoint']
    
    for step in path:
        print(f"Attempting move to {step}...")
        success = g.move(step)
        if not success:
            print(Fore.RED + f"FAILED to move to {step}")
            return

    print(Fore.GREEN + f"Arrived at Border: {g.player.location.name} in {g.player.level_name}")
    print("Testing Sector Hop...")
    
    # This triggers the automatic map load if 'Checkpoint' has 'transition_to'
    g.tick() 
    
    print(Fore.CYAN + f"Post-Transition: Currently in {g.player.level_name} at {g.player.location.name}")
    if g.player.level_name == 'garbage':
        print(Fore.GREEN + "SUCCESS: Sector transition logic verified.")
    else:
        print(Fore.RED + "FAILURE: Player stuck in Cordon.")

if __name__ == "__main__":
    test_transitions()