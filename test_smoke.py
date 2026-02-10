from main import Game
import builtins

print('\n=== START SMOKE TEST ===')
# Instantiate game (prints initial HUD)
g = Game()
print('\n--- Initial look ---')
g.look()
print('\n--- Initial PDA ---')
g.pda(10)
print('\n--- Engine tick (simulate A-Life) ---')
g.engine.tick()
print('\n--- HUD after tick ---')
g.display_hud()
print('\n--- PDA after tick ---')
g.pda(20)
print("\n--- Loot tests ---")

# Create an empty corpse and a corpse with items at player's location
from entities import Corpse
from items import Medkit, Vodka
empty = Corpse('EmptyTest', [])
full = Corpse('FullTest', [Medkit(), Vodka()])
g.player.location.corpses.append(empty)
g.player.location.corpses.append(full)

# Monkeypatch input to select corpse 1 (empty) then 2 (full)
orig_input = builtins.input
try:
    builtins.input = lambda prompt='': '1'
    print('\n-- Looting corpse 1 (empty) --')
    g.loot()

    builtins.input = lambda prompt='': '2'
    print('\n-- Looting corpse 2 (has items) --')
    g.loot()
finally:
    builtins.input = orig_input

print('\n--- NPC starter gear check ---')
# Create many NPCs and verify at least one spawned with starter gear
from entities import NPC
found = False
for i in range(20):
    n = NPC(f'Test{i}', location=g.player.location)
    if n.inventory.items:
        found = True
        break
print('At least one NPC spawned with starter gear?', found)

print('\n--- Move player to Ruins (should reset scavenge attempts and show presence) ---')
if g.move('Ruins'):
    print('\n--- Look after move ---')
    g.look()
    print('\n--- PDA after move ---')
    g.pda(20)
print('\n=== END SMOKE TEST ===')
