from world import ZoneMap, Location


def get_map() -> ZoneMap:
    m = ZoneMap()
    # canonical map name used by MAP_QUOTAS and registry
    m.name = 'Cordon'
    # authorable hotspots for systemic behavior
    m.hotspots = ['Factory', 'Farm', 'ATP', 'Rookie Village']
    # Metadata for worldbuilding: preferred trader spawn points and POIs
    m.trader_points = [
        {'name': 'Sidorovich', 'location': 'Rookie Village', 'notes': 'Primary trader for Cordon', 'stock': ['Medkit', 'Vodka', 'Makarov', 'Bullets'], 'restock_freq': 200}
    ]
    try:
        from world import register_map
        register_map(m)
    except Exception as e:
        print(f"DEBUG ERROR: [maps.cordon.register_map] {e}")

    rookie = Location('Rookie Village', 'Small loner settlement and shelter', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Loner')
    mill = Location('Mill', 'Old water mill, neutral ground', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner=None)
    atp = Location('ATP', 'Bandit outpost clustered around a wrecked train', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Bandit')
    bridge = Location('Bridge', 'Military-controlled bridge over the river', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Military')
    bridge.is_restricted = True
    farm = Location('Farm', 'Small agricultural plot between bridge and factory', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner=None)
    factory = Location('Factory', 'Derelict factory complex', radiation=0.0, anomaly_risk=0.1, owner=None)
    checkpoint = Location('Checkpoint', 'Frontline checkpoint between sectors', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Military')
    checkpoint.is_restricted = True
    checkpoint.transition_to = 'garbage'
    watchtower = Location('Watchtower', 'Old observation post with clear views', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Military')
    riverside = Location('Riverside', 'Shoreline with salvageable wrecks', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner=None)

    for L in (rookie, mill, atp, bridge, farm, factory, checkpoint, watchtower, riverside):
        m.add_location(L)

    # create a north-south corridor: Rookie -> Mill -> Bridge -> Farm -> Factory -> Checkpoint
    m.connect('Rookie Village', 'Mill')
    m.connect('Mill', 'Bridge')
    m.connect('Bridge', 'Farm')
    m.connect('Farm', 'Factory')
    m.connect('Factory', 'Checkpoint')
    # ATP should be reachable from both Farm and Factory to avoid one-way dead-ends
    m.connect('Farm', 'ATP')
    m.connect('Factory', 'ATP')
    # additional local links
    m.connect('Rookie Village', 'Riverside')
    m.connect('Mill', 'Watchtower')

    return m
