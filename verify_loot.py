from main import Game
import builtins
from entities import Corpse
from items import Medkit, Vodka

g = Game()
# add a full corpse
full = Corpse('Verify', [Medkit(), Vodka()])
g.player.location.corpses.append(full)
# monkeypatch input to choose corpse 1
orig = builtins.input
try:
    builtins.input = lambda prompt='': '1'
    g.loot()
finally:
    builtins.input = orig

print('Player inventory after looting:', g.player.inventory.list_names())
