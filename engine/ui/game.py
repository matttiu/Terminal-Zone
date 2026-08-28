"""The game: player commands, the REPL, and the turn contract.

Every command that changes the world calls :meth:`Game.advance`, which ticks the
simulation once and then redraws. Nothing reads world state mid-tick, so what
the player sees is always the settled result of their action.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from ..content.registry import Content
from ..errors import CommandError
from ..log import get as get_log
from ..model.world import Location
from ..sim.actors import Npc
from ..sim.engine import SimulationEngine, TickReport
from ..sim.environment import probe_anomaly
from .conversation import Conversation
from .render import Palette, Renderer


def _squash(text: str) -> str:
    """Normalise a name for loose player-typed matching."""
    return "".join(c for c in text.lower() if c.isalnum())


@dataclass(frozen=True)
class Command:
    """One player verb, its aliases, and how to run it."""

    names: tuple[str, ...]
    argument: str
    help: str
    handler: Callable[["Game", str], None]

    @property
    def name(self) -> str:
        return self.names[0]

    @property
    def usage(self) -> str:
        return f"{self.name} {self.argument}".strip()


class Game:
    """Binds a loaded world to a terminal session."""

    def __init__(self, content: Content, seed: int | None = None) -> None:
        self.content = content
        self.log = get_log()
        self.engine = SimulationEngine(content, seed=seed)
        self.player = self.engine.start()
        self.palette = Palette(content)
        self.render = Renderer(content, self.palette)

        self.conversation: Conversation | None = None
        self.pending_passage: Location | None = None
        self.pending_crossing = False
        self.trading_with: Npc | None = None
        self.running = True

        self.commands: list[Command] = _build_commands()
        self._lookup = {name: command for command in self.commands for name in command.names}

    # --- output ---
    def say(self, *lines: str) -> None:
        for line in lines:
            print(line)

    def show(self, lines: list[str]) -> None:
        for line in lines:
            print(line)

    def warn(self, message: str) -> None:
        print(self.palette.warning(message))

    # --- turn contract ---
    def advance(self) -> TickReport:
        """Tick the world once and report what the player notices."""
        report = self.engine.tick()
        self._narrate(report)
        if report.player_died:
            self._game_over()
        return report

    def _narrate(self, report: TickReport) -> None:
        palette = self.palette
        environment = report.player_environment
        if environment is not None:
            if environment.anomaly_avoided:
                self.say(palette.info("Your bolt clatters. Something snaps shut where it landed."))
            elif environment.anomaly_damage:
                self.say(palette.hostile(
                    f"An anomaly catches you for {environment.anomaly_damage}."
                ))
            if environment.radiation_damage:
                self.say(palette.hostile(
                    f"Your detector screams. {environment.radiation_damage} damage from radiation."
                ))
            elif environment.rads_gained:
                self.say(palette.warning(f"Detector clicking. +{environment.rads_gained:.1f} rads."))
            if environment.sickness_damage:
                self.say(palette.hostile("Radiation sickness is eating you from the inside."))

        for attack in report.attacks_on_player:
            self.say(palette.hostile(attack.describe(attack.attacker.display_name, "you")))
        for name in report.arrivals:
            self.say(palette.warning(f"{name} arrives."))

    def _game_over(self) -> None:
        self.say("")
        self.say(self.palette.hostile("You die in the Zone. Somebody will loot you by morning."))
        self.say(self.palette.faint(
            f"Survived {self.player.turns_survived} turns. Kills: {self.player.kills}."
        ))
        self.running = False

    # --- lookups ---
    def npc_here(self, query: str) -> Npc:
        """Find a named NPC on the player's node, or explain why not."""
        present = self.engine.npcs_at(self.player.location)
        if not present:
            raise CommandError("There is nobody here.")
        for npc in present:
            if npc.matches(query):
                return npc
        names = ", ".join(npc.name for npc in present)
        raise CommandError(f"No '{query}' here. Present: {names}")

    def trader_here(self) -> Npc:
        traders = self.engine.traders_at(self.player.location)
        if not traders:
            raise CommandError("There is no trader here.")
        return traders[0]

    def resolve_move(self, query: str) -> tuple[Location | None, bool]:
        """Match a move target against neighbours, then across the border.

        Matching ignores case, spaces, underscores and apostrophes, so
        "fleamarket", "flea market" and "flea_market" all reach the same node.

        Returns the destination and whether taking it crosses into another map.
        """
        query = _squash(query)
        if not query:
            raise CommandError("Move where?")
        location = self.player.location

        for neighbor in location.neighbor_list():
            if _squash(neighbor.id) == query or _squash(neighbor.name) == query:
                return neighbor, False

        if location.is_gateway:
            destination = self.content.resolve_transition(location)
            if destination is not None:
                zone = self.content.zone(destination.map_id)
                targets = {zone.id, _squash(zone.name), _squash(destination.id), _squash(destination.name)}
                if query in targets:
                    return destination, True

        matches = [
            neighbor for neighbor in location.neighbor_list()
            if query in _squash(neighbor.name) or query in _squash(neighbor.id)
        ]
        if len(matches) == 1:
            return matches[0], False
        if len(matches) > 1:
            names = ", ".join(match.name for match in matches)
            raise CommandError(f"'{query}' is ambiguous: {names}")

        exits = ", ".join(neighbor.name for neighbor in location.neighbor_list()) or "nowhere"
        raise CommandError(f"You cannot get to '{query}' from here. Exits: {exits}")

    # --- conversation ---
    def open_conversation(
        self,
        npc: Npc,
        passage_target: Location | None = None,
        passage_crossing: bool = False,
    ) -> None:
        """Start a dialogue, choosing the tree from the NPC then its faction.

        ``passage_target`` is the node the player was trying to reach when this
        NPC stopped them; buying passage resumes that move.
        """
        dialogue = self.content.dialogue.resolve(npc.dialogue_id, npc.faction)
        if dialogue is None:
            self.say(f"{npc.display_name} has nothing to say to you.")
            return

        conversation = Conversation(npc, dialogue, self.engine.rng, self.engine, self.player)
        self.show(conversation.prompt())
        if conversation.is_interactive:
            self.conversation = conversation
            self.pending_passage = passage_target
            self.pending_crossing = passage_crossing
        else:
            self.conversation = None
            self.pending_passage = None
            self.advance()

    def _handle_conversation_input(self, raw: str) -> None:
        conversation = self.conversation
        outcome = conversation.choose(raw, self.player, self.content.balance.economy)
        if outcome is None:
            self.warn("Answer with one of the numbers, or 0 to say nothing.")
            return

        self.show(outcome.lines)

        # Some options (asking for news) leave the conversation running so the
        # player can keep talking without re-issuing 'talk'.
        if not outcome.finished:
            self.show(conversation.prompt_options())
            return

        target = self.pending_passage
        crossing = self.pending_crossing
        self.conversation = None
        self.pending_passage = None
        self.pending_crossing = False

        if outcome.open_trade:
            self.trading_with = conversation.npc
            self.show(self.render.trade_stock(conversation.npc, self.player))
            self.say(self.palette.faint(
                "Use 'buy <item>' and 'sell <item>'. 'leave' to stop."
            ))
            return
        if outcome.start_fight:
            command_fire(self, conversation.npc.name)
            return

        if outcome.granted_passage and target is not None:
            self.player.grant_passage(target)
            self.say(self.palette.friendly(f"The way to {target.name} is open."))
            # Finish the move they paid for, in the same turn.
            perform_move(self, target, crossing)
            return

        self.advance()
        if self.running:
            self.show(self.render.hud(self.player, self.engine))

    # --- REPL ---
    def execute(self, raw: str) -> None:
        """Run one line of player input."""
        raw = raw.strip()
        if not raw:
            return
        if self.conversation is not None:
            self._handle_conversation_input(raw)
            return

        verb, _, argument = raw.partition(" ")
        command = self._lookup.get(verb.lower())
        if command is None:
            self.warn(f"Unknown command '{verb}'. Type 'help'.")
            return
        try:
            command.handler(self, argument.strip())
        except CommandError as error:
            self.warn(str(error))

    def repl(self) -> None:
        """Read commands until the player quits or dies."""
        self.say(self.palette.info("=== TERMINAL ZONE ==="))
        self.say(self.palette.faint(f"Content: {self.content.describe()}"))
        for warning in self.content.warnings:
            self.say(self.palette.warning(f"content warning: {warning}"))
        self.say(self.palette.faint("Type 'help' for commands."))
        self.say("")
        self.show(self.render.look(self.player, self.engine))
        self.show(self.render.hud(self.player, self.engine))

        while self.running:
            try:
                raw = input(f"\n{self.palette.info('>')} ")
            except (EOFError, KeyboardInterrupt):
                self.say("")
                break
            self.execute(raw)
            sys.stdout.flush()
        self.say(self.palette.faint("The Zone keeps turning without you."))


