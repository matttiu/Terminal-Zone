"""What places remember, and what the dead leave written down.

The simulation already produces stories: a firefight at the bridge, a runner
dying in the reeds, a Jackal patrol walking north. Most of it happens out of
sight. This module leaves the evidence behind where it happened, so walking
into a place tells you what went on there: spent casings and a blood trail
toward the church, a grave with a name scratched on it, fresh boot prints.

It also handles notes: diary pages and dead runners' PDAs, found on bodies or
while searching, some of which point at a real stash hidden somewhere nearby.

Like the radio, this draws from its own random stream so it never changes how
a seeded world plays out.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..model.items import Item
from ..rng import Rng
from . import pda
from .comms import fill, short_name

# How long each kind of sign stays readable, in turns.
LIFETIMES = {
    "firefight": 48,
    "blood": 24,
    "tracks": 10,
    "carcass": 160,
    "grave": 100_000,
}
MAX_PER_PLACE = 6


@dataclass
class Trace:
    kind: str
    turn: int
    fields: dict = field(default_factory=dict)
    seed: int = 0


@dataclass
class HiddenStash:
    """A stash a note told the player about, waiting to be dug up."""

    map_id: str
    location_id: str
    items: list[Item]
    note_title: str
    found: bool = False


@dataclass
class ReadNote:
    turn: int
    clock: str
    title: str
    text: str
    stash: HiddenStash | None = None


class Stories:
    """Signs left in places, notes found, stashes they point to."""

    def __init__(self, seed: int | None = None) -> None:
        self.rng = Rng(None if seed is None else seed ^ 0x570E)
        self.marks: dict[tuple[str, str], list[Trace]] = {}
        self.notes: list[ReadNote] = []
        self.used_notes: set[str] = set()
        self.stashes: list[HiddenStash] = []
        self.searched: set[tuple[str, int]] = set()  # bodies already checked for notes
        self._counter = 0

    def first_search(self, corpse) -> bool:
        """True the first time a body is gone through, so it yields one note at most."""
        searched = self.__dict__.setdefault("searched", set())  # saves from before this existed
        key = (corpse.name, corpse.turn)
        if key in searched:
            return False
        searched.add(key)
        return True

    # --- recording ---
    def record(self, map_id: str | None, location_id: str | None, mark: str, turn: int, **fields) -> None:
        kind = mark
        if not map_id or not location_id:
            return
        marks = self.marks.setdefault((map_id, location_id), [])
        if kind in ("tracks", "firefight"):
            # One of these per place is plenty: refresh it instead of stacking.
            for trace in marks:
                if trace.kind == kind and turn - trace.turn < LIFETIMES[kind] // 2:
                    trace.turn = turn
                    if kind == "firefight":
                        sides = set(trace.fields.get("sides", ())) | set(fields.get("sides", ()))
                        trace.fields["sides"] = tuple(sorted(sides))
                    else:
                        trace.fields.update(fields)
                    return
        self._counter += 1
        marks.append(Trace(kind, turn, dict(fields), self._counter))
        if len(marks) > MAX_PER_PLACE:
            # Graves are kept over everything else; the oldest of the rest go.
            others = [trace for trace in marks if trace.kind != "grave"]
            drop = others[0] if others else marks[0]
            marks.remove(drop)

    def step(self, engine) -> None:
        """Read this tick's events and leave their marks."""
        for event in reversed(engine.pda.all()):
            if event.turn < engine.turn:
                break
            data = event.data
            if event.category == pda.DEATH and data.get("name"):
                kind = "grave" if engine.content.is_person(data.get("faction") or None) else "carcass"
                self.record(event.map_id, event.location_id, kind, event.turn,
                            name=data.get("plain") or data["name"], kind=data.get("kind") or data["name"],
                            faction=data.get("faction", ""))
            elif event.category == pda.COMBAT:
                if data.get("retreat"):
                    self.record(event.map_id, event.location_id, "blood", event.turn, toward=data["retreat"])
                elif data.get("faction"):
                    sides = tuple(sorted(filter(None, (data.get("faction"), data.get("target_faction")))))
                    self.record(event.map_id, event.location_id, "firefight", event.turn, sides=sides)

    def footsteps(self, engine, npc, origin, destination) -> None:
        """Somebody walked from one place to the next; leave prints at the first."""
        if not engine.content.comms.traces.get("tracks") or not engine.content.is_person(npc.faction):
            return
        self.record(origin.map_id, origin.id, "tracks", engine.turn,
                    faction=npc.faction or "", toward=destination.name)

    # --- reading a place ---
    def signs(self, engine, location) -> list[str]:
        """What the player notices about a place, freshest first, at most three."""
        phrasings = engine.content.comms.traces
        if not phrasings:
            return []
        marks = self.marks.get((location.map_id, location.id), [])
        out: list[tuple[int, str]] = []
        bodies = {corpse.name for corpse in location.corpses}
        factions = engine.content.factions
        newest: dict[str, int] = {}
        for trace in marks:
            if trace.kind != "grave":
                newest[trace.kind] = max(newest.get(trace.kind, -1), trace.turn)
        for trace in marks:
            if trace.kind != "grave" and trace.turn != newest.get(trace.kind):
                continue  # one sign of each kind is plenty; graves each get theirs
            age = engine.turn - trace.turn
            if age > LIFETIMES.get(trace.kind, 50):
                continue
            if trace.kind in ("grave", "carcass") and trace.fields.get("name") in bodies:
                continue  # the body is still lying here; it tells its own story
            if trace.kind == "tracks" and age < 1:
                continue
            lines = phrasings.get(trace.kind)
            if not lines:
                continue
            values = dict(trace.fields)
            values["ago"] = _ago(engine, age)
            if trace.kind == "firefight":
                people = [factions.name_of(s) for s in trace.fields.get("sides", ()) if engine.content.is_person(s)]
                if any(not engine.content.is_person(s) for s in trace.fields.get("sides", ())):
                    people.append("creatures")
                values["factions"] = _listing(people) or "somebody"
            if trace.kind == "tracks":
                values["faction"] = factions.name_of(trace.fields.get("faction"))
            if "name" in values:
                values["short"] = short_name(values["name"])
            # Stable across redraws: the same sign always reads the same way.
            line = lines[(trace.seed * 7919 + trace.turn) % len(lines)]
            out.append((trace.turn, fill(line, values)))
        out.sort(key=lambda pair: -pair[0])
        return [text for _turn, text in out if text][:3]

    def ambience(self, engine, location) -> str | None:
        """A line about the place itself as you walk in, sometimes."""
        table = engine.content.comms.ambience
        if not table or not self.rng.chance(engine.balance.comms.ambience_chance):
            return None
        keys = [f"map:{location.map_id}"] + [f"tag:{tag}" for tag in location.tags]
        keys.append("night" if engine.is_night else "day")
        keys.append("any")
        pool = [line for key in keys for line in table.get(key, ())]
        return self.rng.choice(pool)

    # --- notes ---
    def find_note(self, engine, source: str, dead: str | None = None):
        """Maybe find something written down. Returns the ReadNote, or None.

        ``source`` is 'corpse' or 'scavenge'. A note with loot hides a real
        stash on the player's map and says where.
        """
        notes = engine.content.comms.notes
        rules = engine.balance.comms
        if not notes:
            return None
        chance = rules.note_chance if source == "corpse" else rules.scavenge_note_chance
        if not self.rng.chance(chance):
            return None
        pool = [
            note for note in notes.values()
            if note.source in ("any", source) and (note.repeatable or note.id not in self.used_notes)
        ]
        note = self.rng.choice(sorted(pool, key=lambda n: n.id))
        if note is None:
            return None
        stash = None
        place_name = ""
        if note.loot:
            spot = self._hiding_place(engine)
            if spot is None:
                return None
            items = []
            for _ in range(self.rng.randint(2, 3)):
                item = engine.content.roll_loot(note.loot, self.rng)
                if item is not None:
                    items.append(item)
            stash = HiddenStash(spot.map_id, spot.id, items, note.title)
            self.stashes.append(stash)
            place_name = spot.name
        zone = engine.zone
        text = fill(note.text, {
            "place": place_name, "map": zone.name,
            "name": dead or "whoever wrote this", "short": short_name(dead) if dead else "",
            "player": engine.content.comms.player_handle,
        })
        self.used_notes.add(note.id)
        found = ReadNote(engine.turn, engine.clock_text(), note.title, text, stash)
        self.notes.append(found)
        return found

    def _hiding_place(self, engine):
        """Somewhere on the player's map a person might hide a stash: not a camp,
        not here, a few moves out."""
        player = engine.player
        zone = engine.zone
        distances = zone.distances_from(player.location_id, 6)
        taken = {(s.map_id, s.location_id) for s in self.stashes if not s.found}
        candidates = [
            zone.locations[loc_id] for loc_id, steps in distances.items()
            if 2 <= steps <= 6
            and not zone.locations[loc_id].shelter
            and not getattr(zone.locations[loc_id], "truce", False)
            and not zone.locations[loc_id].is_gateway
            and (zone.id, loc_id) not in taken
        ]
        if not candidates:
            candidates = [
                loc for loc in zone if loc is not player.location and not loc.shelter
                and (zone.id, loc.id) not in taken
            ]
        return self.rng.choice(sorted(candidates, key=lambda loc: loc.id))

    def stash_at(self, location) -> HiddenStash | None:
        return next(
            (s for s in self.stashes
             if not s.found and s.map_id == location.map_id and s.location_id == location.id),
            None,
        )

    def open_stashes(self) -> list[HiddenStash]:
        return [s for s in self.stashes if not s.found]


