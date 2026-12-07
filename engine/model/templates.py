"""Entity templates and the name generators that christen them.

A template is everything needed to instantiate an NPC: which faction it belongs
to, which role drives its AI, what it carries, what it says, and — for traders —
what it sells. Maps and population quotas refer to templates by id, so a mod can
swap the whole cast without the engine noticing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

TEMPLATE_KEYS = (
    "id", "name", "name_generator", "display_type", "faction", "role", "unique",
    "health", "carry_capacity", "money", "loadout", "dialogue", "trade",
    "natural_weapon", "tags", "jobs", "hazard_immune",
)


@dataclass(frozen=True)
class LoadoutEntry:
    """One item a template spawns with, possibly randomly and in quantity."""

    item: str
    count: tuple[int, int] = (1, 1)
    chance: float = 1.0


@dataclass(frozen=True)
class TradeProfile:
    """A trader's restocking inventory and the cash they can pay out.

    ``purse`` is what stops a player emptying a battlefield into one trader and
    walking away rich: the money is finite and only comes back on restock.
    """

    stock: tuple[LoadoutEntry, ...] = ()
    restock_turns: int = 50
    max_stock: int = 12
    purse: int = 0
    # What this trader pays over or under the usual rate, by item id or
    # category: (("relic", 1.3), ("food", 0.5)). 0 means they won't buy it.
    buys: tuple[tuple[str, float], ...] = ()

    def rate_for(self, item_id: str, category: str) -> float:
        rates = dict(self.buys)
        return rates.get(item_id, rates.get(category, 1.0))


@dataclass(frozen=True)
class NameGenerator:
    """Assembles names from interchangeable word lists."""

    id: str
    format: str
    parts: Mapping[str, tuple[str, ...]]

    def generate(self, rng) -> str:
        chosen = {key: (rng.choice(values) or "") for key, values in self.parts.items()}
        try:
            return self.format.format(**chosen)
        except KeyError as exc:
            raise ContentError(
                f"name format references {exc} which has no word list",
                f"name_generators.{self.id}",
            ) from exc


@dataclass(frozen=True)
class EntityTemplate:
    """A blueprint for one kind of inhabitant."""

    id: str
    faction: str
    role: str
    name: str | None = None
    name_generator: str | None = None
    display_type: str | None = None
    unique: bool = False
    # Creatures of the field: radiation, anomalies and storms leave them alone.
    hazard_immune: bool = False
    health: int = 100
    carry_capacity: float = 30.0
    money: int = 0
    loadout: tuple[LoadoutEntry, ...] = ()
    dialogue: str | None = None
    trade: TradeProfile | None = None
    natural_weapon_damage: int = 0
    tags: frozenset[str] = frozenset()
    # Job template ids this kind of NPC hands out.
    jobs: tuple[str, ...] = ()

    @property
    def is_trader(self) -> bool:
        return self.trade is not None


def _parse_loadout_entry(raw, path: str) -> LoadoutEntry:
    """Accept either ``"medkit"`` or ``{"item": "medkit", "count": [1,3]}``."""
    if isinstance(raw, str):
        return LoadoutEntry(item=raw.lower())
    entry = s.obj(raw, path)
    return LoadoutEntry(
        item=s.get_id(entry, "item", path),
        count=s.get_range(entry, "count", path, (1, 1)),
        chance=s.get_number(entry, "chance", path, 1.0),
    )


def _parse_loadout(raw: Mapping, key: str, path: str) -> tuple[LoadoutEntry, ...]:
    entries = s.get_list(raw, key, path)
    return tuple(
        _parse_loadout_entry(entry, s.sub(s.sub(path, key), index))
        for index, entry in enumerate(entries)
    )


def parse_name_generators(raw: Mapping, path: str) -> dict[str, NameGenerator]:
    generators: dict[str, NameGenerator] = {}
    block = s.get_dict(raw, "name_generators", path)
    for generator_id, body in block.items():
        generator_id = str(generator_id).lower()
        generator_path = s.sub(s.sub(path, "name_generators"), generator_id)
        body = s.obj(body, generator_path)
        parts_block = s.get_dict(body, "parts", generator_path)
        parts: dict[str, tuple[str, ...]] = {}
        for part_name, words in parts_block.items():
            words_path = s.sub(s.sub(generator_path, "parts"), part_name)
            values = s.array(words, words_path)
            if not values:
                raise ContentError("word list is empty", words_path)
            parts[str(part_name)] = tuple(str(word) for word in values)
        generators[generator_id] = NameGenerator(
            id=generator_id,
            format=s.get_str(body, "format", generator_path, "{name}"),
            parts=parts,
        )
    return generators


def parse_templates(raw: Mapping, path: str) -> dict[str, EntityTemplate]:
    """Build the template table from the ``templates`` array of ``entities.json``."""
    templates: dict[str, EntityTemplate] = {}
    for index, entry in enumerate(s.get_list(raw, "templates", path)):
        entry_path = s.sub(s.sub(path, "templates"), index)
        entry = s.obj(entry, entry_path)
        template_id = s.get_id(entry, "id", entry_path)
        where = f"{path}.templates[{template_id}]"

        if template_id in templates:
            raise ContentError(f"duplicate template id '{template_id}'", where)

        unexpected = s.unknown_keys(entry, TEMPLATE_KEYS, where)
        if unexpected:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unexpected)
                + f"; supported fields are: {', '.join(TEMPLATE_KEYS)}",
                where,
            )

        trade = None
        if "trade" in entry:
            trade_block = s.get_dict(entry, "trade", where)
            trade_path = s.sub(where, "trade")
            trade = TradeProfile(
                stock=_parse_loadout(trade_block, "stock", trade_path),
                restock_turns=s.get_int(trade_block, "restock_turns", trade_path, 50),
                max_stock=s.get_int(trade_block, "max_stock", trade_path, 12),
                purse=s.get_int(trade_block, "purse", trade_path, 0),
                buys=tuple(
                    (str(key).lower(), float(rate))
                    for key, rate in s.get_weights(trade_block, "buys", trade_path).items()
                ),
            )

        natural_damage = 0
        if "natural_weapon" in entry:
            weapon_block = s.get_dict(entry, "natural_weapon", where)
            natural_damage = s.get_int(weapon_block, "damage", s.sub(where, "natural_weapon"), 0)

        name = s.get_str(entry, "name", where, None)
        generator = s.get_id(entry, "name_generator", where, None)
        if not name and not generator:
            raise ContentError(
                "a template needs either 'name' or 'name_generator'", where
            )

        templates[template_id] = EntityTemplate(
            id=template_id,
            faction=s.get_id(entry, "faction", where),
            role=s.get_id(entry, "role", where),
            name=name,
            name_generator=generator,
            display_type=s.get_str(entry, "display_type", where, None),
            unique=s.get_bool(entry, "unique", where, False),
            hazard_immune=s.get_bool(entry, "hazard_immune", where, False),
            health=s.get_int(entry, "health", where, 100),
            carry_capacity=s.get_number(entry, "carry_capacity", where, 30.0),
            money=s.get_int(entry, "money", where, 0),
            loadout=_parse_loadout(entry, "loadout", where),
            dialogue=s.get_id(entry, "dialogue", where, None),
            trade=trade,
            natural_weapon_damage=natural_damage,
            tags=frozenset(s.get_id_list(entry, "tags", where)),
            jobs=tuple(s.get_id_list(entry, "jobs", where)),
        )
    return templates
