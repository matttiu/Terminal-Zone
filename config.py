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

try:
    from tools import tz_logging as log
except Exception:
    class _FallbackLog:
        @staticmethod
        def debug(msg, *args, **kwargs):
            pass
        
        @staticmethod
        def info(msg):
            print(f"[INFO] {msg}")
        
        @staticmethod
        def warning(msg):
            print(f"[WARN] {msg}")
        
        @staticmethod
        def error(msg):
            print(f"[ERROR] {msg}")
        
        @staticmethod
        def log_exception(msg, e=None):
            try:
                import traceback
                if e:
                    print(f"[EXCEPTION] {msg}: {e}")
                else:
                    print(f"[EXCEPTION] {msg}")
                traceback.print_exc()
            except Exception:
                print(f"[EXCEPTION] {msg}")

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
# Primary relation matrix: -1 hostile, 0 neutral, 1 ally
RELATION_MATRIX = {
    'Loner': {'Bandit': -1, 'Military': 0, 'Trader': 0, 'Mutant': -1, 'Player': 0},
    'Bandit': {'Loner': -1, 'Military': -1, 'Trader': -1, 'Mutant': -1, 'Player': -1},
    'Military': {'Loner': 0, 'Bandit': -1, 'Trader': 0, 'Mutant': -1, 'Player': 0},
    'Trader': {'Loner': 0, 'Bandit': -1, 'Military': 0, 'Mutant': -1, 'Player': 0},
    'Mutant': {'Loner': -1, 'Bandit': -1, 'Military': -1, 'Trader': -1, 'Player': -1},
    # 'Player' may be used as a pseudo-faction for player-specific relations
    'Player': {'Loner': 0, 'Bandit': -1, 'Military': -1, 'Trader': 0, 'Mutant': -1},
}

# Backwards-compatible alias to support existing modules that import FACTION_HOSTILE
def _build_faction_hostile_from_matrix():
    d = {}
    for src, targets in RELATION_MATRIX.items():
        hostile = [t for t, v in targets.items() if v == -1]
        if hostile:
            d[src] = hostile
    return d

FACTION_HOSTILE = _build_faction_hostile_from_matrix()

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


# New Data-Driven Registries
# ENTITY_TEMPLATES: templates for named NPC templates referenced by maps
ENTITY_TEMPLATES = {
    'sidorovich': {
        'name': 'Sidorovich',
        'role': 'TRADER',
        'faction': 'Trader',
        'is_stationary': True,
        'stock_template': ['Medkit', 'Vodka', 'Artifact'],
        'dialogue': ["I'm buying, I'm selling..."]
    },
    'default_guard': {
        'role': 'GUARD',
        'faction': 'Military'
    }
}

# MUTANT_DATA: canonical stats for mutant types used by the engine
MUTANT_DATA = {
    'Blind Dog': {'hp': 50, 'damage': 8, 'speed': 1.2},
    'Pseudodog': {'hp': 80, 'damage': 12, 'speed': 1.0},
    'Bloodsucker': {'hp': 120, 'damage': 25, 'speed': 0.9}
}

# Expanded templates required by the Golden Prompt
ENTITY_TEMPLATES.update({
    'flea_market_trader': {
        'name': 'Flea Market Trader',
        'faction': 'Trader',
        'role': 'TRADER',
        'stock_template': ['Vodka', 'Medkit', 'Bullets']
    },
    'bridge_guard': {
        'name': 'Bridge Guard',
        'faction': 'Military',
        'role': 'GUARD',
        'stock_template': ['AK74', 'Gasmask']
    }
})

# Mutant canonical stats (data-driven)
MUTANT_DATA.update({
    'Flesh': {'hp': 40, 'damage': 8, 'speed': 'Medium'},
    'Boar': {'hp': 80, 'damage': 20, 'speed': 'Fast'},
    'Blind Dog': {'hp': 30, 'damage': 12, 'speed': 'Very Fast'}
})

# Ensure every faction in the relation matrix has a loadout entry to avoid NoneType
LOADOUT_REGISTRY = {fac: FACTION_LOADOUTS.get(fac, []) for fac in RELATION_MATRIX.keys()}

# Factions that should receive patrol routes by default (data-driven)
PATROL_FACTIONS = ['Military']

