"""Tab completion that knows what is around you.

``go <Tab>`` offers the exits, ``fire <Tab>`` the people here, ``buy <Tab>`` the
trader's shelf. Everything is read from the live game, so it is always right.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

from prompt_toolkit.completion import Completer, Completion

if TYPE_CHECKING:  # pragma: no cover
    from .game import Game


class GameCompleter(Completer):
    """Completes against whichever game is being played right now."""

    def __init__(self, get_game) -> None:
        self._get_game = get_game

    @property
    def game(self) -> "Game":
        return self._get_game()

    def _arguments(self, verb: str) -> Iterable[str]:
        game = self.game
        command = game.lookup(verb)
        if command is None:
            return []
        kind = command.completes
        player = game.player
        if kind == "exit":
            return [loc.name for loc, _crossing in game.exits()] + [
                loc.map_label for loc, _crossing in game.exits() if loc.map_label != loc.name
            ] + [
                game.content.zone(loc.map_id).name for loc, crossing in game.exits() if crossing
            ]
        if kind == "npc":
            return [npc.name for npc in game.present()]
        if kind == "item":
            return [item.name for item in player.inventory]
        if kind == "target":
            return [npc.name for npc in game.present()] + [item.name for item in player.inventory]
        if kind == "stock" and game.engine.traders_at(player.location):
            return [item.name for item in game.engine.traders_at(player.location)[0].stock]
        if kind == "corpse":
            return [corpse.name for corpse in player.location.corpses]
        if kind == "ground":
            return [item.name for corpse in player.location.corpses for item in corpse.items] + [
                item.name for item in player.location.ground_items
            ]
        if kind == "command":
            return [name for c in game.commands for name in c.names[:1]]
        return []

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if self.game is None or self.game.conversation is not None:
            return
        if " " not in text:
            for command in self.game.commands:
                for name in command.names:
                    if name.startswith(text.lower()) and len(name) > 1:
                        yield Completion(name, start_position=-len(text), display_meta=command.help)
                        break
            return
        verb, _, partial = text.partition(" ")
        seen: set[str] = set()
        for option in self._arguments(verb):
            if option in seen:
                continue
            seen.add(option)
            if option.lower().startswith(partial.lower()) or partial.lower() in option.lower():
                yield Completion(option, start_position=-len(partial))