class PersonalStashes:
    """Places with ``"stash": true`` where the player can leave things."""

    def __init__(self) -> None:
        self.boxes: dict[tuple[str, str], list[Item]] = {}

    def at(self, location) -> list[Item]:
        return self.boxes.setdefault((location.map_id, location.id), [])

    def weight(self, location) -> float:
        return sum(item.weight for item in self.boxes.get((location.map_id, location.id), []))

    def put(self, location, item: Item) -> None:
        box = self.at(location)
        if item.definition.stackable:
            for existing in box:
                if existing.merge(item):
                    return
        box.append(item)

    def elsewhere(self, content, location) -> list[tuple[str, int]]:
        """(place, number of stacks) for every other stash with something in it."""
        out = []
        for (map_id, loc_id), items in self.boxes.items():
            if not items or (map_id, loc_id) == (location.map_id, location.id):
                continue
            zone = content.maps.get(map_id)
            node = zone.get(loc_id) if zone else None
            if node is not None:
                out.append((f"{zone.name} › {node.name}", len(items)))
        return out


def _listing(words: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    if len(words) <= 2:
        return " and ".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def _ago(engine, turns: int) -> str:
    """Rough time words for how long ago something happened."""
    minutes_per_turn = engine.balance.world.minutes_per_turn
    if minutes_per_turn <= 0:
        return "recently" if turns < 10 else "a while ago"
    minutes = turns * minutes_per_turn
    if minutes < 30:
        return "minutes ago"
    if minutes < 90:
        return "within the hour"
    if minutes < 6 * 60:
        return "a few hours ago"
    if minutes < 24 * 60:
        return "earlier today" if minutes < 14 * 60 else "since yesterday"
    days = minutes // (24 * 60)
    return "yesterday" if days == 1 else f"{days} days ago"
