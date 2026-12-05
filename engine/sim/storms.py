"""Storms: a recurring hazard that sweeps a whole region and only shelter survives.

The schedule is per world, the warning reaches every PDA, and the AI hears the
same warning the player does: stalkers run for cover, and anybody caught in the
open pays. When it passes, it leaves fresh artifacts in the anomaly fields,
which is what makes going back out worth the risk.
"""
from __future__ import annotations

from ..model.balance import StormRules
from ..rng import Rng

CALM = "calm"
WARNING = "warning"
ACTIVE = "active"


class StormSystem:
    def __init__(self, rules: StormRules, rng: Rng) -> None:
        self.rules = rules
        self.rng = rng
        self.next_at: int | None = None
        self.ends_at: int | None = None

    @property
    def enabled(self) -> bool:
        return self.rules.enabled

    def schedule(self, turn: int) -> None:
        if self.enabled:
            self.next_at = turn + self.rng.randint(*self.rules.interval)

    def phase(self, turn: int) -> str:
        if not self.enabled or self.next_at is None:
            return CALM
        if self.ends_at is not None and turn < self.ends_at:
            return ACTIVE
        if turn >= self.next_at - self.rules.warning_turns:
            return WARNING
        return CALM

    def turns_until(self, turn: int) -> int | None:
        if self.next_at is None or self.ends_at is not None:
            return None
        return max(0, self.next_at - turn)

    def step(self, turn: int) -> str | None:
        """Advance the schedule to ``turn``; returns warning/start/end on a change."""
        if not self.enabled:
            return None
        if self.next_at is None:
            self.schedule(turn)
            return None
        if self.ends_at is not None:
            if turn >= self.ends_at:
                self.ends_at = None
                self.schedule(turn)
                return "end"
            return None
        if turn >= self.next_at:
            self.ends_at = turn + self.rules.duration
            return "start"
        if turn == self.next_at - self.rules.warning_turns:
            return "warning"
        return None

    def text(self, which: str) -> str:
        template = {
            "warning": self.rules.warning_text,
            "start": self.rules.start_text,
            "end": self.rules.end_text,
        }[which]
        return template.replace("{name}", self.rules.name)
