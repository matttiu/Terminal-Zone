"""Write edited JSON back without reformatting the whole file.

The shipped packs are laid out by hand: short entries on one line, related
fields grouped, blank lines between sections. Running every save through
``json.dumps(indent=2)`` would throw that away and turn a one-number change
into a thousand-line diff.

:func:`update` instead parses the original text keeping the span of every
value, compares it with the new data, and replaces only the values that
changed. Anything new is written in the style of its surroundings: inline if
the container it lands in is inline or the value is short, indented otherwise.
"""
from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from json.decoder import scanstring
from typing import Any

INLINE_WIDTH = 90
_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][-+]?\d+)?")
_SPACE = " \t\n\r"


@dataclass
class Node:
    """One JSON value and where it sits in the text."""

    start: int
    end: int
    value: Any
    # For objects: (key, key_start, value node). For arrays: value nodes.
    members: list = field(default_factory=list)


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    def skip(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in _SPACE:
            self.pos += 1

    def parse(self) -> Node:
        self.skip()
        node = self.value()
        self.skip()
        if self.pos != len(self.text):
            raise ValueError(f"extra data at offset {self.pos}")
        return node

    def value(self) -> Node:
        text, start = self.text, self.pos
        char = text[start:start + 1]
        if char == "{":
            return self.object()
        if char == "[":
            return self.array()
        if char == '"':
            value, self.pos = scanstring(text, start + 1)
            return Node(start, self.pos, value)
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if text.startswith(literal, start):
                self.pos = start + len(literal)
                return Node(start, self.pos, value)
        match = _NUMBER.match(text, start)
        if not match:
            raise ValueError(f"unexpected character at offset {start}")
        self.pos = match.end()
        raw = match.group()
        return Node(start, self.pos, json.loads(raw))

    def object(self) -> Node:
        node = Node(self.pos, 0, {})
        self.pos += 1
        self.skip()
        if self.text[self.pos] == "}":
            self.pos += 1
            node.end = self.pos
            return node
        while True:
            self.skip()
            key_start = self.pos
            key, self.pos = scanstring(self.text, self.pos + 1)
            self.skip()
            self.pos += 1  # the colon
            self.skip()
            child = self.value()
            node.members.append((key, key_start, child))
            node.value[key] = child.value
            self.skip()
            if self.text[self.pos] == ",":
                self.pos += 1
                continue
            self.pos += 1  # the closing brace
            node.end = self.pos
            return node

    def array(self) -> Node:
        node = Node(self.pos, 0, [])
        self.pos += 1
        self.skip()
        if self.text[self.pos] == "]":
            self.pos += 1
            node.end = self.pos
            return node
        while True:
            self.skip()
            child = self.value()
            node.members.append(child)
            node.value.append(child.value)
            self.skip()
            if self.text[self.pos] == ",":
                self.pos += 1
                continue
            self.pos += 1
            node.end = self.pos
            return node


def parse(text: str) -> Node:
    return _Parser(text).parse()


# --- writing new values -------------------------------------------------------

def _inline(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))


def dumps(value: Any, indent: str = "", step: str = "  ") -> str:
    """Pretty JSON that keeps short containers on one line."""
    flat = _inline(value)
    if not isinstance(value, (dict, list)) or len(flat) + len(indent) <= INLINE_WIDTH or not value:
        return flat
    inner = indent + step
    if isinstance(value, dict):
        parts = [f"{inner}{json.dumps(k, ensure_ascii=False)}: {dumps(v, inner, step)}" for k, v in value.items()]
        return "{\n" + ",\n".join(parts) + "\n" + indent + "}"
    parts = [inner + dumps(v, inner, step) for v in value]
    return "[\n" + ",\n".join(parts) + "\n" + indent + "]"


def format_new(value: Any) -> str:
    """A whole new file."""
    return dumps(value) + "\n"


# --- patching -----------------------------------------------------------------

def _line_indent(text: str, pos: int) -> str:
    """The whitespace that starts the line ``pos`` is on."""
    line_start = text.rfind("\n", 0, pos) + 1
    match = re.match(r"[ \t]*", text[line_start:pos])
    return match.group() if match else ""


def _step(text: str) -> str:
    """The file's indent unit, guessed from its first indented line."""
    match = re.search(r"\n([ \t]+)\S", text)
    return match.group(1) if match else "  "


