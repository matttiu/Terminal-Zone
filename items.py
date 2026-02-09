from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class Item:
    name: str
    weight: float = 1.0
    value: int = 0
    is_consumable: bool = True

    def use(self, entity) -> Optional[str]:
        """Apply item effect to an entity. Returns a short message or None."""
        return None


@dataclass
class Medkit(Item):
    heal: int = 25

    def __init__(self, heal: int = 25):
        super().__init__(name="Medkit", weight=1.5, value=10, is_consumable=True)
        self.heal = heal

    def use(self, entity) -> Optional[str]:
        before = entity.health
        entity.health = min(100, entity.health + self.heal)
        return f"Healed {entity.name} for {entity.health - before} HP"


@dataclass
class Vodka(Item):
    rad_reduction: float = 5.0

    def __init__(self, rad_reduction: float = 5.0):
        super().__init__(name="Vodka", weight=0.7, value=5, is_consumable=True)
        self.rad_reduction = rad_reduction

    def use(self, entity) -> Optional[str]:
        before = entity.rads
        entity.rads = max(0.0, entity.rads - self.rad_reduction)
        return f"Reduced Rads by {before - entity.rads:.1f}"


@dataclass
class Artifact(Item):
    artifact_value: int = 100
    rad_penalty: float = 2.0

    def __init__(self, artifact_value: int = 100, rad_penalty: float = 2.0):
        super().__init__(name="Artifact", weight=2.0, value=artifact_value, is_consumable=False)
        self.artifact_value = artifact_value
        self.rad_penalty = rad_penalty

    def use(self, entity) -> Optional[str]:
        entity.rads += self.rad_penalty
        return f"Gained artifact worth {self.artifact_value}, but +{self.rad_penalty} rads"


__all__ = ["Item", "Medkit", "Vodka", "Artifact"]


@dataclass
class Weapon(Item):
    ammo_count: int = 0
    damage: int = 0

    def __init__(self, name: str, ammo_count: int = 0, damage: int = 0, weight: float = 2.0, value: int = 50):
        super().__init__(name=name, weight=weight, value=value, is_consumable=False)
        self.ammo_count = ammo_count
        self.damage = damage


@dataclass
class Armor(Item):
    rad_protection: float = 0.0

    def __init__(self, name: str, rad_protection: float = 0.0, weight: float = 1.5, value: int = 50):
        super().__init__(name=name, weight=weight, value=value, is_consumable=False)
        self.rad_protection = rad_protection


class Bullet(Item):
    def __init__(self, count: int = 1):
        super().__init__(name="Bullets", weight=0.01 * count, value=1 * count, is_consumable=True)


# Specific equipment
class Makarov(Weapon):
    def __init__(self):
        super().__init__(name="Makarov", ammo_count=8, damage=12, weight=1.5, value=120)


class Gasmask(Armor):
    def __init__(self):
        super().__init__(name="Gasmask", rad_protection=0.5, weight=1.2, value=200)


class AK74(Weapon):
    def __init__(self):
        super().__init__(name="AK-74", ammo_count=30, damage=45, weight=4.5, value=400)


__all__.extend(["Weapon", "Armor", "Bullet", "Makarov", "Gasmask"]) 
