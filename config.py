"""
Central configuration and registries for the Zone engine.

Holds global faction relations, map quotas, and the persistent
`MAP_REGISTRY` used by map modules. This file is intended to
avoid circular imports between core systems, world, and entities.
"""
from typing import Dict

# Faction relations: which factions are hostile to which
FACTION_HOSTILE = {
    'Bandit': ['Loner', 'Military'],
    'Loner': ['Bandit'],
    'Military': ['Bandit']
}

# Territorial allowances per faction (lowercase map names)
FACTION_TERRITORY = {
    'Military': ['cordon', 'agroprom'],
    'Bandit': ['cordon', 'garbage'],
    'Loner': ['cordon', 'garbage', 'rostok']
}

# Regional quotas per map (local quotas)
MAP_QUOTAS = {
    'cordon': {'Loner': 10, 'Bandit': 5, 'Military': 8},
    'garbage': {'Loner': 2, 'Bandit': 10, 'Military': 0}
}

# Global registry of named ZoneMap instances to allow cross-map systems (population census)
# This must remain a single persistent dict used by world.register_map and PopulationManager.
MAP_REGISTRY: Dict[str, object] = {}

__all__ = ["FACTION_HOSTILE", "FACTION_TERRITORY", "MAP_QUOTAS", "MAP_REGISTRY"]
