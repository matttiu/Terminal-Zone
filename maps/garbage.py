from world import ZoneMap, Location


def get_map() -> ZoneMap:
    m = ZoneMap()
    m.name = 'Garbage'
    m.hotspots = ['Depot', 'Flea Market', 'Vehicle Graveyard']
    # Metadata for worldbuilding: trader and POI hints
    m.trader_points = [
        {'name': 'Flea Market Trader', 'location': 'Flea Market', 'notes': 'Local bazaar trader', 'stock': ['Vodka', 'Medkit', 'Bullets'], 'restock_freq': 40}
    ]
    try:
        from world import register_map
        register_map(m)
    except Exception as e:
        print(f"DEBUG ERROR: [maps.garbage.register_map] {e}")

    south_cp = Location('South Checkpoint', 'Checkpoint connecting back to the Cordon', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Military')
    south_cp.is_restricted = True
    south_cp.transition_to = 'cordon'
    flea = Location('Flea Market', 'Small bazaar and loner shelter', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Loner')
    depot = Location('Depot', 'Makeshift bandit depot', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Bandit')
    graveyard = Location('Vehicle Graveyard', 'Rusting hulks and radiation hotspots', radiation=0.6, anomaly_risk=0.4, is_shelter=False, owner=None)
    north_cp = Location('Northern Checkpoint', 'Northern transit point, neutral observation post', radiation=0.0, anomaly_risk=0.0, owner=None)

    shack = Location('Scrap Shack', 'Makeshift shelter and scavenger outpost', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Loner')
    obs = Location('Observation Post', 'Neutral vantage point', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner=None)
    for L in (south_cp, flea, depot, graveyard, north_cp, shack, obs):
        m.add_location(L)

    # connections as specified
    m.connect('South Checkpoint', 'Flea Market')
    m.connect('Flea Market', 'Depot')
    m.connect('Flea Market', 'Vehicle Graveyard')
    m.connect('Depot', 'Northern Checkpoint')
    m.connect('Flea Market', 'Scrap Shack')
    m.connect('Vehicle Graveyard', 'Observation Post')

    return m
