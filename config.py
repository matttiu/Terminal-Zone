"""Central configuration and registries for the Zone engine.

This file centralizes balance constants and keeps light registries
used by cross-map systems. Additions here should be engine-wide
constants only (avoid heavy logic to prevent circular imports).

This module includes small, safe helpers used by tooling: a
`validate_config()` routine and a concise `summary()` used by
diagnostic scripts and pre-commit checks.
"""
from typing import Any, Dict, List
import importlib

# Guarded logger: prefer tools.tz_logging when available
try:
    from tools import tz_logging as log
except Exception:
    class _FallbackLog:
        @staticmethod
        def log_exception(msg, e=None):
            try:
                import traceback
                traceback.print_exc()
            except Exception:
                try:
                    print('LOG ERROR:', msg, getattr(e, '__repr__', lambda: e)())
                except Exception:
                    print('LOG ERROR:', msg)

    log = _FallbackLog()

# Engine-wide balance constants (Tactical Cleanup V1.1)
MAX_GLOBAL_NPCs = 40
# alias with corrected pluralization for external callers
MAX_GLOBAL_NPCS = MAX_GLOBAL_NPCs

# Module version for audit and changelogs
VERSION = "0.1.0"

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
MAP_MODULES: List[str] = [
    "maps.cordon",
    "maps.garbage",
    "maps.deterministic",
]

PLUGIN_MODULES = [
    # "my_mod.traders",
]


def register_map(name: str, zone_obj: Any) -> None:
    """Register a ZoneMap instance under a normalized (lowercase) name.

    This is intentionally lightweight to avoid circular imports; callers
    should pass a minimal object that represents a map.
    """
    if not name:
        return
    MAP_REGISTRY[name.lower()] = zone_obj


def load_modules(mods: List[str]) -> None:
    for m in mods:
        try:
            importlib.import_module(m)
        except Exception:
            # best-effort import for optional modules/plugins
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
                except Exception as e:
                    log.log_exception(f"initialize() failed loading {mod_path}", e)
        except Exception as e:
            log.log_exception(f"load_modules() failed importing {mod_path}", e)
            continue

    # Plugins may not expose get_map; import them to allow registration side-effects
    load_modules(PLUGIN_MODULES)


# Optional registries for mod authors
TRADER_REGISTRY: Dict[str, Any] = {}

def register_trader(name: str, data: dict) -> None:
    """Register lightweight trader metadata used by the spawn system.

    `data` is intentionally a simple dict (stock template, restock, etc.)
    to keep this module free from heavy trader logic.
    """
    if not name:
        return
    TRADER_REGISTRY[name] = data or {}

# Faction loadouts: lists of item names to choose from when spawning NPCs
FACTION_LOADOUTS = {
    'Military': ['AK74', 'Gasmask', 'Bullets'],
    'Bandit': ['Makarov', 'Bullets', 'Vodka'],
    'Loner': ['Makarov', 'Medkit', 'Vodka']
}

# Bribe rules (per-faction default); can be overridden per-NPC via `_bribe_amount`
FACTION_BRIBE = {
    'Military': 100,
    'Bandit': 0,  # not bribeable by default
    'Loner': 0
}

# Artifact spawn affinity: favor these locations for artifact finds
ARTIFACT_AFFINITY = {
    'Factory': 0.15,
    'Vehicle Graveyard': 0.25,
}

# Trader economics: multipliers applied to base `Item.value` when buying/selling
TRADER_ECONOMICS = {
    'buy_multiplier': 1.0,   # player buys from trader at value * buy_multiplier
    'sell_multiplier': 1.0,  # player sells to trader at value * sell_multiplier
}

# Reinforcement scheduling: delay range (in turns) for reactive spawns
REINFORCEMENT_DELAY_RANGE = (3, 6)

# Mutant variants for richer worldbuilding
MUTANT_VARIANTS = {
    'Blind Dog': {'hp': 50, 'dialogue': ['*growl*', '*whimper*'], 'chance': 0.6},
    'Pseudodog': {'hp': 80, 'dialogue': ['*howl*', '*snap*'], 'chance': 0.3},
    'Bloodsucker': {'hp': 120, 'dialogue': ['*hiss*', '*silence*'], 'chance': 0.1}
}


# Auto-initialize disabled here to avoid circular imports with map modules.
# Maps are imported explicitly by the application bootstrap (main.py) when needed.


def validate_config(raise_on_error: bool = False) -> List[str]:
    """Perform lightweight validation of the configuration.

    Returns a list of error messages (empty if OK). When
    `raise_on_error` is True a RuntimeError is raised on first error.
    """
    errors: List[str] = []
    if not isinstance(MAP_REGISTRY, dict):
        errors.append("MAP_REGISTRY must be a dict")
    if not isinstance(TRADER_REGISTRY, dict):
        errors.append("TRADER_REGISTRY must be a dict")
    if not isinstance(MAP_MODULES, list):
        errors.append("MAP_MODULES must be a list of module paths")
    if errors and raise_on_error:
        raise RuntimeError('; '.join(errors))
    return errors


def summary() -> Dict[str, Any]:
    """Return a concise diagnostic summary for tooling and audits."""
    return {
        'version': VERSION,
        'maps_registered': sorted(list(MAP_REGISTRY.keys())),
        'traders_registered': sorted(list(TRADER_REGISTRY.keys())),
        'map_modules': list(MAP_MODULES),
    }

__all__ = [
    "VERSION",
    "MAX_GLOBAL_NPCs",
    "MAX_GLOBAL_NPCS",
    "PDA_MAX_HISTORY",
    "RAD_PROTECTION_THRESHOLD",
    "SCV_SUCCESS_CHANCE",
    "BASE_ANOMALY_DAMAGE",
    "MAP_QUOTAS",
    "FACTION_HOSTILE",
    "FACTION_TERRITORY",
    "MAP_REGISTRY",
    "MAP_MODULES",
    "TRADER_REGISTRY",
    "register_map",
    "register_trader",
    "validate_config",
    "summary",
]
