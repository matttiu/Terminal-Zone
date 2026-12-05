"""The PDA feed: the player's window onto A-Life happening out of sight.

Events are stored structured, not as pre-rendered strings, so the UI can filter
by map and category and colour them without parsing text back out.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

# Categories exist so balance.json can silence classes of chatter.
# LOCAL categories are only heard near where they happen; the rest are PDA
# broadcasts that reach the whole map.
COMBAT = "combat"
DEATH = "death"
MOVEMENT = "movement"
SPAWN = "spawn"
WORLD = "world"
TRADE = "trade"
PLAYER = "player"
SCAVENGE = "scavenge"

LOCAL = frozenset({COMBAT, MOVEMENT, SPAWN, SCAVENGE})


@dataclass(frozen=True)
class Event:
    """One logged occurrence, tagged with where and when it happened.

    ``data`` carries the facts behind the sentence — who, where, which faction —
    so consumers like the rumour mill can reason about an event instead of
    parsing the prose back out of ``text``.
    """

    turn: int
    category: str
    text: str
    map_id: str | None = None
    data: Mapping[str, str] = field(default_factory=dict)
    location_id: str | None = None

    def render(self, show_turn: bool = True) -> str:
        return f"T{self.turn:<4} {self.text}" if show_turn else self.text


class PdaFeed:
    """A bounded, filterable log of world events."""

    def __init__(self, max_history: int = 200) -> None:
        self.max_history = max(1, max_history)
        self._events: list[Event] = []
        self.turn = 0
        self._muted: set[str] = set()

    def mute(self, categories: Iterable[str]) -> None:
        """Suppress categories the content pack does not want logged."""
        self._muted.update(categories)

    def set_turn(self, turn: int) -> None:
        self.turn = turn

    def log(
        self,
        category: str,
        text: str,
        map_id: str | None = None,
        data: Mapping[str, str] | None = None,
        location_id: str | None = None,
    ) -> None:
        if category in self._muted:
            return
        self._events.append(
            Event(self.turn, category, text, map_id, dict(data or {}), location_id)
        )
        if len(self._events) > self.max_history:
            del self._events[: len(self._events) - self.max_history]

    def recent(
        self,
        lines: int,
        map_id: str | None = None,
        categories: Iterable[str] | None = None,
    ) -> list[Event]:
        """The most recent matching events, oldest first.

        Events with no map are global (weather, scheduling) and always pass the
        map filter.
        """
        wanted = set(categories) if categories else None
        selected = [
            event for event in self._events
            if (map_id is None or event.map_id is None or event.map_id == map_id)
            and (wanted is None or event.category in wanted)
        ]
        return selected[-lines:] if lines > 0 else selected

    def all(self) -> list[Event]:
        return list(self._events)

    def clear(self) -> None:
        self._events.clear()

    def __len__(self) -> int:
        return len(self._events)
