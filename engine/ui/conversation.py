"""Running a conversation.

A conversation is a content-defined dialogue plus the player's numbered choice.
The only verbs are the ones ``dialogue.json`` is allowed to name, so a pack can
add a bribe, a trade or a threat to any NPC without an engine change.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..model.dialogue import Dialogue, DialogueOption
from ..sim.actors import Npc, Player


@dataclass
class Outcome:
    """What the game loop should do once an option has been resolved."""

    lines: list[str]
    finished: bool = True
    open_trade: bool = False
    start_fight: bool = False
    granted_passage: bool = False
    open_jobs: bool = False


class Conversation:
    """One live exchange between the player and an NPC."""

    def __init__(self, npc: Npc, dialogue: Dialogue, rng, engine=None, player=None) -> None:
        self.npc = npc
        self.dialogue = dialogue
        self.rng = rng
        self.engine = engine
        self.player = player
        self.opening = dialogue.opening(rng)
        # What the NPC said most recently; the conversation panel shows it.
        self.last_line = self.opening
        # Rumours already passed on, so asking twice does not repeat the answer.
        self._told: set[str] = set()

    @property
    def options(self) -> tuple[DialogueOption, ...]:
        return self.dialogue.options

    @property
    def is_interactive(self) -> bool:
        """A wordless encounter (a mutant snarling) has nothing to answer."""
        return bool(self.options) and not self.dialogue.non_verbal

    def prompt(self) -> list[str]:
        return [f"{self.npc.display_name}: \"{self.opening}\""] + self.prompt_options()

    def prompt_options(self) -> list[str]:
        """Just the numbered choices, for redisplay after a repeatable answer."""
        if not self.options:
            return []
        lines = [f"  [{index}] {option.label()}" for index, option in enumerate(self.options, start=1)]
        lines.append("  [0] Say nothing")
        return lines

    def choose(self, raw: str, player: Player, economy) -> Outcome | None:
        """Resolve a numbered answer. Returns None when the input is not a choice."""
        outcome = self._choose(raw, player, economy)
        if outcome is not None:
            for line in outcome.lines:
                prefix = f"{self.npc.display_name}: \""
                if line.startswith(prefix) and line.endswith('"'):
                    self.last_line = line[len(prefix):-1]
        return outcome

    def _choose(self, raw: str, player: Player, economy) -> Outcome | None:
        raw = raw.strip()
        if raw in ("0", "exit", "leave", "back"):
            return Outcome(lines=["You break off the conversation."])
        if not raw.isdigit():
            return None
        index = int(raw)
        if not 1 <= index <= len(self.options):
            return None
        return self._resolve(self.options[index - 1], player, economy)

    def _resolve(self, option: DialogueOption, player: Player, economy) -> Outcome:
        if option.action == "end":
            return Outcome(lines=[])

        if option.action == "trade":
            if not self.npc.is_trader:
                return Outcome(lines=[f"{self.npc.name} has nothing to sell."])
            return Outcome(lines=[], open_trade=True)

        if option.action == "attack":
            return Outcome(lines=[], start_fight=True)

        if option.action == "jobs":
            return Outcome(lines=[], open_jobs=True)

        if option.action == "pay":
            return self._pay(option, player, economy)

        if option.action == "say":
            line = self.rng.choice(option.lines) or "..."
            return Outcome(
                lines=[f"{self.npc.display_name}: \"{line}\""],
                finished=not option.repeatable,
            )

        if option.action == "rumor":
            return self._rumor(option)

        return Outcome(lines=[f"{self.npc.name} ignores that."])

    def _rumor(self, option: DialogueOption) -> Outcome:
        """Pass on something that actually happened in the simulation.

        The facts come from the live world; the wording comes from the content
        pack. If nothing is worth repeating, the NPC says so rather than
        inventing news.
        """
        from ..sim import rumors as rumor_source

        registry = self.engine.content.dialogue if self.engine else None
        if registry is None or self.player is None:
            return Outcome(lines=[f"{self.npc.name} has nothing for you."])

        mill = rumor_source.RumourMill(self.engine)
        available = [
            rumour for rumour in mill.gather(self.npc, self.player)
            if registry.rumor_phrasings(rumour.kind)
            and self._key(rumour) not in self._told
        ]
        chosen = rumor_source.pick(available, self.rng)

        if chosen is None:
            quiet = registry.rumor_phrasings(rumor_source.QUIET)
            line = self.rng.choice(quiet) if quiet else "Nothing worth telling."
        else:
            self._told.add(self._key(chosen))
            template = self.rng.choice(registry.rumor_phrasings(chosen.kind)) or ""
            line = self._fill(template, chosen.fields)

        return Outcome(
            lines=[f"{self.npc.display_name}: \"{line}\""],
            finished=not option.repeatable,
        )

    @staticmethod
    def _key(rumour) -> str:
        return rumour.kind + "|" + "|".join(sorted(rumour.fields.values()))

    @staticmethod
    def _fill(template: str, fields: dict) -> str:
        """Substitute {placeholders}, leaving unknown ones visible but harmless."""
        out = template
        for key, value in fields.items():
            out = out.replace("{" + key + "}", str(value))
        return out

    def _pay(self, option: DialogueOption, player: Player, economy) -> Outcome:
        amount = option.amount
        if player.money < amount:
            line = option.fail_line or f"{self.npc.name} spits. You do not have {amount}."
            return Outcome(lines=[f"{self.npc.display_name}: \"{line}\""])

        player.money -= amount
        self.npc.money += amount
        lines = [f"You hand over {amount} {economy.currency_name}."]
        if option.success_line:
            lines.append(f"{self.npc.display_name}: \"{option.success_line}\"")

        if option.on_success.pacify:
            self.npc.pacified = True
            self.npc.target = None
        # The caller decides *which* node the passage applies to; a checkpoint
        # guard is bribed for the crossing ahead, not the ground underfoot.
        return Outcome(lines=lines, granted_passage=option.on_success.grant_passage)
