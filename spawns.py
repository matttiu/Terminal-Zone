from entities import NPC
from entities import generate_stalker_name
import items as items_module


def seed(engine, zone_map, level_name: str):
    """Place initial static entities for a given level into engine.npcs."""
    try:
        level_name = str(level_name).lower()
    except Exception:
        level_name = ''
    if level_name == 'cordon':
        # Sidorovich (Trader) at Rookie Village
        rv = zone_map.get_location('Rookie Village')
        if rv:
            s = NPC('Sidorovich', level_name=level_name, faction='Trader', location=rv)
            s.role = 'TRADER'
            s.is_setpiece = True
            s.state = 'IDLE'
            s.is_stationary = True
            engine.npcs.append(s)
        # Wolf (Guard) at Rookie Village
        if rv:
            w = NPC('Wolf', level_name=level_name, faction='Loner', location=rv)
            w.role = 'GUARD'
            w.state = 'IDLE'
            w.home_node = 'Rookie Village'
            engine.npcs.append(w)
        # 2 Bridge Guards at Bridge
        bridge = zone_map.get_location('Bridge')
        for i in range(2):
            name = f"Bridge Guard {i+1}"
            g = NPC(name, level_name=level_name, faction='Military', location=bridge)
            g.role = 'GUARD'
            g.state = 'IDLE'
            g.home_node = 'Bridge'
            g.is_stationary = True
            engine.npcs.append(g)

    if level_name == 'garbage':
        flea = zone_map.get_location('Flea Market')
        if flea:
            trader = NPC('Flea Market Trader', level_name=level_name, faction='Trader', location=flea)
            trader.role = 'TRADER'
            trader.is_setpiece = True
            trader.state = 'IDLE'
            trader.is_stationary = True
            engine.npcs.append(trader)
        depot = zone_map.get_location('Depot')
        for i in range(2):
            name = f"Depot Guard {i+1}"
            g = NPC(name, level_name=level_name, faction='Bandit', location=depot)
            g.role = 'GUARD'
            g.state = 'IDLE'
            g.home_node = 'Depot'
            engine.npcs.append(g)

    # Deterministic test spawns for automated tests
    try:
        if str(level_name).lower() == 'deterministic':
            tp = zone_map.get_location('TraderPost')
            if tp:
                t = NPC('DetTrader', level_name=level_name, faction='Trader', location=tp)
                t.role = 'TRADER'
                t.state = 'IDLE'
                t.is_stationary = True
                # give simple, cheap stock for deterministic tests
                try:
                    t.stock = [items_module.Medkit(), items_module.Vodka()]
                except Exception:
                    t.stock = []
                engine.npcs.append(t)

            cf = zone_map.get_location('CombatField')
            if cf:
                b = NPC('Bandit One', level_name=level_name, faction='Bandit', location=cf)
                l = NPC('Loner One', level_name=level_name, faction='Loner', location=cf)
                # make health low so deterministic engagement is easy to test
                try:
                    b.health = 30
                    l.health = 20
                except Exception:
                    pass
                try:
                    # Keep deterministic combatants stationary so tests are reliable
                    b.is_stationary = True
                    l.is_stationary = True
                    b.role = 'COMBATANT'
                    l.role = 'COMBATANT'
                except Exception:
                    pass
                engine.npcs.append(b)
                engine.npcs.append(l)
    except Exception:
        pass
