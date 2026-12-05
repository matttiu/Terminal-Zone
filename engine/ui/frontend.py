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
from dataclasses import dataclass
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


class SessionFrontend(Frontend):
    """The title menu, the game, and what follows a run, shared by both terminals.

    Subclasses provide :meth:`screen` (show something, optionally with numbered
    choices) and :meth:`play` (run one game until it stops).
    """

    console: Console

    def run(self, session) -> None:
        from .render import Renderer
        from .style import Palette

        self.session = session
        self.render = Renderer(session.content, Palette(session.content), self.unicode)
        self.reader = _Input(self)
        self.quitting = False
        title = session.content.balance.ui.title
        while not self.quitting:
            options = session.main_menu()
            content = session.content
            subtitle = content.name + (f" - {content.description}" if content.description else "")
            choice = self.choose(self.render.title(title, subtitle or content.describe(), self.console.width), options)
            if choice is None or choice.key == "quit":
                break
            game = None
            if choice.key == "continue":
                game = session.continue_game()
            elif choice.key in ("new_standard", "new_hardcore"):
                mode = "hardcore" if choice.key == "new_hardcore" else "standard"
                if mode == "hardcore" and not self._confirm_new_hardcore():
                    continue
                presets = session.difficulty_menu()
                difficulty = None
                if len(presets) > 1:
                    picked = self.choose(Text("DIFFICULTY", style="bold"), presets + [_BACK])
                    if picked is None or picked is _BACK:
                        continue
                    difficulty = picked.key
                game = session.new_game(mode, difficulty)
            elif choice.key == "saves":
                game = self._saves_menu()
            while game is not None and not self.quitting:
                self.game = game
                game.welcome()
                self.play(game)
                game = self.after_game(game)
        self.farewell()

    def choose(self, header: RenderableType, options: list):
        """Show a header and numbered options; return the chosen option."""
        error = ""
        while True:
            self.screen(header, options, error)
            try:
                raw = self.reader.read("> ").strip()
            except (EOFError, KeyboardInterrupt):
                self.quitting = True
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1]
            error = f"Type a number from 1 to {len(options)}."

    def _confirm_new_hardcore(self) -> bool:
        """A new hardcore run ends the old one for good, so ask first."""
        current = self.session.hardcore_run()
        if current is None:
            return True
        header = Group(
            Text("NEW HARDCORE GAME", style="bold"),
            Text(""),
            Text("You already have a hardcore run going:", style="yellow"),
            Text(f"  {current.place}, {current.clock}"),
            Text("Starting a new one deletes it. There is only ever one hardcore life."),
        )
        picked = self.choose(header, [_KEEP_RUN, _END_RUN])
        return picked is _END_RUN

    def _saves_menu(self):
        """List saves; load one, or delete one after typing its name."""
        session = self.session
        while not self.quitting:
            entries = session.load_menu()
            if not entries:
                return None
            options = [option for option, _ in entries]
            picked = self.choose(Text("SAVES", style="bold"), options + [_BACK])
            if picked is None or picked is _BACK:
                return None
            path = entries[options.index(picked)][1]
            action = self.choose(
                Group(Text(picked.label, style="bold"), Text(picked.detail, style="dim")),
                [_LOAD, _DELETE, _BACK],
            )
            if action is _LOAD:
                return session.load(path)
            if action is _DELETE:
                typed = self.ask(
                    Group(
                        Text(f"DELETE '{picked.label}'?", style="bold red"),
                        Text(picked.detail, style="dim"),
                        Text(""),
                        Text("This can't be undone."),
                    ),
                    f"Type the save's name ({picked.label}) to delete it, or press Enter to keep it.",
                )
                if typed is not None and typed.strip().lower() == picked.label.lower():
                    session.delete(path)
        return None

    def ask(self, header: RenderableType, question: str) -> str | None:
        """Show a header and a question; return what the player typed."""
        self.screen(header, [], question)
        try:
            return self.reader.read("> ")
        except (EOFError, KeyboardInterrupt):
            self.quitting = True
            return None

    def after_game(self, game: "Game"):
        """The screen after a run stops; returns a game to play next, or None."""
        session = self.session
        if game.won:
            self.choose(self.render.ending(game.engine.ending, game.player), [_CONTINUE])
            return None
        if game.dead:
            options = session.after_death(game)
            picked = self.choose(self.render.death(game.player, game.engine, game.death_cause), options)
            if picked is None or picked.key == "quit":
                self.quitting = True
                return None
            if picked.key == "continue":
                return session.continue_game()
            return None
        return None

    def screen(self, header: RenderableType, options: list, error: str = "") -> None:
        raise NotImplementedError

    def play(self, game: "Game") -> None:
        raise NotImplementedError

    def farewell(self) -> None:
        self.console.print(Text("The Zone keeps turning without you.", style="dim"))


