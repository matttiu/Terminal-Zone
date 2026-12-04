"""Factions and the relation matrix that drives every hostility decision.

Nothing in the engine asks "is this a bandit?". It asks the registry what the
relation between two faction ids is, and content decides what that means.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

HOSTILE = -1
NEUTRAL = 0
ALLIED = 1

# The player is tracked as its own reputation subject rather than as its
# faction, so shooting your own faction-mates still has consequences.
PLAYER_SUBJECT = "@player"


@dataclass(frozen=True)
class Faction:
    """A group entities belong to. ``id`` is the only thing the engine uses."""

    id: str
    name: str
    color: str = "white"
    territory_label: str = ""
    playable: bool = False


class FactionRegistry:
    """Factions plus their pairwise relations, with reputation tracked per run.

    Relations come from content as a sparse matrix. Reputation shifts (the
    player shooting someone) are layered on top at runtime without mutating the
    content-provided baseline, so a reload always starts from a clean slate.
    """

    def __init__(
        self,
        factions: Mapping[str, Faction],
        relations: Mapping[str, Mapping[str, int]],
        default_relation: int = NEUTRAL,
        hostile_threshold: int = HOSTILE,
        attack_penalty: int = -1,
        spreads_to_allies: bool = True,
        points_per_step: int = 100,
        max_standing: int = 2,
    ) -> None:
        self._factions = dict(factions)
        self._relations = {a: dict(row) for a, row in relations.items()}
        self.default_relation = default_relation
        self.hostile_threshold = hostile_threshold
        self.attack_penalty = attack_penalty
        self.spreads_to_allies = spreads_to_allies
        # Runtime reputation deltas keyed by (observer_faction, subject_faction).
        self._reputation: dict[tuple[str, str], int] = {}
        # Goodwill the player has banked with each faction toward the next step
        # of standing. Favours are small; a standing step is a big deal.
        self.points_per_step = max(1, points_per_step)
        self.max_standing = max_standing
        self._goodwill: dict[str, int] = {}

    # --- lookup ---
    def __contains__(self, faction_id: object) -> bool:
        return str(faction_id).lower() in self._factions

    def get(self, faction_id: str | None) -> Faction | None:
        if not faction_id:
            return None
        return self._factions.get(str(faction_id).lower())

    def require(self, faction_id: str, path: str) -> Faction:
        faction = self.get(faction_id)
        if faction is None:
            raise ContentError(
                f"unknown faction '{faction_id}'; defined factions are: "
                + ", ".join(sorted(self._factions)),
                path,
            )
        return faction

    def all(self) -> list[Faction]:
        return list(self._factions.values())

    def name_of(self, faction_id: str | None) -> str:
        faction = self.get(faction_id)
        return faction.name if faction else "Unaffiliated"

    def color_of(self, faction_id: str | None) -> str:
        faction = self.get(faction_id)
        return faction.color if faction else "white"

    # --- relations ---
    def relation(self, source: str | None, target: str | None) -> int:
        """Relation of ``source`` *towards* ``target``, including reputation."""
        if not source or not target:
            return self.default_relation
        source, target = source.lower(), target.lower()
        if source == target:
            return ALLIED
        base = self._relations.get(source, {}).get(target, self.default_relation)
        return base + self._reputation.get((source, target), 0)

    def is_hostile(self, source: str | None, target: str | None) -> bool:
        return self.relation(source, target) <= self.hostile_threshold

    def is_allied(self, source: str | None, target: str | None) -> bool:
        return self.relation(source, target) >= ALLIED

    def hostiles_of(self, source: str) -> list[str]:
        return [f.id for f in self._factions.values() if self.is_hostile(source, f.id)]

    # --- reputation ---
    def record_attack(self, victim_faction: str | None, attacker_faction: str | None) -> list[str]:
        """Worsen how the victim's faction sees the attacker's.

        Returns the faction ids whose stance actually changed, so the caller can
        report it. When ``spreads_to_allies`` is set, the victim's allies take
        the same offence.
        """
        if not victim_faction or not attacker_faction or victim_faction == attacker_faction:
            return []
        offended = [victim_faction.lower()]
        if self.spreads_to_allies:
            offended += [
                f.id for f in self._factions.values()
                if f.id != victim_faction.lower() and self.is_allied(victim_faction, f.id)
            ]

        changed = []
        for faction_id in offended:
            key = (faction_id, attacker_faction.lower())
            was_hostile = self.is_hostile(faction_id, attacker_faction)
            self._reputation[key] = self._reputation.get(key, 0) + self.attack_penalty
            if not was_hostile and self.is_hostile(faction_id, attacker_faction):
                changed.append(faction_id)
        return changed

    def reputation(self, observer: str, subject: str) -> int:
        return self._reputation.get((observer.lower(), subject.lower()), 0)

    # --- the player ---
    def stance_toward_player(self, faction_id: str | None, player_faction: str | None) -> int:
        """How a faction regards the player: its stance on their faction, soured
        by anything the player has personally done to it."""
        if not faction_id:
            return self.default_relation
        base = self.relation(faction_id, player_faction)
        return base + self._reputation.get((faction_id.lower(), PLAYER_SUBJECT), 0)

    def is_hostile_to_player(self, faction_id: str | None, player_faction: str | None) -> bool:
        return self.stance_toward_player(faction_id, player_faction) <= self.hostile_threshold

    def goodwill(self, faction_id: str) -> int:
        return self._goodwill.get(faction_id.lower(), 0)

    def record_player_favor(self, faction_id: str | None, points: int, player_faction: str | None) -> bool:
        """Bank goodwill with a faction; True when it raised the player's standing."""
        if not faction_id or points <= 0:
            return False
        faction_id = faction_id.lower()
        key = (faction_id, PLAYER_SUBJECT)
        banked = self._goodwill.get(faction_id, 0) + points
        raised = False
        while banked >= self.points_per_step:
            if self.stance_toward_player(faction_id, player_faction) >= self.max_standing:
                banked = min(banked, self.points_per_step - 1)
                break
            banked -= self.points_per_step
            self._reputation[key] = self._reputation.get(key, 0) + 1
            raised = True
        self._goodwill[faction_id] = banked
        return raised

    def record_player_attack(
        self, victim_faction: str | None, player_faction: str | None
    ) -> list[str]:
        """Register that the player attacked a faction, spreading to its allies.

        Returns only the factions that were *not* already hostile and now are,
        so the game reports a genuine turn rather than restating old grudges.
        """
        if not victim_faction:
            return []
        victim_faction = victim_faction.lower()
        offended = [victim_faction]
        if self.spreads_to_allies:
            offended += [
                f.id for f in self._factions.values()
                if f.id != victim_faction and self.is_allied(victim_faction, f.id)
            ]

        turned: list[str] = []
        for faction_id in offended:
            was_hostile = self.is_hostile_to_player(faction_id, player_faction)
            key = (faction_id, PLAYER_SUBJECT)
            self._reputation[key] = self._reputation.get(key, 0) + self.attack_penalty
            if not was_hostile and self.is_hostile_to_player(faction_id, player_faction):
                turned.append(faction_id)
        return turned


