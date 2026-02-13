"""Deterministic playtest that asserts key behaviors: trader, buy/sell, combat, death/corpse.

Exits with non-zero code on failure; prints PASS summary on success.
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import Game
import config


def find_npc_by_name(engine, name):
    for n in engine.npcs:
        if n.name == name:
            return n
    return None


def run():
    g = Game()
    # force load deterministic map
    try:
        g.load_map('deterministic')
    except Exception as e:
        print('Failed to load deterministic map:', e)
        return 2

    # Place player at Start
    try:
        start = g.map.get_location('Start')
        g.player.location = start
        g.player.level_name = 'deterministic'
        g.engine.player = g.player
    except Exception as e:
        print('Failed to place player at Start:', e)
        return 3

    # After map load, PopulationManager/spawns should have placed deterministic NPCs
    # Run one tick to ensure any population maintenance runs
    g.tick()

    # Check trader presence
    trader = None
    for n in g.engine.npcs:
        if getattr(n, 'role', '').upper() == 'TRADER' and n.location and n.location.name == 'TraderPost':
            trader = n
            break
    if not trader:
        print('FAIL: Trader not found at TraderPost')
        return 4
    print('Trader found:', trader.name)

    # Test buy: ensure trader has stock and player can buy Medkit
    stock = getattr(trader, 'stock', []) or []
    medkit = None
    for it in stock:
        if it.name == 'Medkit':
            medkit = it
            break
    if not medkit:
        print('FAIL: Trader stock missing Medkit')
        return 5
    # move player to TraderPost and attempt buy
    g.player.location = g.map.get_location('TraderPost')
    g.player.level_name = 'deterministic'
    before_money = g.player.money
    g.buy('Medkit')
    # after buying, player should have Medkit in inventory and money reduced
    inv_names = g.player.inventory.list_names()
    if 'Medkit' not in inv_names:
        print('FAIL: Medkit not in player inventory after buy')
        return 6
    if g.player.money >= before_money:
        print('FAIL: Player money did not decrease after buy')
        return 7
    print('Buy test passed')

    # Test combat/death: move to CombatField and fire at Bandit One (health set low by spawner)
    g.player.location = g.map.get_location('CombatField')
    g.player.level_name = 'deterministic'
    # Ensure Bandit One present
    bandit = find_npc_by_name(g.engine, 'Bandit One')
    if not bandit:
        print('FAIL: Bandit One not found at CombatField')
        return 8
    # Ensure player has a Makarov with ammo
    has_mak = any(it.name == 'Makarov' for it in g.player.inventory.items)
    if not has_mak:
        # give player a Makarov
        try:
            import items as items_module
            g.player.inventory.add(items_module.Makarov())
        except Exception as e:
            from tz_logging import log_exception
            log_exception("deterministic_playtest.tick() error", e)
    # Fire once (player.fire deals 35 dmg in code)
    g.fire('Bandit One')
    # After firing, ensure Bandit One is dead and removed from engine.npcs
    bandit_after = find_npc_by_name(g.engine, 'Bandit One')
    if bandit_after:
        print('FAIL: Bandit One still alive after lethal fire')
        return 9
    # Check for corpse at CombatField
    corpses = g.map.get_location('CombatField').corpses
    if not corpses:
        print('FAIL: No corpses at CombatField after Bandit death')
        return 10
    print('Combat and death test passed')

    print('\nALL DETERMINISTIC TESTS PASSED')
    return 0


if __name__ == '__main__':
    rc = run()
    sys.exit(rc)
