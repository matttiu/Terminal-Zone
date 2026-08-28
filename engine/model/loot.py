"""Weighted loot tables.

Locations, corpses and spawners all draw from named tables so what the Zone
yields is entirely a content decision. A table can roll "nothing", which is how
scarcity is expressed without a separate success-chance constant.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError


@dataclass(frozen=True)
class LootEntry:
    item: str
    weight: float
    count: tuple[int, int] = (1, 1)


@dataclass(frozen=True)
class LootTable:
    """A weighted draw. ``nothing_weight`` competes with the real entries."""

    id: str
    entries: tuple[LootEntry, ...]
    nothing_weight: float = 0.0

    def roll(self, rng) -> LootEntry | None:
        """Pick one entry, or None when the draw comes up empty."""
        options: list[tuple[LootEntry | None, float]] = [(entry, entry.weight) for entry in self.entries]
        if self.nothing_weight > 0:
            options.append((None, self.nothing_weight))
        return rng.weighted(options)


class LootRegistry:
    def __init__(self, tables: Mapping[str, LootTable]) -> None:
        self._tables = dict(tables)

    def get(self, table_id: str | None) -> LootTable | None:
        if not table_id:
            return None
        return self._tables.get(table_id.lower())

    def require(self, table_id: str, path: str) -> LootTable:
        table = self.get(table_id)
        if table is None:
            raise ContentError(
                f"unknown loot table '{table_id}'; defined tables are: "
                + ", ".join(sorted(self._tables)),
                path,
            )
        return table

    def ids(self) -> list[str]:
        return sorted(self._tables)


def parse_loot(raw: Mapping, path: str) -> LootRegistry:
    """Build a :class:`LootRegistry` from ``loot.json``."""
    tables: dict[str, LootTable] = {}
    block = s.get_dict(raw, "tables", path)
    for table_id, body in block.items():
        table_path = s.sub(s.sub(path, "tables"), table_id)
        body = s.obj(body, table_path)
        entries: list[LootEntry] = []
        for index, entry in enumerate(s.get_list(body, "entries", table_path)):
            entry_path = s.sub(s.sub(table_path, "entries"), index)
            entry = s.obj(entry, entry_path)
            entries.append(
                LootEntry(
                    item=s.get_id(entry, "item", entry_path),
                    weight=s.get_number(entry, "weight", entry_path, 1.0),
                    count=s.get_range(entry, "count", entry_path, (1, 1)),
                )
            )
        nothing = s.get_number(body, "nothing_weight", table_path, 0.0)
        if not entries and nothing <= 0:
            raise ContentError("loot table has no entries and cannot roll", table_path)
        tables[str(table_id).lower()] = LootTable(
            id=str(table_id).lower(), entries=tuple(entries), nothing_weight=nothing
        )
    return LootRegistry(tables)
