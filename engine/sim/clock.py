"""Time of day.

A pack opts in with ``balance.world.minutes_per_turn``. Without it there is no
clock, nothing is ever night, and the header just counts turns.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..model.balance import WorldRules


@dataclass(frozen=True)
class Time:
    day: int
    hour: int
    minute: int
    phase: str

    @property
    def is_night(self) -> bool:
        return self.phase == "night"

    def text(self) -> str:
        return f"Day {self.day} {self.hour:02d}:{self.minute:02d} {self.phase}"


def _in_window(hour: float, start: float, end: float) -> bool:
    """Whether hour falls in [start, end), wrapping past midnight."""
    if start <= end:
        return start <= hour < end
    return hour >= start or hour < end


def time_at(rules: WorldRules, turn: int) -> Time | None:
    if rules.minutes_per_turn <= 0:
        return None
    total = int(rules.start_hour * 60) + turn * rules.minutes_per_turn
    day = total // 1440 + 1
    minute_of_day = total % 1440
    hour = minute_of_day / 60
    night_start, night_end = rules.night_start_hour, rules.night_end_hour
    if _in_window(hour, night_start, night_end):
        phase = "night"
    elif _in_window(hour, night_end, night_end + 2):
        phase = "dawn"
    elif _in_window(hour, night_start - 2, night_start):
        phase = "dusk"
    else:
        phase = "day"
    return Time(day, minute_of_day // 60, minute_of_day % 60, phase)