# --- command implementations -------------------------------------------------
# Each takes (game, argument). Commands that change the world call game.advance()
# exactly once, at the end, so the player sees the settled result.

def command_look(game: Game, argument: str) -> None:
    game.show(game.render.look(game.player, game.engine))


def command_map(game: Game, argument: str) -> None:
    game.show(game.render.local_map(game.engine.zone, game.player))


def command_status(game: Game, argument: str) -> None:
    game.show(game.render.status(game.player, game.engine))


def command_inventory(game: Game, argument: str) -> None:
    game.show(game.render.inventory(game.player))


def perform_move(game: Game, destination: Location, crossing: bool) -> None:
    """Walk the player to a node and settle the turn.

    Kept separate from :func:`command_move` so that paying a toll can finish the
    move the player was already making, rather than leaving them standing in the
    open having spent the money for nothing.
    """
    game.player.location = destination
    game.player.scavenge_attempts.clear()
    game.trading_with = None

    if crossing:
        zone = game.content.zone(destination.map_id)
        game.say(game.palette.info(f"You cross into {zone.name}."))
    else:
        game.say(f"You move to {destination.name}.")

    game.advance()
    if game.running:
        game.show(game.render.look(game.player, game.engine))
        game.show(game.render.hud(game.player, game.engine))


