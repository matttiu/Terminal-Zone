"""The radio: people in the Zone talking about what is actually happening.

The PDA feed (``pda.py``) is a dry log of events. This turns the same events
into messages from real, living people: a runner telling the channel that
Magpie is down at Willow Farm, a trader announcing a delivery, somebody pinned
down and begging for help, a Jackal you can overhear because you are close
enough to their frequency.

Every message has a speaker who exists right now, on the map they say it from.
Nothing here is scripted: the engine picks *who* and *when* from the
simulation, and ``comms.json`` supplies how they say it. A pack without chatter
lines gets a quiet radio and everything else plays as before.

The system draws from its own random stream, so switching chatter on or off
never changes how the rest of a seeded world plays out.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..rng import Rng
from . import pda
from .actors import Npc

# Message flags, for colouring and for which ones always reach the log.
NOTICE = "notice"        # the PDA itself telling you something
DIRECT = "direct"        # somebody talking to you
SOS = "sos"              # a call for help
INTERCEPTED = "intercepted"  # a hostile channel you are close enough to hear

ALWAYS_SHOWN = (NOTICE, DIRECT, SOS)


@dataclass
class Message:
    """One thing heard on the PDA."""

    turn: int
    sender: str
    faction: str | None
    text: str
    kind: str
    map_id: str | None = None
    flag: str = ""
    sender_uid: int | None = None
    clock: str = ""


@dataclass
class Contact:
    """Somebody the player has spoken to and can hear from anywhere."""

    npc: Npc
    name: str
    faction: str | None
    met: int
    fate: str = ""

    def status(self, engine) -> tuple[str, str]:
        """(state, where): 'alive', 'dead' or 'gone', and the last known place."""
        if self.fate:
            return "dead", self.fate
        npc = self.npc
        if not npc.alive:
            return "dead", "dead"
        if npc not in engine.npcs or npc.location is None:
            return "gone", "out of range"
        zone = engine.content.maps.get(npc.map_id)
        where = f"{zone.name} › {npc.location.name}" if zone else npc.location.name
        return "alive", where


@dataclass
class Distress:
    """Somebody on the player's map asking for help with a fight they are losing."""

    npc: Npc
    started: int
    expires: int
    reward: int
    enemy: str
    state: str = "open"  # open, saved, lost or expired

    @property
    def open(self) -> bool:
        return self.state == "open"


