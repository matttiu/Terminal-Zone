"""Player commands.

Each takes ``(game, argument)``. Commands that change the world end with exactly
one :meth:`Game.advance`, so the player always sees the settled result. Adding a
verb means writing one function and adding one row to :func:`build_commands`.
"""
from __future__ import annotations

import difflib

from typing import TYPE_CHECKING

from ..errors import CommandError
from ..model.items import apply_effects
from ..model.world import Location
from ..sim.actors import Npc
from ..sim.combat import reload_weapon
from ..sim.environment import probe_anomaly
from rich.text import Text

from .render import group_items
from .style import join

if TYPE_CHECKING:  # pragma: no cover
    from .game import Command, Game


# --- looking ---------------------------------------------------------------

def command_look(game: "Game", argument: str) -> None:
    if argument:
        return command_examine(game, argument)
    game.show(game.location_view, "here")


def command_map(game: "Game", argument: str) -> None:
    game.show(
        lambda w, h: game.render.full_map(game.engine.zone, game.player, game.engine, w, h),
        "map", full=True,
    )


def command_status(game: "Game", argument: str) -> None:
    game.show(lambda w, h: game.render.status(game.player, game.engine), "status", full=True)


def command_inventory(game: "Game", argument: str) -> None:
    game.show(lambda w, h: game.render.inventory(game.player), "inventory", full=True)


PDA_ALIASES = {
    "": "comms", "comms": "comms", "chat": "comms", "radio": "comms", "messages": "comms", "msg": "comms",
    "log": "log", "events": "log", "signals": "log",
    "contacts": "contacts", "people": "contacts", "friends": "contacts",
    "sos": "sos", "help": "sos", "distress": "sos",
    "notes": "notes", "note": "notes", "read": "notes",
}


def command_pda(game: "Game", argument: str) -> None:
    words = argument.lower().split()
    count = next((int(w) for w in words if w.isdigit()), 0)
    names = [w for w in words if not w.isdigit()]
    if names and names[0] in ("quiet", "loud"):
        from .. import settings

        settings.put("pda_popups", names[0] == "loud")
        game._pda_popups = names[0] == "loud"
        game.say("New PDA messages will " + ("show in the log." if names[0] == "loud" else
                                            "wait in the PDA; only calls for help and notices still show."))
        return
    if not names and getattr(game, "_raw", "").split()[:1] == ["log"]:
        names = ["log"]  # the old 'log' command still opens the signal log
    tab = PDA_ALIASES.get(names[0] if names else "")
    if tab is None:
        raise CommandError("PDA tabs: comms, log, contacts, sos, notes. 'pda quiet' or 'pda loud' for popups.")
    lines = count or (game.content.balance.pda.default_lines if tab == "log" else 40)
    engine = game.engine
    game.show(lambda w, h: game.render.pda_screen(engine, tab, lines, w), "pda", full=True)
    if tab == "comms":
        engine.comms.mark_read()


