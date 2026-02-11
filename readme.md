# S.T.A.L.K.E.R Terminal Zone — README

This repository is a small, system-driven foundation for a text-based survival sim inspired by STALKER. It focuses on A-Life (autonomous entities), environmental hazards (radiation, anomalies), and a CLI you can play and extend.

---
# S.T.A.L.K.E.R Terminal Zone — Developer & Player Guide

A lightweight, system-driven foundation for a text-based survival sim inspired by S.T.A.L.K.E.R. The project emphasizes A-Life (autonomous entities), environmental hazards (radiation, anomalies), and small, extensible map modules.

---

## Requirements
- Python 3.10+ (recommended)
- Optional: `colorama` for colored terminal output (used extensively by the HUD)

Install optional dependencies:

```bash
pip install colorama
```

Run the game (from the project root):

```bash
python main.py
```

Note for PowerShell users: Bash-style heredocs like `python - <<'PY'` do not work in PowerShell. Use `python -c "code"` or run a script file instead.

---

**Quick overview:** the codebase is intentionally modular: maps live under `maps/` (each map is a module that exposes `get_map()`), world logic is in `world.py`, actors in `entities.py`, simulation and PDA logging in `systems.py`, and game orchestration in `main.py`.

---

## Player-facing commands (current behavior)
- `look` — Describe the current location, its neighbors (with distance classification), and present NPCs. NPCs display as `Name [Faction]`.
- `move <Name>` — Move to a neighboring location by name. Matching is case-insensitive and accepts multi-word names.
- `scavenge` — Attempt to find loot at the current location. Locations apply per-location caps and a pity mechanic.
- `use <item>` — Use an inventory item (consumables consumed on use).
- `status` — Show HP, radiation, RU (currency), encumbrance, and current location.
- `pda` — Show recent A-Life log entries. The in-game PDA filters entries by your current map (level) while still allowing truly-global messages to appear.
- `buy <item>` / `sell <item>` — Trade if a trader NPC is present.
- `talk <npc name>` — Start conversation with a local NPC (name matching is fuzzy/case-insensitive).
- `inv` / `inventory` — List inventory items and weights.
- `help` — List available commands.
- `quit` / `exit` — Exit the game.

Notes:
- Every player action that changes world state advances the simulation tick; `SimulationEngine.tick()` processes NPC actions each tick.
- The `look` command now prints map nodes grouped by distance (LOCAL, NEARBY, DISTANT) using the BFS distance classification. Locations that transition to another map are tagged `[BORDER EXIT]`.

---

## Project layout & responsibilities
- `main.py` — Game bootstrap, REPL, HUD, and player-facing glue. Contains `Game.load_map(map_name)` which dynamically imports `maps.<map_name>` and places the player into the new map. `Game.move` performs case-insensitive neighbor lookup and triggers map transitions when landing on a location with `transition_to` set.
- `maps/` — Each module (e.g., `maps.cordon`, `maps.garbage`) exposes `get_map() -> ZoneMap`. Map builders should only construct and return a `ZoneMap` (no side effects). Map modules set `Location.transition_to = '<other_map_name>'` on border nodes when appropriate.
- `world.py` — `Location` and `ZoneMap`. `Location` now includes `transition_to` and helpers used by the HUD. `ZoneMap.display_map()` prints a BFS-classified view (LOCAL/NEARBY/DISTANT) and colors/labels locations using `FACTION_DISPLAY`.
- `entities.py` — `Entity`, `Player`, `NPC`. `display_name` formatting (`{name} [{faction}]`) is used across the UI and PDA logs.
- `systems.py` — `SimulationEngine`, `GlobalPDAFeed`, and other A‑Life helpers. By default `SimulationEngine.npcs` is empty at engine init and is cleared on map loads; spawn NPCs via `EntityManager` or map-specific spawn code.
- `items.py` — Item classes and definitions.
- `mechanics.py` — Environment effects (radiation, anomaly handling), protective item checks, and survival math.
- `run_heartbeat.py` — Non-interactive runner for A-Life heartbeat and smoke tests.

---

## Map modules (how to add a new map)
Create a new file under `maps/` (for example `maps/myzone.py`) and implement a `get_map()` function that builds and returns a `ZoneMap` instance. Minimal example:

```python
from world import ZoneMap, Location

def get_map():
    m = ZoneMap('myzone')
    m.add(Location('Outpost', description='Abandoned guard post', owner='Duty'))
    m.add(Location('Field', description='Overgrown field', owner=None))
    m.connect('Outpost', 'Field')
    # To make Outpost a border that transitions to 'otherzone':
    # m.locations['Outpost'].transition_to = 'otherzone'
    return m
```

The `Game.load_map('myzone')` API will dynamically import `maps.myzone` and use its `get_map()` result.

---

## PDA & logging
- The `GlobalPDAFeed` holds recent, bounded log entries. `Game.pda()` displays entries filtered by the player's current `level_name` so you see relevant local activity; some entries are explicitly global and will appear regardless of level.
- Developer note: many PDA log calls now use `entity.display_name` so faction info is consistent.

---

## Factions & display registry
- `FACTION_DISPLAY` (in `world.py`) centralizes faction labels and color metadata. `Location.color_label()` uses the registry and falls back to a neutral label when `owner` is missing.
- Hostility tagging in the HUD is driven by a canonical mapping (`FACTION_HOSTILE`) used by `world.py` and `systems.py`. Military factions may be hostile only after provocation (tracked on the `Player` as `has_attacked_military`). Bandits are always hostile by default.

---

## Tweak points (where to change behavior)
- World layout: edit or add `maps/*.py` modules or change map wiring in `main.py` (where maps are loaded for playtesting).
- NPC behavior: edit `entities.NPC.decide_action()` for behavior weights and new action types.
- Loot & items: change spawn, rarity, and item stats in `world.Location.scavenge()` and `items.py`.
- PDA granularity: update `systems.GlobalPDAFeed` to tag entries with canonical location strings for more precise filtering.

---

## Developer tips & tests
- Deterministic tests: seed RNG at startup (`random.seed(123)`) for reproducible runs.
- Quick non-interactive validation: run

```bash
python run_heartbeat.py
```

- Inspect maps and owners quickly from Python (PowerShell users: use `python -c`):

```powershell
python -c "import importlib, pprint; m = importlib.import_module('maps.cordon'); c = m.get_map(); pprint.pp(list(c.locations.keys()))"
```

---

## Common development tasks
- Add a new map: create `maps/<name>.py` with `get_map()`.
- Spawn NPCs for testing: use `EntityManager.spawn()` in a small script or add temporary spawn code in `main.py` during development.
- Add a REPL helper to load maps manually (developer option): implement a `loadmap <name>` command that calls `Game.load_map(name)`.

---

## Next recommended improvements
1. Tag every PDA log entry with a canonical location string to improve filtering and remote-log analysis.
2. Add a `loadmap` REPL command for fast manual map switching during testing.
3. Add pytest-based unit tests for `world.ZoneMap.find_path`, `Location.scavenge`, and deterministic NPC decisions.

---

If you'd like, I can (pick one):
- (A) update PDA log call sites to include canonical location tags, and run a smoke test, or
- (B) add a `loadmap` REPL command for manual testing, or
- (C) implement a small pytest harness for `ZoneMap` and `Location.scavenge`.

---

S.T.A.L.K.E.R Terminal Zone — Developer Guide