def _menu_lines(options: list, error: str) -> list[RenderableType]:
    lines: list[RenderableType] = []
    for index, option in enumerate(options, start=1):
        line = Text.assemble((f" {index} ", "bold black on yellow"), " ", (option.label, "bold"))
        if option.detail:
            line.append(f"   {option.detail}", style="dim")
        lines.append(line)
    if error:
        lines.append(Text(error, style="yellow"))
    return lines


@dataclass(frozen=True)
class _Choice:
    key: str
    label: str
    detail: str = ""


_BACK = _Choice("back", "Back")
_LOAD = _Choice("load", "Load")
_DELETE = _Choice("delete", "Delete")
_KEEP_RUN = _Choice("keep", "Keep my hardcore run")
_END_RUN = _Choice("end", "Delete it and start over")
_CONTINUE = _Choice("continue", "Continue")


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

    def __init__(self, frontend: "Frontend") -> None:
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
                history=history,
                completer=GameCompleter(lambda: getattr(frontend, "game", None)),
                complete_while_typing=False,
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


class PlainFrontend(SessionFrontend):
    """Scrolling output, one command after another."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(highlight=False)
        self.unicode = _supports_unicode(self.console)
        self.pages = 1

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

    def screen(self, header: RenderableType, options: list, error: str = "") -> None:
        self.console.print(header)
        self.console.print()
        for line in _menu_lines(options, error):
            self.console.print(line)

    def play(self, game: "Game") -> None:
        while game.running:
            try:
                raw = self.reader.read("\n" + _mode_prompt(game))
            except (EOFError, KeyboardInterrupt):
                self.quitting = True
                break
            game.execute(raw)
            self._after_command()


class ScreenFrontend(SessionFrontend):
    """A fixed layout, redrawn after every command."""

    LOG_MIN = 5

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(highlight=False)
        self.unicode = _supports_unicode(self.console)

    @staticmethod
    def fits(console: Console) -> bool:
        return console.width >= MIN_SCREEN_WIDTH and console.height >= MIN_SCREEN_HEIGHT

    # --- loop ---
    def screen(self, header: RenderableType, options: list, error: str = "") -> None:
        from rich.align import Align

        self.console.clear()
        width, height = self.console.size
        menu = Group(*_menu_lines(options, error))
        body = Group(header, Text(""), Align.center(menu))
        lines = len(self.console.render_lines(body, self.console.options))
        self.console.print("\n" * max(0, (height - lines - 2) // 2), end="")
        self.console.print(body)

    def play(self, game: "Game") -> None:
        while game.running:
            self.draw()
            try:
                raw = self.reader.read(_mode_prompt(game))
            except (EOFError, KeyboardInterrupt):
                self.quitting = True
                break
            if not raw.strip():
                game.view_page += 1  # Enter alone turns the page of a long screen
                continue
            game.execute(raw)

    def farewell(self) -> None:
        self.console.clear()
        super().farewell()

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
            content, title = self._paged(view, title, width - 4, body_height - 2)
            root["body"].update(Panel(content, title=title, title_align="left", border_style="grey50"))
        else:
            map_width = max(30, min(60, int(width * 0.42)))
            root["body"].split_row(Layout(name="map", size=map_width), Layout(name="main"))
            minimap = game.render.minimap(game.engine.zone, game.player, game.engine, map_width - 2, body_height - 2)
            root["body"]["map"].update(Panel(minimap, title=game.engine.zone.name, title_align="left", border_style="grey50", padding=0))
            content, title = self._paged(view, title, width - map_width - 4, body_height - 2)
            root["body"]["main"].update(Panel(content, title=title, title_align="left", border_style="grey50"))

        self.console.clear()
        self.console.print(root, height=height)

    def _paged(self, view, title: str, width: int, height: int):
        """Fit a screen into the panel: one page at a time, never cropped.

        Returns the renderable to show and the panel title (with "2/3" when
        the screen has more than one page). Enter on an empty line turns the
        page; any real command goes back to the first.
        """
        renderable = view(width, height)
        options = self.console.options.update(width=width, height=None)
        lines = self.console.render_lines(renderable, options, pad=False, new_lines=False)
        self.pages = 1
        if len(lines) <= height or height < 3:
            return renderable, title
        per_page = height - 1
        self.pages = math.ceil(len(lines) / per_page)
        page = self.game.view_page % self.pages
        chunk = lines[page * per_page:(page + 1) * per_page]
        arrow = "▼" if self.unicode else "v"
        last = page == self.pages - 1
        if width >= 50:
            more = "press Enter to go back to the start" if last else "press Enter for more"
        else:
            more = "Enter: back to start" if last else "Enter: more"
        footer = Text(f"{arrow} {more}  ({page + 1}/{self.pages})", style="bold yellow",
                      no_wrap=True, overflow="ellipsis")
        return Group(_Lines(chunk), footer), f"{title} {page + 1}/{self.pages}"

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


class _Lines:
    """Pre-rendered lines, so one page of a long screen can be shown as-is."""

    def __init__(self, lines) -> None:
        self.lines = lines

    def __rich_console__(self, console, options):
        from rich.segment import Segment

        for line in self.lines:
            yield from line
            yield Segment.line()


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
