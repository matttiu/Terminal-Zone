"""Extended automated playtest: exercises common commands and records output.

This is non-interactive and safe: avoids `loot()` which requires input.
"""
import sys
from pathlib import Path
from random import choice, random, randint
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import Game


def try_action(g, act, *args):
    print(f"\n>> ACTION: {act} {args}")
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


def run_sequence(iterations=40, delay=0.05):
    g = Game()
    actions = ['look', 'status', 'pda']
    # get neighbors map helper
    for i in range(iterations):
        # random small pause to simulate time
        time.sleep(delay)
        # occasionally scavenge (if location supports it)
        if random() < 0.25:
            try_action(g, 'scavenge')
            continue
        # sometimes move to a random neighbor
        if random() < 0.25:
            neighs = list(g.player.location.neighbors.keys())
            if neighs:
                dest = choice(neighs)
                try_action(g, 'move', dest)
                continue
        # try talk if NPC present
        if random() < 0.15:
            targets = find_targets_at(g)
            if targets:
                tgt = choice(targets).name
                try_action(g, 'talk', tgt)
                # if dialogue active, randomly pick a choice
                if getattr(g, 'active_dialogue', None):
                    choice_num = '2' if random() < 0.5 else '1'
                    print('>> RESPOND DIALOGUE:', choice_num)
                    g.handle_dialogue(g.active_dialogue, choice_num)
                continue
        # sometimes fire at a target to test combat
        if random() < 0.10:
            targets = find_targets_at(g)
            if targets:
                tgt = choice(targets).name
                try_action(g, 'fire', tgt)
                continue
        # try buy/sell if trader present
        if random() < 0.10:
            traders = find_trader_at(g)
            if traders:
                trader = traders[0]
                stock = getattr(trader, 'stock', []) or []
                if stock:
                    itemname = stock[0].name
                    try_action(g, 'buy', itemname)
                else:
                    # attempt to sell first inventory item
                    inv = g.player.inventory.items
                    if inv:
                        try_action(g, 'sell', inv[0].name)
                continue
        # else, pick a generic action
        act = choice(actions)
        try_action(g, act)

    # After iterations show final status and PDA
    print('\n--- FINAL STATUS ---')
    g.status()
    print('\n--- PDA RECENT ---')
    g.pda(30)


if __name__ == '__main__':
    run_sequence()