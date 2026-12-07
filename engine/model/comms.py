"""What the Zone says: PDA chatter, the signs places keep, and dead men's notes.

``comms.json`` is pure phrasing. The engine decides *when* somebody gets on the
radio (a friend died, a storm is coming, they are pinned down and want help)
and *what* is true (who, where, which faction); the pack decides how people in
that world talk about it. Kinds a pack leaves out are simply never said, so a
pack can start with a handful of lines and grow.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

# Everything the engine can put on the radio. See docs/modding.md for the
# fields each kind can use.
CHATTER_KINDS = (
    "ambient",          # idle talk on the open channel
    "ambient_night",    # the same, after dark (falls back to ambient)
    "warning",          # hostiles massed somewhere: {faction} {place} {count}
    "firefight",        # calling in a fight: {place} {enemy}
    "death_ally",       # one of ours is down: {name} {place} {killer}
    "death_enemy",      # gloating over a kill: {name} {place} {victim_faction}
    "beast_kill",       # dropped a creature: {kind} {place}
    "find",             # a lucky find while scavenging: {item} {place}
    "restock",          # a trader announcing a delivery: {place}
    "storm_warning",
    "storm_start",
    "storm_end",
    "sos",              # pinned down, asking for help: {place} {enemy} {reward}
    "sos_thanks",       # to the player, who came: {player} {place} {reward}
    "sos_lost",         # nobody came in time: {name} {place}
    "player_kill",      # the player killed someone this speaker hated: {player} {name} {place}
    "player_murder",    # the player killed one of the speaker's own: {player} {name} {place}
    "player_region",    # the player turned up in a new region: {player} {map}
    "player_rank",      # the player's name is going round: {player} {rank}
)

# Signs a place keeps of what happened in it, shown under the place.
TRACE_KINDS = (
    "firefight",  # {factions} {ago}
    "grave",      # a person died here and has been buried or picked up: {name} {ago}
    "carcass",    # a creature died here: {kind} {ago}
    "blood",      # somebody wounded fled: {toward} {ago}
    "tracks",     # people passed through: {faction} {toward} {count} {ago}
)

NOTE_SOURCES = ("any", "corpse", "scavenge")


@dataclass(frozen=True)
class Line:
    """One way of saying something, optionally only for some factions."""

    text: str
    factions: tuple[str, ...] = ()

    def fits(self, faction: str | None) -> bool:
        return not self.factions or (faction or "") in self.factions


@dataclass(frozen=True)
class ChatterKind:
    """The lines for one kind of message, and the answers others may give."""

    lines: tuple[Line, ...] = ()
    replies: tuple[Line, ...] = ()


@dataclass(frozen=True)
class Note:
    """Something written down and left behind: a diary page, a dead runner's PDA.

    With ``loot`` the note points at a real stash the engine hides somewhere
    on the map the player is on; ``{place}`` names it.
    """

    id: str
    title: str
    text: str
    loot: str | None = None
    source: str = "any"
    repeatable: bool = False


@dataclass(frozen=True)
class CommsContent:
    """Everything ``comms.json`` contributed. Empty means the systems stay quiet."""

    player_handle: str = "the new face"
    chatter: Mapping[str, ChatterKind] = field(default_factory=dict)
    traces: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    ambience: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    notes: Mapping[str, Note] = field(default_factory=dict)

    @property
    def has_chatter(self) -> bool:
        return bool(self.chatter)

    def lines(self, kind: str, faction: str | None) -> list[Line]:
        entry = self.chatter.get(kind)
        return [line for line in entry.lines if line.fits(faction)] if entry else []

    def replies(self, kind: str, faction: str | None) -> list[Line]:
        entry = self.chatter.get(kind)
        return [line for line in entry.replies if line.fits(faction)] if entry else []


EMPTY = CommsContent()


def _parse_lines(raw, path: str) -> tuple[Line, ...]:
    out: list[Line] = []
    for index, entry in enumerate(s.array(raw, path)):
        entry_path = s.sub(path, index)
        if isinstance(entry, str):
            out.append(Line(entry))
            continue
        entry = s.obj(entry, entry_path)
        unexpected = s.unknown_keys(entry, ("text", "factions"), entry_path)
        if unexpected:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unexpected) + "; a line has 'text' and 'factions'",
                entry_path,
            )
        out.append(Line(
            text=s.get_str(entry, "text", entry_path),
            factions=tuple(s.get_id_list(entry, "factions", entry_path)),
        ))
    return tuple(out)


def _strings(raw, path: str) -> tuple[str, ...]:
    lines = s.array(raw, path)
    for index, line in enumerate(lines):
        if not isinstance(line, str):
            raise ContentError("expected a line of text", s.sub(path, index))
    return tuple(lines)


def parse_comms(raw: Mapping, path: str) -> CommsContent:
    """Build :class:`CommsContent` from ``comms.json``; every section is optional."""
    if not raw:
        return EMPTY
    unexpected = s.unknown_keys(raw, ("player_handle", "chatter", "traces", "ambience", "notes"), path)
    if unexpected:
        raise ContentError(
            "unrecognised field(s): " + ", ".join(unexpected)
            + "; comms.json has player_handle, chatter, traces, ambience and notes",
            path,
        )

    chatter: dict[str, ChatterKind] = {}
    chatter_path = s.sub(path, "chatter")
    for kind, body in s.get_dict(raw, "chatter", path).items():
        kind = str(kind).lower()
        kind_path = s.sub(chatter_path, kind)
        if kind not in CHATTER_KINDS:
            raise ContentError(
                f"unknown chatter kind '{kind}'; supported kinds are: " + ", ".join(CHATTER_KINDS),
                kind_path,
            )
        if isinstance(body, dict):
            unknown = s.unknown_keys(body, ("lines", "replies"), kind_path)
            if unknown:
                raise ContentError(
                    "unrecognised field(s): " + ", ".join(unknown) + "; use 'lines' and 'replies'",
                    kind_path,
                )
            lines = _parse_lines(body.get("lines", []), s.sub(kind_path, "lines"))
            replies = _parse_lines(body.get("replies", []), s.sub(kind_path, "replies"))
        else:
            lines, replies = _parse_lines(body, kind_path), ()
        if not lines:
            raise ContentError("a chatter kind needs at least one line", kind_path)
        chatter[kind] = ChatterKind(lines, replies)

    traces: dict[str, tuple[str, ...]] = {}
    for kind, body in s.get_dict(raw, "traces", path).items():
        kind = str(kind).lower()
        kind_path = s.sub(s.sub(path, "traces"), kind)
        if kind not in TRACE_KINDS:
            raise ContentError(
                f"unknown trace kind '{kind}'; supported kinds are: " + ", ".join(TRACE_KINDS),
                kind_path,
            )
        lines = _strings(body, kind_path)
        if not lines:
            raise ContentError("a trace kind needs at least one line", kind_path)
        traces[kind] = lines

    ambience: dict[str, tuple[str, ...]] = {}
    for key, body in s.get_dict(raw, "ambience", path).items():
        key_path = s.sub(s.sub(path, "ambience"), key)
        lines = _strings(body, key_path)
        if lines:
            ambience[str(key).lower()] = lines

    notes: dict[str, Note] = {}
    notes_path = s.sub(path, "notes")
    for note_id, body in s.get_dict(raw, "notes", path).items():
        note_id = str(note_id).lower()
        note_path = s.sub(notes_path, note_id)
        body = s.obj(body, note_path)
        unknown = s.unknown_keys(body, ("title", "text", "loot", "source", "repeatable"), note_path)
        if unknown:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unknown)
                + "; a note has title, text, loot, source and repeatable",
                note_path,
            )
        source = s.get_id(body, "source", note_path, "any")
        if source not in NOTE_SOURCES:
            raise ContentError(
                f"unknown note source '{source}'; use one of: " + ", ".join(NOTE_SOURCES), note_path
            )
        notes[note_id] = Note(
            id=note_id,
            title=s.get_str(body, "title", note_path, "A note"),
            text=s.get_str(body, "text", note_path),
            loot=s.get_id(body, "loot", note_path, None),
            source=source,
            repeatable=s.get_bool(body, "repeatable", note_path, False),
        )

    return CommsContent(
        player_handle=s.get_str(raw, "player_handle", path, EMPTY.player_handle),
        chatter=chatter,
        traces=traces,
        ambience=ambience,
        notes=notes,
    )
