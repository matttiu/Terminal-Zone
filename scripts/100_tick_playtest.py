"""100-tick player playtest with detailed output for assessment.

Runs the game for 100 ticks, performing random actions and outputting
player status at regular intervals.
"""
import sys
from pathlib import Path
from random import choice, random, seed
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import Game
from utils import get_npcs_at_location


def run_100_ticks(output_interval: int = 10):
    seed(42)
    g = Game()
    
    print("=" * 60)
    print("100-TICK PLAYER PLAYTEST - ASSESSMENT OUTPUT")
    print("=" * 60)
    
    print(f"\n[INIT] Player starting at: {g.player.location.name}")
    print(f"[INIT] Player level: {g.player.level_name}")
    print(f"[INIT] NPCs in engine: {len(g.engine.npcs)}")
    print(f"[INIT] Maps registered: {list(g.engine.zone_map.__class__.__name__)}")
    
    initial_npcs = len(g.engine.npcs)
    
    def player_status():
        loc = g.player.location
        npcs_here = get_npcs_at_location(g.engine, loc, g.player.level_name)
        return {
            'turn': g.engine.turn,
            'location': loc.name,
            'level': g.player.level_name,
            'hp': g.player.health,
            'rads': g.player.rads,
            'money': g.player.money,
            'inventory': g.player.inventory.list_names(),
            'npcs_here': len(npcs_here),
            'total_npcs': len(g.engine.npcs),
        }
    
    def print_status():
        s = player_status()
        print(f"\n--- TURN {s['turn']} ---")
        print(f"Location: {s['location']} (Level: {s['level']})")
        print(f"HP: {s['hp']} | Rads: {s['rads']:.1f} | Money: {s['money']} RU")
        print(f"Inventory: {s['inventory'][:5]}{'...' if len(s['inventory']) > 5 else ''}")
        print(f"NPCs here: {s['npcs_here']} | Total NPCs: {s['total_npcs']}")
    
    print_status()
    
    for i in range(1, 101):
        r = random()
        
        if r < 0.3:
            neighs = list(g.player.location.neighbors.keys())
            if neighs:
                dest = choice(neighs)
                g.move(dest)
        elif r < 0.45:
            g.scavenge()
        elif r < 0.55:
            g.look()
        elif r < 0.65:
            npcs = get_npcs_at_location(g.engine, g.player.location, g.player.level_name)
            if npcs:
                target = choice(npcs)
                g.talk(target.name)
                if g.active_dialogue:
                    g.handle_dialogue(g.active_dialogue, choice(['1', '2']))
        elif r < 0.72:
            g.status()
        elif r < 0.80:
            g.pda(5)
        elif r < 0.88:
            inv = g.player.inventory.items
            if inv:
                usable = [it for it in inv if getattr(it, 'is_consumable', False)]
                if usable:
                    g.use(choice(usable).name)
        else:
            g.tick()
        
        if i % output_interval == 0:
            print_status()
    
    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)
    
    final = player_status()
    print(f"Final Turn: {final['turn']}")
    print(f"Final Location: {final['location']} (Level: {final['level']})")
    print(f"Final HP: {final['hp']} | Rads: {final['rads']:.1f} | Money: {final['money']} RU")
    print(f"Final Inventory ({len(final['inventory'])} items): {final['inventory']}")
    print(f"NPCs at location: {final['npcs_here']} | Total NPCs: {final['total_npcs']}")
    print(f"NPCs change: {final['total_npcs'] - initial_npcs:+d}")
    
    print("\n--- RECENT PDA (last 20 entries) ---")
    g.pda(20)
    
    print("\n--- ENGINE STATS ---")
    print(f"Anomaly HP lost: {getattr(g.engine, 'anomaly_hp_lost', 0)}")
    print(f"Combat HP lost: {getattr(g.engine, 'combat_hp_lost', 0)}")
    
    return final


if __name__ == '__main__':
    run_100_ticks()
