from main import Game
import builtins

print('\n=== FIRE & CONVO TEST ===')
g = Game()

# Move player to Ruins (where bandits are spawned by the manager)
if not g.move('Ruins'):
    print('Could not move to Ruins')

# Ensure there's a bandit at Ruins; if not, spawn one
bandits_here = [n for n in g.engine.npcs if getattr(n, 'faction', None) == 'Bandit' and n.location == g.player.location]
if not bandits_here:
    from entities import NPC
    b = NPC("Test Bandit", location=g.player.location)
    b.faction = 'Bandit'
    g.engine.npcs.append(b)
    bandits_here = [b]

target = bandits_here[0]
print('Target before:', target.name, 'HP=', target.health)

# Reduce target HP so a single shot will kill (checks immediate death handling before tick)
target.health = 10

# Prepare a partial name (strip quotes) to test partial/case-insensitive matching
part = target.name.split()[-1].replace("'", "")
print('Firing using partial name:', part)

# Fire using partial name
g.fire(part)

# After firing at very low HP, the target should be removed from engine.npcs
alive = any(n for n in g.engine.npcs if n is target)
print('Target alive after fire?', alive)

# Test talk() faction handling: spawn a bandit and talk using partial name
from entities import NPC
tb = NPC("Bandit Bob", location=g.player.location)
tb.faction = 'Bandit'
g.engine.npcs.append(tb)

san = 'Bob'
print('Talking to partial name:', san)
g.talk(san)
print('active_dialogue is set?', getattr(g, 'active_dialogue', None) is not None)
print('current_convo is set?', getattr(g, 'current_convo', None) is not None)

print('\n=== END FIRE & CONVO TEST ===')
