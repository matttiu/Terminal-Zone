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


def command_pda(game: "Game", argument: str) -> None:
    lines = int(argument) if argument.isdigit() else game.content.balance.pda.default_lines
    events = game.engine.player_feed(lines)
    game.show(lambda w, h: game.render.pda(events, game.player), "pda", full=True)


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
    enter_location(game, destination, crossing)
    for npc in game.engine.pursue_player(origin, destination):
        game.say(game.palette.hostile(f"{npc.display_name} comes after you!"))
    game.advance()
    if game.running:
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
        game.advance()
        if not game.running or game.player.health < health or game.in_combat():
            if turns > 1 and game.running:
                game.warn("Something interrupts your wait.")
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
    if stash is not None:
        names = ", ".join(item.label() for item in stash) or "nothing - somebody beat you to it"
        game.say(game.palette.friendly(f"You find the stash: {names}."))
    elif not location.has_resources:
        game.say(game.palette.faint("Picked clean. Nothing left worth carrying."))
    else:
        found = game.engine.scavenge_node(game.player, location)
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

    taken, left = [], []
    for corpse in selected:
        for item in list(corpse.items):
            if game.player.inventory.add(item):
                corpse.items.remove(item)
                taken.append(item.label())
            else:
                left.append(item.label())
        if corpse.is_empty and corpse in corpses:
            corpses.remove(corpse)
    if take_ground:
        for item in list(ground):
            if game.player.inventory.add(item):
                ground.remove(item)
                taken.append(item.label())
            else:
                left.append(item.label())

    if taken:
        game.say(game.palette.friendly("You take: " + ", ".join(taken)))
    if left:
        game.warn("Too heavy to carry: " + ", ".join(sorted(set(left))))
    if not taken and not left:
        game.say(game.palette.faint("Nothing worth taking."))
    game.advance()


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
    game.show(lambda w, h: game.render.trade(trader, game.player, w, game.engine.buy_price), "trade")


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

    unit_price = economy.sell_price(item.definition.value)
    quantity = min(wanted, item.count) if item.definition.stackable else 1

    # The trader's purse is finite. Sell them what they can actually pay for.
    if unit_price > 0:
        affordable = trader.money // unit_price
        if affordable <= 0:
            raise CommandError(f"{trader.name} is out of cash. Come back after the next convoy.")
        quantity = min(quantity, affordable)

    profile = trader.template.trade
    if profile is not None and len(trader.stock) >= profile.max_stock:
        if not any(existing.id == item.id and existing.definition.stackable for existing in trader.stock):
            raise CommandError(f"{trader.name}'s shelves are full.")

    if item.definition.stackable:
        sold = item.split(quantity)
        if item.count <= 0:
            player.inventory.remove(item)
    else:
        sold = item
        player.inventory.remove(item)
        if player.equipped_weapon is item:
            player.equip_best_weapon()

    price = unit_price * sold.count
    player.money += price
    trader.money = max(0, trader.money - price)
    for existing in trader.stock:
        if existing.merge(sold):
            break
    else:
        trader.stock.append(sold)
    game.say(game.palette.friendly(f"You sell {sold.label()} for {price} {economy.currency_name}."))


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
        C(("pda", "log"), "[n]", "Signals your PDA has picked up.", command_pda, "looking"),
        C(("status", "st"), "", "Your condition and standing.", command_status, "looking"),
        C(("bolt", "b"), "", "Throw a bolt to test for anomalies.", command_bolt, "looking"),

        C(("go", "move", "g"), "<exit>", "Walk to a connected place.", command_move, "moving", "exit"),
        C(("wait", "z"), "[turns]", "Let time pass (stops if trouble comes).", command_wait, "moving"),
        C(("scavenge", "search", "s"), "", "Search this place for supplies.", command_scavenge, "moving", details='Each place holds a limited amount that slowly comes back, and you get a few tries per visit. Searching is also how you dig up a stash for a job.'),
        C(("loot",), "[# or all]", "Strip bodies and pick up what's on the ground.", command_loot, "moving", "corpse", details="'loot 1' strips the first body, 'loot all' takes everything from every body and the ground, as far as your carry limit allows."),

        C(("fire", "shoot", "f"), "[target]", "Shoot somebody here.", command_fire, "fighting", "npc", details="'fire' alone shoots the only hostile here; otherwise 'fire 2' or a name. Shots can miss: 'cover' and 'aim' first improve your odds. Shooting someone who isn't hostile asks first and turns their faction against you."),
        C(("aim", "a"), "", "Spend a turn aiming; your next shot is likelier to hit.", command_aim, "fighting"),
        C(("cover", "c"), "", "Take cover; harder to hit until you move.", command_cover, "fighting"),
        C(("throw",), "[item]", "Throw a grenade into the room.", command_throw, "fighting", "item"),
        C(("reload", "r"), "", "Reload your weapon.", command_reload, "fighting"),

        C(("inventory", "inv", "i"), "", "What you are carrying.", command_inventory, "gear", details="Everything you carry, numbered, with what is in your hand, what you wear and what is on your belt. Use the numbers with use, equip, wear, remove, drop, sell and examine: 'use 5', 'x 3'."),
        C(("use", "u"), "<item>", "Use a carried item.", command_use, "gear", "item", details="Eat, drink, bandage or inject. 'x <item>' shows exactly what it does. Field dressings and trauma kits stop bleeding."),
        C(("equip", "wield"), "[item]", "Hold a weapon, or the best one.", command_equip, "gear", "item", details="You hold one weapon at a time; 'equip' alone picks the best one you carry. 'x <weapon>' shows its damage, magazine and accuracy. Free unless enemies are present."),
        C(("wear",), "[item]", "Put on armour (or the best you have), or belt an artifact.", command_wear, "gear", "item", details="You wear one piece per slot (head, body...), and the layers combine. 'wear' alone puts on the best piece you carry for every slot. Wearing a relic clips it to your belt, where it works every turn; the belt has limited slots. Free unless enemies are present."),
        C(("drop",), "<item> [n]", "Leave something on the ground.", command_drop, "gear", "item"),
        C(("remove", "unequip"), "<item>", "Take off armour or a belted artifact.", command_remove, "gear", "item"),
        C(("scan",), "", "Sweep for artifacts with a detector.", command_scan, "gear"),
        C(("sleep", "rest"), "[hours]", "Sleep in a shelter to recover.", command_sleep, "moving", details='Only in a shelter, and not with enemies around. Default 6 hours, at most 12. Recovers fatigue and some health. You wake early if attacked or if a storm starts.'),

        C(("talk", "t"), "[person]", "Speak to somebody here.", command_talk, "people", "npc"),
        C(("trade",), "", "Deal with a trader here.", command_trade, "people"),
        C(("buy",), "<item> [n]", "Buy from the trader.", command_buy, "people", "stock"),
        C(("sell",), "<item> [n]", "Sell to the trader.", command_sell, "people", "item"),
        C(("leave",), "", "Stop trading.", command_leave, "people"),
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