def parse_factions(raw: Mapping, path: str) -> FactionRegistry:
    """Build a :class:`FactionRegistry` from ``factions.json``."""
    factions: dict[str, Faction] = {}
    entries = s.get_list(raw, "factions", path)
    if not entries:
        raise ContentError("at least one faction must be defined", s.sub(path, "factions"))

    for index, entry in enumerate(entries):
        entry_path = s.sub(s.sub(path, "factions"), index)
        entry = s.obj(entry, entry_path)
        faction_id = s.get_id(entry, "id", entry_path)
        if faction_id in factions:
            raise ContentError(f"duplicate faction id '{faction_id}'", entry_path)
        factions[faction_id] = Faction(
            id=faction_id,
            name=s.get_str(entry, "name", entry_path, faction_id.title()),
            color=s.get_id(entry, "color", entry_path, "white"),
            territory_label=s.get_str(entry, "territory_label", entry_path, ""),
            playable=s.get_bool(entry, "playable", entry_path, False),
        )

    default_relation = s.get_int(raw, "default_relation", path, NEUTRAL)
    symmetric = s.get_bool(raw, "symmetric_relations", path, True)

    relations: dict[str, dict[str, int]] = {}
    relation_block = s.get_dict(raw, "relations", path)
    for source, row in relation_block.items():
        source_id = str(source).lower()
        row_path = s.sub(s.sub(path, "relations"), source_id)
        if source_id not in factions:
            raise ContentError(f"unknown faction '{source}'", row_path)
        for target, value in s.obj(row, row_path).items():
            target_id = str(target).lower()
            if target_id not in factions:
                raise ContentError(f"unknown faction '{target}'", s.sub(row_path, target_id))
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ContentError("relation must be a number", s.sub(row_path, target_id))
            relations.setdefault(source_id, {})[target_id] = int(value)

    if symmetric:
        # Authors usually state a relation once; mirror it unless they were
        # explicit about the other direction being different.
        for source_id, row in list(relations.items()):
            for target_id, value in row.items():
                mirrored = relations.setdefault(target_id, {})
                mirrored.setdefault(source_id, value)

    reputation = s.get_dict(raw, "reputation", path)
    reputation_path = s.sub(path, "reputation")
    return FactionRegistry(
        factions=factions,
        relations=relations,
        default_relation=default_relation,
        hostile_threshold=s.get_int(reputation, "hostile_threshold", reputation_path, HOSTILE),
        attack_penalty=s.get_int(reputation, "attack_penalty", reputation_path, -1),
        spreads_to_allies=s.get_bool(reputation, "spreads_to_allies", reputation_path, True),
        points_per_step=s.get_int(reputation, "points_per_step", reputation_path, 100),
        max_standing=s.get_int(reputation, "max_standing", reputation_path, 2),
    )