def command_move(game: Game, argument: str) -> None:
    destination, crossing = game.resolve_move(argument)
    if destination is None:
        raise CommandError("Move where?")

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


def command_scavenge(game: Game, argument: str) -> None:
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
            game.warn("You find something, but you cannot carry any more.")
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
    if game.running:
        game.show(game.render.hud(game.player, game.engine))


def command_use(game: Game, argument: str) -> None:
    from ..model.items import apply_effects

    if not argument:
        raise CommandError("Use what?")
    item = game.player.inventory.search(argument)
    if item is None:
        raise CommandError(f"You are not carrying a '{argument}'.")
    if not item.definition.is_usable:
        raise CommandError(f"{item.name} is not something you can use.")

    messages = apply_effects(item, game.player, game.content.balance.survival)
    if item.definition.consume_on_use:
        if item.definition.stackable and item.count > 1:
            item.count -= 1
        else:
            game.player.inventory.remove(item)
    game.say(game.palette.friendly(f"{item.name}: " + ", ".join(messages)))
    game.advance()
    if game.running:
        game.show(game.render.hud(game.player, game.engine))


def command_equip(game: Game, argument: str) -> None:
    if not argument:
        weapon = game.player.equip_best_weapon()
        if weapon is None:
            raise CommandError("You have no weapon to hold.")
        game.say(f"You ready the {weapon.name}.")
        return
    item = game.player.inventory.search(argument)
    if item is None:
        raise CommandError(f"You are not carrying a '{argument}'.")
    if not item.definition.is_weapon:
        raise CommandError(f"{item.name} is not a weapon.")
    game.player.equipped_weapon = item
    game.say(f"You ready the {item.label()}.")


def command_reload(game: Game, argument: str) -> None:
    from ..sim.combat import reload_weapon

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


def command_talk(game: Game, argument: str) -> None:
    if not argument:
        raise CommandError("Talk to whom?")
    npc = game.npc_here(argument)
    game.open_conversation(npc)


