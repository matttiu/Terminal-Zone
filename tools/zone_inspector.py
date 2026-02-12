import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game
from config import MAP_REGISTRY
from colorama import Fore

def audit_zone():
    game = Game()
    print(Fore.YELLOW + "\n--- GLOBAL ZONE INSPECTION ---")
    
    for map_name, zone_map in MAP_REGISTRY.items():
        npcs_on_map = [n for n in game.engine.npcs if n.level_name.lower() == map_name.lower()]
        print(Fore.CYAN + f"\nMAP: {map_name.upper()} ({len(npcs_on_map)} NPCs)")
        
        # Group NPCs by location for a clear view
        loc_report = {}
        for npc in npcs_on_map:
            loc_name = npc.location.name if npc.location else "VOID"
            loc_report[loc_name] = loc_report.get(loc_name, []) + [npc.name]
            
        for loc, names in loc_report.items():
            print(f"  [{loc}]: {', '.join(names)}")

if __name__ == "__main__":
    audit_zone()