class _Patcher:
    def __init__(self, text: str) -> None:
        self.text = text
        self.step = _step(text)

    def render(self, node: Node, new: Any) -> str:
        """The text for ``new``, reusing ``node``'s original text where it can."""
        old = node.value
        if _same(old, new):
            return self.text[node.start:node.end]
        if not node.members:
            # Nothing of the old layout to keep: write it like a new value.
            return self.fresh(new, node.start)
        if isinstance(old, dict) and isinstance(new, dict):
            return self.render_object(node, new)
        if isinstance(old, list) and isinstance(new, list):
            return self.render_array(node, new)
        return self.fresh(new, node.start)

    def fresh(self, value: Any, pos: int) -> str:
        """A brand-new value, styled for the line it is written on."""
        return dumps(value, _line_indent(self.text, pos), self.step)

    def _layout(self, node: Node, starts: list[int]):
        """Opening text, the gaps between members, and closing text."""
        text = self.text
        ends = [m[2].end if isinstance(m, tuple) else m.end for m in node.members]
        head = text[node.start + 1:starts[0]]
        gaps = [text[ends[i]:starts[i + 1]] for i in range(len(starts) - 1)]
        tail = text[ends[-1]:node.end - 1]
        return head, gaps, tail

    def _default_gap(self, node: Node, gaps: list[str], member_indent: str) -> str:
        multiline = "\n" in self.text[node.start:node.end]
        for gap in gaps:
            if "\n" in gap:
                return ",\n" + member_indent
        if gaps:
            return gaps[0]
        return (",\n" + member_indent) if multiline else ", "

    def _assemble(self, node: Node, open_: str, close: str, pieces: list[tuple[str, int | None]]) -> str:
        """Join rendered members, keeping the original gap between any two
        members that were next to each other before."""
        if not pieces:
            return open_ + close
        starts = [m[1] if isinstance(m, tuple) else m.start for m in node.members]
        if node.members:
            head, gaps, tail = self._layout(node, starts)
            member_indent = _line_indent(self.text, starts[0])
            default = self._default_gap(node, gaps, member_indent)
        else:
            member_indent = _line_indent(self.text, node.start) + self.step
            head, gaps, tail = "", [], ""
            default = ", "
        out = [open_, head]
        for index, (piece, origin) in enumerate(pieces):
            if index:
                previous = pieces[index - 1][1]
                if origin is not None and previous is not None and origin == previous + 1:
                    out.append(gaps[previous])
                else:
                    out.append(default)
            out.append(piece)
        out.append(tail)
        out.append(close)
        return "".join(out)

    def render_object(self, node: Node, new: dict) -> str:
        originals = {key: (index, key_start, child) for index, (key, key_start, child) in enumerate(node.members)}
        pieces: list[tuple[str, int | None]] = []
        # Keep the original key order; new keys go after the last one.
        order = [k for k, _, _ in node.members if k in new] + [k for k in new if k not in originals]
        for key in order:
            if key in originals:
                index, key_start, child = originals[key]
                key_text = self.text[key_start:child.start]
                pieces.append((key_text + self.render(child, new[key]), index))
            else:
                where = node.members[0][1] if node.members else node.start
                indent = _line_indent(self.text, where) + ("" if node.members else self.step)
                pieces.append((json.dumps(key, ensure_ascii=False) + ": " + dumps(new[key], indent, self.step), None))
        if node.members and pieces and not any(o is not None for _, o in pieces):
            return self.fresh(new, node.start)
        return self._assemble(node, "{", "}", pieces)

    def render_array(self, node: Node, new: list) -> str:
        old = node.value
        old_keys = [_identity(v) for v in old]
        new_keys = [_identity(v) for v in new]
        matcher = difflib.SequenceMatcher(a=old_keys, b=new_keys, autojunk=False)
        pieces: list[tuple[str, int | None]] = []
        where = node.members[0].start if node.members else node.start
        for tag, a0, a1, b0, b1 in matcher.get_opcodes():
            if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0):
                for offset in range(b1 - b0):
                    child = node.members[a0 + offset]
                    pieces.append((self.render(child, new[b0 + offset]), a0 + offset))
            elif tag in ("insert", "replace"):
                for value in new[b0:b1]:
                    pieces.append((self.fresh(value, where), None))
            # "delete": the old members are simply not written.
        return self._assemble(node, "[", "]", pieces)


def _same(a: Any, b: Any) -> bool:
    # True == 1 in Python, so compare types. Numbers are the exception: the
    # browser sends 5.0 back as 5, which must not count as an edit.
    numbers = (int, float)
    if isinstance(a, numbers) and isinstance(b, numbers) and not isinstance(a, bool) and not isinstance(b, bool):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return set(a) == set(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def _identity(value: Any) -> str:
    """What lines array members up between the old and new list."""
    if isinstance(value, dict) and "id" in value:
        return "id:" + str(value["id"])
    if isinstance(value, dict) and "item" in value:
        return "item:" + str(value["item"])
    return _inline(value)


def update(text: str, new: Any) -> str:
    """Return ``text`` changed to hold ``new``, touching as little as it can.

    Falls back to a clean reformat if the original is not valid JSON. Keeps
    the file's line endings, CRLF or LF.
    """
    if "\r\n" in text:
        return update(text.replace("\r\n", "\n"), new).replace("\n", "\r\n")
    try:
        root = parse(text)
    except (ValueError, IndexError):
        return format_new(new)
    patcher = _Patcher(text)
    body = patcher.render(root, new)
    return text[:root.start] + body + text[root.end:]