def command_examine(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Examine what? A person here, or something you carry.")
    if game.present():
        try:
            npc = game.npc_here(argument)
        except CommandError:
            npc = None
        if npc is not None and not argument.isdigit():
            game.show(lambda w, h: game.render.examine_npc(npc, game.engine), "examine", full=True)
            return
    try:
        item = game.item_carried(argument)
    except CommandError:
        npc = game.npc_here(argument)  # Raises the clearest error if nobody matches either.
        game.show(lambda w, h: game.render.examine_npc(npc, game.engine), "examine", full=True)
        return
    game.show(lambda w, h: game.render.examine_item(item), "examine", full=True)


def command_bolt(game: "Game", argument: str) -> None:
    """Throw a bolt to read the ground without stepping on it."""
    location = game.player.location
    game.player.probed.add((location.map_id, location.id))
    if probe_anomaly(location, game.content.balance.survival, game.engine.rng):
        game.say(game.palette.hostile(
            f"The bolt vanishes with a crack. Anomalies here - about {location.anomaly_risk:.0%} a turn."
        ))
    else:
        game.say(game.palette.friendly("The bolt lands and lies still. Ground looks clean."))


# --- moving ----------------------------------------------------------------

def enter_location(game: "Game", destination: Location, crossing: bool, announce: bool = True) -> None:
    """Put the player on a node without ticking; the caller settles the turn."""
    game.player.in_cover = False
    game.player.aiming = False
    game.player.location = destination
    game.player.visit(destination)
    game.player.scavenge_attempts.clear()
    game.trading_with = None
    if not announce:
        return
    if crossing:
        zone = game.content.zone(destination.map_id)
        game.say(game.palette.info(f"You cross into {zone.name}."))
    else:
        game.say(f"You move to {destination.name}.")


def perform_move(game: "Game", destination: Location, crossing: bool) -> None:
    """Walk the player to a node and settle the turn.

    Kept separate from :func:`command_move` so that paying a toll can finish the
    move the player was already making, rather than leaving them standing in the
    open having spent the money for nothing.
    """
    origin = game.player.location
    player = game.player
    if player.inventory.overloaded:
        # Too much on your back: it takes a turn to get going.
        game.say(game.palette.warning("You stagger under the load. It takes twice as long to get anywhere."))
        player.fatigue = min(100.0, player.fatigue + game.content.balance.survival.overload_fatigue)
        game.advance()
        if not game.running:
            return
    enter_location(game, destination, crossing)
    for npc in game.engine.pursue_player(origin, destination):
        game.say(game.palette.hostile(f"{npc.display_name} comes after you!"))
    game.engine.comms.player_arrived(game.engine)
    game.advance()
    if game.running:
        line = game.engine.stories.ambience(game.engine, destination)
        if line:
            game.say(Text(line, style="italic grey66"))
        game.show(game.location_view, "here")
        if crossing:
            game.autosave(f"entered {game.content.zone(destination.map_id).name}")


def command_move(game: "Game", argument: str) -> None:
    destination, crossing = game.resolve_move(argument)

    threats = game.engine.threats()
    if threats and not game.confirm(
        f"{len(threats)} hostile(s) here will get a shot at your back. Repeat to run for it."
    ):
        return

    if threats:
        for shot in game.engine.parting_shots():
            name = shot.attacker.display_name
            game.say(game.palette.hostile(shot.describe(name, "you") + " as you run."))
            game.death_cause = f"Shot in the back by {name} at {game.player.location.name}."
        if not game.player.alive:
            game.advance()
            return

    # A restricted node's owners stop you at the line unless you have passage.
    if destination.restricted and not game.player.has_passage(destination):
        if destination.owner and destination.owner != game.player.faction:
            guards = [
                npc for npc in game.engine.npcs_at(destination)
                if npc.faction == destination.owner
            ]
            if guards:
                game.say(game.palette.warning(f"{guards[0].display_name} blocks the way."))
                game.open_conversation(guards[0], destination, crossing)
                return

    perform_move(game, destination, crossing)


def command_wait(game: "Game", argument: str) -> None:
    turns = 1
    if argument.isdigit():
        turns = max(1, min(int(argument), 20))
    game.say(game.palette.faint("You wait, and listen." if turns == 1 else f"You wait ({turns} turns)."))
    for _ in range(turns):
        health = game.player.health
        calls = len(game.engine.comms.open_distress())
        game.advance()
        if not game.running or game.player.health < health or game.in_combat():
            if turns > 1 and game.running:
                game.warn("Something interrupts your wait.")
            break
        if len(game.engine.comms.open_distress()) > calls:
            if turns > 1:
                game.warn("A call for help cuts through the static. 'pda sos' to see it.")
            break


# --- scavenging ------------------------------------------------------------

def command_scavenge(game: "Game", argument: str) -> None:
    location = game.player.location
    rules = game.content.balance.world
    attempts = game.player.scavenge_attempts.get(location.id, 0)
    if attempts >= rules.player_scavenge_attempts_per_visit:
        raise CommandError("You have been over this ground already. Move on.")
    game.player.scavenge_attempts[location.id] = attempts + 1

    stash = game.engine.jobs.search_stash(game.engine)
    hidden = game.engine.stories.stash_at(location)
    if stash is not None:
        names = ", ".join(item.label() for item in stash) or "nothing - somebody beat you to it"
        game.say(game.palette.friendly(f"You find the stash: {names}."))
    elif hidden is not None:
        hidden.found = True
        kept, dropped = [], []
        for item in hidden.items:
            (kept if game.player.inventory.add(item) else dropped).append(item)
        location.ground_items.extend(dropped)
        names = ", ".join(item.label() for item in kept + dropped) or "nothing - somebody beat you to it"
        game.say(game.palette.friendly(f"Right where the note said: {names}."))
        if dropped:
            game.warn("Some of it is too heavy to carry; it's on the ground.")
    elif not location.has_resources:
        game.say(game.palette.faint("Picked clean. Nothing left worth carrying."))
    else:
        found = game.engine.scavenge_node(game.player, location)
        note = game.engine.stories.find_note(game.engine, "scavenge")
        if note is not None:
            _announce_note(game, note)
        if found is not None:
            game.player.scavenge_luck = 0.0
            game.say(game.palette.friendly(f"You find {found.label()}."))
        elif location.ground_items:
            game.warn("You find something, but you cannot carry any more. It's on the ground.")
        else:
            # Repeated failures build a pity chance, so a bad streak still ends.
            game.player.scavenge_luck = min(
                rules.player_scavenge_pity_cap,
                game.player.scavenge_luck + rules.player_scavenge_pity_step,
            )
            if game.engine.rng.chance(game.player.scavenge_luck):
                consolation = game.content.roll_loot(location.loot_table, game.engine.rng)
                if consolation is not None and game.player.inventory.add(consolation):
                    game.player.scavenge_luck = 0.0
                    game.say(game.palette.friendly(f"Buried in the muck: {consolation.label()}."))
                else:
                    game.say("Nothing.")
            else:
                game.say("Nothing.")
    game.advance()


def _loot_rank(player, item) -> tuple:
    """Which things matter most when you can't carry everything.

    Story items, rounds for your guns, medicine, food and relics first; after
    that, whatever is worth the most per kilogram.
    """
    d = item.definition
    ammo = {w.definition.weapon.ammo for w in player.inventory.weapons() if w.definition.weapon.ammo}
    ops = {effect.op for effect in d.effects}
    if d.category == "quest":
        tier = 0
    elif d.id in ammo:
        tier = 1
    elif ops & {"heal", "stop_bleeding", "reduce_rads"}:
        tier = 2
    elif "feed" in ops:
        tier = 3
    elif d.passive is not None:
        tier = 4
    elif d.throwable is not None or d.detector is not None:
        tier = 5
    else:
        tier = 6
    density = d.value / max(0.05, d.weight)
    return (tier, -density)


def _leftovers(location) -> list[tuple[str, list, "object"]]:
    """Everything still lying here: (where it is, the list holding it, the item)."""
    out = []
    for corpse in location.corpses:
        for item in corpse.items:
            out.append((corpse.name, corpse.items, item))
    for item in location.ground_items:
        out.append(("ground", location.ground_items, item))
    return out


def _show_leftovers(game: "Game") -> None:
    location = game.player.location
    entries = [(source, item) for source, _holder, item in _leftovers(location)]
    if entries:
        engine = game.engine
        game.show(lambda w, h: game.render.leftovers(engine, entries), "left here", full=False)


def command_loot(game: "Game", argument: str) -> None:
    location = game.player.location
    corpses = location.corpses
    ground = location.ground_items
    if not corpses and not ground:
        raise CommandError("There is nothing here to loot.")

    # `loot` takes the lot; `loot 2` or `loot pavel` takes one body. Naming a
    # corpse that is not here is an error, not a silent grab of everything.
    selected = list(corpses)
    take_ground = True
    if argument and argument != "all":
        take_ground = False
        if argument.isdigit():
            index = int(argument)
            if not 1 <= index <= len(corpses):
                raise CommandError(
                    f"There are {len(corpses)} bodies here. Use 'loot 1' to 'loot {len(corpses)}'."
                    if corpses else "There are no bodies here."
                )
            selected = [corpses[index - 1]]
        else:
            from .game import squash

            query = squash(argument)
            named = [c for c in corpses if query in squash(c.name)]
            if not named:
                here = ", ".join(c.name for c in corpses) or "nothing"
                raise CommandError(f"No body matching '{argument}'. Here: {here}")
            selected = named

    player = game.player
    engine = game.engine
    junk = player.junk_ids
    cash = 0
    for corpse in selected:
        if corpse.cash:
            cash += corpse.cash
            corpse.money = 0
    player.money += cash

    pool = [(corpse.items, item) for corpse in selected for item in corpse.items]
    if take_ground:
        pool += [(ground, item) for item in ground]
    skipped = [item for _holder, item in pool if item.id in junk]
    wanted = sorted(
        ((holder, item) for holder, item in pool if item.id not in junk),
        key=lambda pair: _loot_rank(player, pair[1]),
    )
    # Looting fills the bag to its normal capacity, never into overload: that
    # costs turns and stamina, so it takes a deliberate 'take'.
    bag = player.inventory
    taken, left = [], []
    for holder, item in wanted:
        if bag.total_weight + item.weight <= bag.capacity + 1e-9 and bag.add(item):
            holder.remove(item)
            taken.append(item.label())
        else:
            left.append(item)

    notes = []
    for corpse in selected:
        if engine.stories.first_search(corpse) and game.content.is_person(corpse.faction):
            note = engine.stories.find_note(engine, "corpse", corpse.name)
            if note is not None:
                notes.append(note)
    for corpse in list(corpses):
        if corpse.is_empty:
            corpses.remove(corpse)

    currency = game.content.balance.economy.currency_name
    if cash:
        game.say(game.palette.friendly(f"{cash} {currency} in their pockets."))
    if taken:
        game.say(game.palette.friendly("You take: " + ", ".join(taken)))
    if left:
        weight = sum(item.weight for item in left)
        hint = ("'take <#>' picks from what's left" + (", even if it overloads you" if bag.overload > 0 else ""))
        game.warn(f"No room for {len(left)} more ({weight:.1f} kg). The best of it is in your bag; {hint}.")
    if skipped:
        game.say(game.palette.faint(f"Left the junk: {', '.join(sorted({i.name for i in skipped}))}."))
    if not taken and not left and not cash and not skipped:
        game.say(game.palette.faint("Nothing worth taking."))
    for note in notes:
        _announce_note(game, note)
    game.advance()
    if game.running and left:
        _show_leftovers(game)


def _announce_note(game: "Game", note) -> None:
    game.say(game.palette.info(f"You find something written down: {note.title}."))
    game.say(Text(note.text, style="italic"))
    if note.stash is not None:
        zone = game.content.maps.get(note.stash.map_id)
        node = zone.get(note.stash.location_id) if zone else None
        game.say(game.palette.warning(
            f"{game.render.glyphs.cache} Marked on your map: a stash at {node.name if node else '?'}. "
            "Scavenge there to dig it up. 'pda notes' keeps what you've read."))


def command_take(game: "Game", argument: str) -> None:
    location = game.player.location
    entries = _leftovers(location)
    if not entries:
        raise CommandError("There is nothing lying here to take.")
    if not argument:
        _show_leftovers(game)
        return
    query, wanted = _split_quantity(argument)
    if query.isdigit():
        index = int(query)
        if not 1 <= index <= len(entries):
            raise CommandError(f"Take which? 1 to {len(entries)}. 'take' alone lists them.")
        source, holder, item = entries[index - 1]
    else:
        q = query.lower()
        match = next((e for e in entries if e[2].name.lower() == q), None) or next(
            (e for e in entries if q in e[2].name.lower() or q in e[2].id), None)
        if match is None:
            raise CommandError(f"Nothing called '{query}' here. 'take' alone lists what is.")
        source, holder, item = match
    player = game.player
    piece = item.split(min(wanted, item.count)) if item.definition.stackable and wanted < item.count else item
    if not player.inventory.add(piece):
        if piece is not item:
            item.merge(piece)
        free = player.inventory.limit - player.inventory.total_weight
        raise CommandError(f"Too heavy: {piece.weight:.1f} kg and you have room for {max(0.0, free):.1f}. "
                           "Drop something, or mark it junk and sell it.")
    if piece is item:
        holder.remove(item)
    for corpse in list(location.corpses):
        if corpse.is_empty:
            location.corpses.remove(corpse)
    game.say(game.palette.friendly(f"You take {piece.label()}" + (f" from {source}." if source != "ground" else ".")))
    game.advance()
    if game.running:
        _show_leftovers(game)


def command_junk(game: "Game", argument: str) -> None:
    player = game.player
    junk = player.junk_ids
    if not argument:
        if not junk:
            raise CommandError("Nothing marked as junk. 'junk <item>' marks a kind of item: "
                               "'loot' leaves it, 'sell junk' sells it all, 'drop junk' and 'store junk' too.")
        names = sorted(game.content.items[i].name for i in junk if i in game.content.items)
        game.say("Junk: " + ", ".join(names) + ". 'junk <item>' again unmarks one.")
        return
    try:
        definition = game.item_carried(argument).definition
    except CommandError:
        here = [item for _s, _h, item in _leftovers(player.location)]
        q = argument.lower()
        found = next((i for i in here if q in i.name.lower() or q == i.id), None)
        if found is None:
            raise
        definition = found.definition
    if definition.category == "quest":
        raise CommandError(f"You might need the {definition.name}. It can't be junk.")
    if definition.id in junk:
        junk.discard(definition.id)
        game.say(f"{definition.name} is no longer junk.")
    else:
        junk.add(definition.id)
        game.say(f"{definition.name} marked as junk: 'loot' will leave it, 'sell junk' sells every one.")


def _junk_items(player) -> list:
    keep = {id(player.equipped_weapon)} | {id(i) for i in player.worn_items()} | {id(i) for i in player.belt_items()}
    return [item for item in player.inventory if item.id in player.junk_ids and id(item) not in keep]


# --- gear ------------------------------------------------------------------

def command_use(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Use what?")
    item = game.item_carried(argument)
    if not item.definition.is_usable:
        hint = " Try 'wear'." if item.definition.is_armor else " Try 'equip'." if item.definition.is_weapon else ""
        raise CommandError(f"{item.name} is not something you can use.{hint}")

    messages = apply_effects(item, game.player, game.content.balance.survival)
    if item.definition.consume_on_use:
        if item.definition.stackable and item.count > 1:
            item.count -= 1
        else:
            game.player.inventory.remove(item)
    game.say(game.palette.friendly(f"{item.name}: " + ", ".join(messages)))
    game.advance()


def command_equip(game: "Game", argument: str) -> None:
    if not argument:
        weapon = game.player.equip_best_weapon()
        if weapon is None:
            raise CommandError("You have no weapon to hold.")
        game.say(f"You ready the {weapon.label()}.")
    else:
        item = game.item_carried(argument)
        if not item.definition.is_weapon:
            hint = " Try 'wear'." if item.definition.is_armor else ""
            raise CommandError(f"{item.name} is not a weapon.{hint}")
        game.player.equipped_weapon = item
        game.say(f"You ready the {item.label()}.")
    game.costs_turn_in_combat()


def command_wear(game: "Game", argument: str) -> None:
    player = game.player
    if not argument:
        worn = player.wear_best_armor()
        if not worn:
            raise CommandError("You have no armour to put on.")
        game.say("You wear: " + ", ".join(item.name for item in worn) + ".")
    else:
        item = game.item_carried(argument)
        if item.definition.passive is not None:
            slots = game.content.balance.survival.belt_slots
            if slots <= 0:
                raise CommandError("You have no way to carry an artifact on your belt.")
            if item in player.belt_items():
                raise CommandError(f"The {item.name} is already on your belt.")
            if len(player.belt_items()) >= slots:
                raise CommandError(f"Your belt is full ({slots}). 'remove' one first.")
            player.belt.append(item)
            player.refresh_capacity(player.base_capacity)
            game.say(f"You clip the {item.name} to your belt.")
        elif not item.definition.is_armor:
            raise CommandError(f"{item.name} is not something you can wear.")
        else:
            replaced = player.wear(item)
            game.say(f"You put on the {item.name}." + (f" ({replaced.name} comes off.)" if replaced else ""))
    game.say(game.palette.faint(
        f"Protection now: armor {player.damage_reduction:.0%}, radiation {player.rad_protection:.0%}."
    ))
    game.costs_turn_in_combat()


def command_reload(game: "Game", argument: str) -> None:
    weapon = game.player.equipped_weapon
    if weapon is None or weapon not in game.player.inventory.items:
        weapon = game.player.ensure_weapon()
    if weapon is None:
        raise CommandError("You have no weapon.")
    spec = weapon.definition.weapon
    if weapon.loaded >= spec.magazine:
        raise CommandError(f"The {weapon.name} is already full.")
    if not reload_weapon(game.player, weapon):
        ammo = game.content.item_def(spec.ammo).name if spec.ammo else "ammunition"
        raise CommandError(f"No {ammo} left.")
    game.say(f"You reload the {weapon.name}. {weapon.loaded}/{spec.magazine}.")
    game.costs_turn_in_combat()


def command_drop(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Drop what?")
    if argument.strip().lower() == "junk":
        items = _junk_items(game.player)
        if not items:
            raise CommandError("You carry nothing marked as junk.")
        for item in items:
            game.player.inventory.remove(item)
            game.player.location.ground_items.append(item)
        game.say(f"You dump the junk: {', '.join(item.label() for item in items)}.")
        return
    query, wanted = _split_quantity(argument)
    item = game.item_carried(query)
    player = game.player
    if item.definition.stackable and wanted < item.count:
        dropped = item.split(wanted)
    else:
        dropped = item
        player.inventory.remove(item)
        if player.equipped_weapon is item:
            player.equipped_weapon = None
    player.location.ground_items.append(dropped)
    game.say(f"You drop {dropped.label()}.")


# --- fighting --------------------------------------------------------------

def attack(game: "Game", target: Npc) -> None:
    """Fire on someone standing here and settle the turn."""
    weapon = game.player.ensure_weapon()
    if weapon is not None and weapon.loaded <= 0:
        if not reload_weapon(game.player, weapon):
            game.warn(f"The {weapon.name} is empty and you have nothing to feed it.")

    result = game.engine.player_attacks(target)
    if result.dry:
        game.warn("Click. You swing wildly instead.")
    game.say(game.palette.hostile(result.describe("You", target.display_name, second_person=True)))
    if result.killed:
        game.say(game.palette.warning(f"{target.display_name} drops."))
    else:
        from .render import condition

        word, _ = condition(target.health, target.max_health)
        game.say(game.palette.faint(f"{target.display_name} looks {word}."))
    game.advance()


def _refuse_on_truce(game: "Game") -> None:
    location = game.player.location
    if getattr(location, "truce", False):
        keeper = game.content.factions.name_of(location.owner) if location.owner else "Everybody"
        raise CommandError(f"Neutral ground: {keeper} keeps the peace here. Take it outside.")


def command_fire(game: "Game", argument: str) -> None:
    _refuse_on_truce(game)
    if not argument:
        threats = game.engine.threats()
        if len(threats) == 1:
            target = threats[0]
        else:
            raise CommandError("Fire at whom? Name or number them.")
    else:
        target = game.npc_here(argument)
    if not game.engine.is_hostile_to_player(target):
        faction = game.content.factions.name_of(target.faction)
        if not game.confirm(
            f"{target.name} is not hostile. Shooting turns the {faction} (and their allies) "
            "against you. Repeat the command to fire anyway."
        ):
            return
    attack(game, target)


def command_talk(game: "Game", argument: str) -> None:
    if not argument:
        present = [npc for npc in game.present() if not game.engine.is_hostile_to_player(npc)]
        if len(present) == 1:
            game.open_conversation(present[0])
            return
        raise CommandError("Talk to whom? Name or number them.")
    npc = game.npc_here(argument)
    game.open_conversation(npc)


# --- trading ---------------------------------------------------------------

def command_trade(game: "Game", argument: str) -> None:
    trader = game.trader_here()
    game.trading_with = trader
    game.show(game.trade_view(trader), "trade")


def _split_quantity(argument: str) -> tuple[str, int]:
    """Read a trailing count, so 'buy bullets 20' moves a stack at once."""
    parts = argument.rsplit(" ", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0].strip(), max(1, int(parts[1]))
    return argument.strip(), 1


def _pick_group(groups, query: str, what: str):
    if query.isdigit():
        index = int(query)
        if 1 <= index <= len(groups):
            return groups[index - 1]
        raise CommandError(f"Pick {what} 1 to {len(groups)}.")
    wanted = query.lower()
    for batch in groups:
        if batch[0].id == wanted or batch[0].name.lower() == wanted:
            return batch
    for batch in groups:
        if wanted in batch[0].name.lower() or wanted in batch[0].id:
            return batch
    return None


def command_buy(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Buy what?")
    trader = game.trader_here()
    game.trading_with = trader
    economy = game.content.balance.economy
    query, wanted = _split_quantity(argument)
    batch = _pick_group(group_items(trader.stock), query, "an item")
    if batch is None:
        raise CommandError(f"{trader.name} has no '{query}'.")
    item = batch[0]

    quantity = min(wanted, item.count) if item.definition.stackable else 1
    price = game.engine.buy_price(item.definition.value) * quantity
    if game.player.money < price:
        raise CommandError(f"That costs {price} {economy.currency_name}; you have {game.player.money}.")

    purchase = item.split(quantity) if item.definition.stackable else item
    if not game.player.inventory.add(purchase):
        if item.definition.stackable:
            item.merge(purchase)
        raise CommandError("You cannot carry that.")

    game.player.money -= price
    trader.money += price
    if not item.definition.stackable or item.count <= 0:
        trader.stock.remove(item)
    game.say(game.palette.friendly(f"You buy {purchase.label()} for {price} {economy.currency_name}."))


def command_sell(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Sell what?")
    trader = game.trader_here()
    game.trading_with = trader
    economy = game.content.balance.economy
    if argument.strip().lower() == "junk":
        return _sell_junk(game, trader)
    query, wanted = _split_quantity(argument)
    batch = _pick_group(group_items(game.player.inventory), query, "an item")
    if batch is None:
        raise CommandError(f"You are not carrying a '{query}'.")
    # Sell spare copies before the one in your hand.
    batch = sorted(batch, key=lambda it: it is game.player.equipped_weapon)
    item = batch[0]
    player = game.player
    if item is player.equipped_weapon and len(player.inventory.weapons()) == 1:
        raise CommandError("You will not sell your only weapon.")

    unit_price = game.engine.sell_price(trader, item)
    if unit_price <= 0 < economy.sell_price(item.definition.value):
        raise CommandError(f"{trader.name} won't buy {item.name}. Try another trader.")
    if item.definition.stackable:
        quantity = min(wanted, item.count)
        sold_items = [item]
    else:
        # 'sell 3 4' sells four of a kind of thing that doesn't stack.
        spare = [it for it in batch if it is not player.equipped_weapon or len(player.inventory.weapons()) > 1]
        sold_items = spare[: max(1, wanted)]
        quantity = len(sold_items)

    # The trader's purse is finite. Sell them what they can actually pay for.
    if unit_price > 0:
        affordable = trader.money // unit_price
        if affordable <= 0:
            raise CommandError(f"{trader.name} is out of cash. Come back after the next convoy.")
        quantity = min(quantity, affordable)

    total = 0
    labels = []
    if item.definition.stackable:
        sold = item.split(quantity)
        if item.count <= 0:
            player.inventory.remove(item)
        total = _hand_over(game, trader, sold, unit_price)
        labels.append(sold.label())
    else:
        for piece in sold_items[:quantity]:
            player.inventory.remove(piece)
            if player.equipped_weapon is piece:
                player.equip_best_weapon()
            total += _hand_over(game, trader, piece, unit_price)
        labels.append(item.name + (f" x{quantity}" if quantity > 1 else ""))
    game.say(game.palette.friendly(f"You sell {', '.join(labels)} for {total} {economy.currency_name}."))


def _hand_over(game: "Game", trader, sold, unit_price: int) -> int:
    """Move a sold stack onto the trader's shelf and the money into your pocket."""
    price = unit_price * sold.count
    game.player.money += price
    trader.money = max(0, trader.money - price)
    for existing in trader.stock:
        if existing.merge(sold):
            break
    else:
        trader.stock.append(sold)
    return price


def _sell_junk(game: "Game", trader) -> None:
    economy = game.content.balance.economy
    items = _junk_items(game.player)
    if not items:
        raise CommandError("You carry nothing marked as junk. 'junk <item>' marks a kind of item.")
    total, sold, kept = 0, [], []
    for item in items:
        unit = game.engine.sell_price(trader, item)
        if unit <= 0:
            kept.append(item.name)
            continue
        count = min(item.count, trader.money // unit)
        if count <= 0:
            kept.append(item.name)
            continue
        if item.definition.stackable and count < item.count:
            piece = item.split(count)
        else:
            piece = item
            game.player.inventory.remove(item)
        total += _hand_over(game, trader, piece, unit)
        sold.append(piece.label())
    if sold:
        game.say(game.palette.friendly(f"You sell the junk ({', '.join(sold)}) for {total} {economy.currency_name}."))
    if kept:
        reason = "is out of cash for" if trader.money <= 0 else "won't take"
        game.warn(f"{trader.name} {reason}: {', '.join(sorted(set(kept)))}.")


# --- stashes ---------------------------------------------------------------

def _stash_here(game: "Game"):
    location = game.player.location
    if not getattr(location, "stash", False):
        places = [
            loc.name for loc in game.engine.zone if getattr(loc, "stash", False) and game.player.has_visited(loc)
        ]
        where = f" Yours on this map: {', '.join(places)}." if places else " Camps and safe houses have them."
        raise CommandError(f"There's nowhere safe to leave things here.{where}")
    if game.in_combat():
        raise CommandError("Not with people shooting at you.")
    return location


def command_stash(game: "Game", argument: str) -> None:
    location = _stash_here(game)
    engine = game.engine
    game.show(lambda w, h: game.render.stash(engine, location, w), "stash", full=True)


def command_store(game: "Game", argument: str) -> None:
    location = _stash_here(game)
    player = game.player
    engine = game.engine
    if not argument:
        raise CommandError("Store what? 'store 3', 'store bullets 20', 'store junk' or 'store all'.")
    keep = {id(player.equipped_weapon)} | {id(i) for i in player.worn_items()} | {id(i) for i in player.belt_items()}
    word = argument.strip().lower()
    if word in ("all", "junk"):
        items = [i for i in player.inventory if id(i) not in keep and i.definition.category != "quest"]
        if word == "junk":
            items = [i for i in items if i.id in player.junk_ids]
        moving = [(item, item.count) for item in items]
    else:
        query, wanted = _split_quantity(argument)
        batch = _pick_group(group_items(player.inventory), query, "an item")
        if batch is None:
            raise CommandError(f"You are not carrying a '{query}'.")
        free = [it for it in batch if id(it) not in keep] or batch
        if free[0].definition.stackable:
            moving = [(free[0], min(wanted, free[0].count))]
        else:
            moving = [(it, 1) for it in free[: max(1, wanted)]]
    if not moving:
        raise CommandError("Nothing to store: what you're using stays on you.")
    cap = game.content.balance.world.stash_capacity
    stored, full = [], False
    for item, count in moving:
        piece = item.split(count) if item.definition.stackable and count < item.count else item
        if cap > 0 and engine.stashes.weight(location) + piece.weight > cap + 1e-9:
            if piece is not item:
                item.merge(piece)
            full = True
            continue
        if piece is item:
            player.inventory.remove(item)
            if player.equipped_weapon is item:
                player.equipped_weapon = None
            if item in player.worn_items():
                del player.worn[item.definition.armor.slot]
        engine.stashes.put(location, piece)
        stored.append(piece.label())
    if stored:
        game.say(game.palette.friendly(f"You stash: {', '.join(stored)}."))
    if full:
        game.warn(f"The stash is full ({cap:.0f} kg). Take something out, or use another one.")
    game.show(lambda w, h: game.render.stash(engine, location, w), "stash", full=True)


def command_retrieve(game: "Game", argument: str) -> None:
    location = _stash_here(game)
    player = game.player
    engine = game.engine
    box = engine.stashes.at(location)
    if not box:
        raise CommandError("Your stash here is empty.")
    if not argument:
        raise CommandError("Take what out? 'retrieve 2', 'retrieve bullets 20' or 'retrieve all'.")
    if argument.strip().lower() == "all":
        moving = [(item, item.count) for item in list(box)]
    else:
        query, wanted = _split_quantity(argument)
        batch = _pick_group(group_items(box), query, "an item")
        if batch is None:
            raise CommandError(f"There's no '{query}' in the stash.")
        if batch[0].definition.stackable:
            moving = [(batch[0], min(wanted, batch[0].count))]
        else:
            moving = [(it, 1) for it in batch[: max(1, wanted)]]
    bag = player.inventory
    everything = argument.strip().lower() == "all"
    taken, heavy = [], False
    for item, count in moving:
        piece = item.split(count) if item.definition.stackable and count < item.count else item
        # 'retrieve all' stops at your normal load; naming an item can overload you.
        roomy = not everything or bag.total_weight + piece.weight <= bag.capacity + 1e-9
        if not roomy or not bag.add(piece):
            if piece is not item:
                item.merge(piece)
            heavy = True
            continue
        if piece is item:
            box.remove(item)
        taken.append(piece.label())
    if taken:
        game.say(game.palette.friendly(f"You take out: {', '.join(taken)}."))
    if heavy:
        game.warn("You can't carry the rest.")
    game.show(lambda w, h: game.render.stash(engine, location, w), "stash", full=True)


def command_leave(game: "Game", argument: str) -> None:
    if game.trading_with is None:
        raise CommandError("You are not trading.")
    game.say(f"You step away from {game.trading_with.name}.")
    game.trading_with = None


# --- combat stances and tools ----------------------------------------------

def command_aim(game: "Game", argument: str) -> None:
    if game.player.ensure_weapon() is None:
        raise CommandError("Aim what? You have no weapon.")
    game.player.aiming = True
    game.say("You steady your aim. Your next shot is more likely to land.")
    game.advance()


def command_cover(game: "Game", argument: str) -> None:
    if game.player.in_cover:
        raise CommandError("You are already in cover.")
    game.player.in_cover = True
    location = game.player.location
    amount = location.cover if location.cover > 0 else game.content.balance.combat.cover_bonus
    game.say(f"You get behind something solid. Incoming fire is {amount:.0%} less likely to hit until you move.")
    game.advance()


def command_throw(game: "Game", argument: str) -> None:
    _refuse_on_truce(game)
    if not argument:
        throwables = [item for item in game.player.inventory if item.definition.throwable]
        if not throwables:
            raise CommandError("You have nothing to throw.")
        item = throwables[0]
    else:
        item = game.item_carried(argument)
    if item.definition.throwable is None:
        raise CommandError(f"Throwing the {item.name} would not achieve much.")
    if not game.present():
        raise CommandError("There is nobody here to throw it at.")
    spec = item.definition.throwable
    if spec.indiscriminate:
        bystanders = [n for n in game.present() if not game.engine.is_hostile_to_player(n)]
        if bystanders and not game.confirm(
            f"The blast will not spare the {len(bystanders)} non-hostile people here. Repeat to throw anyway."
        ):
            return
    if item.definition.stackable and item.count > 1:
        item.count -= 1
    else:
        game.player.inventory.remove(item)
    game.say(game.palette.warning(f"You throw the {item.name}."))
    results = game.engine.player_throws(item)
    if not results:
        game.say(game.palette.faint("It goes off in an empty corner."))
    for npc, dealt, killed in results:
        line = f"The blast catches {npc.display_name} for {dealt}."
        game.say(game.palette.hostile(line + (" They go down." if killed else "")))
    game.advance()


def command_scan(game: "Game", argument: str) -> None:
    detectors = [item for item in game.player.inventory if item.definition.detector]
    if not detectors:
        raise CommandError("You need a detector to find artifacts.")
    detector = max(detectors, key=lambda item: item.definition.detector.chance)
    location = game.player.location
    engine = game.engine
    if location.artifacts and engine.rng.chance(detector.definition.detector.chance):
        artifact = location.artifacts.pop(0)
        game.say(game.palette.info(f"The {detector.name} shrieks. You pull a {artifact.name} out of the field."))
        if not game.player.inventory.add(artifact):
            location.ground_items.append(artifact)
            game.warn("Too heavy to carry - it's on the ground.")
        if location.anomaly_risk > 0:
            from ..sim.environment import check_anomaly

            hit = check_anomaly(game.player, game.content.balance.survival, engine.rng)
            if hit.anomaly_damage:
                game.say(game.palette.hostile(f"The field snaps at you as you reach in. {hit.anomaly_damage} damage."))
                game.death_cause = f"Reached into an anomaly at {location.name} once too often."
    elif location.artifacts:
        game.say(f"The {detector.name} ticks faster, then loses it. Something is here.")
    else:
        game.say(game.palette.faint(f"The {detector.name} stays quiet."))
    game.advance()


def command_sleep(game: "Game", argument: str) -> None:
    rules = game.content.balance.survival
    location = game.player.location
    if rules.sleep_requires_shelter and not location.shelter:
        raise CommandError("You will not sleep out here. Find a shelter.")
    if game.in_combat():
        raise CommandError("Not with hostiles in the room.")
    minutes = game.content.balance.world.minutes_per_turn
    hours = int(argument) if argument.isdigit() else 6
    hours = max(1, min(hours, 12))
    turns = max(1, hours * 60 // minutes) if minutes > 0 else hours
    game.say(f"You bed down for {hours} hour{'s' if hours != 1 else ''}.")
    slept = 0
    for _ in range(turns):
        health = game.player.health
        game.player.fatigue = max(0.0, game.player.fatigue - rules.sleep_fatigue_recovery)
        game.player.health = min(game.player.max_health, game.player.health + rules.sleep_heal)
        game.advance()
        slept += 1
        if not game.running:
            return
        if game.in_combat() or game.player.health < health or game.engine.storm_phase != "calm":
            game.warn("You wake with a start.")
            break
        if any(call.started == game.engine.turn for call in game.engine.comms.open_distress()):
            game.warn("Your PDA wakes you: somebody is calling for help.")
            break
    game.say(game.palette.friendly(f"You wake {'rested' if slept == turns else 'early'}."))
    game.autosave("rested")


def command_remove(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Take off what?")
    item = game.item_carried(argument)
    player = game.player
    if item in player.belt_items():
        player.belt.remove(item)
        player.refresh_capacity(player.base_capacity)
        game.say(f"You take the {item.name} off your belt.")
    elif item in player.worn_items():
        del player.worn[item.definition.armor.slot]
        game.say(f"You take off the {item.name}.")
    else:
        raise CommandError(f"You are not wearing the {item.name}.")
    game.costs_turn_in_combat()


# --- jobs ------------------------------------------------------------------

def _giver_here(game: "Game", argument: str):
    if argument:
        npc = game.npc_here(argument)
        if not npc.template.jobs:
            raise CommandError(f"{npc.name} has no work for you.")
        return npc
    givers = [npc for npc in game.present() if npc.template.jobs and not game.engine.is_hostile_to_player(npc)]
    if not givers:
        raise CommandError("Nobody here is offering work. 'journal' shows the jobs you have.")
    return givers[0]


def open_jobs(game: "Game", npc) -> None:
    board = game.engine.jobs
    for line in board.turn_in(npc, game.engine):
        game.say(game.palette.friendly(line))
    if game.engine.ending:
        game.won = True
        game.running = False
        return
    game.jobs_giver = npc
    game.show(lambda w, h: game.render.job_board(npc, board.offers(npc, game.engine), board.for_giver(npc), game.engine), "jobs", full=True)


def command_jobs(game: "Game", argument: str) -> None:
    open_jobs(game, _giver_here(game, argument))


def command_accept(game: "Game", argument: str) -> None:
    giver = getattr(game, "jobs_giver", None)
    if giver is None or giver.location is not game.player.location or not giver.alive:
        giver = _giver_here(game, "")
    offers = game.engine.jobs.offers(giver, game.engine)
    if not offers:
        raise CommandError(f"{giver.name} has nothing on offer.")
    if not argument.isdigit() or not 1 <= int(argument) <= len(offers):
        raise CommandError(f"Accept which? 1 to {len(offers)}.")
    job = offers[int(argument) - 1]
    for line in game.engine.jobs.accept(job, game.engine):
        game.say(game.palette.info(line))
    game.say(game.palette.faint(job.text))
    open_jobs(game, giver)


def command_journal(game: "Game", argument: str) -> None:
    game.show(lambda w, h: game.render.journal(game.engine), "journal", full=True)


def command_track(game: "Game", argument: str) -> None:
    board = game.engine.jobs
    choice = argument.strip().lower()
    active = board.active()
    if choice == "off":
        board.tracking = False
        game.say("Job guidance off. 'track' turns it back on.")
        return
    board.tracking = True
    if choice in ("", "on"):
        job = board.tracked_job()
        game.say(f"Tracking: {job.title}." if job else "No open jobs to track.")
        return
    if not choice.isdigit() or not 1 <= int(choice) <= len(active):
        raise CommandError(f"Track which job? 1 to {len(active)}, as listed in 'journal'." if active else "You have no jobs.")
    job = active[int(choice) - 1]
    board.tracked = job.uid
    game.say(f"Tracking: {job.title}. Follow the {game.render.glyphs.objective} on the map and exits.")


def command_abandon(game: "Game", argument: str) -> None:
    active = game.engine.jobs.active()
    if not argument.isdigit() or not 1 <= int(argument) <= len(active):
        raise CommandError(f"Abandon which job? 1 to {len(active)}, as listed in 'journal'." if active else "You have no jobs.")
    job = active[int(argument) - 1]
    if not game.confirm(f"Abandon '{job.title}'? Repeat to confirm."):
        return
    game.engine.jobs.abandon(job)
    game.say(f"You give up on {job.title}.")


def command_hints(game: "Game", argument: str) -> None:
    from .. import settings

    choice = argument.strip().lower()
    if choice not in ("on", "off"):
        state = "on" if settings.get("hints") else "off"
        raise CommandError(f"Hints are {state}. 'hints on' or 'hints off'.")
    settings.put("hints", choice == "on")
    game.say(f"Hints {choice}.")


def command_save(game: "Game", argument: str) -> None:
    from .. import save

    if game.hardcore:
        raise CommandError("Hardcore runs save themselves when you rest or cross a border.")
    slot = argument.strip() or "quicksave"
    try:
        path = save.save_game(game.engine, game.mode, slot)
    except OSError as error:
        raise CommandError(f"Could not save: {error}") from error
    game.say(game.palette.friendly(f"Saved to '{slot}'."))
    game.log_file.info("saved %s", path)


# --- system ----------------------------------------------------------------

def command_help(game: "Game", argument: str) -> None:
    topic = argument.strip().lower()
    if not topic:
        game.show(lambda w, h: game.render.help(game.commands, w), "help", full=True)
        return
    groups = sorted({command.group for command in game.commands})
    group = next((g for g in groups if g.startswith(topic)), None)
    if group is not None:
        members = [command for command in game.commands if command.group == group]
        game.show(lambda w, h: game.render.help(members, w), f"help: {group}", full=True)
        return
    command = game.lookup(topic)
    if command is not None:
        game.show(lambda w, h: game.render.help_command(command), f"help: {command.name}", full=True)
        return
    names = groups + [name for c in game.commands for name in c.names if len(name) > 1]
    close = difflib.get_close_matches(topic, names, n=1, cutoff=0.6)
    hint = f" Did you mean 'help {close[0]}'?" if close else f" Topics: {', '.join(groups)}, or any command."
    raise CommandError(f"No help on '{topic}'.{hint}")


def command_quit(game: "Game", argument: str) -> None:
    if game.hardcore:
        if not game.confirm("Leave for the main menu? Your run is saved. Type 'quit' again to confirm."):
            return
        game.autosave()
    elif not game.confirm("Leave for the main menu? Anything since your last save is lost. Type 'quit' again."):
        return
    game.running = False


def build_commands() -> list["Command"]:
    """The command table. Adding a verb means adding one row here."""
    from .game import Command

    C = Command
    return [
        C(("look", "l"), "[thing]", "Look around, or at something.", command_look, "looking", "target"),
        C(("map", "m"), "", "The map of this area.", command_map, "looking"),
        C(("examine", "x"), "<thing>", "Inspect a person here or an item you carry.", command_examine, "looking", "target"),
        C(("pda", "log"), "[tab] [n]", "Your PDA: radio chatter, log, contacts, calls for help, notes.", command_pda, "looking", details="'pda' shows what people are saying on the radio: deaths, fights, storms, deals, calls for help. Tabs: 'pda log' (raw signals), 'pda contacts' (people you've talked to; you hear them anywhere), 'pda sos' (who's asking for help and what they pay), 'pda notes' (things you've found written down). 'pda quiet' stops new messages appearing in the log; calls for help still do."),
        C(("status", "st"), "", "Your condition and standing.", command_status, "looking"),
        C(("bolt", "b"), "", "Throw a bolt to test for anomalies.", command_bolt, "looking"),

        C(("go", "move", "g"), "<exit>", "Walk to a connected place.", command_move, "moving", "exit"),
        C(("wait", "z"), "[turns]", "Let time pass (stops if trouble comes).", command_wait, "moving"),
        C(("scavenge", "search", "s"), "", "Search this place for supplies.", command_scavenge, "moving", details='Each place holds a limited amount that slowly comes back, and you get a few tries per visit. Searching is also how you dig up a stash for a job.'),
        C(("loot",), "[# or all]", "Strip bodies and pick up what's on the ground.", command_loot, "moving", "corpse", details="'loot 1' strips the first body, 'loot all' takes everything from every body and the ground. When you can't carry it all you take the best first: story items, rounds for your guns, medicine, food, relics, then whatever is worth most per kilo. Cash goes straight into your pocket and anything marked junk is left behind. What's left is listed so 'take' can pick from it."),
        C(("take", "pick"), "[#] [n]", "Pick one thing up from the bodies or the ground here.", command_take, "moving", "ground", details="'take' alone lists what's lying here, numbered; 'take 3' picks up one of them, 'take rounds 20' part of a stack."),
        C(("junk",), "[item]", "Mark a kind of item as junk (or list your junk).", command_junk, "moving", "item", details="Junk is left behind by 'loot', and 'sell junk', 'drop junk' and 'store junk' deal with all of it at once. 'junk' on something already marked unmarks it."),

        C(("fire", "shoot", "f"), "[target]", "Shoot somebody here.", command_fire, "fighting", "npc", details="'fire' alone shoots the only hostile here; otherwise 'fire 2' or a name. Shots can miss: 'cover' and 'aim' first improve your odds. Shooting someone who isn't hostile asks first and turns their faction against you."),
        C(("aim", "a"), "", "Spend a turn aiming; your next shot is likelier to hit.", command_aim, "fighting"),
        C(("cover", "c"), "", "Take cover; harder to hit until you move.", command_cover, "fighting"),
        C(("throw",), "[item]", "Throw a grenade into the room.", command_throw, "fighting", "item"),
        C(("reload", "r"), "", "Reload your weapon.", command_reload, "fighting"),

        C(("inventory", "inv", "i"), "", "What you are carrying.", command_inventory, "gear", details="Everything you carry, numbered, with what is in your hand, what you wear and what is on your belt. Use the numbers with use, equip, wear, remove, drop, sell and examine: 'use 5', 'x 3'."),
        C(("use", "u"), "<item>", "Use a carried item.", command_use, "gear", "item", details="Eat, drink, bandage or inject. 'x <item>' shows exactly what it does. Field dressings and trauma kits stop bleeding."),
        C(("equip", "wield"), "[item]", "Hold a weapon, or the best one.", command_equip, "gear", "item", details="You hold one weapon at a time; 'equip' alone picks the best one you carry. 'x <weapon>' shows its damage, magazine and accuracy. Free unless enemies are present."),
        C(("wear",), "[item]", "Put on armour (or the best you have), or belt an artifact.", command_wear, "gear", "item", details="You wear one piece per slot (head, body...), and the layers combine. 'wear' alone puts on the best piece you carry for every slot. Wearing a relic clips it to your belt, where it works every turn; the belt has limited slots. Free unless enemies are present."),
        C(("drop",), "<item> [n]", "Leave something on the ground.", command_drop, "gear", "item", details="'drop junk' leaves everything you've marked as junk."),
        C(("remove", "unequip"), "<item>", "Take off armour or a belted artifact.", command_remove, "gear", "item"),
        C(("scan",), "", "Sweep for artifacts with a detector.", command_scan, "gear"),
        C(("sleep", "rest"), "[hours]", "Sleep in a shelter to recover.", command_sleep, "moving", details='Only in a shelter, and not with enemies around. Default 6 hours, at most 12. Recovers fatigue and some health. You wake early if attacked or if a storm starts.'),

        C(("talk", "t"), "[person]", "Speak to somebody here.", command_talk, "people", "npc"),
        C(("trade",), "", "Deal with a trader here.", command_trade, "people"),
        C(("buy",), "<item> [n]", "Buy from the trader.", command_buy, "people", "stock"),
        C(("sell",), "<item|junk> [n]", "Sell to the trader.", command_sell, "people", "item", details="'sell 3' sells item 3 from your side of the trade screen, 'sell rounds 30' part of a stack, 'sell junk' everything you've marked as junk. Traders pay more for what they want and less (or nothing) for what they don't; the trade screen says which."),
        C(("leave",), "", "Stop trading.", command_leave, "people"),
        C(("stash",), "", "Open your stash box (at camps and safe houses).", command_stash, "people", details="Places marked STASH (camps, safe houses) have a box only you use. 'store' puts things in, 'retrieve' takes them out; neither takes a turn. Each place has its own box, and the stash screen lists what you keep elsewhere."),
        C(("store", "deposit"), "<item|junk|all> [n]", "Put something in your stash here.", command_store, "people", "item"),
        C(("retrieve", "withdraw"), "<#|all> [n]", "Take something out of your stash here.", command_retrieve, "people"),
        C(("jobs", "work"), "[person]", "See what work somebody here offers.", command_jobs, "jobs", "npc", details="Shows a job board of up to three offers, which changes over time; 'accept 2' takes one. Come back and type 'jobs' again to be paid for finished work. Story jobs are yellow."),
        C(("accept",), "<#>", "Take a job from the board.", command_accept, "jobs", details="Use the numbers on the job board you just opened with 'jobs'."),
        C(("journal", "j"), "", "Your jobs, rank and renown.", command_journal, "jobs"),
        C(("track",), "[#|off]", "Point the map at a job (as numbered in 'journal').", command_track, "jobs",
          details="The map, the exits list and the header mark the way to the tracked job with a diamond: "
                  "the place itself, or the border that leads toward it. A new story job is tracked "
                  "automatically. 'track off' hides the guidance; 'track' alone shows what is tracked."),
        C(("abandon",), "<#>", "Give up on a job.", command_abandon, "jobs"),

        C(("help", "?", "h"), "[topic]", "This list; 'help gear' or 'help wear' for more.", command_help, "system", "command"),
        C(("save",), "[slot]", "Save the game (standard mode).", command_save, "system", details="'save' writes the 'quicksave' slot; 'save name' writes a named one. Hardcore games can't be saved by hand: they save themselves when you sleep, cross into a new region or quit. Manage saves from the title menu."),
        C(("hints",), "on|off", "Turn the one-time tips on or off.", command_hints, "system"),
        C(("quit", "exit", "q"), "", "Back to the title menu.", command_quit, "system"),
    ]
