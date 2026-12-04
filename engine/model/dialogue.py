"""Dialogue trees.

Talking to someone used to be a chain of ``if faction == 'Bandit'`` branches in
the game loop. It is now a lookup: template dialogue, else the faction default.
Options name an action the UI knows how to perform, so a mod can add a bribe, a
trade or a threat without touching Python.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

# Actions the UI implements. Content picks from these; it cannot invent verbs.
DIALOGUE_ACTIONS = ("end", "trade", "attack", "pay", "rumor", "say", "jobs")

OPTION_KEYS = (
    "text", "action", "amount", "success_line", "fail_line", "on_success",
    "lines", "repeatable",
)


@dataclass(frozen=True)
class OptionOutcome:
    """What changes when an option succeeds."""

    pacify: bool = False
    grant_passage: bool = False


@dataclass(frozen=True)
class DialogueOption:
    """One numbered choice offered to the player.

    ``repeatable`` keeps the conversation open after the option resolves, which
    is what lets a player keep asking a stalker what he has heard.
    """

    text: str
    action: str
    amount: int = 0
    success_line: str = ""
    fail_line: str = ""
    lines: tuple[str, ...] = ()
    repeatable: bool = False
    on_success: OptionOutcome = OptionOutcome()

    def label(self) -> str:
        """Option text with ``{amount}`` filled in."""
        return self.text.replace("{amount}", str(self.amount))


@dataclass(frozen=True)
class Dialogue:
    """A set of opening lines plus the options that follow them."""

    id: str
    lines: tuple[str, ...]
    options: tuple[DialogueOption, ...] = ()
    non_verbal: bool = False

    def opening(self, rng) -> str:
        return rng.choice(self.lines) or ""


class DialogueRegistry:
    """Dialogue lookup with a faction-level fallback chain."""

    def __init__(
        self,
        dialogues: Mapping[str, Dialogue],
        faction_defaults: Mapping[str, str],
        rumor_phrasings: Mapping[str, tuple[str, ...]] | None = None,
    ) -> None:
        self._dialogues = dict(dialogues)
        self._faction_defaults = dict(faction_defaults)
        self._rumors = dict(rumor_phrasings or {})

    def rumor_phrasings(self, kind: str) -> tuple[str, ...]:
        """Ways this pack knows how to say a given kind of rumour."""
        return self._rumors.get(kind, ())

    def rumor_kinds(self) -> set[str]:
        return set(self._rumors)

    def get(self, dialogue_id: str | None) -> Dialogue | None:
        if not dialogue_id:
            return None
        return self._dialogues.get(dialogue_id.lower())

    def for_faction(self, faction_id: str | None) -> Dialogue | None:
        if not faction_id:
            return None
        return self.get(self._faction_defaults.get(faction_id.lower()))

    def resolve(self, dialogue_id: str | None, faction_id: str | None) -> Dialogue | None:
        """Template dialogue first, then the faction's default."""
        return self.get(dialogue_id) or self.for_faction(faction_id)

    def ids(self) -> list[str]:
        return sorted(self._dialogues)


def parse_dialogue(raw: Mapping, path: str) -> DialogueRegistry:
    """Build a :class:`DialogueRegistry` from ``dialogue.json``."""
    dialogues: dict[str, Dialogue] = {}
    block = s.get_dict(raw, "dialogues", path)

    for dialogue_id, body in block.items():
        dialogue_id = str(dialogue_id).lower()
        dialogue_path = s.sub(s.sub(path, "dialogues"), dialogue_id)
        body = s.obj(body, dialogue_path)

        lines = [str(line) for line in s.get_list(body, "lines", dialogue_path)]
        if not lines:
            raise ContentError("a dialogue needs at least one line", dialogue_path)

        options: list[DialogueOption] = []
        for index, option in enumerate(s.get_list(body, "options", dialogue_path)):
            option_path = s.sub(s.sub(dialogue_path, "options"), index)
            option = s.obj(option, option_path)

            unexpected = s.unknown_keys(option, OPTION_KEYS, option_path)
            if unexpected:
                raise ContentError(
                    "unrecognised field(s): " + ", ".join(unexpected)
                    + f"; supported fields are: {', '.join(OPTION_KEYS)}",
                    option_path,
                )

            action = s.get_id(option, "action", option_path)
            if action not in DIALOGUE_ACTIONS:
                raise ContentError(
                    f"unknown dialogue action '{action}'; supported actions are: "
                    + ", ".join(DIALOGUE_ACTIONS),
                    option_path,
                )

            outcome_block = s.get_dict(option, "on_success", option_path)
            outcome_path = s.sub(option_path, "on_success")
            options.append(
                DialogueOption(
                    text=s.get_str(option, "text", option_path),
                    action=action,
                    amount=s.get_int(option, "amount", option_path, 0),
                    success_line=s.get_str(option, "success_line", option_path, ""),
                    fail_line=s.get_str(option, "fail_line", option_path, ""),
                    lines=tuple(
                        str(line) for line in s.get_list(option, "lines", option_path)
                    ),
                    repeatable=s.get_bool(option, "repeatable", option_path, False),
                    on_success=OptionOutcome(
                        pacify=s.get_bool(outcome_block, "pacify", outcome_path, False),
                        grant_passage=s.get_bool(outcome_block, "grant_passage", outcome_path, False),
                    ),
                )
            )

        dialogues[dialogue_id] = Dialogue(
            id=dialogue_id,
            lines=tuple(lines),
            options=tuple(options),
            non_verbal=s.get_bool(body, "non_verbal", dialogue_path, False),
        )

    faction_defaults: dict[str, str] = {}
    defaults_block = s.get_dict(raw, "faction_defaults", path)
    for faction_id, dialogue_id in defaults_block.items():
        default_path = s.sub(s.sub(path, "faction_defaults"), faction_id)
        if dialogue_id is None:
            continue
        if not isinstance(dialogue_id, str):
            raise ContentError("expected a dialogue id or null", default_path)
        if dialogue_id.lower() not in dialogues:
            raise ContentError(f"unknown dialogue '{dialogue_id}'", default_path)
        faction_defaults[str(faction_id).lower()] = dialogue_id.lower()

    rumors: dict[str, tuple[str, ...]] = {}
    for kind, phrasings in s.get_dict(raw, "rumors", path).items():
        kind_path = s.sub(s.sub(path, "rumors"), kind)
        lines = s.array(phrasings, kind_path)
        if not lines:
            raise ContentError("rumour kind has no phrasings", kind_path)
        rumors[str(kind).lower()] = tuple(str(line) for line in lines)

    return DialogueRegistry(dialogues, faction_defaults, rumors)
