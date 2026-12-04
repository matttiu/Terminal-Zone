"""Built-in ASCII art: the title banner, and the screens around life and death.

The banner is drawn from a tiny block font rather than pasted in, so any title a
pack chooses renders in the same style without anyone hand-drawing letters.
"""
from __future__ import annotations

# 5-row block font. Each glyph is five strings of equal width.
_FONT: dict[str, tuple[str, ...]] = {
    "A": (" ███ ", "█   █", "█████", "█   █", "█   █"),
    "B": ("████ ", "█   █", "████ ", "█   █", "████ "),
    "C": (" ████", "█    ", "█    ", "█    ", " ████"),
    "D": ("████ ", "█   █", "█   █", "█   █", "████ "),
    "E": ("█████", "█    ", "████ ", "█    ", "█████"),
    "F": ("█████", "█    ", "████ ", "█    ", "█    "),
    "G": (" ████", "█    ", "█  ██", "█   █", " ████"),
    "H": ("█   █", "█   █", "█████", "█   █", "█   █"),
    "I": ("███", " █ ", " █ ", " █ ", "███"),
    "J": ("  ███", "    █", "    █", "█   █", " ███ "),
    "K": ("█   █", "█  █ ", "███  ", "█  █ ", "█   █"),
    "L": ("█    ", "█    ", "█    ", "█    ", "█████"),
    "M": ("█   █", "██ ██", "█ █ █", "█   █", "█   █"),
    "N": ("█   █", "██  █", "█ █ █", "█  ██", "█   █"),
    "O": (" ███ ", "█   █", "█   █", "█   █", " ███ "),
    "P": ("████ ", "█   █", "████ ", "█    ", "█    "),
    "Q": (" ███ ", "█   █", "█ █ █", "█  █ ", " ██ █"),
    "R": ("████ ", "█   █", "████ ", "█  █ ", "█   █"),
    "S": (" ████", "█    ", " ███ ", "    █", "████ "),
    "T": ("█████", "  █  ", "  █  ", "  █  ", "  █  "),
    "U": ("█   █", "█   █", "█   █", "█   █", " ███ "),
    "V": ("█   █", "█   █", "█   █", " █ █ ", "  █  "),
    "W": ("█   █", "█   █", "█ █ █", "██ ██", "█   █"),
    "X": ("█   █", " █ █ ", "  █  ", " █ █ ", "█   █"),
    "Y": ("█   █", " █ █ ", "  █  ", "  █  ", "  █  "),
    "Z": ("█████", "   █ ", "  █  ", " █   ", "█████"),
    "0": (" ███ ", "█  ██", "█ █ █", "██  █", " ███ "),
    "1": (" █ ", "██ ", " █ ", " █ ", "███"),
    "2": ("████ ", "    █", " ███ ", "█    ", "█████"),
    "3": ("████ ", "    █", " ███ ", "    █", "████ "),
    "-": ("    ", "    ", "████", "    ", "    "),
    ".": (" ", " ", " ", " ", "█"),
    "'": ("█", "█", " ", " ", " "),
    " ": ("   ", "   ", "   ", "   ", "   "),
}


def banner(text: str, unicode: bool = True) -> list[str]:
    """Render text in the block font. Unknown characters are skipped."""
    rows = ["", "", "", "", ""]
    for char in text.upper():
        glyph = _FONT.get(char)
        if glyph is None:
            continue
        for index in range(5):
            rows[index] += glyph[index] + " "
    rows = [row.rstrip() for row in rows]
    if not unicode:
        rows = [row.replace("█", "#") for row in rows]
    return rows


def fit_banner(text: str, width: int, unicode: bool = True) -> list[str]:
    """The banner on one line if it fits, otherwise one line per word."""
    lines = banner(text, unicode)
    if max((len(line) for line in lines), default=0) <= width:
        return lines
    out: list[str] = []
    for word in text.split():
        if out:
            out.append("")
        out.extend(banner(word, unicode))
    return out


HAZARD = [
    "        ▄▄▄▄▄        ",
    "     ▄█▀  ▀  ▀█▄     ",
    "    █▀  ▄███▄  ▀█    ",
    "   █   ███████   █   ",
    "   █  ▀▀▀ ● ▀▀▀  █   ",
    "    █▄  ▀███▀  ▄█    ",
    "     ▀█▄▄   ▄▄█▀     ",
    "        ▀▀▀▀▀        ",
]

HAZARD_ASCII = [
    "       _____       ",
    "     /   |   \\     ",
    "    |  \\ | /  |    ",
    "    |---(o)---|    ",
    "    |  / | \\  |    ",
    "     \\___|___/     ",
]

SKULL = [
    "      ▄▄████▄▄      ",
    "    ▄██████████▄    ",
    "   ████▀▀██▀▀████   ",
    "   ███  ▄██▄  ███   ",
    "   ▀███████████▀    ",
    "     ██▀▄▀▄▀██      ",
    "      ▀▀▀▀▀▀▀       ",
]

SKULL_ASCII = [
    "     _______     ",
    "    /       \\    ",
    "   |  O   O  |   ",
    "   |    ^    |   ",
    "    \\ |||||  /   ",
    "     '-----'     ",
]


def hazard(unicode: bool = True) -> list[str]:
    return HAZARD if unicode else HAZARD_ASCII


def skull(unicode: bool = True) -> list[str]:
    return SKULL if unicode else SKULL_ASCII
