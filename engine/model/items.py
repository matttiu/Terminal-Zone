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
    # Multiplies the base hit chance: 1.0 is average, a scoped rifle might be
    # 1.2, a sawn-off 0.8.
    accuracy: float = 1.0


@dataclass(frozen=True)
class ThrowSpec:
    """Something thrown at a node: hits up to ``targets`` people there."""

    damage: tuple[int, int]
    targets: int = 3
    # Whether it can also hit people who are not hostile to the thrower.
    indiscriminate: bool = True


@dataclass(frozen=True)
class DetectorSpec:
    """Finds hidden artifacts at a node; ``chance`` per scan to find one."""

    chance: float = 0.5


@dataclass(frozen=True)
class PassiveSpec:
    """What an artifact does while worn on the belt."""

    per_turn: tuple["Effect", ...] = ()
    damage_reduction: float = 0.0
    rad_protection: float = 0.0
    carry: float = 0.0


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
    throwable: ThrowSpec | None = None
    detector: DetectorSpec | None = None
    passive: PassiveSpec | None = None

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


def _effect_feed(entity, amount: float, rules) -> str:
    before = getattr(entity, "hunger", 0.0)
    entity.hunger = max(0.0, before - float(amount))
    return "less hungry" if before > entity.hunger else "not hungry"


def _effect_rest(entity, amount: float, rules) -> str:
    before = getattr(entity, "fatigue", 0.0)
    entity.fatigue = max(0.0, before - float(amount))
    return "more alert" if before > entity.fatigue else "already alert"


def _effect_stop_bleeding(entity, amount: float, rules) -> str:
    if getattr(entity, "bleeding", 0) > 0:
        entity.bleeding = 0
        return "bleeding stopped"
    return "no bleeding to stop"


EFFECT_OPS: dict[str, EffectFn] = {
    "heal": _effect_heal,
    "damage": _effect_damage,
    "add_rads": _effect_add_rads,
    "reduce_rads": _effect_reduce_rads,
    "feed": _effect_feed,
    "rest": _effect_rest,
    "stop_bleeding": _effect_stop_bleeding,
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

    effects = _parse_effects(raw, "effects", where)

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
            accuracy=s.get_number(block, "accuracy", weapon_path, 1.0),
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

    throwable = None
    if "throwable" in raw:
        throw_path = s.sub(where, "throwable")
        block = s.get_dict(raw, "throwable", where)
        throwable = ThrowSpec(
            damage=s.get_range(block, "damage", throw_path),
            targets=max(1, s.get_int(block, "targets", throw_path, 3)),
            indiscriminate=s.get_bool(block, "indiscriminate", throw_path, True),
        )

    detector = None
    if "detector" in raw:
        block = s.get_dict(raw, "detector", where)
        detector = DetectorSpec(chance=s.get_number(block, "chance", s.sub(where, "detector"), 0.5))

    passive = None
    if "passive" in raw:
        passive_path = s.sub(where, "passive")
        block = s.get_dict(raw, "passive", where)
        passive = PassiveSpec(
            per_turn=tuple(_parse_effects(block, "per_turn", passive_path)),
            damage_reduction=s.get_number(block, "damage_reduction", passive_path, 0.0),
            rad_protection=s.get_number(block, "rad_protection", passive_path, 0.0),
            carry=s.get_number(block, "carry", passive_path, 0.0),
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
        throwable=throwable,
        detector=detector,
        passive=passive,
    )


def _parse_effects(raw: Mapping, key: str, where: str) -> list[Effect]:
    effects: list[Effect] = []
    for index, entry in enumerate(s.get_list(raw, key, where)):
        effect_path = s.sub(s.sub(where, key), index)
        entry = s.obj(entry, effect_path)
        op = s.get_id(entry, "op", effect_path)
        if op not in EFFECT_OPS:
            raise ContentError(
                f"unknown effect '{op}'; supported effects are: "
                + ", ".join(sorted(EFFECT_OPS)),
                effect_path,
            )
        effects.append(Effect(op, s.get_number(entry, "amount", effect_path, 0)))
    return effects