AI_CONFIG = {
    'movement_chance': 0.7,
    'movement_chance_guard_home': 0.9,
    'retreat_health_threshold': 30,
    'retreat_duration_ticks': 3,
    'shelter_seek_health_threshold': 50,
    'shelter_seek_rads_threshold': 2.0,
    'home_tether_distance': 2,
    'home_tether_nearby_chance': 0.4,
    'scavenge_commit_ticks': 5,
    'scavenge_patrol_ticks': 3,
    'scavenge_shelter_weight': 0.6,
    'scavenge_wild_weight': 0.5,
    'scavenge_at_home_weight': 0.4,
    'restlessness_chance': 0.05,
    'patrol_chance': 0.05,
    'break_contact_health_threshold': 30,
    'inventory_overweight_threshold': 20.0,
    'squad_formation_chance': 0.3,
    'squad_min_size': 2,
    'emergency_shelter_chance': 0.9,
    'auto_heal_threshold': 70,
    'auto_rad_threshold': 2.0,
    'wild_scavenge_weight': 0.5,
    'wild_idle_weight': 0.25,
    'wild_move_weight': 0.15,
    'shelter_scavenge_weight': 0.6,
    'shelter_idle_weight': 0.2,
    'shelter_move_weight': 0.1,
    'home_scavenge_weight': 0.4,
    'home_idle_weight': 0.3,
    'home_move_weight': 0.3,
}

COMBAT_CONFIG = {
    'player_base_damage': 35,
    'default_unarmed_damage': 2,
    'default_combat_damage': 10,
    'reinforcement_delay_range': (3, 6),
    'reinforcement_count_range': (1, 2),
    'corpse_bullet_min': 5,
    'corpse_bullet_max': 15,
}

ITEM_DATA = {
    'Medkit': {'type': 'consumable', 'weight': 1.5, 'value': 10, 'heal': 25},
    'Vodka': {'type': 'consumable', 'weight': 0.7, 'value': 5, 'rad_reduction': 5.0},
    'Makarov': {'type': 'weapon', 'weight': 1.5, 'value': 120, 'ammo_count': 8, 'damage': 12},
    'AK-74': {'type': 'weapon', 'weight': 4.5, 'value': 400, 'ammo_count': 30, 'damage': 45},
    'Gasmask': {'type': 'armor', 'weight': 1.2, 'value': 200, 'rad_protection': 0.5},
    'Bullets': {'type': 'ammo', 'weight_per_count': 0.01, 'value_per_count': 1},
    'Artifact': {'type': 'artifact', 'weight': 2.0, 'value': 100, 'rad_penalty': 2.0},
}

DIALOGUE_CONFIG = {
    'faction_greetings': {
        'Loner': ["Watch out for the anomalies nearby."],
        'Trader': ["I'm buying, I'm selling..."],
        'Military': ["Clearance required. Move along or pay up."],
        'Guard': ["Move along, Stalker."],
    },
    'hostile_responses': {
        'Bandit': None,
        'default': "Give me {bribe} RU or else."
    },
    'bribe_amounts': {
        'Military': 100,
        'default': 50
    }
}

MUTANT_REGISTRY = {
    'Blind Dog': {'hp': 50, 'damage': 8, 'speed': 'Very Fast', 'dialogue': ['*growl*', '*whimper*'], 'spawn_weight': 0.6},
    'Pseudodog': {'hp': 80, 'damage': 12, 'speed': 'Fast', 'dialogue': ['*howl*', '*snap*'], 'spawn_weight': 0.3},
    'Bloodsucker': {'hp': 120, 'damage': 25, 'speed': 'Slow', 'dialogue': ['*hiss*', '*silence*'], 'spawn_weight': 0.1},
    'Flesh': {'hp': 40, 'damage': 8, 'speed': 'Medium', 'dialogue': ['*squeal*'], 'spawn_weight': 0.7},
    'Boar': {'hp': 80, 'damage': 20, 'speed': 'Fast', 'dialogue': ['*snort*'], 'spawn_weight': 0.3},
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
    "AI_CONFIG",
    "COMBAT_CONFIG",
    "ITEM_DATA",
    "DIALOGUE_CONFIG",
    "MUTANT_REGISTRY",
]
