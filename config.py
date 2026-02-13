"""Central configuration and registries for the Zone engine.

This file centralizes balance constants and keeps light registries
used by cross-map systems. Additions here should be engine-wide
constants only (avoid heavy logic to prevent circular imports).
"""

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
from typing import Dict
import importlib
from typing import Any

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

# Mod lists: edit these to add maps or plugins (module paths)
MAP_MODULES = [
    "maps.cordon",
    "maps.garbage",
    "maps.deterministic",
]

PLUGIN_MODULES = [
    # "my_mod.traders",
]


def register_map(name: str, zone_obj: Any) -> None:
    if not name:
        return
    MAP_REGISTRY[name.lower()] = zone_obj


def load_modules(mods: list[str]) -> None:
    for m in mods:
        try:
            importlib.import_module(m)
        except Exception:
            continue


def initialize() -> None:
    # Import map modules and, where available, call their `get_map()` to
    # obtain a ZoneMap instance and register it. This avoids relying solely
    # on side-effect registration during module import and makes loading
    # deterministic for tooling.
    for mod_path in MAP_MODULES:
        try:
            module = importlib.import_module(mod_path)
            gm = getattr(module, 'get_map', None)
            if callable(gm):
                try:
                    zm = gm()
                    # register by map name (lowercased inside register_map)
                    register_map(getattr(zm, 'name', None), zm)
                except Exception:
                    pass
        except Exception:
            continue

    # Plugins may not expose get_map; import them to allow registration side-effects
    load_modules(PLUGIN_MODULES)


# Optional registries for mod authors
MAP_QUOTAS = MAP_QUOTAS
TRADER_REGISTRY: Dict[str, Any] = {}

def register_trader(name: str, data: dict) -> None:
    if not name:
        return
    TRADER_REGISTRY[name] = data or {}


# Auto-initialize registries where possible
try:
    initialize()
except Exception:
    pass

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
