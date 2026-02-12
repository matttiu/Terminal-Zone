"""Central configuration and registries for the Zone engine.

This file centralizes balance constants and keeps light registries
used by cross-map systems. Additions here should be engine-wide
constants only (avoid heavy logic to prevent circular imports).
"""
from typing import Dict

# Engine-wide balance constants (Tactical Cleanup V1.1)
MAX_GLOBAL_NPCs = 40

# PDA history length for global A-Life movement/event logging
PDA_MAX_HISTORY = 200

# Radiation protection threshold used by armor/hazmat checks
RAD_PROTECTION_THRESHOLD = 0.9

# Scavenging success balance
SCV_SUCCESS_CHANCE = 0.4

# Base anomaly damage modifier
BASE_ANOMALY_DAMAGE = 10


# --- Registries and lightweight maps (kept minimal) ---
# Regional quotas per map (local quotas)
MAP_QUOTAS = {
    'cordon': {'Loner': 10, 'Bandit': 5, 'Military': 8},
    'garbage': {'Loner': 2, 'Bandit': 10, 'Military': 0}
}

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

# Global registry of named ZoneMap instances to allow cross-map systems (population census)
MAP_REGISTRY: Dict[str, object] = {}

__all__ = [
    "MAX_GLOBAL_NPCs",
    "PDA_MAX_HISTORY",
    "RAD_PROTECTION_THRESHOLD",
    "SCV_SUCCESS_CHANCE",
    "BASE_ANOMALY_DAMAGE",
    "MAP_QUOTAS",
    "FACTION_HOSTILE",
    "FACTION_TERRITORY",
    "MAP_REGISTRY",
]
