"""The session around a game: the title menu, new games, saves, and what
happens when a run ends.

Front ends ask the session what to offer and hand it the player's choice; the
session owns the rules (hardcore runs have one save that dies with them,
standard runs can load whatever they like).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .. import save
from ..content.registry import Content
from .frontend import Frontend
from .game import Game

STANDARD = "standard"
HARDCORE = "hardcore"


@dataclass(frozen=True)
class MenuOption:
    key: str
    label: str
    detail: str = ""


class Session:
    def __init__(self, content: Content, seed: int | None, frontend: Frontend) -> None:
        self.content = content
        self.seed = seed
        self.frontend = frontend

    # --- menus ---
    def saves(self):
        return save.list_saves(tuple(self.content.packs))

    def main_menu(self) -> list[MenuOption]:
        options = []
        saves = self.saves()
        if saves:
            latest = saves[0][0]
            options.append(MenuOption("continue", "Continue", latest.describe()))
        options.append(MenuOption("new_standard", "New game", "save anywhere, load after death"))
        options.append(MenuOption("new_hardcore", "New hardcore game", "one life; saves itself when you rest or cross a border"))
        if saves:
            options.append(MenuOption("saves", "Saves", f"load or delete ({len(saves)} on disk)"))
        options.append(MenuOption("quit", "Quit"))
        return options

    def load_menu(self) -> list[tuple[MenuOption, Path]]:
        return [(MenuOption("load", header.slot, header.describe()), path) for header, path in self.saves()]

    def hardcore_run(self):
        """The current hardcore run's save header, if there is one."""
        return save.find_slot("hardcore", tuple(self.content.packs))

    def delete(self, path: Path) -> None:
        save.delete_path(path)

    def after_death(self, game: Game) -> list[MenuOption]:
        options = []
        if not game.hardcore and self.saves():
            options.append(MenuOption("continue", "Load your last save", self.saves()[0][0].describe()))
        options.append(MenuOption("menu", "Main menu"))
        options.append(MenuOption("quit", "Quit"))
        return options

    # --- starting ---
    def difficulty_menu(self) -> list[MenuOption]:
        presets = self.content.balance.difficulties
        default = self.content.balance.default_difficulty
        return [
            MenuOption(p.id, p.name + ("  (recommended)" if p is default and len(presets) > 1 else ""), p.description)
            for p in presets
        ]

    def new_game(self, mode: str, difficulty: str | None = None) -> Game:
        game = Game(self.content, seed=self.seed, frontend=self.frontend, mode=mode, difficulty=difficulty)
        if mode == HARDCORE:
            # A new hardcore run replaces any old one; there is only ever one
            # life. The front end has already asked the player to confirm.
            save.delete_save("hardcore")
        else:
            game.engine.autosave_slot = save.next_autosave_slot()
        game.autosave()
        return game

    def load(self, path: Path) -> Game:
        header = save.read_header(path)
        engine = save.load_game(path)
        game = Game(engine.content, frontend=self.frontend, engine=engine, mode=header.mode if header else STANDARD)
        game.say(game.palette.faint(f"Loaded '{header.slot if header else path.stem}'."))
        return game

    def continue_game(self) -> Game | None:
        saves = self.saves()
        return self.load(saves[0][1]) if saves else None
