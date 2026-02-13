"""500-tick automated playtest: runs random player actions to stress A-Life systems."""
import sys
from pathlib import Path
from random import choice, random
import time
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from main import Game

def try_action(g, act, *args):
    try:
        fn = getattr(g, act)
        res = fn(*args) if args else fn()
        return True, res
    except Exception as e:
        print(f"ERROR running {act}: {e}")
        return False, None


def find_trader_at(g):
    return [n for n in g.engine.npcs if (getattr(n, 'is_trader', False) or getattr(n, 'faction', None) == 'Trader') and n.location and n.location.name == g.player.location.name]


def find_targets_at(g):
    return [n for n in g.engine.npcs if n.location and n.location.name == g.player.location.name]


def run(iterations=500):
    g = Game()
    actions = ['look', 'status', 'pda']
    for i in range(iterations):
        # small sleep to yield CPU
        time.sleep(0.001)
        r = random()
        if r < 0.25:
            try_action(g, 'scavenge')
            continue
        if r < 0.5:
            neighs = list(g.player.location.neighbors.keys())
            if neighs:
                dest = choice(neighs)
                try_action(g, 'move', dest)
                continue
        if r < 0.65:
            targets = find_targets_at(g)
            if targets:
                tgt = choice(targets).name
                try_action(g, 'talk', tgt)
                if getattr(g, 'active_dialogue', None):
                    choice_num = '2' if random() < 0.5 else '1'
                    g.handle_dialogue(g.active_dialogue, choice_num)
                continue
        if r < 0.75:
            targets = find_targets_at(g)
            if targets:
                tgt = choice(targets).name
                try_action(g, 'fire', tgt)
                continue
        if r < 0.9:
            traders = find_trader_at(g)
            if traders:
                trader = traders[0]
                stock = getattr(trader, 'stock', []) or []
                if stock:
                    itemname = stock[0].name
                    try_action(g, 'buy', itemname)
                else:
                    inv = g.player.inventory.items
                    if inv:
                        try_action(g, 'sell', inv[0].name)
                continue
        act = choice(actions)
        try_action(g, act)
    print('\n--- FINAL SUMMARY ---')
    print('Turn:', getattr(g.engine, 'turn', None))
    print('NPC count:', len(g.engine.npcs))
    print('Player RU:', g.player.money)
    print('Player HP/Rads:', g.player.health, g.player.rads)
    print('\nRecent PDA:')
    g.pda(50)

if __name__ == '__main__':
    run()
