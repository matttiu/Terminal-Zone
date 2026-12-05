"""Colours and text styling.

Content names colours (``"green"``, ``"red"``, or anything rich understands,
like ``"bright_cyan"`` or ``"#d4a017"``). They are resolved here into rich
styles, and every helper returns a :class:`rich.text.Text` rather than a markup
string. That matters: names and descriptions come from content, and a stalker
nicknamed ``[Boss]`` must print as written instead of being parsed as markup.
"""
from __future__ import annotations

from rich.errors import StyleSyntaxError
from rich.style import Style
from rich.text import Text

from ..content.registry import Content

Part = "str | Text | tuple[str, str]"


def _valid(color: str | None, fallback: str) -> str:
    if not color:
        return fallback
    try:
        Style.parse(color)
    except StyleSyntaxError:
        return fallback
    return color


class Palette:
    """Resolves content colour names and the semantic UI roles into styles."""

    def __init__(self, content: Content) -> None:
        self.content = content
        self._ui = content.balance.ui

    # --- resolving ---
    def color(self, name: str | None, fallback: str = "white") -> str:
        return _valid(name, fallback)

    def role_style(self, role: str) -> str:
        defaults = {
            "hostile": "red", "friendly": "green", "warning": "yellow",
            "info": "cyan", "neutral": "white",
        }
        return self.color(self._ui.color(role, defaults.get(role, "white")))

    def faction_style(self, faction_id: str | None) -> str:
        return self.color(self.content.factions.color_of(faction_id))

    # --- building text ---
    def paint(self, text: str, color: str | None) -> Text:
        return Text(text, style=self.color(color))

    def hostile(self, text: str) -> Text:
        return Text(text, style=self.role_style("hostile"))

    def friendly(self, text: str) -> Text:
        return Text(text, style=self.role_style("friendly"))

    def warning(self, text: str) -> Text:
        return Text(text, style=self.role_style("warning"))

    def info(self, text: str) -> Text:
        return Text(text, style=self.role_style("info"))

    def faint(self, text: str) -> Text:
        return Text(text, style="dim")

    def bold(self, text: str, color: str | None = None) -> Text:
        return Text(text, style=f"bold {self.color(color)}" if color else "bold")

    def faction(self, faction_id: str | None, text: str | None = None) -> Text:
        name = text if text is not None else self.content.factions.name_of(faction_id)
        return Text(name, style=self.faction_style(faction_id))


def join(*parts, sep: str = "") -> Text:
    """Assemble strings, Text and ``(text, style)`` pairs into one Text."""
    out = Text()
    first = True
    for part in parts:
        if part is None or part == "":
            continue
        if not first and sep:
            out.append(sep)
        first = False
        if isinstance(part, tuple):
            out.append(part[0], style=part[1])
        else:
            out.append(part)
    return out


def bar(value: float, maximum: float, width: int, style: str, unicode: bool = True) -> Text:
    """A filled meter, e.g. ``████████░░`` for 80%."""
    maximum = max(1e-9, maximum)
    filled = max(0, min(width, round(width * value / maximum)))
    full, empty = ("█", "░") if unicode else ("#", ".")
    return Text.assemble((full * filled, style), (empty * (width - filled), "grey37"))
