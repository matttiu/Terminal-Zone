"""Typed accessors for raw JSON.

Every read of content data goes through here so a malformed pack produces one
clear :class:`ContentError` naming the exact field, instead of a ``TypeError``
five frames deep in a simulation loop.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from ..errors import ContentError

_MISSING = object()


def _fail(path: str, message: str) -> None:
    raise ContentError(message, path)


def sub(path: str, key: Any) -> str:
    """Extend a JSON path with a key or index, for error messages."""
    if isinstance(key, int):
        return f"{path}[{key}]"
    return f"{path}.{key}" if path else str(key)


def obj(value: Any, path: str) -> dict:
    if not isinstance(value, dict):
        _fail(path, f"expected an object, found {type(value).__name__}")
    return value


def array(value: Any, path: str) -> list:
    if not isinstance(value, list):
        _fail(path, f"expected an array, found {type(value).__name__}")
    return value


def get_str(data: Mapping, key: str, path: str, default: Any = _MISSING) -> str:
    value = data.get(key, _MISSING)
    if value is _MISSING:
        if default is _MISSING:
            _fail(path, f"missing required field '{key}'")
        return default
    if not isinstance(value, str) or not value.strip():
        _fail(sub(path, key), "expected a non-empty string")
    return value.strip()


def get_id(data: Mapping, key: str, path: str, default: Any = _MISSING) -> str:
    """Read an identifier and normalise it to lowercase.

    Ids are case-insensitive throughout so content authors can write
    ``"Cordon"`` or ``"cordon"`` and have both resolve.
    """
    value = get_str(data, key, path, default)
    return value.lower() if isinstance(value, str) else value


def get_bool(data: Mapping, key: str, path: str, default: bool = False) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        _fail(sub(path, key), f"expected true or false, found {type(value).__name__}")
    return value


def get_number(data: Mapping, key: str, path: str, default: Any = _MISSING) -> float:
    value = data.get(key, _MISSING)
    if value is _MISSING:
        if default is _MISSING:
            _fail(path, f"missing required field '{key}'")
        return float(default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(sub(path, key), f"expected a number, found {type(value).__name__}")
    return float(value)


def get_int(data: Mapping, key: str, path: str, default: Any = _MISSING) -> int:
    value = data.get(key, _MISSING)
    if value is _MISSING:
        if default is _MISSING:
            _fail(path, f"missing required field '{key}'")
        return int(default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(sub(path, key), f"expected a whole number, found {type(value).__name__}")
    return int(value)


def get_list(data: Mapping, key: str, path: str, default: Sequence | None = None) -> list:
    value = data.get(key, _MISSING)
    if value is _MISSING:
        return list(default or [])
    return array(value, sub(path, key))


def get_dict(data: Mapping, key: str, path: str, default: Mapping | None = None) -> dict:
    value = data.get(key, _MISSING)
    if value is _MISSING:
        return dict(default or {})
    return obj(value, sub(path, key))


def get_id_list(data: Mapping, key: str, path: str, default: Sequence | None = None) -> list[str]:
    """Read an array of identifiers, normalised to lowercase."""
    raw = get_list(data, key, path, default)
    out: list[str] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, str) or not entry.strip():
            _fail(sub(sub(path, key), index), "expected a non-empty string")
        out.append(entry.strip().lower())
    return out


def get_range(data: Mapping, key: str, path: str, default: Sequence[int] | None = None) -> tuple[int, int]:
    """Read a ``[low, high]`` pair. A bare number is accepted as ``[n, n]``."""
    value = data.get(key, _MISSING)
    if value is _MISSING:
        if default is None:
            _fail(path, f"missing required field '{key}'")
        return int(default[0]), int(default[1])
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value), int(value)
    items = array(value, sub(path, key))
    if len(items) != 2:
        _fail(sub(path, key), "expected [low, high]")
    low, high = int(items[0]), int(items[1])
    return (low, high) if low <= high else (high, low)


def get_weights(data: Mapping, key: str, path: str) -> dict[str, float]:
    """Read a ``{name: weight}`` map, rejecting negative weights."""
    raw = get_dict(data, key, path)
    out: dict[str, float] = {}
    for name, weight in raw.items():
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            _fail(sub(sub(path, key), name), "expected a number")
        if weight < 0:
            _fail(sub(sub(path, key), name), "weight cannot be negative")
        out[str(name).lower()] = float(weight)
    return out


def unknown_keys(data: Mapping, known: Sequence[str], path: str) -> list[str]:
    """Return keys the engine does not read, so the loader can warn about typos."""
    return sorted(set(data) - set(known))
