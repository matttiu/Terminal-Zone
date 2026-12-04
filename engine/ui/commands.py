"""Player commands.

Each takes ``(game, argument)``. Commands that change the world end with exactly
one :meth:`Game.advance`, so the player always sees the settled result. Adding a
verb means writing one function and adding one row to :func:`build_commands`.
"""
from __future__ import annotations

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
    game.show(lambda w, h: game.render.status(game.player, game.engine), "status")


def command_inventory(game: "Game", argument: str) -> None:
    game.show(lambda w, h: game.render.inventory(game.player), "inventory")


def command_pda(game: "Game", argument: str) -> None:
    lines = int(argument) if argument.isdigit() else game.content.balance.pda.default_lines
    events = game.engine.player_feed(lines)
    game.show(lambda w, h: game.render.pda(events, game.player), "pda")


def command_examine(game: "Game", argument: str) -> None:
    if not argument:
        raise CommandError("Examine what? A person here, or something you carry.")
    if game.present():
        try:
            npc = game.npc_here(argument)
        except CommandError:
            npc = None
        if npc is not None and not argument.isdigit():
            game.show(lambda w, h: game.render.examine_npc(npc, game.engine), "examine")
            return
    try:
        item = game.item_carried(argument)
    except CommandError:
        npc = game.npc_here(argument)  # Raises the clearest error if nobody matches either.
        game.show(lambda w, h: game.render.examine_npc(npc, game.engine), "examine")
        return
    game.show(lambda w, h: game.render.examine_item(item), "examine")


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
    enter_location(game, destination, crossing)
    game.advance()
    if game.running:
        game.show(game.location_view, "here")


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

    if not location.has_resources:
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
        if not item.definition.is_armor:
            raise CommandError(f"{item.name} is not something you can wear.")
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


def command_fire(game: "Game", argument: str) -> None:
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
    game.show(lambda w, h: game.render.trade(trader, game.player, w), "trade")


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
    price = economy.buy_price(item.definition.value) * quantity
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


# --- system ----------------------------------------------------------------

def command_help(game: "Game", argument: str) -> None:
    game.show(lambda w, h: game.render.help(game.commands), "help")


def command_quit(game: "Game", argument: str) -> None:
    if not game.confirm("Leave the Zone? Type 'quit' again to confirm."):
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
        C(("scavenge", "search", "s"), "", "Search this place for supplies.", command_scavenge, "moving"),
        C(("loot",), "[# or all]", "Strip bodies and pick up what's on the ground.", command_loot, "moving", "corpse"),

        C(("fire", "shoot", "f"), "[target]", "Shoot somebody here.", command_fire, "fighting", "npc"),
        C(("reload", "r"), "", "Reload your weapon.", command_reload, "fighting"),

        C(("inventory", "inv", "i"), "", "What you are carrying.", command_inventory, "gear"),
        C(("use", "u"), "<item>", "Use a carried item.", command_use, "gear", "item"),
        C(("equip", "wield"), "[item]", "Hold a weapon, or the best one.", command_equip, "gear", "item"),
        C(("wear",), "[item]", "Put on armour, or the best you have.", command_wear, "gear", "item"),
        C(("drop",), "<item> [n]", "Leave something on the ground.", command_drop, "gear", "item"),

        C(("talk", "t"), "[person]", "Speak to somebody here.", command_talk, "people", "npc"),
        C(("trade",), "", "Deal with a trader here.", command_trade, "people"),
        C(("buy",), "<item> [n]", "Buy from the trader.", command_buy, "people", "stock"),
        C(("sell",), "<item> [n]", "Sell to the trader.", command_sell, "people", "item"),
        C(("leave",), "", "Stop trading.", command_leave, "people"),

        C(("help", "?", "h"), "", "This list.", command_help, "system"),
        C(("quit", "exit", "q"), "", "Leave the Zone.", command_quit, "system"),
    ]
