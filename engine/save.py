"""Saving and loading a game.

A save is the whole simulation — every NPC, node, corpse, job and the random
generator's state — pickled and gzipped, with a small readable header so the
load menu can list saves without unpickling them all. Saves include the content
they were made with, so a save keeps playing the same world even if the pack on
disk changes afterwards.

Saves are trusted local files. Do not load a save someone else sent you: like
any pickle, a crafted one can run code.
"""
from __future__ import annotations

import gzip
import itertools
import json
import os
import pickle
import time
from dataclasses import asdict, dataclass
from pathlib import Path

SAVE_VERSION = 1
MAGIC = b"TZSAVE1\n"


def home() -> Path:
    return Path(os.environ.get("TZ_HOME", Path.home() / ".terminal_zone"))


def save_dir() -> Path:
    folder = home() / "saves"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@dataclass
class SaveHeader:
    slot: str
    packs: list[str]
    mode: str
    turn: int
    clock: str
    place: str
    saved_at: float
    version: int = SAVE_VERSION

    def describe(self) -> str:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.saved_at))
        return f"{self.slot} - {self.mode} - {self.place}, {self.clock} - saved {when}"


def _slot_path(slot: str) -> Path:
    safe = "".join(c for c in slot.lower() if c.isalnum() or c in "-_") or "save"
    return save_dir() / f"{safe}.tzsave"


def save_game(engine, mode: str, slot: str) -> Path:
    """Write the engine to a slot atomically; returns the file written."""
    header = SaveHeader(
        slot=slot,
        packs=list(engine.content.packs),
        mode=mode,
        turn=engine.turn,
        clock=engine.clock_text(),
        place=f"{engine.zone.name} / {engine.player.location.name}",
        saved_at=time.time(),
    )
    path = _slot_path(slot)
    temporary = path.with_suffix(".tmp")
    header_bytes = json.dumps(asdict(header)).encode("utf-8")
    with open(temporary, "wb") as handle:
        handle.write(MAGIC)
        handle.write(len(header_bytes).to_bytes(4, "big"))
        handle.write(header_bytes)
        handle.write(gzip.compress(pickle.dumps(engine, protocol=pickle.HIGHEST_PROTOCOL)))
    os.replace(temporary, path)
    return path


def read_header(path: Path) -> SaveHeader | None:
    try:
        with open(path, "rb") as handle:
            if handle.read(len(MAGIC)) != MAGIC:
                return None
            size = int.from_bytes(handle.read(4), "big")
            data = json.loads(handle.read(size).decode("utf-8"))
        return SaveHeader(**data)
    except (OSError, ValueError, TypeError):
        return None


def list_saves(packs: tuple[str, ...] | None = None) -> list[tuple[SaveHeader, Path]]:
    """Saves on disk, newest first, optionally only those made with these packs."""
    found = []
    for path in save_dir().glob("*.tzsave"):
        header = read_header(path)
        if header is None or header.version != SAVE_VERSION:
            continue
        if packs is not None and tuple(header.packs) != tuple(packs):
            continue
        found.append((header, path))
    found.sort(key=lambda pair: pair[0].saved_at, reverse=True)
    return found


def load_game(path: Path):
    """Read a save back into a live engine."""
    with open(path, "rb") as handle:
        if handle.read(len(MAGIC)) != MAGIC:
            raise ValueError(f"{path.name} is not a Terminal Zone save")
        size = int.from_bytes(handle.read(4), "big")
        handle.read(size)
        engine = pickle.loads(gzip.decompress(handle.read()))
    engine.restore()
    _advance_counters(engine)
    return engine


def delete_save(slot: str) -> None:
    path = _slot_path(slot)
    if path.exists():
        path.unlink()


def delete_path(path: Path) -> None:
    """Delete one save file the player picked. Refuses anything that isn't one.

    Only ``*.tzsave`` files directly inside the saves folder can go, so a bad
    path can never take anything else with it.
    """
    path = Path(path)
    folder = save_dir().resolve()
    target = path.resolve()
    if target.suffix != ".tzsave" or target.parent != folder:
        raise ValueError(f"{path} is not a save file in {folder}")
    if target.exists():
        target.unlink()


def next_autosave_slot() -> str:
    """A fresh automatic slot for a new standard run, so runs never overwrite each other."""
    taken = []
    for path in save_dir().glob("autosave-*.tzsave"):
        number = path.stem.split("-", 1)[1]
        if number.isdigit():
            taken.append(int(number))
    return f"autosave-{max(taken, default=0) + 1}"


def find_slot(slot: str, packs: tuple[str, ...] | None = None) -> SaveHeader | None:
    """The header of a slot made with these packs, if it exists."""
    return next((header for header, _path in list_saves(packs) if header.slot == slot), None)


def _advance_counters(engine) -> None:
    """Keep fresh ids above every id already in the loaded world."""
    from .sim import actors, jobs

    actor_ids = [npc.uid for npc in engine.npcs] + [engine.player.uid]
    actors._ids = itertools.count(max(actor_ids, default=0) + 1)
    job_ids = [job.uid for job in engine.jobs.jobs]
    jobs._ids = itertools.count(max(job_ids, default=0) + 1)
