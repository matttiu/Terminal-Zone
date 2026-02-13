from __future__ import annotations
import random
from typing import Optional, TYPE_CHECKING
from entities import Entity
import items as items_module
if TYPE_CHECKING:
    from items import Armor, Weapon
import config


def process_environment(entity: Entity, pda_feed: Optional[object] = None) -> None:
    """Apply environmental effects like radiation to the entity.

    - If the location has radiation and it's not a shelter, the entity accrues rads
      and may take health damage unless they have protection (e.g., 'hazmat').
    """
    loc = entity.location
    if not loc:
        return

    rad = getattr(loc, "radiation", 0.0)
    if rad <= 0.0:
        return

    # Inventory was changed to an Inventory object; check by isinstance for protective gear
    inv_items = getattr(entity.inventory, 'items', [])
    # Items that provide full protection (e.g., heavy armor/hazmat) are Armor with high rad_protection
    protected = any(isinstance(i, items_module.Armor) and getattr(i, 'rad_protection', 0.0) >= config.RAD_PROTECTION_THRESHOLD for i in inv_items)
    # detect gasmask/armor protection to reduce radiation
    gasmask_protection = 0.0
    for it in inv_items:
        try:
            if isinstance(it, items_module.Gasmask) or (isinstance(it, items_module.Armor) and getattr(it, 'rad_protection', 0.0) > 0.0):
                gasmask_protection = max(gasmask_protection, getattr(it, 'rad_protection', 0.0))
        except Exception as e:
            print(f"DEBUG ERROR: [mechanics-gasmask-detect] {e}")
    if loc.is_shelter:
        if pda_feed:
            pda_feed.log(f"{entity.name} is sheltering in {loc.name}; emissions reduced")
        return

    if not protected:
        # Apply gasmask protection if present (reduces incoming rad)
        effective_rad = rad * (1.0 - gasmask_protection)
        entity.rads += effective_rad
        # Damage scales with effective radiation; clamp to int
        damage = max(0, int(effective_rad))
        if damage > 0:
            entity.health -= damage
            if pda_feed:
                pda_feed.log(f"{entity.name} takes {damage} radiation damage at {loc.name} (rads={entity.rads:.1f})")
    else:
        # small protection effect: reduce rads gain
        entity.rads += rad * 0.2
        if pda_feed:
            pda_feed.log(f"{entity.name} resists radiation at {loc.name} (rads={entity.rads:.1f})")


def check_anomaly(entity: Entity, pda_feed: Optional[object] = None) -> bool:
    """Rolls for an anomaly event based on the location's `anomaly_risk`.

    Returns True if an anomaly triggers and applies light damage.
    """
    loc = entity.location
    if not loc:
        return False
    risk = getattr(loc, "anomaly_risk", 0.0)
    if risk <= 0.0:
        return False

    roll = random.random()
    if roll < risk:
        # Apply a small random effect; anomaly damage is increased (bolt lethality)
        # Use configured base anomaly damage as the effective scale floor.
        # This ensures world tuning is centralized in `config.py`.
        try:
            base = int(getattr(config, 'BASE_ANOMALY_DAMAGE', 10))
        except Exception:
            base = 10
        damage = random.randint(1, max(1, int(risk * base)))
        # Perception 'bolt' check: chance to avoid (bolt chose a different path)
        perception_roll = random.random()
        # 50% base chance to notice/avoid; this can be extended with items/skills later
        if perception_roll < 0.5:
            if pda_feed:
                pda_feed.log(f"ANOMALY: bolt found a different path — {entity.name} avoided damage at {loc.name}")
            return True
        # failed perception: take full doubled damage
        entity.health -= damage
        if pda_feed:
            pda_feed.log(f"ANOMALY: {entity.name} hit by anomaly at {loc.name} for {damage} dmg")
            # if PDA has a backref to engine, increment anomaly counters
            try:
                if hasattr(pda_feed, 'engine') and getattr(pda_feed.engine, 'anomaly_hp_lost', None) is not None:
                    pda_feed.engine.anomaly_hp_lost += damage
            except Exception as e:
                print(f"DEBUG ERROR: [mechanics-increment-anomaly-counter] {e}")
        return True
    return False


__all__ = ["process_environment", "check_anomaly"]
