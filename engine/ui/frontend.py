"""Front ends: how a game reaches a terminal.

The :class:`~engine.ui.game.Game` never prints. It logs messages, asks for an
overlay to be shown, and signals when a turn has passed; a front end decides
what that looks like.

* :class:`ScreenFrontend` redraws a fixed full-screen layout after every
  command, with tab completion and history.
* :class:`PlainFrontend` scrolls, like a classic text adventure. It is what you
  get with ``--plain``, when output is piped, or on a terminal too small for
  the layout.
* :class:`RecordingFrontend` prints nowhere and keeps a transcript, for tests
  and the crash-hunting bot.
"""
from __future__ import annotations

import io
import math
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from rich.console import Console, Group, RenderableType
from rich.layout import Layout
from rich.panel import Panel
from rich.text import Text

if TYPE_CHECKING:  # pragma: no cover
    from .game import Game

MIN_SCREEN_WIDTH = 80
MIN_SCREEN_HEIGHT = 22


class Frontend:
    """The do-nothing base: a front end only overrides what it needs."""

    unicode = True

    def on_say(self, text: Text) -> None:
        pass

    def on_show(self, renderable: RenderableType) -> None:
        pass

    def on_tick(self) -> None:
        pass


class RecordingFrontend(Frontend):
    """Keeps a plain-text transcript of everything said and shown."""

    def __init__(self, width: int = 100) -> None:
        self.console = Console(
            file=io.StringIO(), width=width, record=True, color_system=None,
            force_terminal=False, legacy_windows=False,
        )

    def on_say(self, text: Text) -> None:
        self.console.print(text)

    def on_show(self, renderable: RenderableType) -> None:
        self.console.print(renderable)

    def transcript(self) -> str:
        return self.console.export_text(clear=False)


def _supports_unicode(console: Console) -> bool:
    encoding = (console.encoding or "").lower()
    return "utf" in encoding


class _Input:
    """Reads a line, with prompt_toolkit when there is a real console for it."""

    def __init__(self, game: "Game") -> None:
        self.session = None
        if not sys.stdin.isatty():
            return
        try:
            from prompt_toolkit import PromptSession
            from prompt_toolkit.history import FileHistory, InMemoryHistory

            from .completion import GameCompleter

            history = InMemoryHistory()
            try:
                folder = Path(os.environ.get("TZ_HOME", Path.home() / ".terminal_zone"))
                folder.mkdir(parents=True, exist_ok=True)
                history = FileHistory(str(folder / "history"))
            except OSError:
                pass
            self.session = PromptSession(
                history=history, completer=GameCompleter(game), complete_while_typing=False,
            )
        except Exception:  # noqa: BLE001 - no usable console; plain input() still works
            self.session = None

    def read(self, prompt: str) -> str:
        if self.session is not None:
            return self.session.prompt(prompt)
        return input(prompt)


def _mode_prompt(game: "Game") -> str:
    if game.conversation is not None:
        return "talk> "
    if game.trading_with is not None:
        return "trade> "
    return "> "


