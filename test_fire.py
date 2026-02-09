from main import Game

print('\n=== FIRE TEST ===')
g = Game()
# Move player to Ruins
moved = g.move('Ruins')
if not moved:
    print('Could not move to Ruins')
# Ensure there's a bandit at Ruins; if not, spawn one
bandits_here = [n for n in g.engine.npcs if getattr(n, 'faction', None) == 'Bandit' and n.location == g.player.location]
if not bandits_here:
    # spawn one manually
    from entities import NPC
    from world import ZoneMap
    b = NPC('Test Bandit', location=g.player.location)
    b.faction = 'Bandit'
    g.engine.npcs.append(b)
    bandits_here = [b]

target = bandits_here[0]
print('Target before:', target.name, 'HP=', target.health)
print('Player ammo before:', sum(getattr(it,'ammo_count',0) for it in g.player.inventory.items if getattr(it,'name','')=='Makarov'))
# Fire once
g.fire(target.name)
print('Player ammo after:', sum(getattr(it,'ammo_count',0) for it in g.player.inventory.items if getattr(it,'name','')=='Makarov'))
print('Target after:', target.name, 'HP=', target.health)
print('\n=== END FIRE TEST ===')
