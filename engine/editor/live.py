"""Play the pack being edited, inside the editor's browser tab.

A live run is an ordinary :class:`~engine.ui.game.Game` driven by the normal
full-screen front end, except its console writes into a buffer instead of a
terminal. After each command the screen is drawn there and exported as HTML,
so the browser shows exactly what the terminal would.

Test runs never touch the player's saves: autosave is switched off and the
save, load and quit commands are answered by the editor instead.
"""
from __future__ import annotations

import dataclasses
import io
import threading
from pathlib import Path

from rich.console import Console
from rich.text import Text

from ..content import loader
from ..errors import ContentError, ZoneError

WIDTH, HEIGHT = 120, 40
_BLOCKED = {"save", "load", "quit", "exit", "q"}


class LiveRun:
    def __init__(self, pack_dir: Path, root: Path, seed: int | None = None,
                 start: tuple[str, str] | None = None) -> None:
        from ..ui.frontend import ScreenFrontend
        from ..ui.game import Game

        content = loader.load(pack_dir, root=root)
        if start is not None:
            map_id, location_id = start
            zone = content.maps.get(map_id)
            if zone is None or location_id not in zone.locations:
                raise ContentError(f"there is no location '{map_id}:{location_id}' to start from")
            content.start = dataclasses.replace(content.start, map_id=map_id, location_id=location_id)

        self.console = Console(
            file=io.StringIO(), width=WIDTH, height=HEIGHT, record=True,
            force_terminal=True, color_system="truecolor", highlight=False, legacy_windows=False,
        )
        self.frontend = ScreenFrontend(self.console)
        self.game = Game(content, seed=seed, frontend=self.frontend)
        self.game.autosave = lambda reason="": None  # keep test runs out of the save list
        self.frontend.game = self.game
        self.game.welcome()
        self.pack = pack_dir.name
        self.lock = threading.Lock()

    def command(self, raw: str) -> None:
        game = self.game
        verb = raw.strip().split(" ", 1)[0].lower()
        with self.lock:
            if not game.running:
                return
            if verb in _BLOCKED:
                game.batch += 1
                game.echo(raw.strip())
                game.say(Text("This is a test run from the editor: it can't be saved or loaded. "
                              "Use Restart to begin again.", style="yellow"))
            elif not raw.strip():
                game.view_page += 1  # Enter alone turns the page, as in the terminal
            else:
                game.execute(raw)

    def screen(self) -> dict:
        game = self.game
        with self.lock:
            self.console.export_html(clear=True)  # drop whatever was recorded before
            if game.running:
                self.frontend.draw()
            elif game.won:
                self.console.print(game.render.ending(game.engine.ending, game.player))
            else:
                self.console.print(game.render.death(game.player, game.engine, game.death_cause))
            html = self.console.export_html(inline_styles=True, code_format="{code}", clear=True)
        return {
            "html": html,
            "running": game.running,
            "dead": game.dead,
            "won": game.won,
            "pack": self.pack,
            "location": f"{game.player.location.map_id}:{game.player.location.id}" if game.player.location else "",
        }


class LiveManager:
    """One live run at a time; the editor only has one play tab."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.run: LiveRun | None = None

    def start(self, pack_dir: Path, seed: int | None = None, start: tuple[str, str] | None = None) -> dict:
        try:
            self.run = LiveRun(pack_dir, self.root, seed, start)
        except (ContentError, ZoneError) as error:
            self.run = None
            return {"error": str(error)}
        return self.run.screen()

    def command(self, raw: str) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        self.run.command(raw)
        return self.run.screen()

    def screen(self) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        return self.run.screen()