class PlainFrontend(Frontend):
    """Scrolling output, one command after another."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(highlight=False)
        self.unicode = _supports_unicode(self.console)

    def on_say(self, text: Text) -> None:
        self.console.print(text)

    def on_show(self, renderable: RenderableType) -> None:
        self.console.print(renderable)

    def on_tick(self) -> None:
        self._ticked = True

    def _after_command(self) -> None:
        game = self.game
        if getattr(self, "_ticked", False) and game.running:
            self.console.print(game.render.status_bar(game.player, game.engine))
        self._ticked = False

    def run(self, game: "Game") -> None:
        self.game = game
        reader = _Input(game)
        width = self.console.width
        self.console.print(game.render.title(game.title, game.subtitle, width))
        self.console.print()
        game.welcome()
        while game.running:
            try:
                raw = reader.read("\n" + _mode_prompt(game))
            except (EOFError, KeyboardInterrupt):
                break
            game.execute(raw)
            self._after_command()
        if game.dead:
            self.console.print(game.render.death(game.player, game.engine, game.death_cause))
        self.console.print(Text("The Zone keeps turning without you.", style="dim"))


class ScreenFrontend(Frontend):
    """A fixed layout, redrawn after every command."""

    LOG_MIN = 5

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(highlight=False)
        self.unicode = _supports_unicode(self.console)

    @staticmethod
    def fits(console: Console) -> bool:
        return console.width >= MIN_SCREEN_WIDTH and console.height >= MIN_SCREEN_HEIGHT

    # --- loop ---
    def run(self, game: "Game") -> None:
        self.game = game
        reader = _Input(game)
        self._title(reader)
        game.welcome()
        while game.running:
            self.draw()
            try:
                raw = reader.read(_mode_prompt(game))
            except (EOFError, KeyboardInterrupt):
                break
            game.execute(raw)
        if game.dead:
            self._death(reader)
        self.console.clear()
        self.console.print(Text("The Zone keeps turning without you.", style="dim"))

    def _title(self, reader: _Input) -> None:
        game = self.game
        self.console.clear()
        width, height = self.console.size
        body = game.render.title(game.title, game.subtitle, width)
        lines = len(self.console.render_lines(body, self.console.options))
        self.console.print("\n" * max(0, (height - lines - 4) // 2), end="")
        self.console.print(body)
        self.console.print()
        self.console.print(Text("press Enter to step through the wire", style="dim"), justify="center")
        try:
            reader.read("")
        except (EOFError, KeyboardInterrupt):
            game.running = False

    def _death(self, reader: _Input) -> None:
        game = self.game
        self.console.clear()
        width, height = self.console.size
        body = game.render.death(game.player, game.engine, game.death_cause)
        self.console.print("\n" * max(0, height // 2 - 8), end="")
        self.console.print(body)
        self.console.print()
        self.console.print(Text("press Enter", style="dim"), justify="center")
        try:
            reader.read("")
        except (EOFError, KeyboardInterrupt):
            pass

    # --- drawing ---
    def draw(self) -> None:
        game = self.game
        width, height = self.console.size
        height = max(MIN_SCREEN_HEIGHT, height) - 1  # leave the prompt line
        log_height = max(self.LOG_MIN + 2, height // 4 + 2)
        body_height = max(6, height - log_height - 2)

        root = Layout()
        root.split_column(
            Layout(name="header", size=1),
            Layout(name="body", size=body_height),
            Layout(name="log", size=log_height),
            Layout(name="footer", size=1),
        )
        root["header"].update(game.render.header(game.player, game.engine, game.title))
        root["footer"].update(game.render.status_bar(game.player, game.engine))
        root["log"].update(self._log_panel(width - 4, log_height - 2))

        view, title, full = game.current_view()
        if full:
            root["body"].update(Panel(view(width - 4, body_height - 2), title=title, title_align="left", border_style="grey50"))
        else:
            map_width = max(30, min(60, int(width * 0.42)))
            root["body"].split_row(Layout(name="map", size=map_width), Layout(name="main"))
            minimap = game.render.minimap(game.engine.zone, game.player, game.engine, map_width - 2, body_height - 2)
            root["body"]["map"].update(Panel(minimap, title=game.engine.zone.name, title_align="left", border_style="grey50", padding=0))
            root["body"]["main"].update(Panel(view(width - map_width - 4, body_height - 2), title=title, title_align="left", border_style="grey50"))

        self.console.clear()
        self.console.print(root, height=height)

    def _log_panel(self, width: int, height: int) -> Panel:
        game = self.game
        rows_left = height
        picked: list[Text] = []
        for batch, text in reversed(game.log):
            rows = max(1, math.ceil(max(1, len(text.plain)) / max(1, width)))
            if rows > rows_left:
                break
            rows_left -= rows
            line = text.copy()
            if batch != game.batch:
                line.stylize("dim")
            picked.append(line)
        picked.reverse()
        body = Text("\n").join(picked) if picked else Text("")
        return Panel(body, border_style="grey37", padding=(0, 1))


def choose_frontend(plain: bool = False, ascii_only: bool = False) -> Frontend:
    """The full-screen front end when the terminal can carry it, else plain."""
    console = Console(highlight=False)
    if plain or not console.is_terminal or not ScreenFrontend.fits(console):
        frontend: Frontend = PlainFrontend(console)
    else:
        frontend = ScreenFrontend(console)
    if ascii_only:
        frontend.unicode = False
    return frontend
