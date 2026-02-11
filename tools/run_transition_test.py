import os, sys
# ensure project root on sys.path so top-level imports work when running tools/*
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game

g = Game()
print('Start location:', g.player.location.name, 'level:', getattr(g.player,'level_name',None))
# move sequence along the corridor to reach Checkpoint
for dest in ['Mill','Bridge','Farm','Factory','Checkpoint']:
    ok = g.move(dest)
    print('Moved to', dest, '->', ok, 'now at', g.player.location.name, 'level:', getattr(g.player,'level_name',None))

# Post-check: print engine state and PDA feed to console (no file I/O)
print('\nEngine turn:', getattr(g.engine, 'turn', None), 'NPCs:', len(getattr(g.engine, 'npcs', [])))
feed = getattr(g.engine.pda, 'feed', []) or []
if feed:
    print('--- PDA feed (tail) ---')
    for ln in feed[-40:]:
        print(ln)
else:
    print('No PDA feed entries')
