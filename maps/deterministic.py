from world import ZoneMap, Location


def get_map() -> ZoneMap:
    m = ZoneMap()
    m.name = 'deterministic'
    try:
        from world import register_map
        register_map(m)
    except Exception as e:
        print(f"DEBUG ERROR: [maps.deterministic.register_map] {e}")

    start = Location('Start', 'Deterministic start node for tests', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Loner')
    trader = Location('TraderPost', 'Small trader outpost for deterministic tests', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Trader')
    combat = Location('CombatField', 'Open field used to test combat resolution', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner=None)

    for L in (start, trader, combat):
        m.add_location(L)

    m.connect('Start', 'TraderPost')
    m.connect('TraderPost', 'CombatField')

    return m
