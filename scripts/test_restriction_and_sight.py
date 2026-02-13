from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from main import Game

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from main import Game

g = Game()
# Ensure we are on Cordon and at Rookie Village
g.load_map('cordon')
start = g.map.get_location('Rookie Village')
g.player.location = start
g.player.level_name = 'cordon'
print('\n-- Moving to Bridge (should trigger bribe prompt) --')
moved = g.move('Bridge')
print('move returned:', moved)
if getattr(g, 'active_dialogue', None):
    print('Active dialogue with:', g.active_dialogue.name)
    # choose bribe
    g.handle_dialogue(g.active_dialogue, '1')
    print('Player money after bribe:', g.player.money)
# Advance engine one tick to allow NPCs to react
print('\n-- Advancing engine one tick --')
g.tick()
print('\nPDA feed:')
g.pda(30)
print('\nPlayer HP:', g.player.health)
print('Player location:', g.player.location.name)
