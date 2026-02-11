# S.T.A.L.K.E.R Terminal Zone — README

This repository is a small, system-driven foundation for a text-based survival sim inspired by STALKER. It focuses on A-Life (autonomous entities), environmental hazards (radiation, anomalies), and a CLI you can play and extend.
# S.T.A.L.K.E.R Terminal Zone — README

Lightweight, system-driven survival sim inspired by the S.T.A.L.K.E.R series. This repository provides an A-Life engine (autonomous NPCs), modular maps, an in-memory PDA feed for in-world events, and a text-based REPL interface for player interaction.

This README is organized for both end-users and developers so you can run, play, and extend the project quickly.

---

## Quick start (end user)

Requirements:
- Python 3.10 or newer
- Optional: `colorama` for colored terminal output

Install optional dependency:

```bash
pip install colorama
```

Run the game:

```bash
python main.py
```

Windows note (PowerShell): avoid Bash heredocs; use script files or `python -c "..."`.

---

## Player guide (commands)

Enter commands in the REPL. Key commands and behavior:

- `look` — Describe the current location, neighbors, and present NPCs.
- `move <Name>` — Move to a neighboring location (case-insensitive, accepts multi-word names). Movement advances the simulation tick.
- `scavenge` — Search the current node for items (per-location caps and a pity mechanic apply).
- `use <item>` — Use an inventory item (consumables are removed when used).
- `status` — Show HP, radiation, RU (currency), and inventory summary.
- `pda` — Show recent PDA events filtered by your current level.
- `talk <npc name>` — Start dialogue with a nearby NPC.
- `fire <npc name>` — Fire your equipped weapon at a local NPC (consumes ammo, advances tick).
- `buy <item>` / `sell <item>` — Trade if a trader NPC is present.
- `loot` — Loot a corpse at your location.
- `inv` / `inventory` — List inventory and weights.
- `map` — Display a local map (LOCAL / NEARBY / DISTANT) based on BFS distances.
- `help` — Print the command list.
- `quit` / `exit` — Exit the game.

Gameplay tips:
- Actions that change the world call `SimulationEngine.tick()` which processes NPCs and resolves events.
- Border nodes can have `transition_to = '<map_name>'`; when you step on one the game will import the target map and attempt to place you at the corresponding entry node (using a mirror table when names differ).

---

## Developer guide (overview)

Primary files and roles:

- `main.py` — REPL, HUD, `Game` orchestration, dynamic map loading, and player-facing logic.
- `world.py` — `Location`, `ZoneMap`, BFS helpers, and map display utilities.
- `entities.py` — `Entity`, `Player`, `NPC`; AI decision entry point is `NPC.decide_action()`.
- `systems.py` — `SimulationEngine`, `GlobalPDAFeed`, `PopulationManager`, and other A-Life systems.
- `items.py` — Item classes and item-specific behavior.
- `mechanics.py` — Environment effects (radiation, anomalies) and survival calculations.
- `maps/` — Map modules; each exposes `get_map()` which returns a `ZoneMap` instance.
- `tools/` — Small non-interactive scripts for testing (e.g., `run_20_ticks.py`, `run_transition_test.py`).

Design notes:
- Maps are pure data and shouldn't perform side effects during import.
- PDA is in-memory to avoid hot-path disk writes; add a pluggable backend if you need optional persistence.

---

## Adding maps and transitions

To add a new zone, create `maps/<name>.py` and implement `get_map()` returning a `ZoneMap`. Example:

```python
from world import ZoneMap, Location

def get_map():
    m = ZoneMap()
    m.add(Location('Outpost', description='Abandoned guard post', owner='Duty'))
    m.add(Location('Field', description='Overgrown field'))
    m.connect('Outpost', 'Field')
    # For inter-map transitions:
    # m.locations['Outpost'].transition_to = 'otherzone'
    return m
```

When a player steps on a `transition_to` node, `Game` imports `maps.<otherzone>` and attempts to re-sync the player's position to the corresponding entry node (a `MIRROR_NODES` mapping helps resolve name mismatches).

---

## PDA and logging

`GlobalPDAFeed` stores recent events in-memory. `Game.pda()` filters entries by `player.level_name` so players only see local signals by default. If needed, implement an optional logging backend that subscribes to the PDA feed instead of writing in tight loops.

---

## Testing and debugging

Useful commands:

```bash
python tools/run_transition_test.py
python tools/run_20_ticks.py
```

Developer tips:
- Seed RNG for reproducible tests: `random.seed(42)`.
- Use small harness scripts in `tools/` to exercise parts of the engine without interactive play.

---

## Extension ideas

1. Pluggable logging backend that can be enabled for persistent recording.
2. Add pytest unit tests for `ZoneMap.find_path`, `Location.scavenge`, and deterministic NPC behaviors.
3. Developer shortcut REPL commands (`loadmap <name>`, `spawn <name> at <loc>`) for rapid iteration.

---

If you'd like, I can implement any of the extension ideas, add unit tests, or scaffold a contributor guide.

S.T.A.L.K.E.R Terminal Zone — Developer & Player Guide
1. Tag every PDA log entry with a canonical location string to improve filtering and remote-log analysis.
