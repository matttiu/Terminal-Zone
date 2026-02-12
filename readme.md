# S.T.A.L.K.E.R Terminal Zone — README

Lightweight, system-driven survival sim inspired by the S.T.A.L.K.E.R series. This repository provides an A-Life engine (autonomous NPCs), modular maps, an in-memory PDA feed for in-world events, and a text-based REPL interface for player interaction.

This README is organized for end users and committers to explain gameplay, developer responsibilities, and the recent A-Life refactor.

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

## Gameplay and controls (summary)

Common commands:
- `look` — Describe current location, neighbors, NPCs and corpses (always reflects post-tick state).
- `move <Name>` — Move to a neighboring location (advances the simulation tick).
- `scavenge` — Search the current node for items (now consumes a per-location resource pool).
- `use <item>` — Use an inventory item.
- `status` — Show HP, radiation, RU (currency), and inventory summary.
- `pda` — Show recent PDA events filtered by your current level.
- `talk <npc name>` — Initiate conversation with a nearby NPC.
- `fire <npc name>` — Attack a local NPC (advances the tick).
- `buy <item>` / `sell <item>` — Trade when a trader is present.
- `loot` — Loot a corpse at your current location (looks at `player.location.corpses`).
- `inv` / `inventory` — List inventory.
- `map` — Display a local map (LOCAL / NEARBY / DISTANT) using BFS distances.
- `help` — Print the command list.
- `quit` / `exit` — Exit the game.

Notes on behavior introduced by the refactor:
- The UI (commands like `look`, `map`, and HUD) always queries world state after the engine completes its tick. This prevents mid-tick inconsistencies ("ghost" NPCs) and ensures the display matches finalized NPC movements and combat for the turn.
- `loot` only inspects `player.location.corpses`, so corpses appear where the NPC actually died.

---

## Key refactor details (for committers)

These are the concrete, code-level changes and the rationale behind them.

- Unified turn resolution
    - `Game` now enforces the sequence: Player Input -> Engine Tick -> UI Refresh.
    - New helper `Game.end_turn_and_refresh()` centralizes the tick + HUD refresh flow. Player-facing commands that change world state (move, scavenge, fire, loot) call this helper.

- Corpse placement and looting
    - `NPC.die(engine=None)` was added in `entities.py`. When an NPC dies it creates a `Corpse` object and appends it to the current `Location.corpses` list so loot stays at the physical node where death occurred.
    - The engine-level death handler (`SimulationEngine.handle_death`) delegates to `NPC.die(engine=self)` when available and removes the NPC from `engine.npcs`.
    - `Game.loot()` inspects `player.location.corpses` only.

- Depletable resource pools
    - `Location` now exposes `resource_count: int` in `world.py`.
    - `Location.scavenge()` consumes one unit from `resource_count` on a successful find and returns `None` if the pool is depleted.
    - `SimulationEngine.tick()` performs a slow replenishment pass: each location has a 5% chance per tick to increment `resource_count` up to a cap of 3. This prevents infinite scavenge exploits and creates local scarcity dynamics.

- Faction-aware pathfinding
    - `NPC.decide_action()` accepts an optional `engine` parameter and contains logic to avoid choosing neighbor nodes that already contain 2 or more NPCs from factions that are hostile to the moving NPC (based on `FACTION_HOSTILE`).
    - If a direct step would enter a dangerous node, the NPC attempts to choose an alternative neighbor with fewer hostile occupants. This reduces suicidal crowd-charging into defended nodes.

- Stationary NPC enforcement
    - The population manager (`PopulationManager.maintain_population`) now explicitly skips any NPC with `is_stationary == True` so Traders and Guards are never despawned or migrated by quota balancing logic.

- PDA logging
    - `GlobalPDAFeed` entries are used to record meaningful world events. NPC deaths now produce a PDA-styled entry in the format: `"[LEVEL] NPC Name (Faction) was killed at Location."` when `NPC.die(engine=...)` is invoked.

---

## Developer notes — testing & verification

Run these scripts to exercise parts of the engine without interactive play:

```bash
python tools/run_20_ticks.py
python tools/run_transition_test.py
```

For focused checks:
- Seed RNG for deterministic runs: `python -c "import random; random.seed(42); import tools.run_20_ticks"`
- Inspect `player.location.corpses` after a combat sequence to ensure corpse placement is correct.
- Watch the PDA via `pda` command to verify death log format and resource replenishment messages.

---

## Where to change behaviours

- Movement and AI behavior: `entities.py` (`NPC.decide_action`, `NPC.move`).
- World data and scavenge rules: `world.py` (`Location`, `scavenge`).
- Engine loop, population and replenishment logic: `systems.py` (`SimulationEngine`, `PopulationManager`).
- Player-facing orchestration + unified turn helper: `main.py` (`Game.end_turn_and_refresh`).

---

If you are committing changes that affect A-Life behavior, ensure you include a short note in the commit message describing which of the above systems were modified (turn resolution, corpse handling, resources, pathfinding, population manager, PDA logs).

---

License and credits remain unchanged.

---


## Map files and format

Maps are Python modules in the `maps/` directory and must expose a `get_map()` function returning a `ZoneMap` instance. Keep maps declarative: do not run side-effect code at import time.

Minimal example (`maps/example.py`):

```python
from world import ZoneMap, Location

def get_map():
    m = ZoneMap('example')
    a = Location('Outpost', description='Abandoned guard post', owner='Duty')
    b = Location('Field', description='Overgrown field')
    # optionally pre-seed resource_count for testing
    a.resource_count = 2
    b.resource_count = 1
    m.add_location(a)
    m.add_location(b)
    m.connect('Outpost', 'Field')
    # transition_to links to a different map name (load handled by Game)
    # a.transition_to = 'otherzone'
    return m
```

Location attributes to consider when authoring maps:
- `name` (str): unique node identifier.
- `description` (str): flavor text.
- `is_shelter` (bool): shelters influence NPC behavior and combat avoidance.
- `owner` (str | None): optional faction owner string used by spawners and UI.
- `transition_to` (str | None): other map name to load when a player steps on this node.
- `resource_count` (int): starting depletable resources at this node (scavenge consumes units).
- `corpses` (list): runtime list of `Corpse` objects (don't populate statically).

When adding transitions between maps that differ in node names, extend the game's `MIRROR_NODES` mapping in `main.py` so exits resolve to appropriate entry names in the destination map.

---

End of configuration and map notes.

S.T.A.L.K.E.R Terminal Zone — Developer & Player Guide