def command_fire(game: Game, argument: str) -> None:
    if not argument:
        raise CommandError("Fire at whom?")
    target = game.npc_here(argument)
    weapon = game.player.ensure_weapon()
    if weapon is not None and weapon.loaded <= 0:
        from ..sim.combat import reload_weapon

        if not reload_weapon(game.player, weapon):
            raise CommandError(f"The {weapon.name} is empty and you have nothing to feed it.")

    result = game.engine.player_attacks(target)
    if result.dry:
        game.warn("You swing wildly - no ammunition.")
    game.say(game.palette.hostile(
        result.describe("You", target.display_name, second_person=True)
    ))
    if result.killed:
        game.say(game.palette.warning(f"{target.display_name} drops."))
    else:
        game.say(game.palette.faint(f"{target.display_name}: {target.health} HP left."))

    game.advance()
    if game.running:
        game.show(game.render.hud(game.player, game.engine))


def command_loot(game: Game, argument: str) -> None:
    corpses = game.player.location.corpses
    ground = game.player.location.ground_items
    if not corpses and not ground:
        raise CommandError("There is nothing here to loot.")

    # `loot` takes the lot; `loot 2` or `loot pavel` takes one body. Naming a
    # corpse that is not here is an error, not a silent grab of everything.
    selected = corpses
    if argument:
        if argument.isdigit():
            index = int(argument)
            if not 1 <= index <= len(corpses):
                raise CommandError(
                    f"There are {len(corpses)} corpses here. Use 'loot 1' to 'loot {len(corpses)}'."
                )
            selected = [corpses[index - 1]]
        else:
            query = _squash(argument)
            named = [c for c in corpses if query in _squash(c.name)]
            if not named:
                here = ", ".join(c.name for c in corpses) or "nothing"
                raise CommandError(f"No corpse matching '{argument}'. Here: {here}")
            selected = named

    taken, left = [], []
    for corpse in list(selected):
        for item in list(corpse.items):
            if game.player.inventory.add(item):
                corpse.items.remove(item)
                taken.append(item.label())
            else:
                left.append(item.label())
        if corpse.is_empty:
            corpses.remove(corpse)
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
    if game.running:
        game.show(game.render.hud(game.player, game.engine))


def command_trade(game: Game, argument: str) -> None:
    trader = game.trader_here()
    game.trading_with = trader
    game.show(game.render.trade_stock(trader, game.player))


def _split_quantity(argument: str) -> tuple[str, int]:
    """Read a trailing count, so 'buy bullets 20' moves a stack at once."""
    parts = argument.rsplit(" ", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0].strip(), max(1, int(parts[1]))
    return argument.strip(), 1


def command_buy(game: Game, argument: str) -> None:
    if not argument:
        raise CommandError("Buy what?")
    trader = game.trader_here()
    economy = game.content.balance.economy
    query, wanted = _split_quantity(argument)
    query = query.lower()

    for item in trader.stock:
        if item.id != query and query not in item.name.lower():
            continue

        quantity = min(wanted, item.count) if item.definition.stackable else 1
        price = economy.buy_price(item.definition.value) * quantity
        if game.player.money < price:
            raise CommandError(
                f"That costs {price} {economy.currency_name}; you have {game.player.money}."
            )

        purchase = item.split(quantity) if item.definition.stackable else item
        if not game.player.inventory.add(purchase):
            if item.definition.stackable:
                item.merge(purchase)
            raise CommandError("You cannot carry that.")

        game.player.money -= price
        trader.money += price
        if not item.definition.stackable or item.count <= 0:
            trader.stock.remove(item)
        game.say(game.palette.friendly(
            f"You buy {purchase.label()} for {price} {economy.currency_name}."
        ))
        return
    raise CommandError(f"{trader.name} has no '{argument}'.")


def command_sell(game: Game, argument: str) -> None:
    if not argument:
        raise CommandError("Sell what?")
    trader = game.trader_here()
    economy = game.content.balance.economy
    query, wanted = _split_quantity(argument)
    item = game.player.inventory.search(query)
    if item is None:
        raise CommandError(f"You are not carrying a '{query}'.")
    if item is game.player.equipped_weapon and len(game.player.inventory.weapons()) == 1:
        raise CommandError("You will not sell your only weapon. Equip something else first.")

    unit_price = economy.sell_price(item.definition.value)
    quantity = min(wanted, item.count) if item.definition.stackable else 1

    # The trader's purse is finite. Sell them what they can actually pay for.
    if unit_price > 0:
        affordable = trader.money // unit_price
        if affordable <= 0:
            raise CommandError(
                f"{trader.name} is out of cash. Come back after the next convoy."
            )
        quantity = min(quantity, affordable)

    profile = trader.template.trade
    if profile is not None and len(trader.stock) >= profile.max_stock:
        if not any(existing.id == item.id and existing.definition.stackable for existing in trader.stock):
            raise CommandError(f"{trader.name}'s shelves are full. He is not taking more.")

    if item.definition.stackable:
        sold = item.split(quantity)
        if item.count <= 0:
            game.player.inventory.remove(item)
    else:
        sold = item
        game.player.inventory.remove(item)

    price = unit_price * sold.count
    game.player.money += price
    trader.money = max(0, trader.money - price)
    for existing in trader.stock:
        if existing.merge(sold):
            break
    else:
        trader.stock.append(sold)
    game.say(game.palette.friendly(
        f"You sell {sold.label()} for {price} {economy.currency_name}."
    ))


