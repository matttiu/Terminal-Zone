"""Utility functions for the Zone engine.

Centralizes common patterns like level name normalization and NPC lookups
to ensure consistency across the codebase.
"""
from __future__ import annotations
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from entities import Entity, NPC
    from world import Location
    from systems import SimulationEngine


def normalize_level_name(name) -> str:
    return str(name or '').lower().strip()


def get_npcs_at_location(
    engine: 'SimulationEngine',
    location: 'Location',
    level_name: Optional[str] = None,
    strict_level: bool = False
) -> List['NPC']:
    """Get all NPCs at a specific location.
    
    Single source-of-truth for NPC lookups. Uses engine.npcs as the
    canonical list and filters by location name and optionally level.
    
    Args:
        engine: The simulation engine containing all NPCs
        location: The location to filter by
        level_name: Optional level name to filter by (case-insensitive)
        strict_level: If True, require exact level match. If False, allow NPCs
                      from the same map or unknown level.
    
    Returns:
        List of NPCs at the specified location
    """
    if not location:
        return []
    
    loc_name = getattr(location, 'name', None)
    if not loc_name:
        return []
    
    level = normalize_level_name(level_name) if level_name else None
    
    result = []
    for n in getattr(engine, 'npcs', []):
        try:
            n_loc = getattr(n, 'location', None)
            if not n_loc:
                continue
            if getattr(n_loc, 'name', None) != loc_name:
                continue
            if level is not None and strict_level:
                n_level = normalize_level_name(getattr(n, 'level_name', None))
                if n_level != level:
                    continue
            result.append(n)
        except Exception:
            continue
    
    return result


def get_traders_at_location(
    engine: 'SimulationEngine',
    location: 'Location'
) -> List['NPC']:
    """Get all traders at a specific location."""
    npcs = get_npcs_at_location(engine, location)
    return [
        n for n in npcs
        if getattr(n, 'is_trader', False) or getattr(n, 'faction', None) == 'Trader'
    ]


def get_hostile_npcs_at_location(
    engine: 'SimulationEngine',
    location: 'Location',
    target_faction: str
) -> List['NPC']:
    """Get NPCs at location that are hostile to the given faction."""
    npcs = get_npcs_at_location(engine, location)
    from config import RELATION_MATRIX
    
    hostile = []
    for n in npcs:
        n_fac = getattr(n, 'faction', None)
        if n_fac:
            rel = RELATION_MATRIX.get(n_fac, {}).get(target_faction, 0)
            if rel == -1:
                hostile.append(n)
    
    return hostile


__all__ = [
    "normalize_level_name",
    "get_npcs_at_location",
    "get_traders_at_location",
    "get_hostile_npcs_at_location",
]
