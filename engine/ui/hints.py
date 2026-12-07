"""One-time tips, shown the first time the situation they explain comes up.

Each hint is a test against the game and a line of advice. Once shown it is
remembered in the engine (so a loaded save does not repeat itself), and the
whole system can be switched off with ``hints off``.

The wording is generic on purpose: it names commands and mechanics, never a
particular pack's items or places.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:  # pragma: no cover
    from .game import Game


def _has_effect(game: "Game", op: str) -> bool:
    return any(e.op == op for item in game.player.inventory for e in item.definition.effects)


def _givers_here(game: "Game") -> list:
    return [n for n in game.present() if n.template.jobs and not game.engine.is_hostile_to_player(n)]


HINTS: list[tuple[str, Callable[["Game"], bool], Callable[["Game"], str]]] = [
    ("jobs", lambda g: bool(_givers_here(g)),
     lambda g: f"{_givers_here(g)[0].name} has work. Type 'jobs' to see it; 'journal' tracks what you've taken."),
    ("gear", lambda g: not g.in_combat() and (
        "jobs" in g.engine.__dict__.get("hints_seen", set()) or g.engine.turn >= 3),
     lambda g: "Your gear: 'i' lists it, 'equip' and 'wear' put things on, 'use' eats or bandages, "
               "'x 3' shows an item's stats. 'help' lists every command."),
    ("fight", lambda g: g.in_combat(),
     lambda g: "Hostiles! 'cover' makes you harder to hit until you move, 'aim' steadies your next shot, 'fire' shoots. "
               "Running with 'go' gives them a shot at your back."),
    ("track", lambda g: g.engine.jobs.guidance(g.engine) is not None,
     lambda g: f"{g.render.glyphs.objective} marks the way to your job on the map and in the exits list. "
               "'journal' says what is left; 'track' picks which job to follow."),
    ("trader", lambda g: bool(g.engine.traders_at(g.player.location)) and not g.in_combat(),
     lambda g: "A trader. 'trade' opens their shelf; 'buy 2' and 'sell 3' use the numbers on it. Their cash is limited."),
    ("corpse", lambda g: bool(g.player.location.corpses) and not g.in_combat(),
     lambda g: "There are bodies here. 'loot' takes the best of what they carry first, cash included; "
               "'take' picks out something specific from what's left."),
    ("sos", lambda g: bool(g.engine.comms.open_distress()),
     lambda g: f"Somebody is calling for help ({g.render.glyphs.sos} on the map and exits). Get to them and deal "
               "with whoever is after them, and they pay. 'pda sos' shows the reward and time left."),
    ("overload", lambda g: g.player.inventory.overloaded,
     lambda g: "You're carrying more than you should: every move takes two turns and wears you out. "
               "Drop, sell or 'store' something."),
    ("junk", lambda g: g.player.inventory.load_ratio > 0.75 and not g.player.junk_ids,
     lambda g: "Filling up? 'junk <item>' marks a kind of thing to leave behind: 'loot' skips it, and "
               "'sell junk' or 'drop junk' clears it all at once."),
    ("stash", lambda g: getattr(g.player.location, "stash", False) and not g.in_combat(),
     lambda g: "This place has a stash box for you. 'stash' opens it; 'store' and 'retrieve' move things "
               "in and out without taking a turn."),
    ("note", lambda g: bool(g.engine.stories.open_stashes()),
     lambda g: f"A note points to a hidden stash ({g.render.glyphs.cache} on the map). Go there and 'scavenge' "
               "to dig it up. 'pda notes' keeps everything you've read."),
    ("pda", lambda g: g.content.comms.has_chatter and g.engine.comms.unread >= 4,
     lambda g: "People are talking on the radio. 'pda' shows the chatter, 'pda contacts' the people you've met "
               "(you hear them anywhere). 'pda quiet' keeps chatter out of the log."),
    ("anomaly", lambda g: g.player.location.anomaly_risk > 0,
     lambda g: "The air feels wrong here. 'bolt' tests the ground for anomalies, for free."),
    ("storm", lambda g: g.engine.storm_phase == "warning",
     lambda g: "A storm is coming - see the countdown in the header. Get to a shelter (marked on the map) or underground before it breaks."),
    ("bleeding", lambda g: g.player.bleeding > 0,
     lambda g: "You're bleeding and will keep losing health. " + (
         "'use' something that stops bleeding." if _has_effect(g, "stop_bleeding") else "Find something that stops bleeding, fast.")),
    ("radiation", lambda g: g.player.rads >= g.content.balance.survival.rad_sickness_threshold * 0.4,
     lambda g: "Radiation is building up in you. Past the threshold it hurts every turn. Leave, wear protection, "
               "or 'use' something that clears it."),
    ("hunger", lambda g: g.content.balance.survival.hunger_per_turn > 0 and g.player.hunger >= 50,
     lambda g: "You're getting hungry. 'use' some food before it starts to hurt."),
    ("fatigue", lambda g: g.content.balance.survival.fatigue_per_turn > 0 and g.player.fatigue >= 60,
     lambda g: "You're tired; your aim will suffer. 'sleep' in a shelter to recover."),
    ("relics", lambda g: bool(g.player.location.artifacts) and any(i.definition.detector for i in g.player.inventory),
     lambda g: "Your detector is twitching. 'scan' to search this place for something valuable."),
    ("belt", lambda g: g.content.balance.survival.belt_slots > 0 and any(
        i.definition.passive and i not in g.player.belt_items() for i in g.player.inventory),
     lambda g: "You carry something that works passively. 'wear' it to put it on your belt; 'examine' it first."),
]


def check(game: "Game") -> list[str]:
    """Return any hints that just became relevant, marking them shown."""
    from .. import settings

    if not game.running or game.conversation is not None:
        return []
    if not settings.get("hints"):
        return []
    seen = game.engine.__dict__.setdefault("hints_seen", set())
    fresh = []
    for key, applies, text in HINTS:
        if key in seen:
            continue
        try:
            relevant = applies(game)
        except (AttributeError, IndexError, ValueError):
            relevant = False
        if relevant:
            seen.add(key)
            fresh.append(text(game))
            break  # one tip at a time is plenty
    return fresh