class _Fields(dict):
    """Leave unknown {placeholders} in place rather than failing the line."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def short_name(name: str) -> str:
    """What friends call somebody: the nickname in quotes, else the surname-ish part."""
    quoted = re.search(r"'([^']+)'", name)
    if quoted:
        return quoted.group(1)
    parts = name.split()
    if len(parts) > 1 and parts[0].endswith("."):
        return parts[-1]
    return parts[0] if parts else name


_SENTENCE_START = re.compile(r"(^|[.!?]\s+)\{(\w+)\}")


def fill(text: str, fields: dict) -> str:
    """Fill {placeholders}, capitalising any that start a sentence
    ("the new runner" -> "The new runner did it.")."""
    values = _Fields(fields)

    def capital(match: re.Match) -> str:
        key = match.group(2)
        value = str(values[key])
        return match.group(1) + (value[:1].upper() + value[1:]).replace("{", "{{").replace("}", "}}")

    try:
        return _SENTENCE_START.sub(capital, text).format_map(values)
    except (ValueError, IndexError, KeyError):
        return text


class Comms:
    """Who says what on the radio, contacts, and calls for help."""

    def __init__(self, seed: int | None = None) -> None:
        self.rng = Rng(None if seed is None else seed ^ 0x5EED)
        self.inbox: list[Message] = []
        self.unread = 0
        # Heard since the game last showed new messages in the log.
        self.fresh: list[Message] = []
        # Replies waiting to be said: (due turn, speaker, kind, fields, flag).
        self.pending: list[tuple[int, Npc, str, dict]] = []
        self.cooldowns: dict[tuple[str, str], int] = {}
        self.contacts: dict[int, Contact] = {}
        self.distress: list[Distress] = []
        self.asked: dict[int, int] = {}  # npc uid -> turn they last called for help
        self.regions: set[str] = set()
        self.rank: str | None = None
        self.recent: list[str] = []  # lines said lately, so the radio doesn't repeat itself
        self._said = 0
        self._near: dict[str, int] = {}

    # --- what the UI reads ---
    def heard(self, lines: int = 0) -> list[Message]:
        return self.inbox[-lines:] if lines > 0 else list(self.inbox)

    def open_distress(self) -> list[Distress]:
        return [call for call in self.distress if call.open]

    def distress_at(self, location) -> Distress | None:
        return next(
            (call for call in self.open_distress() if call.npc.location is location), None
        )

    def mark_read(self) -> None:
        self.unread = 0

    def take_fresh(self) -> list[Message]:
        fresh, self.fresh = self.fresh, []
        return fresh

    # --- sending ---
    def notice(self, engine, text: str, kind: str = "notice") -> Message:
        """The PDA itself: always heard, always shown."""
        message = Message(
            engine.turn, "PDA", None, text, kind, engine.player.map_id if engine.player else None,
            NOTICE, clock=_clock(engine),
        )
        self._deliver(engine, message)
        return message

    def say(
        self, engine, speaker: Npc, kind: str, fields: dict | None = None,
        flag: str = "", reply: bool = True, force: bool = False,
    ) -> Message | None:
        """Put a line from ``speaker`` on the air, if the player can hear it."""
        comms = engine.content.comms
        rules = engine.balance.comms
        if not comms.has_chatter or speaker is None or not speaker.alive:
            return None
        if not force and flag not in ALWAYS_SHOWN and self._said >= rules.max_per_turn:
            return None
        heard, intercepted = self._hearing(engine, speaker)
        if not heard:
            return None
        lines = comms.lines(kind, speaker.faction)
        if not lines and kind == "ambient_night":
            lines = comms.lines("ambient", speaker.faction)
        line = self._pick(lines)
        if line is None:
            return None
        values = self._fields(engine, speaker, fields or {})
        if intercepted and not flag:
            flag = INTERCEPTED
        message = Message(
            engine.turn, speaker.display_name, speaker.faction, fill(line.text, values), kind,
            speaker.map_id, flag, speaker.uid, _clock(engine),
        )
        self._deliver(engine, message)
        if flag not in ALWAYS_SHOWN:
            self._said += 1
        if reply and self.rng.chance(rules.reply_chance) and comms.replies(kind, None):
            self._schedule_reply(engine, speaker, kind, values)
        return message

    def _pick(self, lines):
        """A line not said lately, if there is one."""
        recent = getattr(self, "recent", None)
        if recent is None:
            recent = self.recent = []
        fresh = [line for line in lines if line.text not in recent] or lines
        line = self.rng.choice(fresh)
        if line is not None:
            recent.append(line.text)
            del recent[:-40]
        return line

    def _deliver(self, engine, message: Message) -> None:
        self.inbox.append(message)
        limit = max(10, engine.balance.comms.max_history)
        if len(self.inbox) > limit:
            del self.inbox[: len(self.inbox) - limit]
        self.unread += 1
        self.fresh.append(message)
        if len(self.fresh) > 40:
            del self.fresh[:-40]

    def _schedule_reply(self, engine, speaker: Npc, kind: str, values: dict) -> None:
        factions = engine.content.factions
        others = [
            npc for npc in self._people(engine, speaker.map_id)
            if npc is not speaker and not factions.is_hostile(npc.faction, speaker.faction)
            and engine.content.comms.replies(kind, npc.faction)
        ]
        other = self.rng.choice(others)
        if other is None:
            return
        fields = dict(values, to=short_name(speaker.name))
        self.pending.append((engine.turn + self.rng.randint(1, 2), other, kind, fields))

    def _say_reply(self, engine, speaker: Npc, kind: str, fields: dict) -> None:
        line = self._pick(engine.content.comms.replies(kind, speaker.faction))
        if line is None or not speaker.alive:
            return
        heard, intercepted = self._hearing(engine, speaker)
        if not heard:
            return
        values = self._fields(engine, speaker, fields)
        self._deliver(engine, Message(
            engine.turn, speaker.display_name, speaker.faction, fill(line.text, values), kind,
            speaker.map_id, INTERCEPTED if intercepted else "", speaker.uid, _clock(engine),
        ))

    # --- who can hear whom ---
    def _hearing(self, engine, speaker: Npc) -> tuple[bool, bool]:
        """(heard, intercepted). Contacts reach you anywhere; strangers only on your map.

        Factions hostile to you keep their own channel, which you only pick up
        when you are close.
        """
        player = engine.player
        if player is None:
            return False, False
        hostile = engine.is_hostile_to_player(speaker)
        if speaker.uid in self.contacts and not hostile:
            return True, False
        if speaker.map_id != player.map_id:
            return False, False
        if hostile:
            return speaker.location_id in self._near, True
        return True, False

    def _people(self, engine, map_id: str | None) -> list[Npc]:
        content = engine.content
        return [
            npc for npc in engine.npcs
            if npc.alive and npc.map_id == map_id and content.is_person(npc.faction)
        ]

    def _fields(self, engine, speaker: Npc, fields: dict) -> dict:
        zone = engine.content.maps.get(speaker.map_id) if speaker.map_id else None
        values = {
            "player": engine.content.comms.player_handle,
            "map": zone.name if zone else "",
            "here": speaker.location.name if speaker.location else "",
            "me": short_name(speaker.name),
            "faction": engine.content.factions.name_of(speaker.faction),
            "currency": engine.balance.economy.currency_name,
        }
        values.update(fields)
        return values

    def _ready(self, engine, kind: str, key: str = "", scale: int = 1) -> bool:
        """A kind of message waits ``cooldown_turns`` (times ``scale``) before
        the same map, or the same ``key``, repeats it."""
        stamp = (kind, key or (engine.player.map_id if engine.player else ""))
        last = self.cooldowns.get(stamp)
        if last is not None and engine.turn - last < engine.balance.comms.cooldown_turns * scale:
            return False
        self.cooldowns[stamp] = engine.turn
        return True

    # --- contacts ---
    def add_contact(self, engine, npc: Npc, announce: bool = True) -> bool:
        if npc.uid in self.contacts or not engine.content.is_person(npc.faction) or not npc.alive:
            return False
        self.contacts[npc.uid] = Contact(npc, npc.display_name, npc.faction, engine.turn)
        if announce and engine.content.comms.has_chatter:
            self.notice(engine, f"{npc.display_name} added to your contacts. You'll hear them anywhere.")
        return True

    # --- the tick ---
    def step(self, engine) -> None:
        """React to this tick's events. Called once the tick has settled."""
        self._said = 0
        player = engine.player
        if player is None:
            return
        rules = engine.balance.comms
        zone = engine.zone
        self._near = zone.distances_from(player.location_id, max(0, rules.intercept_radius))

        events = []
        for event in reversed(engine.pda.all()):
            if event.turn < engine.turn:
                break
            events.append(event)
        events.reverse()

        for event in events:
            if event.category == pda.DEATH:
                self._on_death(engine, event)
        if not engine.content.comms.has_chatter:
            return

        due = [entry for entry in self.pending if entry[0] <= engine.turn]
        self.pending = [entry for entry in self.pending if entry[0] > engine.turn]
        for _turn, speaker, kind, fields in due:
            self._say_reply(engine, speaker, kind, fields)

        for event in events:
            if event.category == pda.WORLD and event.data.get("storm"):
                self._on_storm(engine, event.data["storm"])
            elif event.category == pda.COMBAT and event.data.get("attacker"):
                self._on_fight(engine, event)
            elif event.category == pda.SCAVENGE and event.data.get("item"):
                self._on_find(engine, event)
            elif event.category == pda.TRADE and event.data.get("restock"):
                self._on_restock(engine, event)

        self._update_distress(engine)
        self._check_distress(engine)
        self._player_news(engine)
        if self.rng.chance(rules.ambient_chance):
            self._ambient(engine)

    # --- reactions ---
    def _by_uid(self, engine, uid: str | None) -> Npc | None:
        if not uid:
            return None
        return next((npc for npc in engine.npcs if str(npc.uid) == uid and npc.alive), None)

    def _on_death(self, engine, event: pda.Event) -> None:
        data = event.data
        uid = data.get("uid")
        contact = self.contacts.get(int(uid)) if uid and uid.isdigit() else None
        if contact is not None and not contact.fate:
            contact.fate = f"killed at {data.get('place', 'somewhere')}, {_clock(engine, day=True)}"
            self.notice(engine, f"Contact lost: {contact.name}, {contact.fate}.", "contact_lost")
        if not engine.content.comms.has_chatter:
            return

        content = engine.content
        factions = content.factions
        rules = engine.balance.comms
        victim_faction = data.get("faction") or None
        place = data.get("place", "")
        killer = self._by_uid(engine, data.get("killer_uid"))
        killer_name = factions.name_of(data.get("killer_faction")) if data.get("killer_faction") else "something"
        if data.get("by_player"):
            killer_name = content.comms.player_handle
        plain = data.get("plain") or data.get("name", "")
        fields = {
            "name": plain, "short": short_name(plain),
            "place": place, "killer": killer_name, "victim_faction": factions.name_of(victim_faction),
            "kind": data.get("kind") or data.get("name", ""),
        }

        if not content.is_person(victim_faction):
            if killer is not None and content.is_person(killer.faction) and self.rng.chance(rules.react_chance * 0.5):
                self.say(engine, killer, "beast_kill", fields)
            return

        if data.get("by_player"):
            mates = [
                npc for npc in self._people(engine, event.map_id) if npc.faction == victim_faction
            ]
            haters = [
                npc for npc in self._people(engine, event.map_id)
                if victim_faction and factions.is_hostile(npc.faction, victim_faction)
                and not engine.is_hostile_to_player(npc)
            ]
            if mates and self.rng.chance(rules.react_chance):
                self.say(engine, self.rng.choice(mates), "player_murder", fields)
            elif haters and self.rng.chance(rules.react_chance):
                self.say(engine, self.rng.choice(haters), "player_kill", fields)
            return

        allies = [
            npc for npc in self._people(engine, event.map_id)
            if npc.faction == victim_faction and npc is not killer
        ]
        if allies and self.rng.chance(rules.react_chance):
            self.say(engine, self.rng.choice(allies), "death_ally", fields)
        elif killer is not None and content.is_person(killer.faction) and self.rng.chance(rules.react_chance * 0.5):
            self.say(engine, killer, "death_enemy", fields)

    def _on_storm(self, engine, change: str) -> None:
        kind = {"warning": "storm_warning", "start": "storm_start", "end": "storm_end"}.get(change)
        people = self._people(engine, engine.player.map_id)
        friendly = [npc for npc in people if not engine.is_hostile_to_player(npc)]
        speaker = self.rng.choice(friendly or people)
        if kind and speaker is not None:
            self.say(engine, speaker, kind, force=True)

    def _on_fight(self, engine, event: pda.Event) -> None:
        if event.map_id != engine.player.map_id:
            return
        speaker = self._by_uid(engine, event.data.get("attacker"))
        if speaker is None or not engine.content.is_person(speaker.faction):
            return
        if not self.rng.chance(engine.balance.comms.react_chance * 0.5):
            return
        place = event.data.get("place", "")
        # Fights are constant; one call-in per place per while, and a breather
        # for the whole map between them, keeps the channel readable.
        if not self._ready(engine, "firefight", f"{event.map_id}:{place}", 4):
            return
        if not self._ready(engine, "firefight", event.map_id or "", 2):
            return
        self.say(engine, speaker, "firefight", {"place": place, "enemy": self._enemy_word(
            engine, event.data.get("target_faction"), event.data.get("target_kind"))})

    @staticmethod
    def _enemy_word(engine, faction: str | None, kind: str | None) -> str:
        """What you'd shout about: 'Jackal' for people, 'Gutterhound' for creatures."""
        if kind and not engine.content.is_person(faction):
            return kind
        return engine.content.factions.name_of(faction)

    def _on_find(self, engine, event: pda.Event) -> None:
        speaker = self._by_uid(engine, event.data.get("finder"))
        if speaker is None or event.map_id != engine.player.map_id:
            return
        if int(event.data.get("value", "0") or 0) < 40:
            return
        if self.rng.chance(engine.balance.comms.react_chance * 0.4) and self._ready(engine, "find"):
            self.say(engine, speaker, "find", {"item": event.data["item"], "place": event.data.get("place", "")})

    def _on_restock(self, engine, event: pda.Event) -> None:
        speaker = self._by_uid(engine, event.data.get("restock"))
        if speaker is not None and not engine.is_hostile_to_player(speaker):
            self.say(engine, speaker, "restock", {"place": event.data.get("place", "")}, reply=False)

    def _ambient(self, engine) -> None:
        people = self._people(engine, engine.player.map_id)
        if not people:
            return
        factions = engine.content.factions
        if self.rng.chance(0.3):
            crowd = self._crowd(engine)
            friendly = [npc for npc in people if not engine.is_hostile_to_player(npc)]
            if crowd is not None and friendly and self._ready(engine, "warning"):
                faction, place, count = crowd
                self.say(engine, self.rng.choice(friendly), "warning", {
                    "faction": factions.name_of(faction), "enemy": factions.name_of(faction),
                    "place": place, "count": str(count),
                })
                return
        speaker = self.rng.choice(people)
        self.say(engine, speaker, "ambient_night" if engine.is_night else "ambient")

    def _crowd(self, engine) -> tuple[str, str, int] | None:
        """The biggest group hostile to the player on their map, if any is worth a warning."""
        tally: dict[tuple[str, str], int] = {}
        for npc in engine.npcs:
            if npc.alive and npc.map_id == engine.player.map_id and npc.location is not None:
                if engine.is_hostile_to_player(npc) and engine.content.is_person(npc.faction):
                    key = (npc.faction, npc.location.name)
                    tally[key] = tally.get(key, 0) + 1
        if not tally:
            return None
        (faction, place), count = max(tally.items(), key=lambda pair: pair[1])
        return (faction, place, count) if count >= 3 else None

    def _player_news(self, engine) -> None:
        """The player's own doings, as the channel sees them."""
        player = engine.player
        content = engine.content
        friendly = [npc for npc in self._people(engine, player.map_id) if not engine.is_hostile_to_player(npc)]
        if player.map_id not in self.regions:
            first = not self.regions
            self.regions.add(player.map_id)
            if not first and friendly and self.rng.chance(0.8):
                self.say(engine, self.rng.choice(friendly), "player_region", force=True)
        rank = content.balance.progression.rank_for(player.renown)
        name = rank.name if rank else None
        if self.rank is None:
            self.rank = name or ""
        elif name and name != self.rank:
            self.rank = name
            if friendly:
                self.say(engine, self.rng.choice(friendly), "player_rank", {"rank": name}, force=True)

    # --- calls for help ---
    def _check_distress(self, engine) -> None:
        rules = engine.balance.comms
        if rules.distress_chance <= 0 or len(self.open_distress()) >= rules.max_distress:
            return
        if not engine.content.comms.lines("sos", None) and not any(
            engine.content.comms.lines("sos", f.id) for f in engine.content.factions.all()
        ):
            return
        player = engine.player
        for npc in self._people(engine, player.map_id):
            target = npc.target
            if target is None or target is player or not target.alive:
                continue
            if engine.is_hostile_to_player(npc) or npc.location is player.location:
                continue
            if npc.health > npc.max_health * 0.6:
                continue
            if engine.turn - self.asked.get(npc.uid, -10_000) < 60:
                continue
            self.asked[npc.uid] = engine.turn
            if not self.rng.chance(rules.distress_chance):
                continue
            reward = self.rng.randint(*rules.distress_reward)
            enemy = self._enemy_word(engine, target.faction, getattr(target, "type_name", None))
            call = Distress(npc, engine.turn, engine.turn + rules.distress_turns, reward, enemy)
            message = self.say(engine, npc, "sos", {
                "place": npc.location.name, "enemy": enemy, "reward": str(reward),
            }, flag=SOS)
            if message is not None:
                self.distress.append(call)
            return

    def player_arrived(self, engine) -> None:
        """Check calls for help the moment the player walks in, before anyone moves."""
        if self.open_distress():
            self._update_distress(engine, arriving=True)

    def _update_distress(self, engine, arriving: bool = False) -> None:
        player = engine.player
        rules = engine.balance.comms
        factions = engine.content.factions
        for call in self.open_distress():
            npc = call.npc
            if arriving and npc.location is not player.location:
                continue
            if not npc.alive:
                call.state = "lost"
                self.notice(engine, f"{npc.name} has gone quiet. The call for help is over.", "sos_over")
                friends = [
                    other for other in self._people(engine, npc.map_id)
                    if other.faction == npc.faction and other is not npc
                ]
                if friends and self.rng.chance(rules.react_chance):
                    self.say(engine, self.rng.choice(friends), "sos_lost", {
                        "name": npc.name, "short": short_name(npc.name),
                        "place": npc.location.name if npc.location else "",
                    })
                continue
            if npc not in engine.npcs:
                call.state = "expired"
                continue
            if npc.location is player.location:
                enemies = [
                    other for other in engine.npcs_at(npc.location)
                    if factions.is_hostile(other.faction, npc.faction)
                ]
                if not enemies and not engine.threats():
                    self._saved(engine, call)
                    continue
            if engine.turn > call.expires:
                call.state = "expired"
                self.notice(engine, f"The call for help from {npc.name} has ended.", "sos_over")

    def _saved(self, engine, call: Distress) -> None:
        npc = call.npc
        player = engine.player
        rules = engine.balance.comms
        call.state = "saved"
        player.money += call.reward
        player.renown += 1
        engine.content.factions.record_player_favor(npc.faction, rules.distress_goodwill, player.faction)
        npc.target = None
        currency = engine.balance.economy.currency_name
        self.say(engine, npc, "sos_thanks", {
            "place": npc.location.name, "reward": str(call.reward),
        }, flag=DIRECT, reply=False, force=True)
        self.notice(engine, f"Call answered: {npc.name} is safe. +{call.reward} {currency} "
                            f"and {engine.content.factions.name_of(npc.faction)} goodwill.", "sos_saved")
        self.add_contact(engine, npc, announce=False)


def _clock(engine, day: bool = False) -> str:
    now = engine.time() if hasattr(engine, "time") else None
    if now is None:
        return f"turn {engine.turn}" if day else f"T{engine.turn}"
    stamp = f"{now.hour:02d}:{now.minute:02d}"
    return f"day {now.day} {stamp}" if day else stamp
