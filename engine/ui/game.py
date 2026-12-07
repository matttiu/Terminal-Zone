"""The game: player state on top of the simulation, and the turn contract.

Every command that changes the world calls :meth:`Game.advance`, which ticks the
simulation once. Nothing reads world state mid-tick, so what the player sees is
always the settled result of their action.

The game never prints. It logs messages (:meth:`say`), asks for a screen to be
shown (:meth:`show`) and tells its front end when a turn has passed. That is what
lets the same game run full-screen, scrolling, or headless under test.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Callable

from rich.console import RenderableType
from rich.text import Text

from ..content.registry import Content
from ..errors import CommandError
from ..log import get as get_log
from ..model.items import Item
from ..model.world import Location
from ..sim import pda
from ..sim.actors import Npc
from ..sim.engine import SimulationEngine, TickReport
from .conversation import Conversation
from .frontend import Frontend, RecordingFrontend
from .render import Renderer
from .style import Palette, join

ViewFn = Callable[[int, int], RenderableType]


def squash(text: str) -> str:
    """Normalise a name for loose player-typed matching."""
    return "".join(c for c in text.lower() if c.isalnum())


@dataclass(frozen=True)
class Command:
    """One player verb, its aliases, and how to run it."""

    names: tuple[str, ...]
    argument: str
    help: str
    handler: Callable[["Game", str], None]
    group: str = "general"
    # What tab completion offers after the verb: exit, npc, item, target, stock, corpse.
    completes: str = ""
    # A longer explanation, shown by 'help <command>'.
    details: str = ""

    @property
    def name(self) -> str:
        return self.names[0]

    @property
    def usage(self) -> str:
        return f"{self.name} {self.argument}".strip()


class Game:
    """Binds a loaded world to a player session."""

    def __init__(
        self,
        content: Content,
        seed: int | None = None,
        frontend: Frontend | None = None,
        engine: SimulationEngine | None = None,
        mode: str = "standard",
        difficulty: str | None = None,
    ) -> None:
        self.content = content
        self.log_file = get_log()
        self.frontend = frontend or RecordingFrontend()
        if engine is None:
            engine = SimulationEngine(content, seed=seed, difficulty=difficulty)
            engine.start()
        self.engine = engine
        self.player = engine.player
        # "standard" saves anywhere; "hardcore" autosaves only and dies for good.
        self.mode = mode
        self.won = False
        self.palette = Palette(content)
        self.render = Renderer(content, self.palette, unicode=self.frontend.unicode)
        self.title = content.balance.ui.title
        self.subtitle = content.describe()

        # (command batch, text): the screen front end dims older batches.
        self.log: list[tuple[int, Text]] = []
        self.batch = 0
        self._overlay: tuple[ViewFn, str, bool] | None = None
        self.view_page = 0  # which page of a long screen is showing

        self.conversation: Conversation | None = None
        self.pending_passage: Location | None = None
        self.pending_crossing = False
        self.trading_with: Npc | None = None
        self.pending_confirm: str | None = None
        self.running = True
        self.dead = False
        self.death_cause = ""

        from .commands import build_commands

        self.commands: list[Command] = build_commands()
        self._lookup = {name: command for command in self.commands for name in command.names}

    @classmethod
    def headless(cls, content: Content, seed: int | None = None, mode: str = "standard") -> "Game":
        return cls(content, seed=seed, frontend=RecordingFrontend(), mode=mode)

    @property
    def hardcore(self) -> bool:
        return self.mode == "hardcore"

    @property
    def autosave_slot(self) -> str:
        if self.hardcore:
            return "hardcore"
        # Each standard run has its own slot, chosen at new game. Saves from
        # before that share the old "autosave" slot.
        return getattr(self.engine, "autosave_slot", "autosave")

    def autosave(self, reason: str = "") -> None:
        """Save to the run's automatic slot; failure is reported, never fatal."""
        from .. import save

        if not self.running:
            return
        try:
            save.save_game(self.engine, self.mode, self.autosave_slot)
        except OSError as error:
            self.warn(f"Autosave failed: {error}")
            return
        if reason:
            self.say(self.palette.faint(f"[autosaved: {reason}]"))

    # --- output ---
    def say(self, *parts) -> None:
        """Log one line. Parts are strings, Text, or (text, style) pairs."""
        text = join(*parts)
        self.log.append((self.batch, text))
        if len(self.log) > 400:
            del self.log[:100]
        self.frontend.on_say(text)

    def echo(self, raw: str) -> None:
        """Record the typed command in the log, without printing it again."""
        self.log.append((self.batch, self.palette.faint(f"> {raw}")))

    def warn(self, message: str) -> None:
        self.say(self.palette.warning(message))

    def show(self, view: ViewFn, title: str = "", full: bool = False) -> None:
        """Put a screen in the main panel until the next command."""
        self._overlay = (view, title, full)
        self.frontend.on_show(view(self.frontend_width(), 40))

    def frontend_width(self) -> int:
        console = getattr(self.frontend, "console", None)
        return console.width if console is not None else 100

    def current_view(self) -> tuple[ViewFn, str, bool]:
        """What the main panel shows now: a conversation, a trade, an overlay, or here."""
        if self.conversation is not None:
            conversation = self.conversation
            return (lambda w, h: self.render.conversation(conversation)), "conversation", False
        if self._overlay is not None:
            return self._overlay
        if self.trading_with is not None:
            return self.trade_view(self.trading_with), "trade", False
        return self.location_view, "here", False

    def trade_view(self, trader: Npc) -> ViewFn:
        engine = self.engine
        return lambda w, h: self.render.trade(trader, self.player, w, engine.buy_price, engine.sell_price)

    def location_view(self, width: int = 0, height: int = 0) -> RenderableType:
        return self.render.location_view(self.player, self.engine, self.exits(), self.present(), width, height)

    def welcome(self) -> None:
        for warning in self.content.warnings:
            self.warn(f"content warning: {warning}")
        self.say(self.palette.faint("Type 'help' for commands, 'i' for your inventory. Numbers work as targets: 'go 1', 'fire 2'."))
        self.show(self.location_view)
        self._offer_hints()

    # --- what is around ---
    def present(self) -> list[Npc]:
        return self.engine.npcs_at(self.player.location)

    def exits(self) -> list[tuple[Location, bool]]:
        """Numbered exits: neighbours in map order, then the border crossing."""
        location = self.player.location
        out = [(neighbor, False) for neighbor in location.neighbor_list()]
        if location.is_gateway:
            destination = self.content.resolve_transition(location)
            if destination is not None:
                out.append((destination, True))
        return out

    def lookup(self, verb: str) -> Command | None:
        return self._lookup.get(verb.lower())

    # --- turn contract ---
    def advance(self) -> TickReport:
        """Tick the world once and report what the player notices."""
        before = self.player.health
        report = self.engine.tick()
        self._narrate(report, before)
        if report.player_died or not self.player.alive:
            self._game_over(report)
        elif self.engine.ending:
            self.won = True
            self.running = False
        self.frontend.on_tick()
        return report

    def _narrate(self, report: TickReport, health_before: int) -> None:
        p = self.palette
        environment = report.player_environment
        if environment is not None:
            if environment.anomaly_avoided:
                self.say(p.warning("The air ripples ahead of you. You step around it just in time."))
            elif environment.anomaly_damage:
                self.say(p.hostile(f"An anomaly lashes out. {environment.anomaly_damage} damage."))
                self.death_cause = f"Torn apart by an anomaly at {self.player.location.name}."
            if environment.radiation_damage:
                self.say(p.hostile(
                    f"Your detector screams. {environment.radiation_damage} damage from radiation."
                ))
                self.death_cause = f"Cooked by radiation at {self.player.location.name}."
            elif environment.rads_gained:
                self.say(p.warning(f"Detector clicking. +{environment.rads_gained:.1f} rads."))
            if environment.sickness_damage:
                self.say(p.hostile("Radiation sickness is eating you from the inside."))
                self.death_cause = "Radiation sickness, slowly."

        for npc in report.spotted:
            self.say(
                p.hostile(f"{npc.display_name}"), " ",
                p.faction(npc.faction, f"[{self.content.factions.name_of(npc.faction)}]"),
                p.hostile(" spots you and takes aim!" if npc.equipped_weapon is not None else " spots you and gathers itself to charge!"),
            )
        for npc, where in report.fled:
            if npc.alive:
                self.say(p.warning(f"{npc.display_name} breaks off and falls back toward {where.name}."))
        for attack in report.attacks_on_player:
            name = attack.attacker.display_name
            if attack.damage:
                self.say(p.hostile(attack.describe(name, "you")))
                if attack.bled:
                    self.say(p.hostile("You're bleeding."))
                self.death_cause = f"Killed by {name} at {self.player.location.name}."
            else:
                self.say(p.faint(attack.describe(name, "you")))
        for name in report.arrivals:
            self.say(p.warning(f"{name} arrives."))

        heard = self._gunfire_nearby(report.turn)
        if heard:
            self.say(p.faint(f"Gunfire in the distance: {', '.join(heard)}."))

        if environment is not None:
            if environment.storm_damage:
                name = self.content.balance.storms.name
                self.say(p.hostile(f"The {name} tears at you in the open. {environment.storm_damage} damage."))
                self.death_cause = f"Caught in the open by the {name} at {self.player.location.name}."
            if environment.bleed_damage:
                self.say(p.hostile(f"You are bleeding. {environment.bleed_damage} damage."))
                self.death_cause = "Bled out."
            if environment.bleed_stopped:
                self.say(p.friendly("The bleeding stops on its own."))
            if environment.starvation_damage:
                self.say(p.hostile("You are starving."))
                self.death_cause = "Starved."

        if report.storm:
            text = self.engine.storms.text(report.storm)
            style = {"warning": "bold yellow", "start": "bold white on red", "end": "bold green"}[report.storm]
            self.say((f" {text} ", style))

        for news in self.engine.job_news:
            self.say(p.info(news))

        self._show_messages()

        lost = health_before - self.player.health
        if lost > 0 and self.player.alive:
            self.say(p.faint(f"You are at {self.player.health} HP."))

    @property
    def pda_popups(self) -> bool:
        if not hasattr(self, "_pda_popups"):
            from .. import settings

            self._pda_popups = bool(settings.get("pda_popups"))
        return self._pda_popups

    def _show_messages(self) -> None:
        """New radio messages in the log: calls for help and notices always,
        chatter up to the pack's limit per turn unless the player muted it."""
        from ..sim.comms import ALWAYS_SHOWN

        fresh = self.engine.comms.take_fresh()
        if not fresh:
            return
        limit = self.content.balance.comms.notify_lines if self.pda_popups else 0
        shown = 0
        for message in fresh:
            if message.flag in ALWAYS_SHOWN:
                self.say(self.render.message_line(message))
            elif shown < limit:
                self.say(self.render.message_line(message))
                shown += 1

    def _gunfire_nearby(self, turn: int) -> list[str]:
        """Places within earshot, other than here, where shots were fired this turn."""
        here = self.player.location
        radius = max(0, self.content.balance.pda.hearing_radius)
        near = self.engine.zone.distances_from(here.id, radius) if radius else {}
        places: list[str] = []
        for event in reversed(self.engine.pda.all()):
            if event.turn < turn:
                break
            if event.category != pda.COMBAT or event.map_id != here.map_id:
                continue
            if event.location_id and event.location_id != here.id and event.location_id in near:
                name = self.engine.zone.locations[event.location_id].name
                if name not in places:
                    places.append(name)
        return places

    def _game_over(self, report: TickReport) -> None:
        self.dead = True
        self.running = False
        if self.hardcore:
            from .. import save

            save.delete_save(self.autosave_slot)
        if not self.death_cause:
            self.death_cause = f"The Zone took you at {self.player.location.name}."
        self.say(self.palette.hostile("You die in the Zone. Somebody will loot you by morning."))

    def after_action(self) -> None:
        """Advance one turn; the common tail of every world-changing command."""
        self.advance()

    def in_combat(self) -> bool:
        return self.engine.player_in_combat

    def costs_turn_in_combat(self) -> None:
        """Tick if hostiles are present and the rules say gear changes take time."""
        if self.in_combat() and not self.content.balance.combat.free_actions_in_combat:
            self.say(self.palette.faint("That took a moment you did not really have."))
            self.advance()

    # --- lookups ---
    def npc_here(self, query: str) -> Npc:
        """Find an NPC on the player's node by number or name, or explain why not."""
        present = self.present()
        if not present:
            raise CommandError("There is nobody here.")
        query = query.strip()
        if query.isdigit():
            index = int(query)
            if 1 <= index <= len(present):
                return present[index - 1]
            raise CommandError(f"There are {len(present)} people here; pick 1 to {len(present)}.")

        wanted = squash(query)
        exact = [npc for npc in present if squash(npc.name) == wanted]
        if len(exact) == 1:
            return exact[0]
        matches = [npc for npc in present if npc.matches(query) or wanted in squash(npc.name)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            options = ", ".join(f"{present.index(npc) + 1}. {npc.name}" for npc in matches)
            raise CommandError(f"Which one? {options}")
        names = ", ".join(f"{i}. {npc.name}" for i, npc in enumerate(present, 1))
        raise CommandError(f"No '{query}' here. Present: {names}")

    def item_carried(self, query: str) -> Item:
        """An inventory item by number (as listed in 'inv') or name."""
        query = query.strip()
        items = list(self.player.inventory)
        if not items:
            raise CommandError("You are carrying nothing.")
        if query.isdigit():
            index = int(query)
            if 1 <= index <= len(items):
                return items[index - 1]
            raise CommandError(f"You carry {len(items)} things; pick 1 to {len(items)}.")
        item = self.player.inventory.search(query)
        if item is None:
            raise CommandError(f"You are not carrying a '{query}'.")
        return item

    def trader_here(self) -> Npc:
        traders = self.engine.traders_at(self.player.location)
        if not traders:
            raise CommandError("There is no trader here.")
        if self.in_combat():
            raise CommandError("Nobody is doing business while bullets are flying.")
        return traders[0]

    def resolve_move(self, query: str) -> tuple[Location, bool]:
        """Match a move target by number, name, or the map across the border."""
        exits = self.exits()
        query = query.strip()
        if not query:
            raise CommandError("Move where? " + self._exit_list())
        if query.isdigit():
            index = int(query)
            if 1 <= index <= len(exits):
                return exits[index - 1]
            raise CommandError(f"There are {len(exits)} exits. " + self._exit_list())

        wanted = squash(query)
        for destination, crossing in exits:
            # The map may print a shorter label; whatever the player read works.
            names = {squash(destination.id), squash(destination.name), squash(destination.map_label)}
            if crossing:
                zone = self.content.zone(destination.map_id)
                names |= {squash(zone.id), squash(zone.name)}
            if wanted in names:
                return destination, crossing

        matches = [
            (destination, crossing) for destination, crossing in exits
            if wanted in squash(destination.name) or wanted in squash(destination.id)
            or wanted in squash(destination.map_label)
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = ", ".join(destination.name for destination, _ in matches)
            raise CommandError(f"'{query}' is ambiguous: {names}")
        raise CommandError(f"You cannot get to '{query}' from here. " + self._exit_list())

    def _exit_list(self) -> str:
        exits = self.exits()
        if not exits:
            return "There is no way out."
        parts = []
        for index, (destination, crossing) in enumerate(exits, 1):
            name = self.content.zone(destination.map_id).name if crossing else destination.name
            parts.append(f"{index}. {name}")
        return "Exits: " + ", ".join(parts)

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
        self.say(join((f"{npc.display_name}: ", "bold"), (f'"{conversation.opening}"', "italic")))
        if conversation.is_interactive and not self.engine.is_hostile_to_player(npc):
            self.engine.comms.add_contact(self.engine, npc)
            self._show_messages()
        if conversation.is_interactive:
            self.conversation = conversation
            self.pending_passage = passage_target
            self.pending_crossing = passage_crossing
            self.frontend.on_show(self.render.conversation(conversation))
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

        for line in outcome.lines:
            self.say(line)

        # Some options (asking for news) leave the conversation running so the
        # player can keep talking without re-issuing 'talk'.
        if not outcome.finished:
            self.frontend.on_show(self.render.conversation(conversation))
            return

        target = self.pending_passage
        crossing = self.pending_crossing
        self.conversation = None
        self.pending_passage = None
        self.pending_crossing = False

        if outcome.open_jobs:
            from .commands import open_jobs

            open_jobs(self, conversation.npc)
            return
        if outcome.open_trade:
            if self.in_combat():
                self.warn("Not now - there is shooting.")
                return
            self.trading_with = conversation.npc
            self.show(self.trade_view(conversation.npc), "trade")
            return
        if outcome.start_fight:
            npc = conversation.npc
            if npc.location is not self.player.location and target is not None:
                # They stopped you at the line; you step up to it with your gun out.
                from .commands import enter_location

                enter_location(self, target, crossing, announce=False)
            from .commands import attack

            attack(self, npc)
            return

        if outcome.granted_passage and target is not None:
            self.player.grant_passage(target)
            # A toll paid at a border buys the whole crossing: clear the matching
            # gate on the far map too, so one bribe gets the player through
            # instead of being stopped again a step later.
            if target.is_gateway:
                far_side = self.content.resolve_transition(target)
                if far_side is not None:
                    self.player.grant_passage(far_side)
            self.say(self.palette.friendly(f"The way to {target.name} is open."))
            from .commands import perform_move

            perform_move(self, target, crossing)
            return

        self.advance()

    # --- input ---
    def execute(self, raw: str) -> None:
        """Run one line of player input."""
        raw = raw.strip()
        if not raw or not self.running:
            return
        self.batch += 1
        self._overlay = None
        self.view_page = 0
        if self.conversation is not None:
            self.echo(raw)
            self._handle_conversation_input(raw)
            self._offer_hints()
            return

        confirm = self.pending_confirm
        self.pending_confirm = None
        verb, _, argument = raw.partition(" ")
        if self.trading_with is not None and verb in ("0", "back", "done", "exit"):
            verb = "leave"
        command = self.lookup(verb)
        self.echo(raw)
        if command is None:
            names = [name for c in self.commands for name in c.names]
            close = difflib.get_close_matches(verb.lower(), names, n=1, cutoff=0.6)
            hint = f" Did you mean '{close[0]}'?" if close else " Type 'help'."
            self.warn(f"Unknown command '{verb}'.{hint}")
            return
        try:
            self._raw = raw
            self._confirmed = confirm == raw
            command.handler(self, argument.strip())
        except CommandError as error:
            self.warn(str(error))
        self._offer_hints()

    def _offer_hints(self) -> None:
        from .hints import check

        for tip in check(self):
            self.say(self.palette.info("Tip: ") + Text(tip, style="italic"))

    def confirm(self, message: str) -> bool:
        """True when the current command was asked for and then repeated verbatim."""
        if getattr(self, "_confirmed", False):
            return True
        self.pending_confirm = getattr(self, "_raw", None)
        self.warn(message)
        return False
