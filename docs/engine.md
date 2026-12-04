# Working on the engine

How the simulation is put together, the turn contract, the AI, and how to add features and test them. Back to the [readme](../readme.md).

16. [Architecture](#16-architecture)
17. [The turn contract](#17-the-turn-contract)
18. [How one NPC decides what to do](#18-how-one-npc-decides-what-to-do)
19. [A-Life systems in detail](#19-a-life-systems-in-detail)
20. [Adding a feature to the engine](#20-adding-a-feature-to-the-engine)
21. [Conventions and gotchas](#21-conventions-and-gotchas)
22. [Testing and verification](#22-testing-and-verification)
24. [Glossary](#24-glossary)

---

## 16. Architecture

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
| `Game` | `ui/game.py` | The player session and the turn contract. |

## 17. The turn contract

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

## 18. How one NPC decides what to do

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

## 19. A-Life systems in detail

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

See [§12](modding.md#12-dialogue-and-rumours). `RumourMill.gather` inspects the PDA feed's
**structured data** — not its prose — plus live occupancy, terrain and trader
state, and returns weighted facts. Recent events weigh more.

## 20. Adding a feature to the engine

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

## 21. Conventions and gotchas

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

**Logging is for the log.** `engine/log.py` writes to `tz_debug.log`. Anything
the player should see goes through the UI layer.

**Location identity.** Nodes are compared with `is`, not by name — two maps may
both have a node called `checkpoint`. Use `npc.location is player.location`.

**`display_name` vs `name`.** `display_name` folds in `display_type`
(`Blighted Runt (Blind Dog)`), which is right for logs and wrong for lists that
already print the type separately.

**Effects, not ids.** NPCs choose medicine by looking for a `heal` effect. Never
hardcode `"medkit"`.

**Turn attribution.** The PDA's turn counter is set to `turn + 1` at the end of
each tick, so a player action logs against the turn it will resolve in.

## 22. Testing and verification

```bash
python -m pytest                                           # the test suite
python -m tools.monkey --games 40 --steps 500              # random-input crash hunt
python -m tools.screenshot --size 100x30 "go 1" "map"      # see the screen as text
python main.py --validate                                  # content resolves
python main.py --content content/dark_valley --validate    # layering works
python main.py --simulate 500 --seed 1                     # A-Life is stable
```

Sample report:

```
Simulated 500 turns (seed 1).
  population: 39 -> 41
  by map:     cordon=21, garbage=20
  by faction: bandit=12, loner=15, military=6, mutant=6, trader=2
  corpses left: 2   depleted nodes: 5
  nodes occupied: 12/16
  pda events: 200
```

**How to read it:**

| Line | Healthy | Bad sign |
| --- | --- | --- |
| `population` | Stays near the sum of quotas | Runaway growth = a template escaping its allowance. Collapse = something killing faster than it spawns. |
| `by faction` | Roughly matches quotas | One faction climbing means migration or reinforcement is unbalanced. |
| `corpses left` | Low, if `corpse_decay_turns` is set | Growing = decay is off, or nothing is looting. |
| `nodes occupied` | Most of the map | Collapse means something is herding everyone into a corner. |
| `depleted nodes` | A handful | All of them = scavenging outpaces regen. |

**Always run several seeds.** A-Life is stochastic; one run proves nothing. The
current content holds population 37–47 and 10–14 of 16 nodes occupied across
eight seeds at 500 turns.

Before committing an engine change: run the tests and the monkey, validate both
packs, simulate several seeds, then actually play a few turns.

The test suite includes a check that every shipped pack still loads; a mod
written against an older version should keep working, because every new
content field is optional.

## 24. Glossary

| Term | Meaning |
| --- | --- |
| **A-Life** | Autonomous life: the world simulating itself independently of the player. |
| **Actor** | Anything alive that occupies a node — `Player` or `Npc`. |
| **Allowance** | How many of a template a map should hold: quotas plus setpieces. |
| **Content pack** | A directory with a `manifest.json`. The unit of modding. |
| **Effect** | One operation an item performs (`heal`, `add_rads`, …). |
| **Gateway** | A node with a `transition` — a border crossing. |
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
