from main import Game

g = Game()
print('Start:', g.player.location.name, 'level:', g.player.level_name)
print('\nInitial map:')
g.map.display_map(g.player.location.name, g.player)

steps = ['Mill','Bridge','Farm','Factory','Checkpoint']
for s in steps:
    ok = g.move(s)
    print('\nMoved to', s, '->', ok)
    print('Now at:', g.player.location.name, 'level:', getattr(g.player,'level_name',None))
    g.map.display_map(g.player.location.name, g.player)
