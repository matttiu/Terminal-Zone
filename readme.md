# S.T.A.L.K.E.R Terminal Zone — README

This repository is a small, system-driven foundation for a text-based survival sim inspired by STALKER. It focuses on A-Life (autonomous entities), environmental hazards (radiation, anomalies), and a CLI you can play and extend.

---

## Requirements
- Python 3.10+
- Optional: `colorama` for colored terminal output

Install the optional dependency:

```bash
pip install colorama
```

Run the game:

```bash
python main.py
```

## How to play — Commands
- `look` — Describe current location, neighbors, and list NPCs present. NPC format: `Name [Faction] (Loot: N items)`.
- `move <Name>` — Move to a neighboring location by name (case-sensitive to map names).
- `scavenge` — Search current location for loot. There is a per-location attempt cap and a pity system that increases chance for consolation loot after failures.
- `use <item>` — Use an item from your inventory (e.g., `use Medkit`). Consumable items are removed on use.
- `status` — Shows HP, Rads, RU (rubles), Inventory, and Location.
- `pda` — Shows recent A-Life logs (default last 15 entries).
- `buy <item>` / `sell <item>` — Trade with a trader NPC if present (uses numeric RU currency).
- `talk <npc name>` — Fuzzy-match a local NPC and view dialogue (does not advance time).
- `inv` or `inventory` — List your inventory items.
- `help` — Show available commands.
- `quit` / `exit` — Exit the game.

Notes:
- Every successful player action (move, scavenge, buy/sell) advances the world tick; NPCs act each tick.
- Traders are anchored: they do not wander.

---

## File map and where things live
- `main.py` — Game bootstrap, REPL, HUD and player-facing UI. Key functions:
	- `Game.display_hud()` — shows vitals and present NPCs
	- `Game.look()` — detailed location description and NPC list
	- `Game.scavenge()` — player scavenge action + scavenge-pity logic
	- `Game.buy()` / `Game.sell()` — trader interactions using `player.money`

- `world.py` — Spatial world model:
	- `Location` — node attributes: `name`, `description`, `radiation`, `anomaly_risk`, `is_shelter`, `neighbors`, and `scavenge()` which returns `Item` or `None`.
	- `ZoneMap` — holds `Location` objects and provides `find_path()` (BFS) and helper accessors.

- `entities.py` — Entity models and AI decisions:
	- `Inventory` — weight-limited item container; methods `add()`, `remove()`, `get_item_by_name()`.
	- `Entity` — base actor: `name`, `health`, `rads`, `location`, `inventory`, `move()`.
	- `Player` — `move_to()` convenience.
	- `NPC` — `decide_action(zone_map)` returns an `Action` (move, scavenge, idle). Behavior weights and wounded shelter-seeking are here.

- `items.py` — Item definitions:
	- `Item` base class: `name`, `weight`, `value`, `is_consumable`, and `use(entity)`.
	- Examples: `Medkit`, `Vodka`, `Artifact`, `Weapon`, `Armor`, `Makarov`, `Gasmask`, `Bullet`.

- `systems.py` — A-Life simulation and logging:
	- `SimulationEngine.tick()` — advances the world, iterates `self.npcs`, calls `decide_action()`, handles movement, scavenging, environment effects, anomalies, and PDA logging.
	- `GlobalPDAFeed` — bounded event log used by the HUD and `pda` command.
	- `EntityManager` — helper to spawn NPC groups.

- `mechanics.py` — Environment & survival rules:
	- `process_environment(entity, pda_feed)` — applies radiation and item protections (gas mask), damage over time.
	- `check_anomaly(entity, pda_feed)` — probabilistic anomalies that may damage entities.

Auxiliary:
- `run_heartbeat.py` — non-interactive A-Life heartbeat runner used for simulation validation.

---

## Design & data flow (how the simulation works)
1. The player and NPCs hold references to `Location` objects from the `ZoneMap`.
2. `main.Game` constructs the map, player, and `SimulationEngine`, and spawns NPCs with `EntityManager`.
3. Each player action that changes state triggers `engine.tick()`.
4. `SimulationEngine.tick()` loops all `self.npcs` once per tick. For each NPC it:
	 - Ensures a `uid` exists (used for debugging/identification).
	 - Calls `NPC.decide_action(zone_map)` which may mutate `npc.location` (movement) or return `Action.SCAVENGE`.
	 - If scavenging, the engine attempts to get an `Item` from `Location.scavenge()` and add it to the NPC's `inventory`.
	 - Calls `mechanics.process_environment()` and `mechanics.check_anomaly()` which append PDA entries as needed.
5. The `GlobalPDAFeed` stores human-readable timestamps (`T{turn}`) and is read by `Game.pda()`.

---

## Tweak points (what to change and where)
- Change world layout and radiation:
	- Edit `main.py` where `ZoneMap()` is constructed; add `Location` instances and use `map.connect()`.
- Adjust NPC behavior:
	- `entities.NPC.decide_action()` controls weights and wounded shelter logic. Modify probabilities or add new `Action` types.
- Loot & item tuning:
	- `world.Location.scavenge()` contains the basic loot table and probabilities. Replace with region/rarity tables there.
	- `items.py` defines item weights/values/effects.
- Economy & trading:
	- `main.Game.buy()` and `sell()` handle RU transactions. Change price logic by altering item `value` fields in `items.py` or the buy/sell math.
- A-Life frequency:
	- `SimulationEngine.tick()` is called once per player action. To decouple time, call `tick()` on a timed loop or adjust how often player actions advance the clock.

---

## Developer tips & debugging
 - To reproduce deterministic behavior for testing, seed Python's RNG (`random.seed(123)`) early (e.g., at top of `main.py`).
 - Use `run_heartbeat.py` for short non-interactive simulation runs and validation.
- To inspect NPC state, add temporary printouts in `SimulationEngine.tick()` or use breakpoints in a debugger.

## Example edits (quick recipes)
- Add a new armor item with radiation protection:
	1. Open `items.py` and add a new `class HeavyArmor(Armor): ...` with `rad_protection` set.
	2. Spawn it on a Location by adding it to the trader stock in `main.py` or creating a location-specific spawn.

- Make NPCs prefer scavenging over moving:
	1. Open `entities.py` and edit the weight thresholds in `NPC.decide_action()` (e.g., make scavenge < 0.6, move 0.3).

---

## Tests & automation
- Run the heartbeat simulation for non-interactive validation:

```bash
python run_heartbeat.py
```

For CI or more robust testing, consider adding `unittest` or `pytest` suites that seed RNG and assert deterministic outcomes.

---

S.T.A.L.K.E.R Terminal Zone — Developer Guide
