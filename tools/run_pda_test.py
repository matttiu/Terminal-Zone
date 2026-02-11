from main import Game

g = Game()
for dest in ['Mill','Factory','Checkpoint']:
    g.move(dest)
print('\nPDA FEED (filtered to current level):')
g.pda(30)
