import os, sys
# ensure project root on sys.path so top-level imports work when running tools/*
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import Game

g = Game()
# follow corridor path so moves succeed
steps = ['Mill','Bridge','Farm','Factory','Checkpoint']
for dest in steps:
    ok = g.move(dest)
    print('Moved to', dest, '->', ok)
print('\nPDA FEED (filtered to current level):')
g.pda(30)
