"""Drawing a zone map as ASCII.

Nodes sit on a grid. A pack can place them with ``"pos": [x, y]``; a pack that
does not still gets a readable map from an automatic layered layout, so map
positions are a nicety for authors rather than a chore.

Edges are routed as straight lines or single L-bends. Every cell of track stores
which directions it connects (north, east, south, west) and is drawn from that
mask, so where two routes meet the junction character comes out right without
any special casing.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable, Iterable

from rich.text import Text

from ..model.world import Location, ZoneMap

N, E, S, W = 1, 2, 4, 8

_UNICODE_LINES = {
    0: " ",
    N: "│", S: "│", N | S: "│",
    E: "─", W: "─", E | W: "─",
    N | E: "└", N | W: "┘", S | E: "┌", S | W: "┐",
    N | S | E: "├", N | S | W: "┤", E | W | N: "┴", E | W | S: "┬",
    N | E | S | W: "┼",
}
_ASCII_LINES = {mask: ("|" if mask in (N, S, N | S) else "-" if mask in (E, W, E | W) else "+") for mask in range(16)}
_ASCII_LINES[0] = " "


@dataclass(frozen=True)
class Glyphs:
    """The characters the map is drawn with; swapped wholesale for ASCII mode."""

    lines: dict
    player: str
    hostile: str
    trader: str
    radiation: str
    anomaly: str
    shelter: str
    border: str
    unknown: str
    open_box: str
    close_box: str
    objective: str = "◆"
    sos: str = "✚"       # somebody calling for help
    cache: str = "✉"     # a stash a note told you about
    stash: str = "▣"     # your own stash box


UNICODE = Glyphs(
    lines=_UNICODE_LINES, player="@", hostile="!", trader="$", radiation="☢",
    anomaly="≈", shelter="⌂", border="»", unknown="?", open_box="[", close_box="]",
)
ASCII = Glyphs(
    lines=_ASCII_LINES, player="@", hostile="!", trader="$", radiation="R",
    anomaly="~", shelter="^", border=">", unknown="?", open_box="[", close_box="]",
    objective="*", sos="+", cache="%", stash="#",
)


def auto_layout(zone: ZoneMap) -> dict[str, tuple[float, float]]:
    """Lay out a map with no positions: columns by distance, rows by order.

    Starts from the first node in the file (usually the author's entry point),
    walks breadth first, and stacks each depth in a column. Disconnected pieces
    get their own band underneath so nothing is drawn on top of anything else.
    """
    placed: dict[str, tuple[float, float]] = {}
    band_top = 0
    for root in zone:
        if root.id in placed:
            continue
        depth = {root.id: 0}
        order: list[str] = []
        queue = deque([root.id])
        while queue:
            current = queue.popleft()
            order.append(current)
            for neighbor in zone.locations[current].neighbors:
                if neighbor not in depth:
                    depth[neighbor] = depth[current] + 1
                    queue.append(neighbor)
        rows: dict[int, int] = {}
        for node_id in order:
            column = depth[node_id]
            row = rows.get(column, 0)
            rows[column] = row + 1
            placed[node_id] = (float(column), float(band_top + row))
        band_top += max(rows.values()) + 1
    return placed


def positions(zone: ZoneMap) -> dict[str, tuple[float, float]]:
    """Author positions when every node has one, otherwise the automatic layout."""
    if all(location.pos is not None for location in zone):
        return {location.id: location.pos for location in zone}
    return auto_layout(zone)


class _Canvas:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.masks = [[0] * width for _ in range(height)]
        self.mask_style = [[""] * width for _ in range(height)]
        self.cells: list[list[tuple[str, str] | None]] = [[None] * width for _ in range(height)]

    def track(self, row: int, col: int, mask: int, style: str) -> None:
        if 0 <= row < self.height and 0 <= col < self.width:
            self.masks[row][col] |= mask
            if style:
                self.mask_style[row][col] = style

    def blank(self, row: int, first: int, last: int) -> None:
        """Clear a stretch of a row: no box text and no track."""
        for c in range(max(0, first), min(self.width, last + 1)):
            if 0 <= row < self.height:
                self.cells[row][c] = (" ", "")
                self.masks[row][c] = 0

    def put(self, row: int, col: int, text: str, style: str) -> None:
        for offset, char in enumerate(text):
            c = col + offset
            if 0 <= row < self.height and 0 <= c < self.width:
                self.cells[row][c] = (char, style)

    def to_text(self, glyphs: Glyphs, top: int, left: int, height: int, width: int) -> Text:
        out = Text(no_wrap=True, overflow="crop")
        for r in range(top, top + height):
            if r > top:
                out.append("\n")
            if not 0 <= r < self.height:
                out.append(" " * width)
                continue
            for c in range(left, left + width):
                if not 0 <= c < self.width:
                    out.append(" ")
                    continue
                cell = self.cells[r][c]
                if cell is not None:
                    out.append(cell[0], style=cell[1] or None)
                else:
                    mask = self.masks[r][c]
                    out.append(glyphs.lines.get(mask, " "), style=self.mask_style[r][c] or "grey50")
        return out


@dataclass
class _Box:
    location: Location
    row: int
    left: int
    width: int
    text: str
    style: str

    @property
    def right(self) -> int:
        return self.left + self.width - 1

    @property
    def center(self) -> int:
        return self.left + self.width // 2


class MapView:
    """Renders one zone map, with fog of war, for the HUD minimap or full screen.

    ``style_for`` turns a location into a rich style (faction colours live in
    content, so the caller resolves them). ``markers`` returns the short status
    characters to print inside a node's box.
    """

    COLUMN_GAP = 4
    ROW_STEP = 2

    def __init__(self, glyphs: Glyphs = UNICODE) -> None:
        self.glyphs = glyphs

    def render(
        self,
        zone: ZoneMap,
        here: Location | None,
        known: set[str],
        style_for: Callable[[Location], str],
        markers: Callable[[Location], str],
        width: int,
        height: int,
        label_width: int = 16,
        gap: int | None = None,
    ) -> Text:
        canvas, boxes = self._draw(zone, here, known, style_for, markers, label_width, gap)
        if here is not None and here.id in boxes:
            focus = boxes[here.id]
            top = max(0, min(focus.row - height // 2, canvas.height - height))
            left = max(0, min(focus.center - width // 2, canvas.width - width))
        else:
            top = left = 0
        if canvas.height <= height:
            top = -((height - canvas.height) // 2)
        if canvas.width <= width:
            left = -((width - canvas.width) // 2)
        else:
            self._trim_edges(canvas, boxes, left, width)
        return canvas.to_text(self.glyphs, top, left, height, width)

    def _trim_edges(self, canvas: "_Canvas", boxes: dict, left: int, width: int) -> None:
        """Replace boxes the window would cut in half with an arrow at the edge.

        Half a name ("[Old Highw") reads as a glitch; an arrow reads as "the
        map goes on this way".
        """
        right = left + width - 1
        more_left, more_right = ("‹", "›") if self.glyphs is UNICODE else ("<", ">")
        for box in boxes.values():
            if box.left < left <= box.right:
                canvas.blank(box.row, box.left, box.right)
                canvas.put(box.row, left, more_left, "grey50")
            elif box.left <= right < box.right:
                canvas.blank(box.row, box.left, box.right)
                canvas.put(box.row, right, more_right, "grey50")

    def size(self, zone: ZoneMap, known: set[str], label_width: int = 16) -> tuple[int, int]:
        """Width and height of the fully drawn map, for sizing a full-screen view."""
        canvas, _ = self._draw(zone, None, known, lambda _l: "", lambda _l: "", label_width)
        return canvas.width, canvas.height

    # --- drawing ---
    def _label(self, location: Location, markers: Callable[[Location], str], label_width: int) -> str:
        name = location.map_label
        if len(name) > label_width:
            name = name[: label_width - 1] + "…" if self.glyphs is UNICODE else name[:label_width]
        mark = markers(location)
        return f"{self.glyphs.open_box}{name}{mark}{self.glyphs.close_box}"

    def _draw(self, zone, here, known, style_for, markers, label_width, gap=None):
        gap = self.COLUMN_GAP if gap is None else gap
        layout = positions(zone)
        shown = [loc for loc in zone if loc.id in known]
        if not shown:
            return _Canvas(1, 1), {}

        labels = {loc.id: self._label(loc, markers, label_width) for loc in shown}
        xs = sorted({layout[loc.id][0] for loc in shown})
        ys = sorted({layout[loc.id][1] for loc in shown})

        column_width: dict[float, int] = {}
        for loc in shown:
            x = layout[loc.id][0]
            column_width[x] = max(column_width.get(x, 0), len(labels[loc.id]))
        centers: dict[float, int] = {}
        cursor = 1
        for x in xs:
            centers[x] = cursor + column_width[x] // 2
            cursor += column_width[x] + gap
        rows = {y: 1 + index * self.ROW_STEP for index, y in enumerate(ys)}

        canvas = _Canvas(cursor + 1, rows[ys[-1]] + 2)
        boxes: dict[str, _Box] = {}
        for loc in shown:
            x, y = layout[loc.id]
            text = labels[loc.id]
            boxes[loc.id] = _Box(loc, rows[y], centers[x] - len(text) // 2, len(text), text, style_for(loc))

        drawn: set[frozenset[str]] = set()
        for box in boxes.values():
            for neighbor_id in box.location.neighbors:
                pair = frozenset((box.location.id, neighbor_id))
                if neighbor_id not in boxes or pair in drawn:
                    continue
                drawn.add(pair)
                touches_here = here is not None and here.id in pair
                self._route(canvas, box, boxes[neighbor_id], "white" if touches_here else "grey50", boxes)

        for box in boxes.values():
            style = box.style
            if here is not None and box.location.id == here.id:
                style = f"{style} reverse bold".strip()
            canvas.put(box.row, box.left, box.text, style)
        return canvas, boxes

    def _route(self, canvas: _Canvas, a: _Box, b: _Box, style: str, boxes: dict) -> None:
        others = [box for box in boxes.values() if box is not a and box is not b]

        def blocked(cells: list[tuple[int, int]]) -> int:
            return sum(
                1 for row, col in cells for box in others
                if box.row == row and box.left <= col <= box.right
            )

        options = [cells for cells in self._candidates(a, b)]
        best = min(options, key=lambda cells: blocked([(r, c) for r, c, _m in cells]))
        for row, col, mask in best:
            canvas.track(row, col, mask, style)

    def _candidates(self, a: _Box, b: _Box) -> list[list[tuple[int, int, int]]]:
        """Possible tracks between two boxes, each a list of (row, col, mask)."""
        if a.row == b.row:
            left, right = (a, b) if a.left < b.left else (b, a)
            return [[(a.row, col, E | W) for col in range(left.right + 1, right.left)]]

        upper, lower = (a, b) if a.row < b.row else (b, a)
        for col in (upper.center, lower.center):
            if lower.left <= col <= lower.right and upper.left <= col <= upper.right:
                return [[(row, col, N | S) for row in range(upper.row + 1, lower.row)]]
        if lower.left <= upper.center <= lower.right:
            return [[(row, upper.center, N | S) for row in range(upper.row + 1, lower.row)]]
        if upper.left <= lower.center <= upper.right:
            return [[(row, lower.center, N | S) for row in range(upper.row + 1, lower.row)]]

        going_right = lower.center > upper.center
        # Option 1: down from the upper box, then across into the lower box's side.
        col = upper.center
        down_first = [(row, col, N | S) for row in range(upper.row + 1, lower.row)]
        if going_right:
            down_first.append((lower.row, col, N | E))
            down_first += [(lower.row, c, E | W) for c in range(col + 1, lower.left)]
        else:
            down_first.append((lower.row, col, N | W))
            down_first += [(lower.row, c, E | W) for c in range(lower.right + 1, col)]

        # Option 2: across from the upper box's side, then down into the lower box.
        col = lower.center
        if going_right:
            across_first = [(upper.row, c, E | W) for c in range(upper.right + 1, col)]
            across_first.append((upper.row, col, W | S))
        else:
            across_first = [(upper.row, c, E | W) for c in range(col + 1, upper.left)]
            across_first.append((upper.row, col, E | S))
        across_first += [(row, col, N | S) for row in range(upper.row + 1, lower.row)]
        # Option 3: drop into the gap row under the upper box, cross, then drop.
        mid = upper.row + 1
        start, end = upper.center, lower.center
        dogleg = [(mid, start, N | (E if going_right else W))]
        span = range(start + 1, end) if going_right else range(end + 1, start)
        dogleg += [(mid, c, E | W) for c in span]
        dogleg.append((mid, end, S | (W if going_right else E)))
        dogleg += [(row, end, N | S) for row in range(mid + 1, lower.row)]
        return [down_first, across_first, dogleg]


def known_nodes(zone: ZoneMap, visited: Iterable[str], fog: bool) -> set[str]:
    """Visited nodes and everything next to them; the whole map without fog."""
    if not fog:
        return set(zone.locations)
    seen = {node for node in visited if node in zone.locations}
    for node in list(seen):
        seen.update(zone.locations[node].neighbors)
    return seen
