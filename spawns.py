from entities import NPC
from entities import generate_stalker_name


def seed(engine, zone_map, level_name: str):
    """Place initial static entities for a given level into engine.npcs."""
    if level_name == 'cordon':
        # Sidorovich (Trader) at Rookie Village
        rv = zone_map.get_location('Rookie Village')
        if rv:
            s = NPC('Sidorovich', location=rv)
            s.faction = 'Trader'
            s.role = 'TRADER'
            s.state = 'IDLE'
            s.is_stationary = True
            s.level_name = 'cordon'
            engine.npcs.append(s)
        # Wolf (Guard) at Rookie Village
        if rv:
            w = NPC('Wolf', location=rv)
            w.faction = 'Loner'
            w.role = 'GUARD'
            w.state = 'IDLE'
            w.home_node = 'Rookie Village'
            w.level_name = 'cordon'
            engine.npcs.append(w)
        # 2 Bridge Guards at Bridge
        bridge = zone_map.get_location('Bridge')
        for i in range(2):
            name = f"Bridge Guard {i+1}"
            g = NPC(name, location=bridge)
            g.faction = 'Military'
            g.role = 'GUARD'
            g.state = 'IDLE'
            g.home_node = 'Bridge'
            g.is_stationary = True
            g.level_name = 'cordon'
            engine.npcs.append(g)

    if level_name == 'garbage':
        flea = zone_map.get_location('Flea Market')
        if flea:
            trader = NPC('Flea Market Trader', location=flea)
            trader.faction = 'Trader'
            trader.role = 'TRADER'
            trader.state = 'IDLE'
            trader.is_stationary = True
            trader.level_name = 'garbage'
            engine.npcs.append(trader)
        depot = zone_map.get_location('Depot')
        for i in range(2):
            name = f"Depot Guard {i+1}"
            g = NPC(name, location=depot)
            g.faction = 'Bandit'
            g.role = 'GUARD'
            g.state = 'IDLE'
            g.home_node = 'Depot'
            g.level_name = 'garbage'
            engine.npcs.append(g)
