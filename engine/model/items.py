"""Items: static definitions loaded from JSON, and the stacks entities carry.

An item's *behaviour* is a list of effects, each naming an operation the engine
implements. Content authors combine those operations; they never write code, so
adding a new consumable is a JSON edit rather than a new Python class.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping

from ..content import schema as s
from ..errors import ContentError


@dataclass(frozen=True)
class Effect:
    """One operation applied to an entity when an item is used."""

    op: str
    amount: float


@dataclass(frozen=True)
class WeaponSpec:
    damage: int
    ammo: str | None
    magazine: int
    loaded: int


@dataclass(frozen=True)
class ArmorSpec:
    rad_protection: float
    damage_reduction: float
    # Which body slot the piece occupies. Only one item per slot is worn, so a
    # gasmask and a jacket stack but two jackets do not. Packs that predate
    # slots get "body" for everything, which matches the old best-of behaviour.
    slot: str = "body"

    @property
    def rating(self) -> float:
        """A rough single number for picking the better of two pieces."""
        return self.damage_reduction + self.rad_protection


@dataclass(frozen=True)
class ItemDef:
    """Immutable definition of an item type, shared by every stack of it."""

    id: str
    name: str
    category: str
    weight: float = 1.0
    value: int = 0
    description: str = ""
    stackable: bool = False
    consume_on_use: bool = True
    effects: tuple[Effect, ...] = ()
    weapon: WeaponSpec | None = None
    armor: ArmorSpec | None = None

    @property
    def is_weapon(self) -> bool:
        return self.weapon is not None

    @property
    def is_armor(self) -> bool:
        return self.armor is not None

    @property
    def is_usable(self) -> bool:
        return bool(self.effects)


class Item:
    """A concrete stack of an item, in the world or in an inventory.

    Stackable definitions (ammo) use ``count``; weapons track their own
    ``loaded`` rounds so two of the same rifle can hold different magazines.
    """

    __slots__ = ("definition", "count", "loaded")

    def __init__(self, definition: ItemDef, count: int = 1, loaded: int | None = None) -> None:
        self.definition = definition
        self.count = max(1, int(count)) if definition.stackable else 1
        if definition.weapon is not None:
            self.loaded = definition.weapon.loaded if loaded is None else max(0, int(loaded))
        else:
            self.loaded = 0

    @property
    def id(self) -> str:
        return self.definition.id

    @property
    def name(self) -> str:
        return self.definition.name

    @property
    def weight(self) -> float:
        return self.definition.weight * self.count

    @property
    def value(self) -> int:
        return int(self.definition.value * self.count)

    def label(self) -> str:
        """Display name, annotated with count or loaded rounds where useful."""
        if self.definition.stackable and self.count > 1:
            return f"{self.name} x{self.count}"
        if self.definition.weapon is not None:
            return f"{self.name} [{self.loaded}/{self.definition.weapon.magazine}]"
        return self.name

    def split(self, count: int) -> "Item":
        """Remove ``count`` units from this stack and return them as a new stack."""
        if not self.definition.stackable:
            raise ValueError(f"{self.name} is not stackable")
        take = max(0, min(int(count), self.count))
        self.count -= take
        return Item(self.definition, take)

    def merge(self, other: "Item") -> bool:
        """Absorb another stack of the same definition; False if incompatible."""
        if not self.definition.stackable or other.definition.id != self.definition.id:
            return False
        self.count += other.count
        return True

    def __repr__(self) -> str:
        return f"<Item {self.definition.id} x{self.count}>"


# --- Effect operations -------------------------------------------------------
# Each operation is a mechanism. Content chooses which ones to invoke and with
# what magnitude; the vocabulary is deliberately small and general.

EffectFn = Callable[[object, float, object], str]


def _effect_heal(entity, amount: float, rules) -> str:
    before = entity.health
    entity.health = min(rules.max_health, entity.health + int(amount))
    gained = entity.health - before
    return f"restored {gained} HP" if gained else "no wounds to close"


def _effect_damage(entity, amount: float, rules) -> str:
    entity.health -= int(amount)
    return f"took {int(amount)} damage"


def _effect_add_rads(entity, amount: float, rules) -> str:
    entity.rads += float(amount)
    return f"+{amount:g} rads"


def _effect_reduce_rads(entity, amount: float, rules) -> str:
    before = entity.rads
    entity.rads = max(0.0, entity.rads - float(amount))
    return f"-{before - entity.rads:.1f} rads"


EFFECT_OPS: dict[str, EffectFn] = {
    "heal": _effect_heal,
    "damage": _effect_damage,
    "add_rads": _effect_add_rads,
    "reduce_rads": _effect_reduce_rads,
}


def apply_effects(item: Item, entity, rules) -> list[str]:
    """Apply every effect on ``item`` to ``entity``; one message per effect."""
    messages: list[str] = []
    for effect in item.definition.effects:
        operation = EFFECT_OPS.get(effect.op)
        if operation is None:
            continue
        messages.append(operation(entity, effect.amount, rules))
    return messages


# --- Loading -----------------------------------------------------------------

def parse_item(raw: Mapping, path: str) -> ItemDef:
    """Build an :class:`ItemDef` from one entry of ``items.json``."""
    item_id = s.get_id(raw, "id", path)
    where = f"{path}[{item_id}]"

    effects: list[Effect] = []
    for index, entry in enumerate(s.get_list(raw, "effects", where)):
        effect_path = s.sub(s.sub(where, "effects"), index)
        entry = s.obj(entry, effect_path)
        op = s.get_id(entry, "op", effect_path)
        if op not in EFFECT_OPS:
            raise ContentError(
                f"unknown effect '{op}'; supported effects are: "
                + ", ".join(sorted(EFFECT_OPS)),
                effect_path,
            )
        effects.append(Effect(op, s.get_number(entry, "amount", effect_path, 0)))

    weapon = None
    if "weapon" in raw:
        weapon_path = s.sub(where, "weapon")
        block = s.get_dict(raw, "weapon", where)
        magazine = max(1, s.get_int(block, "magazine", weapon_path, 1))
        weapon = WeaponSpec(
            damage=s.get_int(block, "damage", weapon_path),
            ammo=s.get_id(block, "ammo", weapon_path, None),
            magazine=magazine,
            loaded=max(0, s.get_int(block, "loaded", weapon_path, magazine)),
        )

    armor = None
    if "armor" in raw:
        armor_path = s.sub(where, "armor")
        block = s.get_dict(raw, "armor", where)
        armor = ArmorSpec(
            rad_protection=s.get_number(block, "rad_protection", armor_path, 0.0),
            damage_reduction=s.get_number(block, "damage_reduction", armor_path, 0.0),
            slot=s.get_id(block, "slot", armor_path, "body"),
        )

    return ItemDef(
        id=item_id,
        name=s.get_str(raw, "name", where, item_id.replace("_", " ").title()),
        category=s.get_id(raw, "category", where, "misc"),
        weight=s.get_number(raw, "weight", where, 1.0),
        value=s.get_int(raw, "value", where, 0),
        description=s.get_str(raw, "description", where, ""),
        stackable=s.get_bool(raw, "stackable", where, False),
        consume_on_use=s.get_bool(raw, "consume_on_use", where, bool(effects)),
        effects=tuple(effects),
        weapon=weapon,
        armor=armor,
    )
