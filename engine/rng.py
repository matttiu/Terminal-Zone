"""Seeded randomness.

Every stochastic system in the engine draws from one :class:`Rng` instance so a
seed reproduces a run exactly. Nothing calls the global ``random`` module.
"""
from __future__ import annotations

import random
from typing import Iterable, Sequence, TypeVar

T = TypeVar("T")


class Rng:
    """A seeded random source with the few helpers the engine actually needs."""

    def __init__(self, seed: int | None = None) -> None:
        self.seed = seed
        self._r = random.Random(seed)

    def chance(self, probability: float) -> bool:
        """True with the given probability; clamped, so 0.0 and 1.0 are safe."""
        if probability <= 0.0:
            return False
        if probability >= 1.0:
            return True
        return self._r.random() < probability

    def random(self) -> float:
        return self._r.random()

    def randint(self, low: int, high: int) -> int:
        """Inclusive integer in [low, high], tolerating a reversed range."""
        if low > high:
            low, high = high, low
        return self._r.randint(low, high)

    def uniform(self, low: float, high: float) -> float:
        if low > high:
            low, high = high, low
        return self._r.uniform(low, high)

    def choice(self, seq: Sequence[T]) -> T | None:
        return self._r.choice(seq) if seq else None

    def sample(self, seq: Sequence[T], k: int) -> list[T]:
        k = max(0, min(k, len(seq)))
        return self._r.sample(list(seq), k)

    def shuffled(self, seq: Iterable[T]) -> list[T]:
        out = list(seq)
        self._r.shuffle(out)
        return out

    def weighted(self, options: Sequence[tuple[T, float]]) -> T | None:
        """Pick one option from ``(value, weight)`` pairs. Ignores non-positive weights."""
        pool = [(value, float(weight)) for value, weight in options if float(weight) > 0.0]
        if not pool:
            return None
        total = sum(weight for _, weight in pool)
        roll = self._r.random() * total
        upto = 0.0
        for value, weight in pool:
            upto += weight
            if roll < upto:
                return value
        return pool[-1][0]
