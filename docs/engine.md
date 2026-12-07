# Engine guide

How the code is put together: the layers, the turn contract, the AI, the
systems, saves and front ends, and how to add a feature and test it. Back to
the [readme](../readme.md). Content authors want the
[modding guide](modding.md) instead.

1. [Architecture](#1-architecture)
2. [The turn contract](#2-the-turn-contract)
3. [How one NPC decides what to do](#3-how-one-npc-decides-what-to-do)
4. [A-Life systems in detail](#4-a-life-systems-in-detail)
5. [Adding a feature to the engine](#5-adding-a-feature-to-the-engine)
6. [Conventions and gotchas](#6-conventions-and-gotchas)
7. [Testing and verification](#7-testing-and-verification)
8. [Glossary](#8-glossary)

---

## 1. Architecture

Three layers, one direction of dependency. `ui` may use `sim` and `model`; `sim`
may use `model`; `model` may use `content.schema`. Nothing points back up.

```
                 main.py
                    |
       loads a pack via engine/content/loader.py
                    |
                    v
             +--------------+
             |   Content    |   the entire world, parsed and cross-checked
             +--------------+
                    |
        +-----------+-----------+
        v                       v
  SimulationEngine   <------>   Game (ui)
   owns world state             reads it, never mid-tick
```

**`engine/content/`** — turns JSON into a `Content` object.
- `schema.py` wraps every field read so a bad value reports its own JSON path.
- `loader.py` resolves `requires`, merges packs, then **cross-validates**: every
  id one section borrows from another is resolved at load.
- `registry.py` is `Content` — the only object the simulation is handed.

**`engine/model/`** — passive typed objects. `parse_*` functions here are the
only code that reads raw JSON. Mostly frozen dataclasses.

**`engine/sim/`** — the living world. `engine.py` owns the tick; everything else
is a system it calls.

**`engine/ui/`** — presentation. Never mutates world state except through engine
methods.

**`engine/editor/`** — `--editor`, the browser content editor. Standard
library only; it edits the JSON and leans on `content/loader.py` to check every
change. Its field list, `editor/catalog.py`, must know every field the loader
reads (`tests/test_catalog.py` fails otherwise): when you add a content field,
add it there too. See the [editor guide](editor.md#how-it-works).

**Top-level modules:** `save.py` (save files), `settings.py` (player
preferences), `scaffold.py` (`--new-pack`), `paths.py` (finds `content/` from a
checkout, a pip install or the exe), `log.py`, `rng.py`, `errors.py`.

### Key types

| Type | Where | Is |
| --- | --- | --- |
| `Content` | `content/registry.py` | The loaded world. Lookups, item creation, loot rolls. |
| `ZoneMap` / `Location` | `model/world.py` | A level and its nodes. BFS pathfinding lives here. |
| `Role` | `model/roles.py` | An AI personality. |
| `EntityTemplate` | `model/templates.py` | An NPC blueprint. |
| `ItemDef` / `Item` | `model/items.py` | Definition vs. a carried stack. |
| `FactionRegistry` | `model/factions.py` | Relations and reputation. |
| `SimulationEngine` | `sim/engine.py` | World state and the tick. |
| `Npc` / `Player` | `sim/actors.py` | Actors. NPCs hold goal state; the AI decides. |
| `Brain` / `WorldView` | `sim/ai.py` | Decisions, and the slice of world they can see. |
| `JobBoard` / `Job` | `sim/jobs.py` | Offers, the player's journal, completion and payment. |
| `Difficulty` | `model/balance.py` | The preset in play; the engine's `difficulty` property. |
| `Game` | `ui/game.py` | One game in progress and the turn contract. |
| `Session` | `ui/session.py` | Title menu, new game, load, what happens after death. |
| `Frontend` | `ui/frontend.py` | Where output goes: full screen, plain, or recorded. |

### From `main.py` to a turn

```
main.py
  loader.load(pack)                    -> Content (or exit 2 with the ContentError)
  choose_frontend(plain, ascii)        -> ScreenFrontend if the terminal is big enough, else PlainFrontend
  frontend.run(Session(content, seed, frontend))
      Session.main_menu()              continue / new / hardcore / load / quit
      Session.new_game(mode, difficulty) or Session.load(path)
          -> Game(content, frontend, engine, mode, difficulty)
      frontend.play(game)              read a line, game.execute(line), redraw, repeat
      Session.after_death() / back to the menu on quit
```

**The game never prints.** `Game.say()` adds a line to the log, `Game.show()`
puts a renderable in the main panel, `Game.warn()` is a say in the warning
colour. The frontend decides how those appear: `ScreenFrontend` redraws the
full layout each turn, `PlainFrontend` prints them in order, and
`RecordingFrontend` (used by `Game.headless()`, the tests and the bots) keeps
them in lists. Anything you build must work with all three.

## 2. The turn contract

A tick is **atomic** and always runs in the same order:

```
SimulationEngine.tick()
  0. turn += 1
  1. environment on the player          radiation, then anomaly
  2. _phase_environment()               same for every NPC; deaths resolve now
  3. _phase_decisions()                 each NPC acts, one map at a time
  4. _phase_engagement()                who is shooting at whom
  5. _phase_combat()                    everyone with a target takes one shot
  6. _phase_upkeep()                    resources, restock, population, reinforcements
  7. pda turn := turn + 1               so player actions log against the next turn
```

**The UI only reads world state after a tick completes.** Every command that
changes the world calls `Game.advance()` exactly once, at the end. This is what
prevents the "ghost NPC" class of bug, where a display half-way through a turn
shows people who have already moved or died.

Decisions are made per map with a `WorldView` — a frozen picture of that map's
occupancy — so each NPC sees a coherent world rather than a half-updated one.

## 3. How one NPC decides what to do

`Brain.decide(npc, view)` in `engine/sim/ai.py`, in strict order. Each step can
end the turn; the first that does, wins.

```
 1. Dead or nowhere?                     -> nothing
 2. Self-care          role.can_use_items       use a heal / rad-cure item
 3. Trigger retreat    survival.retreat_below_health
 4. Retreating?        retreat_ticks > 0        run for shelter
 5. Loot bodies        role.loots_corpses       strip a corpse here
 6. Immobile?          not role.can_move        idle
 7. Seek shelter       survival.seek_shelter_*  hurt or irradiated
 8. Go to market       trade.offload_above_*    sell, then buy ammo
 9. Migrate            migration.chance         head for a border, cross it
10. Tether             tether.*                 drift home
11. Continue goal      goal_ticks > 0           keep at it
12. Roll a new goal    weights[context]         then act on it immediately
```

**Movement safety** applies throughout: `avoid_hostile_owned_nodes` and
`avoid_hostile_crowd_size` filter candidate destinations. If pathing would step
into an unwelcome node, the AI looks for a tolerable neighbour that does not lose
ground before committing to it. If it is boxed in, it accepts the risk.

**Nothing here contains a number.** Every threshold is `npc.role.<something>`.
That is the invariant to preserve when editing this file.

A few behaviours sit outside the numbered steps: when a storm warning is out,
NPCs not on a storm-proof node head for the nearest one; NPCs never pick a
shelter or market held by a faction hostile to them (`_welcome` in `ai.py`); and
`hazard_immune` templates ignore radiation, anomalies and storms.

## 4. A-Life systems in detail

### Gear circulates

A firefight leaves bodies with their kit on them. `loots_corpses` NPCs strip
them; `trade.offload_above_value` sends a laden stalker to a `market` node; on
arrival they **actually sell** to the trader, whose purse is finite.

Observed in play: `Dmitri 'Nail' sold 6 item(s) to Barkeep for 601 RU`, dropping
Barkeep's purse from 700 to 57. Walk in after that and he cannot afford your
salvage until his next restock. Corpses left standing after 500 turns dropped
from ~120 to under 10.

NPCs keep their weapon, its ammunition, armour and medicine, and sell the rest.

### Migration

`migration.chance` sends an NPC to a border node; crossing re-anchors them on the
far side, where the tether finds them a new home. From then on they count toward
that map's population.

This interacts with quotas in a way worth understanding: the source map is now
under quota and backfills, and the destination culls once it exceeds its
allowance plus `migrant_tolerance`. Total population stays flat while individuals
genuinely move.

### Population

Each map declares its own population. Per check, `Population.maintain`:
1. counts living NPCs by template on that map;
2. spawns deficits, throttled by `max_spawns_per_check`;
3. culls anything above its **allowance** — quotas *plus* the setpieces its
   locations place, so a market garrison is never mistaken for surplus;
4. re-establishes dead setpieces whose `respawn_turns` have elapsed;
5. rolls ambient wildlife on tagged nodes.

Never culled: `unique` templates, `stationary` roles, anyone on the player's node.
Nothing spawns on the player's node either.

### Reputation

Attacking someone worsens how their faction sees you, and `spreads_to_allies`
propagates it. The player is a distinct reputation subject, so shooting your own
faction still counts. Turning hostile is permanent for the run.

### Rumours

See [rumours in the modding guide](modding.md#11-dialogue-and-rumours). `RumourMill.gather` inspects the PDA feed's
**structured data** — not its prose — plus live occupancy, terrain and trader
state, and returns weighted facts. Recent events weigh more.

### Combat

`sim/combat.py` is the only attack path, for NPCs and the player alike.
`hit_chance()` starts from `combat.base_hit_chance`, multiplies by the weapon's
`accuracy`, adds `aim_bonus` if the shooter aimed, subtracts the target's cover
(the node's `cover` or `combat.cover_bonus`), the wounded, night and exhaustion
penalties, and the difficulty's `enemy_accuracy` when the target is the player,
then clamps to `min_hit_chance`/`max_hit_chance`. A hit rolls damage with
`hit_variance`, applies armour, the difficulty's `damage_taken` for the player,
and may open a bleeding wound (`bleed_chance`). With `base_hit_chance` 1.0 and
`bleed_chance` 0 (the classic pack), none of this changes anything.

### Clock, needs and storms

`sim/clock.py` turns the turn count into a time of day when
`world.minutes_per_turn` is set. `environment.py` adds hunger and fatigue each
turn (scaled by the difficulty's `needs`), and applies starvation, bleeding and
belted relics' `per_turn` effects. `sim/storms.py` runs a state machine:
`calm` -> `warning` (for `warning_turns`) -> `active` (for `duration`) -> calm,
damaging anyone not on a `storm_proof` node (shelter, or an underground map)
and reseeding artifacts when it ends.

### Jobs

`sim/jobs.py`. `JobBoard.offers(giver)` builds up to three offers per giver
from the giver template's `jobs` list, refreshing every 60 turns. Story jobs
whose `requires` are met and that nothing `excludes` always appear. Building an
offer resolves it against the live world: a `kill` job picks a real living NPC,
a `deliver`/`visit`/`stash` job picks a real node (nearby preferred). After each
tick `JobBoard.update()` marks jobs ready, failed (target gone, time out) or
complete; `turn_in()` pays (reward scaled by the difficulty's `rewards`),
grants renown and goodwill, and returns an ending text when there is one.
`Game` shows the ending screen and stops the run.

### Radio, signs and notes

`engine/sim/comms.py` (`engine.comms`) turns the tick's PDA events into radio
lines from real NPCs: deaths, fights, finds, restocks, storms, the player's
kills, regions and rank, plus ambient talk and replies. It reads the
structured `data` every event carries, so add fields there (not to the text)
when a new line needs them. It also keeps the player's contacts and the calls
for help (`Distress`): a call is checked the moment the player arrives
(`player_arrived`, before the tick moves anyone) and again every tick. All
wording comes from the pack's `comms.json` (`engine/model/comms.py`); a pack
without chatter gets only the PDA's own notices.

`engine/sim/stories.py` holds `Stories` (`engine.stories`): traces left at
places from the same events (graves, carcasses, blood trails, firefights,
footprints), shown by `signs()`; ambience lines; notes and the hidden stashes
they point to. `PersonalStashes` (`engine.stashes`) is the player's stash
boxes.

Each has its own random stream, seeded from the run, so turning chatter on or
off never changes how a seeded world plays out.

### Saves

`engine/save.py`. A save file is the 8-byte magic `TZSAVE1\n`, one line of JSON
header (slot, packs, mode, turn, clock, place, time saved), then a gzip-compressed
pickle of the whole `SimulationEngine`, including the content it was built from.
That is why a save keeps working when the pack changes, and why saves must not
be shared: unpickling runs code. `load_game()` restores and calls
`_advance_counters()` so ids issued after loading don't collide. Files are
written to a temp name and renamed, so a crash mid-save can't destroy the old
one. Hardcore mode saves on new game, region crossing, sleep and quit, and
deletes the slot on death.

Anything you add to the engine's state is saved automatically, as long as it
pickles (no open files, lambdas or generators). Give new attributes a default
when reading old saves: `getattr(engine, "new_thing", default)` or
`engine.__dict__.setdefault(...)`, as `hints.py` does.

Systems added after saves existed are created on load by
`SimulationEngine._install_late_state()`, which `restore()` calls. New
attributes on slotted classes (locations, corpses) are read with `getattr` and
a default; new attributes elsewhere are class-level defaults. Follow the same
pattern and an old save never breaks.

### Hints and settings

`ui/hints.py` is a list of `(key, applies(game), text(game))`. After each
command `hints.check()` shows the first unseen hint whose condition holds and
records its key in `engine.hints_seen`, so it is per save. To add one, append a
tuple; conditions should read state, never change it, and are wrapped so an
error just means "not now".

`engine/settings.py` reads `~/.terminal_zone/settings.json` (`TZ_HOME`
overrides the folder). Unknown keys and broken files are ignored, so adding a
setting means adding it to `DEFAULTS` and reading it with `settings.get()`.

## 5. Adding a feature to the engine

The usual shape of a change is **two edits**: a field on a content schema, and a
mechanism that reads it.

Worked example — *"NPCs should sometimes drop something when they flee"*:

1. **Schema.** Add `drop_chance` to `Role` in `model/roles.py`: the dataclass
   field, and the `s.get_number(...)` line in `parse_roles`. Add the key to
   `ROLE_KEYS` or it will be rejected as unrecognised.
2. **Mechanism.** In `sim/combat.py` or `sim/engine.py`, where break-contact is
   handled, read `npc.role.drop_chance` and move an item to
   `location.ground_items`.
3. **Content.** Set `"drop_chance": 0.2` on the roles that should do it.
4. **Verify.** `--validate`, then `--simulate 400` across a few seeds.

Adding a **command**: write `command_x(game, argument)` in `ui/commands.py` and
add one row to `build_commands()`. Help and tab completion come from the table.
Commands never print: use `game.say(...)` for log lines and `game.show(view)` to
put a screen in the main panel.

Adding an **item effect**: add a function to `EFFECT_OPS` in `model/items.py`.
It becomes available to content immediately, and validation will start accepting
it by name.

Adding a **rumour kind**: emit facts in `sim/rumors.py`, add the constant, and
add phrasings in content. Kinds with no phrasings are silently unused, so old
packs keep working.

Adding a **system** (like storms or hunger): put its numbers in a new
`balance` block with a dataclass and parser in `model/balance.py`, default it
to **off**, and call it from the tick. Old packs must play exactly as before,
and `tests/packs/systems` (the pack with everything on) should get a test that
switches it on. Then document it in `docs/modding.md`.

Adding a **screen**: a function in `ui/render.py` returning a rich renderable,
shown with `game.show()`. Check it in both terminals with
`python -m tools.screenshot` and `--plain`.

## 6. Conventions and gotchas

**Fail loudly.** Content errors raise `ContentError` naming file and field.
Never `except: pass`. The previous version of this codebase swallowed exceptions
everywhere and it made every bug cost ten times what it should have.

**No unread fields.** If a schema accepts a key, something must read it. A field
that is accepted and silently ignored is worse than one that errors — the author
believes it works. (Two such fields were found and removed while writing these
docs.)

**Seeded randomness only.** Draw from `engine.rng.Rng`, never the global
`random`, or `--seed` stops reproducing runs.

**Ids are lowercase.** `schema.get_id` normalises. Compare ids to ids, never to
display names.

**Logging is for the log.** `engine/log.py` writes to `~/.terminal_zone/tz_debug.log` (`TZ_LOG_FILE` overrides). Anything
the player should see goes through the UI layer.

**Location identity.** Nodes are compared with `is`, not by name — two maps may
both have a node called `checkpoint`. Use `npc.location is player.location`.

**`display_name` vs `name`.** `display_name` folds in `display_type`
(`Blighted Runt (Blind Dog)`), which is right for logs and wrong for lists that
already print the type separately.

**Effects, not ids.** NPCs choose medicine by looking for a `heal` effect. Never
hardcode `"medkit"`.

**`Location` has `__slots__`.** A new location attribute must be added to the
slots, or assigning it raises `AttributeError`.

**Dead NPCs linger.** `engine.npcs` still holds NPCs that died this tick until
cleanup; check `npc.alive` when counting.

**Never touch the player's real home folder in tests.** The test suite and the
bots set `TZ_HOME` to a temporary folder. Do the same in anything new that
saves.

**Turn attribution.** The PDA's turn counter is set to `turn + 1` at the end of
each tick, so a player action logs against the turn it will resolve in.

## 7. Testing and verification

```bash
pip install -e ".[dev]"                                    # pytest
python -m pytest                                           # the test suite (under a minute)
python -m tools.monkey --games 40 --steps 500              # random-input crash hunt
python -m tools.survivor --games 20 --turns 1500           # careful-player balance bot
python -m tools.screenshot --size 100x30 "go 1" "map"      # see the screen as text
python main.py --validate                                  # content resolves
python main.py --content content/core --validate           # the classic pack still loads
python main.py --content content/dark_valley --validate    # layering works
python main.py --simulate 500 --seed 1                     # A-Life is stable
```

| Test file | Covers |
| --- | --- |
| `test_content.py` | Loading, merging, validation errors, every shipped pack. |
| `test_simulation.py` | Ticks, population, migration, multi-seed stability. |
| `test_game.py` | Commands, rendering, confirmations, the turn contract. |
| `test_systems.py` | Every optional system, against `tests/packs/systems`. |
| `test_hollow.py` | The default world: reachability, the story paths and all three endings. |
| `test_product.py` | Difficulty, hints, settings, `--new-pack`, saves. |
| `test_playtest.py` | Regressions from real playtests: paging, help, saves, quest markers, fights. |
| `test_monkey.py` | A short monkey run in the suite. |
| `test_editor.py` | The content editor: format-preserving writes, checks, saves and backups, rename and references, mods, the wizard, the web API and live runs. |
| `test_catalog.py` | The editor's field list matches the loader's key lists and rule dataclasses. |
| `test_schemas.py` | Every shipped pack file fits its exported JSON Schema and uses only fields the editor knows. |

**The tools.** All three take `--pack <folder under content/>` (default
`hollow`) and a `--seed`.

- `tools.monkey` sends random and malformed commands and fails on any
  exception. Use it after any UI or command change.
- `tools.survivor` plays like a careful human (cover, bandages, food, sleep,
  shelters in storms, selling salvage) and reports how many runs survive, the
  median turns lived and the causes of death. If careful play keeps dying to
  the same thing, that thing is overtuned. The Hollow on Runner: about 70% of
  runs survive 1500 turns.
- `tools.screenshot` renders the full-screen layout after a list of commands,
  so you can check a screen without a terminal (`--size WxH`, `--pack` accepts
  a path).

Sample `--simulate` report for The Hollow:

```
Simulated 500 turns (seed 1).
  population: 151 -> 175
  by map:     ashwood=25, deep=1, fenline=20, glasslands=24, hollowtown=26, meridian=16, saltmarsh=18, spillway=17, underworks=9, yards=19
  by faction: choir=14, corps=33, fauna=40, jackal=22, ledger=7, meridian=21, runner=38
  corpses left: 23   depleted nodes: 11
  nodes occupied: 70/137
  pda events: 250
```

**How to read it:**

| Line | Healthy | Bad sign |
| --- | --- | --- |
| `population` | Stays near the sum of quotas | Runaway growth = a template escaping its allowance. Collapse = something killing faster than it spawns. |
| `by faction` | Roughly matches quotas | One faction climbing means migration or reinforcement is unbalanced. |
| `corpses left` | Low, if `corpse_decay_turns` is set | Growing = decay is off, or nothing is looting. |
| `nodes occupied` | Most of the map | Collapse means something is herding everyone into a corner. |
| `depleted nodes` | A handful | All of them = scavenging outpaces regen. |

**Always run several seeds.** A-Life is stochastic; one run proves nothing.
Across seeds at 500 turns The Hollow holds a population of about 170-176 and
67-74 of 137 places occupied (the Deep stays nearly empty on purpose).

Before committing an engine change: run the tests and the monkey, validate all
three packs, simulate several seeds, run the survivor if you touched combat or
survival, then actually play a few turns in a real terminal.

The test suite includes a check that every shipped pack still loads; a mod
written against an older version should keep working, because every new
content field is optional.

### Building a release

```bash
pip install -e ".[build]"     # PyInstaller
python tools/build_exe.py     # dist/TerminalZone/ and dist/TerminalZone-<version>-windows.zip
```

The build is a folder, not a single file: `TerminalZone.exe`, `_internal/`
(Python and libraries), and `content/`, `docs/` and a `README.txt` copied
beside it. `content/` stays outside the exe on purpose so players can mod it;
`engine/paths.py` makes the frozen exe look there. The script smoke-tests every
shipped pack through the built exe before zipping.

To publish: bump `__version__` in `engine/__init__.py` and `version` in
`pyproject.toml`, add a `CHANGELOG.md` section, commit, then push a matching
tag (`git tag v2.0.3 && git push origin v2.0.3`). `.github/workflows/release.yml`
runs the tests, builds on Windows and attaches the zip to a GitHub Release, using
that version's changelog section as the notes. It refuses a tag that doesn't
match `__version__`.

## 8. Glossary

| Term | Meaning |
| --- | --- |
| **A-Life** | Autonomous life: the world simulating itself independently of the player. |
| **Actor** | Anything alive that occupies a node — `Player` or `Npc`. |
| **Allowance** | How many of a template a map should hold: quotas plus setpieces. |
| **Content pack** | A directory with a `manifest.json`. The unit of modding. |
| **Effect** | One operation an item performs (`heal`, `add_rads`, …). |
| **Gateway** | A node with a `transition` — a border crossing. |
| **Hardcore** | One-life mode: autosave only, save deleted on death. |
| **Job** | A contract from a giver: kill, fetch, deliver, visit or stash. |
| **Renown** | Points from jobs and kills that set the player's rank. |
| **Storm-proof** | A shelter, or any node on an `underground` map. |
| **Goal** | An action a role commits to for some turns. |
| **Home** | The node an NPC is tethered to; nearest node its faction owns. |
| **Loadout** | A list of items something spawns with. |
| **Map / level** | One JSON file describing a graph of locations. |
| **Node / location** | One place in a map. |
| **Quota** | How many of a template a map wants. |
| **Role** | An AI personality: thresholds, goals, weights. |
| **Rumour** | A true fact about the world, phrased by content. |
| **Setpiece** | An entity placed on a specific node by the map. |
| **Stack** | An `Item` instance; stackables carry a `count`. |
| **Tag** | A free-form label on a node. How AI finds *kinds* of places. |
| **Template** | A blueprint for an NPC. |
| **Tether** | The leash keeping an NPC near home. |
| **Tick** | One turn of world simulation. |
| **Weight context** | Which behaviour table applies: `at_home`, `in_shelter`, `default`… |