def command_pda(game: Game, argument: str) -> None:
    lines = int(argument) if argument.isdigit() else game.content.balance.pda.default_lines
    events = game.engine.pda.recent(lines, map_id=game.player.map_id)
    game.show(game.render.pda(events, game.player))


def command_bolt(game: Game, argument: str) -> None:
    """Throw a bolt to read the ground ahead without stepping on it."""
    location = game.player.location
    if probe_anomaly(location, game.content.balance.survival, game.engine.rng):
        game.say(game.palette.hostile(
            "The bolt vanishes with a crack. Anomalies here - move carefully."
        ))
    else:
        game.say(game.palette.friendly("The bolt lands and lies still. Ground looks clean."))


def command_wait(game: Game, argument: str) -> None:
    game.say(game.palette.faint("You wait, and listen."))
    game.advance()
    if game.running:
        game.show(game.render.hud(game.player, game.engine))


def command_leave(game: Game, argument: str) -> None:
    if game.trading_with is None:
        raise CommandError("You are not trading.")
    game.say(f"You step away from {game.trading_with.name}.")
    game.trading_with = None


def command_help(game: Game, argument: str) -> None:
    game.say(game.palette.info("Commands:"))
    width = max(len(command.usage) for command in game.commands)
    for command in game.commands:
        aliases = f" ({', '.join(command.names[1:])})" if len(command.names) > 1 else ""
        game.say(f"  {command.usage:<{width}}  {command.help}{game.palette.faint(aliases)}")


def command_quit(game: Game, argument: str) -> None:
    game.running = False


def _build_commands() -> list[Command]:
    """The command table. Adding a verb means adding one row here."""
    return [
        Command(("look", "l"), "", "Describe where you are standing.", command_look),
        Command(("move", "go", "m"), "<place>", "Walk to a connected location.", command_move),
        Command(("map",), "", "Show nearby locations and who holds them.", command_map),
        Command(("scavenge", "search"), "", "Search this location for supplies.", command_scavenge),
        Command(("status", "st"), "", "Your condition and faction standing.", command_status),
        Command(("inventory", "inv", "i"), "", "List what you are carrying.", command_inventory),
        Command(("use",), "<item>", "Use a carried item.", command_use),
        Command(("equip", "wield"), "[item]", "Ready a weapon, or the best one.", command_equip),
        Command(("reload",), "", "Reload your weapon from carried ammunition.", command_reload),
        Command(("talk", "t"), "<person>", "Speak to somebody here.", command_talk),
        Command(("fire", "shoot", "f"), "<target>", "Shoot somebody here.", command_fire),
        Command(("loot",), "[who]", "Take from corpses here; name or number one.", command_loot),
        Command(("trade",), "", "See what a trader here offers.", command_trade),
        Command(("buy",), "<item> [n]", "Buy from a trader here.", command_buy),
        Command(("sell",), "<item> [n]", "Sell to a trader here.", command_sell),
        Command(("leave",), "", "Stop trading.", command_leave),
        Command(("pda", "log"), "[n]", "Read recent signals from this area.", command_pda),
        Command(("bolt",), "", "Throw a bolt to test for anomalies.", command_bolt),
        Command(("wait", "z"), "", "Let a turn pass.", command_wait),
        Command(("help", "?"), "", "Show this list.", command_help),
        Command(("quit", "exit", "q"), "", "Leave the Zone.", command_quit),
    ]
