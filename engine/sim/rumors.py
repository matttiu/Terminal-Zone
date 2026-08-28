"""What the Zone is talking about.

Rumours are read out of the live simulation, not from a list of pre-written
lines: who actually died, where the shooting actually was, which node is
actually crawling with bandits right now. Content supplies the phrasing; this
module supplies the facts.

This is the point where A-Life becomes something the player can *hear* rather
than only stumble into. An NPC saying "they found Boris at the Factory" is
saying it because Boris really died at the Factory forty turns ago.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import pda
from .actors import Npc, Player

# Rumour kinds. Content provides a phrasing list for each it wants to use;
# kinds with no phrasings are simply never spoken.
DEATH = "death"
BEAST_KILL = "beast_kill"
FIREFIGHT = "firefight"
CROWD = "crowd"
RADIATION = "radiation"
ANOMALY = "anomaly"
RICH = "rich"
STRIPPED = "stripped"
BORDER = "border"
TRADER = "trader"
BROKE = "broke"
QUIET = "quiet"


@dataclass
class Rumour:
    """One true thing, plus the fields a phrasing template can interpolate."""

    kind: str
    fields: dict[str, str] = field(default_factory=dict)
    weight: float = 1.0


class RumourMill:
    """Gathers things worth repeating from the state of one map."""

    def __init__(self, engine) -> None:
        self.engine = engine
        self.content = engine.content

    def gather(self, speaker: Npc, player: Player) -> list[Rumour]:
        """Everything ``speaker`` could plausibly pass on right now.

        Knowledge is limited to the speaker's own map — a stalker in the Cordon
        has no idea what is happening two levels north, and should not say so.
        """
        map_id = speaker.map_id
        if map_id is None:
            return []
        zone = self.content.maps.get(map_id)
        if zone is None:
            return []

        rumours: list[Rumour] = []
        rumours += self._from_events(map_id)
        rumours += self._from_occupancy(zone, speaker, player)
        rumours += self._from_terrain(zone, speaker)
        rumours += self._from_traders(zone, speaker)
        return rumours

    # --- sources ---
    def _from_events(self, map_id: str) -> list[Rumour]:
        """Recent violence, from the structured facts behind the PDA log.

        Deaths are split by whether the dead thing was a person: nobody says
        "you knew Blighted Alpha?" about a dog. Which factions count as people
        is a content decision, read from whether they have anything to say.
        """
        out: list[Rumour] = []
        seen_places: set[str] = set()
        events = self.engine.pda.recent(40, map_id=map_id)

        for event in reversed(events):
            age = max(1, self.engine.turn - event.turn)
            recency = max(0.2, 1.5 - age * 0.05)
            place = event.data.get("place")

            if event.category == pda.DEATH:
                name = event.data.get("name")
                if not (name and place):
                    continue
                if self._is_person(event.data.get("faction")):
                    out.append(Rumour(DEATH, {"name": name, "place": place}, recency))
                else:
                    out.append(
                        Rumour(
                            BEAST_KILL,
                            {"kind": event.data.get("kind") or name, "place": place},
                            recency * 0.7,
                        )
                    )
            elif event.category == pda.COMBAT:
                if place and place not in seen_places:
                    seen_places.add(place)
                    out.append(Rumour(FIREFIGHT, {"place": place}, recency * 0.8))
        return out[:8]

    def _is_person(self, faction_id: str | None) -> bool:
        """Whether a faction is the sort you talk about by name.

        A faction with no dialogue of its own — or one whose dialogue is marked
        non-verbal — is wildlife as far as gossip is concerned.
        """
        if not faction_id:
            return False
        dialogue = self.content.dialogue.for_faction(faction_id)
        return dialogue is not None and not dialogue.non_verbal

    def _from_occupancy(self, zone, speaker: Npc, player: Player) -> list[Rumour]:
        """Where people are massed right now, if it matters to the listener."""
        factions = self.content.factions
        tally: dict[tuple[str, str], int] = {}
        for npc in self.engine.npcs:
            if npc.alive and npc.map_id == zone.id and npc.location_id:
                key = (npc.location_id, npc.faction)
                tally[key] = tally.get(key, 0) + 1

        out: list[Rumour] = []
        for (location_id, faction_id), count in tally.items():
            if count < 3 or location_id == speaker.location_id:
                continue
            if not factions.is_hostile_to_player(faction_id, player.faction):
                continue
            location = zone.get(location_id)
            if location is None:
                continue
            out.append(
                Rumour(
                    CROWD,
                    {
                        "faction": factions.name_of(faction_id),
                        "place": location.name,
                        "count": str(count),
                    },
                    1.4,
                )
            )
        return out

    def _from_terrain(self, zone, speaker: Npc) -> list[Rumour]:
        """Hazards and pickings the speaker would know about locally."""
        out: list[Rumour] = []
        for location in zone:
            if location.id == speaker.location_id:
                continue
            if location.radiation > 0:
                out.append(Rumour(RADIATION, {"place": location.name}, 0.8))
            if location.anomaly_risk >= 0.15:
                out.append(Rumour(ANOMALY, {"place": location.name}, 0.9))
            if location.max_resources and location.resources >= location.max_resources:
                out.append(Rumour(RICH, {"place": location.name}, 1.1))
            elif location.max_resources and location.resources == 0:
                out.append(Rumour(STRIPPED, {"place": location.name}, 0.5))
            if location.is_gateway:
                far = self.content.resolve_transition(location)
                if far is not None:
                    out.append(
                        Rumour(
                            BORDER,
                            {
                                "place": location.name,
                                "map": self.content.zone(far.map_id).name,
                            },
                            0.7,
                        )
                    )
        return out

    def _from_traders(self, zone, speaker: Npc) -> list[Rumour]:
        """Whether the local dealer is worth walking to."""
        out: list[Rumour] = []
        for npc in self.engine.npcs:
            if not (npc.alive and npc.is_trader and npc.map_id == zone.id):
                continue
            if npc is speaker or npc.location is None:
                continue
            profile = npc.template.trade
            starting = profile.purse if profile else 0
            fields = {"name": npc.display_name, "place": npc.location.name}
            if starting and npc.money < starting * 0.25:
                out.append(Rumour(BROKE, fields, 1.2))
            else:
                out.append(Rumour(TRADER, fields, 0.6))
        return out

def pick(rumours: list[Rumour], rng) -> Rumour | None:
    """Choose one rumour, favouring the fresh and the dangerous."""
    if not rumours:
        return None
    return rng.weighted([(rumour, rumour.weight) for rumour in rumours])
