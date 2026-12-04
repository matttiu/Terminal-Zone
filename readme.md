# Terminal Zone

A text survival simulation in the shape of a terminal: a world that runs whether
or not you are looking at it. Scavengers search, fight, loot the dead, haul
salvage to traders, and migrate between regions while you are somewhere else
entirely. The PDA feed is how you find out what happened.

The default world is **The Hollow**: a quarantined valley around a research
station that lit up like a second sun twelve years ago. Ten regions and 137
places, five factions with their own agendas, relics to find, a storm that comes
every couple of days, and a story with three endings depending on whose side
you take. The original prototype world (`content/core`, inspired by
*S.T.A.L.K.E.R.*) still ships as a small classic pack.

It is also a **modular engine**. Every faction, item, weapon, mutant, dialogue
line, map node and balance number lives in JSON under `content/`. Point the
engine at a different folder and you are playing a different game — no Python
required.

---

## Table of contents

**Start here**

1. [Install and run](#1-install-and-run)
2. [Your first ten minutes as a player](#2-your-first-ten-minutes-as-a-player)
3. [The design rule everything follows](#3-the-design-rule-everything-follows)
4. [Repository layout](#4-repository-layout)

**Making your own content**

5. [Content packs: the mental model](#5-content-packs-the-mental-model)
6. [manifest.json: the pack front door](#6-manifestjson-the-pack-front-door)
7. [Maps](#7-maps)
8. [Factions](#8-factions)
9. [Items](#9-items)
10. [Loot tables](#10-loot-tables)
11. [Entities: roles, templates, names](#11-entities-roles-templates-names)
12. [Dialogue and rumours](#12-dialogue-and-rumours)
13. [Balance](#13-balance)
14. [Layering packs (writing a mod)](#14-layering-packs-writing-a-mod)
15. [Recipes: how do I…](#15-recipes-how-do-i)

**Working on the engine**

16. [Architecture](#16-architecture)
17. [The turn contract](#17-the-turn-contract)
18. [How one NPC decides what to do](#18-how-one-npc-decides-what-to-do)
19. [A-Life systems in detail](#19-a-life-systems-in-detail)
20. [Adding a feature to the engine](#20-adding-a-feature-to-the-engine)
21. [Conventions and gotchas](#21-conventions-and-gotchas)
22. [Testing and verification](#22-testing-and-verification)
23. [Troubleshooting](#23-troubleshooting)
24. [Glossary](#24-glossary)

---

# Start here

## 1. Install and run

**Requirements:** Python 3.10 or newer, plus `rich` (drawing) and
`prompt_toolkit` (tab completion and history).

```bash
pip install -r requirements.txt
python main.py
```

The game runs full-screen when the terminal is at least 80×22, and falls back
to scrolling text when it is smaller, when output is piped, or with `--plain`.
Windows Terminal, iTerm2 and any modern Linux terminal all work; on an old
console that mangles box-drawing characters, add `--ascii`.

### Command line

```bash
python main.py                                  # play The Hollow
python main.py --content content/core           # the small classic prototype world
python main.py --content content/dark_valley    # classic world plus the example mod
python main.py --seed 42                        # reproducible run
python main.py --validate                       # check content, don't play
python main.py --simulate 500 --seed 1          # run A-Life headless, print a report
python main.py --plain                          # scrolling text, no full-screen layout
python main.py --ascii                          # plain ASCII characters only
python main.py --version
```

| Flag | Meaning |
| --- | --- |
| `--content <dir>` | Content pack directory. Default `content/hollow`. |
| `--seed <int>` | Seed the RNG. Same seed + same input = same run, exactly. |
| `--validate` | Load and cross-check the pack, print a summary, exit. |
| `--simulate <turns>` | Run the world with no player and report on it. |
| `--plain` | Scrolling output instead of the full-screen layout. |
| `--ascii` | Draw everything with plain ASCII. |

`--validate` is the one you will use constantly while editing JSON. Get in the
habit of running it after every change. Besides every id and field, it refuses two places that
share a map `pos`, and warns about any place the player could never walk to
from the start.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Normal exit |
| `1` | Engine error during play |
| `2` | Content error — the pack is malformed. The message names the file and field. |

---

## 2. Your first ten minutes as a player

In The Hollow you start at Lowgate, the runner camp on the southern fence, with
a service pistol, a respirator, a work jacket, two field dressings, some
hardtack, a Tick Counter detector and 150 scrip. Talk to Mother Hask: her first
job starts the story. (Other packs start you elsewhere.)

**The title menu** offers *New game* (save anywhere with `save [slot]`, load
your last save after death), *New hardcore game* (one life; the game saves
itself when you sleep, cross a border or quit, and the save is deleted when you
die), *Continue* and *Load*. Saves live in `~/.terminal_zone/saves` (set
`TZ_HOME` to move them).

The screen has five parts: a header (where you are, the turn, an **IN COMBAT**
flag), the **map** on the left, the **main panel** on the right (the place you
are standing, or whatever screen you asked for), the **log** of what just
happened, and your **status bar** at the bottom.

**Everything is numbered.** Exits, people, bodies, inventory and trade goods
all carry a number, and every command accepts it: `go 2`, `fire 1`, `loot 3`,
`buy 2 20`, `use 4`. Names still work and are matched loosely (`go flea
market`, `fire pavel`). **Tab** completes commands and the names around you;
up-arrow recalls earlier commands.

| Command | Aliases | What it does |
| --- | --- | --- |
| `look [thing]` | `l` | Show where you are, or examine something |
| `map` | `m` | The map of this area, with fog of war and a legend |
| `examine <thing>` | `x` | A person here (condition, weapon, armour, attitude) or an item you carry |
| `pda [n]` | `log` | Signals your PDA has picked up |
| `status` | `st` | Health, protection, money, standing with every faction |
| `bolt` | `b` | Throw a bolt to test the ground for anomalies |
| `go <exit>` | `move`, `g` | Walk to a connected place, or across a border |
| `wait [turns]` | `z` | Let time pass; a long wait stops if trouble arrives |
| `scavenge` | `search`, `s` | Search this place; its resources are finite |
| `loot [# or all]` | | Strip bodies and pick up what is on the ground |
| `fire [target]` | `shoot`, `f` | Shoot somebody; with one hostile present, no target needed |
| `aim` | `a` | Spend a turn aiming; your next shot is likelier to hit |
| `cover` | `c` | Get behind something; harder to hit until you move |
| `throw [item]` | | Throw a grenade into the room (it hits whoever is there) |
| `reload` | `r` | Reload from carried ammunition |
| `inventory` | `inv`, `i` | What you carry, what is in your hand and what you wear |
| `use <item>` | `u` | Use a consumable |
| `equip [item]` | `wield` | Hold a weapon, or the best one |
| `wear [item]` | | Put on armour, or the best you have for each slot |
| `drop <item> [n]` | | Leave something on the ground |
| `remove <item>` | `unequip` | Take off armour, or an artifact from your belt |
| `scan` | | Sweep for artifacts with a detector |
| `sleep [hours]` | `rest` | Sleep in a shelter; recovers fatigue and health, wakes you if trouble comes |
| `talk [person]` | `t` | Speak to somebody here |
| `trade` | | Deal with a trader here |
| `buy <item> [n]` / `sell <item> [n]` | | Buy and sell; numbers refer to the trade screen |
| `leave` | `0` while trading | Stop trading |
| `jobs [person]` | `work` | What work somebody here offers; also hands in finished jobs |
| `accept <#>` | | Take a job from the board |
| `journal` | `j` | Your jobs, what is left to do, your rank and renown |
| `abandon <#>` | | Give up on a job |
| `save [slot]` | | Save (standard mode only) |
| `help` | `?`, `h` | The command list |
| `quit` | `exit`, `q` | Back to the title menu (asks you to confirm) |

### Free actions vs. turns

Anything that changes the world costs a turn, and **the world moves during it**.
Looking, the map, status, inventory, examining and throwing a bolt are always
free. Equipping, reloading and putting on armour are free *unless hostiles are
present*, when they cost a turn; trading is refused during a fight. Moving,
scavenging, looting, using items, shooting, waiting and finishing a
conversation always advance the clock.

### Combat in brief

- **First contact.** Hostiles who have only just noticed you spend that turn
  taking aim, so walking into a room is never a free hit for whoever is in it.
  You always get one action.
- **Running costs.** Leaving a node with hostiles in it asks for confirmation,
  and each of them may get a parting shot at your back.
- **Shooting a non-hostile asks first.** Repeat the command to do it anyway.
- **Exits warn you.** An exit marked `!2 hostile` has two people on it who
  would shoot you.
- **Shots can miss** (when the pack turns hit chance on). Aiming, the
  target's cover, wounds, exhaustion and darkness all move the odds.
- **Wounds bleed** (when enabled). A bleeding wound costs health every turn
  until it clots or you use something that stops bleeding.
- **Grenades do not choose.** Anyone in the room can be caught, and you are
  asked to confirm if non-hostiles are present.

### Things that will kill you

- **Radiation** accumulates. Above the sickness threshold it damages you every
  turn. Shelters block it; vodka and artifacts clear it.
- **Anomalies** are invisible. `bolt` tells you whether the ground here is
  dangerous, for free. Use it.
- **Shooting someone** makes their whole faction — and their allies —
  permanently hostile. Including your own faction, if you shoot your own people.
- **Armour goes in slots.** One piece per slot (`head`, `body`, …) is worn, and
  layers combine: a 50% gasmask over a 10% jacket stops 55% of the radiation.
- **Weight**. Carry capacity is 30 kg. Looted rifles are heavy.
- **Restricted nodes** are held by their owner faction. Their guards will stop
  you and want a bribe. Paying grants passage through that node permanently;
  it also completes the move you were making.
- **Hunger and fatigue** (when the pack enables them) climb every turn. Eat;
  sleep in shelters. Starving hurts, exhaustion ruins your aim.
- **Storms** (when enabled) are announced a few turns ahead in the header.
  Get under a roof; anyone caught in the open takes heavy damage. They also
  reseed artifacts.
- **Money is finite, and so is a trader's.** A trader who has just bought half
  the Zone from a passing stalker cannot afford your salvage.

### Jobs, ranks and the story

People with work (traders, camp leaders) answer `jobs`. A board offers up to
three contracts at a time and changes every so often. Each is filled in from
the live world: a bounty names a bandit who is really out there, a stash sits
at a real place. Finish the job, come back and type `jobs` again to be paid.
Completed work earns renown (which raises your rank) and goodwill with the
giver's faction, enough of which improves how they regard you.

Story jobs are marked in yellow. They unlock one another, and the last ones end
the game.

### Artifacts

Anomalous places can hold artifacts. They are invisible without a detector:
`scan` sweeps for them, and reaching into the field can hurt. An artifact clipped
to your belt with `wear` works passively: it might shed radiation, add armour or
let you carry more. Belt slots are limited.

### Reading the PDA

`pda` shows what A-Life did near you. It is real: if it says a stalker died at
the Factory, that stalker existed and died there. Ask NPCs "heard anything?" and
they will tell you the same facts in their own words.

---

## 3. The design rule everything follows

**No hardcoding.** Nothing under `engine/` may name a faction, a location, an
item, or a balance number belonging to the game world. Those live in `content/`.

If you can find `"Rookie Village"`, `"Bandit"`, `"Makarov"`, or a bare
`health < 30` threshold in the engine, that is a bug worth filing.

The test to apply to any change: *could someone ship a completely different
setting — different factions, maps, items, dialogue — by editing only JSON?*
If not, the change is in the wrong layer.

What this buys you: a mod that adds a map, a faction with its own relations, a
weapon, a mutant, a trader and a bribe dialogue is **entirely JSON**. There is a
working example in `content/dark_valley/`.

---

## 4. Repository layout

```
main.py                     entry point: parses args, loads a pack, starts the game
readme.md                   this file
.github/
  copilot-instructions.md   rules for AI agents working on this repo

content/                    THE GAME WORLD — all of it
  core/                     the stock Zone
    manifest.json           what this pack ships, and where a new game starts
    balance.json            every tunable number
    factions.json           factions and the relation matrix
    items.json              items, weapons, armour and their effects
    loot.json               weighted loot tables
    entities.json           AI roles, NPC templates, name generators
    dialogue.json           dialogue trees and rumour phrasings
    maps/
      cordon.json           one file per level
      garbage.json
  dark_valley/              an example mod that builds on core
  hollow/                   THE DEFAULT WORLD — a standalone pack: ten maps,
                            jobs.json with the story, every optional system on

engine/                     THE RULES — knows how, never what
  __init__.py               version and ENGINE_API
  errors.py                 ZoneError, ContentError, CommandError
  log.py                    file logging (never prints to the player)
  rng.py                    the single seeded random source

  content/                  loading and validating packs
    schema.py               typed JSON accessors; every read reports its path
    loader.py               pack resolution, merging, cross-validation
    registry.py             Content — the only object the simulation is given

  model/                    content parsed into typed Python objects
    balance.py              the tunables
    factions.py             factions, relations, reputation
    items.py                item definitions, stacks, effect operations
    loot.py                 loot tables
    roles.py                AI behaviour profiles
    templates.py            NPC blueprints and name generators
    dialogue.py             dialogue trees and rumour phrasings
    world.py                Location, ZoneMap, map parsing, pathfinding

  sim/                      the living world
    actors.py               Player, Npc, Inventory, Corpse
    ai.py                   role-driven decisions
    combat.py               one attack path for everybody
    environment.py          radiation and anomalies
    population.py           quotas, wildlife, setpiece respawn, reinforcements
    rumors.py               turns live world state into things NPCs can say
    spawner.py              templates into NPCs
    pda.py                  the event feed
    engine.py               the tick

  ui/                       presentation only
    game.py                 player session, lookups, the turn contract
    commands.py             every player verb, and the command table
    render.py               every screen, as rich renderables
    mapview.py              the ASCII map: layout, edge routing, fog of war
    frontend.py             full-screen, plain and headless front ends
    completion.py           context-aware tab completion
    style.py                colours and text helpers
    art.py                  banner font and built-in art
    conversation.py         dialogue sessions

tests/                      pytest suite (python -m pytest)
tools/
  monkey.py                 random-input crash hunter (python -m tools.monkey)
  screenshot.py             render the full-screen layout to text
```

About 7,500 lines: ~6,300 Python in `engine/`, ~1,200 JSON in `content/`.

### Where is X documented?

| Looking for | Go to |
| --- | --- |
| How to play | [§2](#2-your-first-ten-minutes-as-a-player) |
| Adding a level | [§7 Maps](#7-maps), [§15 Recipes](#15-recipes-how-do-i) |
| Changing how an NPC behaves | [§11 Roles](#11-entities-roles-templates-names), [§18](#18-how-one-npc-decides-what-to-do) |
| Adding an item or weapon | [§9 Items](#9-items) |
| Writing dialogue | [§12](#12-dialogue-and-rumours) |
| Tuning difficulty | [§13 Balance](#13-balance) |
| Writing a mod | [§14](#14-layering-packs-writing-a-mod) |
| Understanding the code | [§16](#16-architecture)–[§20](#20-adding-a-feature-to-the-engine) |
| Something broke | [§23 Troubleshooting](#23-troubleshooting) |
| What a word means | [§24 Glossary](#24-glossary) |

---

# Making your own content

## 5. Content packs: the mental model

Two words get confused constantly. They are not the same thing.

- A **map** is one level — one JSON file in `maps/`. Cordon and Garbage are two
  maps *in the same pack*. Adding a third level to the stock game means dropping
  `maps/swamps.json` into `content/core/maps/`. That is all.
- A **pack** is a whole content bundle with its own `manifest.json` — a mod. A
  pack can `requires` another pack and extend it.

`content/dark_valley/` is a separate *pack* purely to demonstrate that modding
works. Its map could just as well have been a third file inside `core`. **Nothing
about a level requires it to have its own pack.**

### What is per-map and what is shared

| Lives in the map file | Shared across all maps in a pack |
| --- | --- |
| locations, links, tags, hazards | AI roles and their behaviour weights |
| `population.quotas` — who lives here | items, loot tables |
| `ambient_spawns` — local wildlife | factions and relations |
| setpiece `entities` — the local trader | dialogue trees and rumour phrasings |
| border `transition`s | everything in `balance.json` |

**Roles are shared on purpose.** A role is a *personality*, and a bandit should
behave like a bandit wherever he stands. What varies per map is **who is there
and how many** — that is what `quotas` and `ambient_spawns` are for.

If you genuinely want map-specific behaviour, define a second role
(`"swamp_stalker"`) and point that map's templates at it. Nothing stops you.

### Ids

Every id is lowercase and case-insensitive: write `"Cordon"` or `"cordon"`, both
resolve. Use `snake_case` for multi-word ids (`rookie_village`, `blind_dog`).
Ids are how everything refers to everything else.

---

## 6. manifest.json: the pack front door

```json
{
  "id": "core",
  "name": "Terminal Zone - Core Content",
  "version": "1.0.0",
  "engine_api": 1,
  "description": "The stock Zone.",

  "requires": [],

  "files": {
    "balance":  ["balance.json"],
    "factions": ["factions.json"],
    "items":    ["items.json"],
    "loot":     ["loot.json"],
    "entities": ["entities.json"],
    "dialogue": ["dialogue.json"],
    "maps":     ["maps/*.json"]
  },

  "start": {
    "name": "You",
    "faction": "loner",
    "map": "cordon",
    "location": "rookie_village",
    "health": 100,
    "money": 100,
    "carry_capacity": 30.0,
    "loadout": [
      {"item": "makarov"},
      {"item": "gasmask"},
      {"item": "bullets", "count": 24}
    ]
  }
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Pack id. Must be unique among loaded packs. |
| `name`, `description`, `version` | no | Human-facing. |
| `engine_api` | no (default 1) | Must match the engine's `ENGINE_API`, or loading fails. |
| `requires` | no | Pack ids to load first. Looked up as sibling directories. |
| `files` | yes | Which files feed which section. Glob patterns allowed. |
| `start` | yes for a playable pack | Where a new game begins. Inherited from a required pack if omitted. |

The seven sections are `balance`, `factions`, `items`, `loot`, `entities`,
`dialogue`, `maps`. A section you do not list simply contributes nothing.

**Loadout entries** appear in several places and always take the same shape:
`"medkit"` for one, or `{"item": "medkit", "count": [1,3], "chance": 0.4}`.
`count` accepts a number or a `[low, high]` range; `chance` is 0–1.

---

## 7. Maps

One file per level, listed under `files.maps`.

```json
{
  "id": "cordon",
  "name": "Cordon",
  "description": "The southern edge of the Zone.",

  "population": {
    "quotas": {"loner_stalker": 8, "bandit_raider": 4, "military_soldier": 3},
    "spawn_tags": ["gateway", "home"]
  },

  "ambient_spawns": [
    {
      "tags": ["mutant_den"],
      "templates": [
        {"template": "blind_dog", "weight": 0.6},
        {"template": "flesh", "weight": 0.4}
      ],
      "chance": 0.15,
      "count": [1, 2],
      "max_per_node": 3
    }
  ],

  "locations": [ ... ]
}
```

### Map-level fields

| Field | Meaning |
| --- | --- |
| `id` | Map id, referenced by transitions and `start.map`. |
| `name`, `description` | Shown in the UI. |
| `population.quotas` | `{template_id: count}` — how many of each template belong here. |
| `population.spawn_tags` | Tags marking where replacement migrants walk in. |
| `ambient_spawns` | Recurring wildlife rules, applied to every node carrying the tags. They never push the world past `balance.world.max_global_npcs`. |
| `underground` | `true` for tunnels and caves: storms cannot reach anyone on this map. Default `false`. |
| `locations` | The nodes. |

### Location fields

```json
{
  "id": "factory",
  "name": "Factory",
  "description": "A derelict works. The air shimmers wrong between the presses.",
  "owner": "bandit",
  "shelter": false,
  "restricted": false,
  "radiation": 0.0,
  "anomaly_risk": 0.18,
  "resources": 3,
  "loot_table": "scavenge_industrial",
  "tags": ["hotspot", "mutant_den", "anomalous"],
  "links": ["checkpoint", "farm"],
  "entities": [{"template": "sidorovich", "respawn_turns": 60}],
  "transition": {"map": "garbage", "entry": "south_checkpoint", "two_way": true}
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | required | Node id, unique within the map. |
| `name` | from id | Display name. |
| `description` | `""` | Flavour text, shown on `look`. |
| `owner` | none | Faction id holding this node. Drives the territory label and hostility. |
| `shelter` | `false` | Blocks radiation; NPCs flee here when hurt. |
| `restricted` | `false` | The owner's people stop you at the line and want a bribe. |
| `radiation` | `0.0` | Rads accrued per turn, before armour. |
| `anomaly_risk` | `0.0` | Chance per turn of triggering an anomaly. |
| `resources` | `0` | How many successful scavenges this node holds. Regenerates slowly. |
| `loot_table` | `balance.world.default_loot_table` | What scavenging here yields. |
| `tags` | `[]` | Free-form. This is how AI and spawns find places. |
| `links` | `[]` | Neighbouring node ids. Declared once; made bidirectional at load. |
| `entities` | `[]` | Setpieces placed here at world creation. |
| `transition` | none | A border crossing to another map. |
| `pos` | auto | `[x, y]` grid position on the drawn map. Columns and rows are taken in sorted order, so `[0,0]`, `[1,0]`, `[1,1]` is all you need. If any node in a map lacks `pos`, the whole map is laid out automatically. y grows downward. |
| `map_label` | `name` | A shorter name for the map box, for long names. |
| `art` | none | ASCII art shown in the location panel: an array of lines, or one string with newlines. |
| `cover` | `balance.combat.cover_bonus` | How much taking cover here cuts the chance of being hit, `0`–`1`. |
| `artifact_table` | none | Loot table artifacts are drawn from. Without one, no artifacts form here. |
| `artifact_cap` | `0` | Most artifacts that can lie here at once. |

### Tags are the mechanism that replaced place names

A role that says `"target_tags": ["hotspot"]` heads for whatever *your* map tags
as a hotspot. The engine never knows what a Factory is.

Tags used by the stock content:

| Tag | Who reads it |
| --- | --- |
| `hotspot` | stalker `scavenge` goal, beast `hunt` goal |
| `anomalous` | stalker `scavenge` goal |
| `mutant_den` | ambient spawn rules |
| `market` | stalker `trade.target_tags` — where salvage gets sold |
| `home` | map `population.spawn_tags` |
| `gateway` | patrol route, `population.spawn_tags` |
| `crossroads` | patrol route |
| `safe` | nothing yet — a label for your own use |

Invent your own freely and point a role at them.

### Setpiece entities

```json
"entities": [
  {"template": "sidorovich", "respawn_turns": 60},
  {"template": "loner_guard", "count": 2, "respawn_turns": 25}
]
```

| Field | Meaning |
| --- | --- |
| `template` | Template id to place. |
| `count` | Number, or `[low, high]`. Default `1`. |
| `respawn_turns` | If they die, come back after this many turns. `0` = gone for good. |

Setpieces are placed at world creation and are counted against the map's
population allowance, so a market garrison is never mistaken for surplus and
culled.

### Transitions (borders)

```json
"transition": {"map": "garbage", "entry": "south_checkpoint", "two_way": true}
```

`two_way` defaults to `true`: if the destination node declares no crossing of its
own, the loader gives it the return trip automatically. **This is what lets a mod
bolt a new map onto the existing world by declaring one gateway, without editing
or shipping a copy of the map it attaches to.**

To cross, the player types the destination map's name (`move garbage`) while
standing on the gateway node.

---

## 8. Factions

```json
{
  "symmetric_relations": true,
  "default_relation": 0,

  "factions": [
    {"id": "loner", "name": "Loner", "color": "green",
     "territory_label": "STALKER CAMP", "playable": true}
  ],

  "relations": {
    "loner":  {"bandit": -1, "mutant": -1, "military": 0},
    "bandit": {"military": -1, "trader": -1, "mutant": -1}
  },

  "reputation": {
    "attack_penalty": -1,
    "hostile_threshold": -1,
    "spreads_to_allies": true
  }
}
```

| Field | Meaning |
| --- | --- |
| `factions[].id` | Faction id. |
| `factions[].name` | Display name. |
| `factions[].color` | One of `black red green yellow blue magenta cyan white`. |
| `factions[].territory_label` | Shown on nodes this faction owns, e.g. `[BANDIT CONTROLLED]`. |
| `factions[].playable` | **Descriptive only.** The `start` block decides the player's faction. |
| `default_relation` | Relation for any pair not listed. `0` = neutral. |
| `symmetric_relations` | Mirror each stated relation unless the reverse is stated explicitly. |
| `relations` | Sparse matrix. `-1` hostile, `0` neutral, `1` allied. |
| `reputation.attack_penalty` | Relation change when you attack someone. |
| `reputation.hostile_threshold` | At or below this, they shoot on sight. |
| `reputation.spreads_to_allies` | Attacking a faction also offends its allies. |

**The player is tracked as its own reputation subject**, not as its faction. This
matters: shooting your own faction-mates still costs you. With `attack_penalty: -1`
and `hostile_threshold: -1`, it takes two attacks to turn your own faction
hostile (they start at `+1` allied), but only one to turn a neutral faction.

---

## 9. Items

```json
{
  "items": [
    {
      "id": "medkit", "name": "Medkit", "category": "consumable",
      "weight": 1.5, "value": 10,
      "description": "Army-issue field kit. Smells of iodine.",
      "consume_on_use": true,
      "effects": [{"op": "heal", "amount": 25}]
    },
    {
      "id": "ak74", "name": "AK-74", "category": "weapon",
      "weight": 4.5, "value": 400,
      "weapon": {"damage": 45, "ammo": "rifle_rounds", "magazine": 30, "loaded": 30}
    },
    {
      "id": "gasmask", "name": "Gasmask", "category": "armor",
      "weight": 1.2, "value": 200,
      "armor": {"rad_protection": 0.5, "damage_reduction": 0.0}
    },
    {
      "id": "bullets", "name": "Pistol Rounds", "category": "ammo",
      "weight": 0.01, "value": 1, "stackable": true
    }
  ]
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | required | Item id. |
| `name` | from id | Display name. |
| `category` | `misc` | Free-form label. Stock content uses `consumable`, `weapon`, `armor`, `ammo`, `artifact`, `misc`. |
| `weight` | `1.0` | Kilograms, per unit. |
| `value` | `0` | Base price, per unit. Multipliers in `balance.economy`. |
| `description` | `""` | Shown in inventory. |
| `stackable` | `false` | Merge into a single stack with a count. Use for ammo. |
| `consume_on_use` | `true` if it has effects | Whether using it destroys one. |
| `effects` | `[]` | What using it does. |
| `weapon` | none | Makes it a weapon. |
| `armor` | none | Makes it armour. |
| `throwable` | none | Makes it a grenade: `{"damage": [lo, hi], "targets": 3, "indiscriminate": true}`. |
| `detector` | none | Makes `scan` work: `{"chance": 0.5}` per sweep of finding an artifact present. |
| `passive` | none | Works while on the belt: `{"per_turn": [effects], "damage_reduction": 0.1, "rad_protection": 0.1, "carry": 5}`. Needs `balance.survival.belt_slots > 0`. |

### Effects

An item's behaviour is a list of operations. The engine implements the verbs;
content combines them. **This is the whole vocabulary:**

| `op` | Effect |
| --- | --- |
| `heal` | Restore `amount` health, capped at max. |
| `damage` | Deal `amount` damage. |
| `add_rads` | Add `amount` radiation. |
| `reduce_rads` | Remove `amount` radiation, floored at zero. |
| `feed` | Remove `amount` hunger. |
| `rest` | Remove `amount` fatigue. |
| `stop_bleeding` | Close bleeding wounds. |

An artifact that heals but irradiates is just two effects:

```json
"effects": [{"op": "heal", "amount": 10}, {"op": "add_rads", "amount": 4.0}]
```

NPCs pick items to use **by effect, not by id** — anything with a `heal` effect
counts as medicine, anything with `reduce_rads` counts as a rad cure. Your new
bandage works without the engine being told it exists.

### Weapons and armour

| `weapon` field | Meaning |
| --- | --- |
| `damage` | Base damage before variance and armour. |
| `ammo` | Item id of its ammunition. Must exist. |
| `magazine` | Rounds it holds. |
| `loaded` | Rounds it spawns with. Defaults to `magazine`. |
| `accuracy` | Multiplies the hit chance, default `1.0`. A sawn-off might be `0.8`, a rifle `1.1`. |

| `armor` field | Meaning |
| --- | --- |
| `rad_protection` | `0`–`1` fraction of incoming radiation blocked. |
| `damage_reduction` | `0`–`1` fraction of incoming damage blocked. Capped at 0.9 by the engine so nobody becomes invulnerable. |
| `slot` | Body slot, default `body`. Any word works; one piece per slot is worn. |

Everyone wears the best piece they carry for each slot (players can change it
with `wear`). Worn pieces in different slots combine multiplicatively, so
protection approaches but never reaches 100%.

---

## 10. Loot tables

```json
{
  "tables": {
    "scavenge_common": {
      "nothing_weight": 55,
      "entries": [
        {"item": "medkit", "weight": 12},
        {"item": "vodka",  "weight": 14},
        {"item": "bullets", "weight": 8, "count": [4, 12]}
      ]
    }
  }
}
```

| Field | Meaning |
| --- | --- |
| `nothing_weight` | Competes with the real entries. This is how scarcity is expressed. |
| `entries[].item` | Item id. Must exist. |
| `entries[].weight` | Relative chance. |
| `entries[].count` | Number or `[low, high]`. Default `1`. |

In the example, `55 / (55+12+14+8) = 62%` of draws yield nothing.

**A node's `resources` counts finds, not attempts** — searching an empty table
does not strip the node. Resources regenerate slowly per
`balance.world.resource_regen_chance`.

---

## 11. Entities: roles, templates, names

`entities.json` has three blocks: `name_generators`, `roles`, `templates`.

### Name generators

```json
"name_generators": {
  "stalker": {
    "format": "{first} '{nick}'",
    "parts": {
      "first": ["Ivan", "Boris", "Dmitri"],
      "nick":  ["Fox", "Shade", "Hawk"]
    }
  }
}
```

`format` may reference any key in `parts`. Produces `Boris 'Shade'`.

### Roles — the AI, as data

**This is the most important file in the project.** There is no behaviour code
specific to any NPC type; a role is a complete personality, and `engine/sim/ai.py`
holds no thresholds of its own.

```json
"stalker": {
  "mobile": true,
  "loots_corpses": true,
  "avoid_hostile_owned_nodes": true,
  "avoid_hostile_crowd_size": 2,

  "tether":  {"max_distance": 2, "return_chance_at_edge": 0.4, "strict": false},

  "survival": {
    "retreat_below_health": 30, "retreat_ticks": 3,
    "seek_shelter_below_health": 50, "seek_shelter_above_rads": 2.0,
    "seek_shelter_chance": 0.9,
    "use_healing_below_health": 70, "use_rad_cure_above_rads": 2.0
  },

  "trade": {
    "offload_above_weight_ratio": 0.5, "offload_above_value": 120,
    "target_tags": ["market"], "sells_at_market": true, "restock_ammo": true
  },

  "migration": {"chance": 0.015, "min_health": 60},
  "squad":     {"chance": 0.35, "max_size": 4},

  "goals": {
    "scavenge": {"commit_ticks": 5, "target_tags": ["hotspot", "anomalous"],
                 "allow_current_node": true},
    "wander": {"commit_ticks": 0},
    "idle":   {"commit_ticks": 0}
  },

  "weights": {
    "default":    {"scavenge": 0.50, "idle": 0.20, "wander": 0.30},
    "in_shelter": {"scavenge": 0.60, "idle": 0.20, "wander": 0.20},
    "at_home":    {"scavenge": 0.40, "idle": 0.30, "wander": 0.30}
  }
}
```

**Top level**

| Field | Default | Meaning |
| --- | --- | --- |
| `mobile` | `true` | Whether this role moves at all. |
| `stationary` | `false` | Pinned in place. Traders. Also never flees combat. |
| `hostile_to_player_on_sight` | `false` | Attacks the player regardless of relations. Mutants. |
| `avoid_hostile_owned_nodes` | `true` | Won't walk into territory owned by an enemy faction. |
| `avoid_hostile_crowd_size` | `2` | Won't enter a node holding this many enemies. `0` disables. |
| `can_trade` | `true` | Whether it deals with traders at all. |
| `can_use_items` | `true` | Whether it uses medicine. |
| `loots_corpses` | `false` | Strips bodies at its node. |

**`tether`** — how far it strays from home. Home is assigned at spawn: the
nearest node its faction owns, else where it spawned.

| Field | Default | Meaning |
| --- | --- | --- |
| `max_distance` | `2` | Hops from home it tolerates. |
| `return_chance_at_edge` | `0.4` | Chance per turn of turning back at that distance. |
| `strict` | `false` | Always walks home when away. Guards. |

**`survival`** — self-preservation, all read from content.

| Field | Meaning |
| --- | --- |
| `retreat_below_health` | Below this, drop everything and run for shelter. |
| `retreat_ticks` | For how many turns. |
| `seek_shelter_below_health` / `seek_shelter_above_rads` | Softer shelter-seeking triggers. |
| `seek_shelter_chance` | Chance per turn of acting on them. |
| `use_healing_below_health` | Below this, use a carried `heal` item. |
| `use_rad_cure_above_rads` | Above this, use a carried `reduce_rads` item. |

**`trade`** — going to market.

| Field | Default | Meaning |
| --- | --- | --- |
| `offload_above_weight_ratio` | `1.0` | Fraction of capacity that triggers a market run. |
| `offload_above_value` | `0` | Sellable value that triggers one. Usually the effective trigger — looted kit is mostly light ammunition. |
| `target_tags` | `[]` | Where markets are. Required, or trading is off. |
| `sells_at_market` | `true` | Actually hand goods over on arrival. |
| `restock_ammo` | `true` | Spend some earnings on rounds for the carried weapon. |

**`patrol`** — for roles that walk a beat.

| Field | Default | Meaning |
| --- | --- | --- |
| `target_tags` | `[]` | Which nodes are stops. Required, or patrolling is off. |
| `max_stops` | `4` | Route length, nearest to home first. |

**`migration`** — leaving the level.

| Field | Default | Meaning |
| --- | --- | --- |
| `chance` | `0.0` | Per-turn chance of heading for a border. Keep it small; `0.015` is already visible. |
| `min_health` | `0` | Won't travel wounded. |

**`squad`** — travelling in company.

| Field | Default | Meaning |
| --- | --- | --- |
| `chance` | `0.0` | Chance of adopting a nearby faction-mate's destination. |
| `max_size` | `4` | Group cap. |

**`goals`** — the actions this role can commit to.

| Field | Default | Meaning |
| --- | --- | --- |
| `commit_ticks` | `0` | Turns it sticks with this goal once chosen. |
| `target_tags` | `[]` | What kind of node the goal happens at. Empty = here. |
| `allow_current_node` | `true` | Whether the current node can satisfy it. |

Goal ids with built-in behaviour: `scavenge` searches the node, `wander` steps to
a neighbour, `idle` does nothing, `patrol` walks the route. Any other id is
treated as "travel there and wait out the commit" — which is what `hunt` is.

**`weights`** — which goal gets rolled, per situation.

Contexts are tried most-specific first: `at_home_shelter`, `at_home`,
`in_shelter`, `default`. **A `default` table is required.** Every key must name a
goal the role defines, or loading fails.

### Templates

```json
{
  "id": "sidorovich",
  "name": "Sidorovich",
  "faction": "trader",
  "role": "trader",
  "unique": true,
  "health": 120,
  "dialogue": "trader_generic",
  "loadout": [{"item": "sawn_off"}, {"item": "bullets", "count": 24}],
  "trade": {
    "stock": ["medkit", "vodka", {"item": "bullets", "count": 40}],
    "purse": 900,
    "restock_turns": 40,
    "max_stock": 12
  }
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | required | Template id. Quotas and setpieces reference this. |
| `faction` | required | Must exist. |
| `role` | required | Must exist. |
| `name` | — | Fixed name. Either this or `name_generator` is required. |
| `name_generator` | — | Generator id for a random name. |
| `display_type` | none | A kind label: `Blind Dog`, `camp guard`, `sentry`. Shown in the UI and used in rumours. |
| `unique` | `false` | Never despawned as surplus. |
| `health` | `100` | Starting and maximum health. |
| `carry_capacity` | `30.0` | Kilograms. |
| `money` | `0` | Starting cash. |
| `loadout` | `[]` | What it spawns carrying. |
| `dialogue` | faction default | Dialogue id. |
| `trade` | none | Makes it a trader. |
| `natural_weapon` | none | `{"damage": N}` — claws, for things with no gun. |
| `hazard_immune` | `false` | Radiation, anomalies and storms leave it alone. For creatures born of the field. |
| `jobs` | `[]` | Job ids this NPC offers (see *Jobs* above). |
| `tags` | `[]` | Free-form, for your own use. |

**`trade`** — a trader's shop.

| Field | Default | Meaning |
| --- | --- | --- |
| `stock` | `[]` | Loadout entries restocked periodically. |
| `purse` | `0` | Cash on hand. **Finite** — this is what stops the player selling infinite salvage. |
| `restock_turns` | `50` | Turns between restocks. Also refills the purse. |
| `max_stock` | `12` | Shelf limit, enforced against player and NPC sales alike. |

---

## 12. Dialogue and rumours

`dialogue.json` has three blocks: `faction_defaults`, `dialogues`, `rumors`.

Dialogue is chosen per NPC **template** first, falling back to the **faction**
default. An NPC with neither has nothing to say.

```json
"military_checkpoint": {
  "lines": [
    "Clearance required. Move along or pay up.",
    "This sector is closed. You've got one chance to turn around."
  ],
  "options": [
    {
      "text": "Pay {amount} RU",
      "action": "pay",
      "amount": 100,
      "success_line": "Fine. Keep moving, and don't stop.",
      "fail_line": "Empty pockets. Then get out of my sight.",
      "on_success": {"pacify": true, "grant_passage": true}
    },
    {"text": "What's going on out there?", "action": "rumor", "repeatable": true},
    {"text": "Draw on him", "action": "attack"},
    {"text": "Back off", "action": "end"}
  ]
}
```

| Dialogue field | Meaning |
| --- | --- |
| `lines` | Opening lines; one is picked at random. At least one required. |
| `options` | Numbered choices. |
| `non_verbal` | Wordless. Prints a line, offers nothing. Also marks the faction as "not a person" for rumours. |

| Option field | Meaning |
| --- | --- |
| `text` | Shown to the player. `{amount}` is substituted. |
| `action` | One of the six verbs below. |
| `amount` | Money, for `pay`. |
| `lines` | Responses, for `say`. |
| `repeatable` | Keep the conversation open afterwards. |
| `success_line` / `fail_line` | For `pay`. |
| `on_success.pacify` | This NPC stops being hostile. |
| `on_success.grant_passage` | Permanent passage through the node they were blocking. |

### The actions

| Action | Does |
| --- | --- |
| `end` | Close the conversation. |
| `trade` | Open the trader's stock. |
| `attack` | Start shooting. |
| `pay` | Take `amount` if the player has it, then apply `on_success`. |
| `say` | Speak a random line from `lines`. |
| `rumor` | Report something that is actually happening in the world. |
| `jobs` | Open this NPC's job board (their template needs `jobs`). |

Content cannot invent verbs. Anything else fails validation.

### Rumours — dialogue that reads the simulation

The `rumor` action does not pick from written news. `engine/sim/rumors.py` asks
the live world what is true near the speaker; content supplies only the phrasing.

```json
"rumors": {
  "death":     ["They found {name} at {place}. What was left of him."],
  "firefight": ["There was shooting over at {place}. Heavy, then nothing."],
  "crowd":     ["{faction} are thick at {place} - {count} of them. Go around."],
  "rich":      ["Nobody's picked over {place} yet."],
  "broke":     ["{name} at {place} is cleaned out."],
  "quiet":     ["Nothing. And that bothers me more than gunfire."]
}
```

When a stalker says *"Word is Yuri 'Patch' stopped a bullet at Rookie Village"*,
Yuri really existed, really died, and really died there.

| Kind | Fired when | Placeholders |
| --- | --- | --- |
| `death` | A person died recently on this map | `{name}`, `{place}` |
| `beast_kill` | A non-person died recently | `{kind}`, `{place}` |
| `firefight` | Combat happened at a node | `{place}` |
| `crowd` | 3+ NPCs of a player-hostile faction at one node | `{faction}`, `{place}`, `{count}` |
| `radiation` | A node has radiation | `{place}` |
| `anomaly` | A node has anomaly risk ≥ 0.15 | `{place}` |
| `rich` | A node is at full resources | `{place}` |
| `stripped` | A node is at zero resources | `{place}` |
| `border` | A node is a gateway | `{place}`, `{map}` |
| `trader` | A trader is solvent | `{name}`, `{place}` |
| `broke` | A trader is below 25% of their purse | `{name}`, `{place}` |
| `quiet` | Fallback when nothing is worth repeating | — |

Supply phrasings only for the kinds you want spoken; the rest are never used.

Two rules the engine enforces: a speaker only knows about **its own map**, and it
never repeats the same rumour twice in one conversation. Whether a dead thing is
a "person" (`death`) or wildlife (`beast_kill`) is decided by whether its faction
has non-`non_verbal` dialogue — a content decision, not a hardcoded list.

---

### Jobs

Jobs go in a `jobs` file (`"files": {"jobs": ["jobs.json"]}` in the
manifest). A template offers them by listing ids in its `jobs` field, and a
dialogue option with `"action": "jobs"` (or the `jobs` command) opens the board.

```json
{"jobs": [
  {"id": "bandit_bounty", "kind": "kill", "title": "Bounty: {target}",
   "text": "{target} has been robbing my runners near {place}. {reward} if he stops.",
   "target_factions": ["bandit"], "reward": [150, 250], "renown": 2, "favor": 50},
  {"id": "medkits", "kind": "fetch", "title": "Bring {count} {item}",
   "items": ["medkit"], "count": [2, 4], "reward": [80, 120], "time_limit": 120},
  {"id": "parcel", "kind": "deliver", "title": "Parcel to {place}",
   "item": "sealed_parcel", "to_tags": ["market"], "reward": [60, 90]},
  {"id": "the_end", "kind": "visit", "title": "The way north", "to": {"map": "north", "location": "gate"},
   "story": true, "once": true, "requires": ["the_middle"], "ending": "You walk through the gate..."}
]}
```

| Field | Meaning |
| --- | --- |
| `kind` | `kill` (a living NPC matching `target_factions` / `target_templates`), `fetch` (bring `count` of one of `items`), `deliver` (carry the `item` it hands you to the destination), `visit` (reach the destination), `stash` (search the destination; you find `count` rolls from `loot_table`). |
| `to` / `to_tags` | The destination: one exact node, or any node with one of the tags (nearby ones preferred). |
| `title` / `text` / `done_text` | Shown on the board and on completion. `{target}`, `{place}`, `{region}`, `{item}`, `{count}`, `{reward}`, `{giver}` are filled in. |
| `reward` / `renown` / `favor` | Money range, renown, and goodwill with the giver's faction. |
| `time_limit` | Turns to finish, or `0` for no limit. |
| `once` / `requires` / `story` | Never repeat; only offer after these job ids are done; always show it (highlighted) when eligible. Chain these for a storyline. |
| `ending` | Finishing this job ends the game with this text. A `visit` ending completes on arrival. |
| `weight` | How often an ordinary job is picked for the board. |
| `complete_on_arrival` | A `visit` job pays the moment you arrive instead of asking you to report back. |
| `excludes` | Never offer this job once any of these job ids is taken or done. Use it to make branching story paths exclusive. |

The validator checks every id a job names and warns about jobs no template
offers.

## 13. Balance

Every tunable number in the game. If a magic number appears anywhere in
`engine/`, that is a bug.

### `world`

| Field | Stock | Meaning |
| --- | --- | --- |
| `max_global_npcs` | 60 | Hard cap across all maps. |
| `resource_regen_chance` | 0.05 | Per-node, per-turn chance of regaining one resource. |
| `resource_regen_cap` | 3 | Ceiling for regrowth. |
| `default_loot_table` | `scavenge_common` | Used by nodes with no `loot_table`. |
| `corpse_decay_turns` | 40 | Bodies vanish after this. `0` = never, and they pile up. |
| `player_scavenge_attempts_per_visit` | 3 | Searches per node before you must move. |
| `player_scavenge_pity_step` | 0.05 | Bonus find chance added per failed search. |
| `player_scavenge_pity_cap` | 0.5 | Ceiling for that bonus. |
| `minutes_per_turn` | 0 | Game minutes per turn. `0` turns the clock (and day/night) off. |
| `start_hour` | 8 | Hour the game starts at. |
| `night_start_hour` / `night_end_hour` | 21 / 5 | When night falls and lifts. |
| `night_spawn_multiplier` | 1.0 | Scales ambient spawns at night: `2.0` means mutants come out in the dark. |
| `artifact_regen_chance` | 0 | Per-node, per-turn chance an artifact forms (up to the node's `artifact_cap`). |

### `survival`

| Field | Stock | Meaning |
| --- | --- | --- |
| `max_health` | 100 | Player maximum. |
| `rad_damage_per_point` | 1.0 | Damage per point of radiation absorbed. |
| `rad_sickness_threshold` | 10.0 | Accumulated rads at which sickness starts. |
| `rad_sickness_damage` | 2 | Damage per turn while sick. |
| `rad_decay_per_turn` | 0.05 | Natural rad shedding. |
| `shelter_blocks_radiation` | true | Shelters negate ambient radiation. |
| `anomaly_damage` | `[6, 18]` | Damage range when one triggers. |
| `anomaly_avoid_chance` | 0.5 | Chance to notice and escape it. |
| `bolt_reveals_anomaly` | true | Whether `bolt` reliably detects danger. |

| `hunger_per_turn` / `fatigue_per_turn` | 0 | How fast needs climb (out of 100). `0` turns the need off. |
| `starving_at` / `starvation_damage` | 80 / 1 | Hunger at which you take damage each turn. |
| `exhausted_at` / `exhausted_accuracy_penalty` | 80 / 0.15 | Fatigue at which your aim suffers, and by how much. |
| `sleep_fatigue_recovery` / `sleep_heal` | 10 / 2 | Recovered per turn of sleep. |
| `sleep_requires_shelter` | true | Whether `sleep` only works in shelters. |
| `bleed_chance` | 0 | Chance a hit opens a bleeding wound. `0` turns bleeding off. |
| `bleed_damage` / `bleed_clot_chance` | 1 / 0.1 | Damage per turn while bleeding, and the chance per turn it stops on its own. |
| `belt_slots` | 0 | Artifacts the player can wear for their passive effects. |

A node's `anomaly_risk` is the *chance of triggering*; damage comes from this
range and is deliberately independent of it.

### `combat`

| Field | Stock | Meaning |
| --- | --- | --- |
| `unarmed_damage` | 2 | Damage with no weapon and no claws. |
| `hit_variance` | 0.25 | ±25% damage spread. |
| `engage_chance` | 0.35 | Per-turn chance two hostiles at a node start shooting. |
| `break_contact_below_health` | 30 | Below this, a mobile NPC may flee. |
| `break_contact_chance` | 0.5 | Chance it does. Stationary roles never flee. |
| `aggro_spreads_to_faction_at_node` | true | Shooting one angers his mates present. |
| `corpse_bonus_table` | `corpse_bonus` | Extra loot added to every corpse. |
| `first_contact_grace` | true | Hostiles who only just noticed the player hold fire that turn. |
| `free_actions_in_combat` | false | Whether equipping, reloading and wearing stay free with hostiles present. |
| `parting_shot_chance` | 0.5 | Chance each hostile fires as the player leaves their node. |
| `base_hit_chance` | 1.0 | Chance an ordinary shot lands. `1.0` means nobody misses (the classic behaviour). |
| `min_hit_chance` / `max_hit_chance` | 0.05 / 1.0 | Clamp after every modifier. |
| `aim_bonus` / `cover_bonus` | 0.25 / 0.3 | Added by `aim`; subtracted by the target's cover (unless the node sets `cover`). |
| `wounded_accuracy_penalty` | 0 | Subtracted at most when the shooter is near death, scaled by wounds. |
| `night_accuracy_penalty` | 0 | Subtracted at night. |
| `renown_per_kill` | 1 | Renown for killing someone who was hostile to you. |
| `reinforcement.enabled` | true | Whether deaths summon backup. |
| `reinforcement.on_death_of_factions` | `["military"]` | Which factions reinforce. |
| `reinforcement.delay_turns` | `[3, 6]` | Arrival delay. |
| `reinforcement.count` | `[1, 2]` | How many arrive. |

### `storms`

| Field | Stock | Meaning |
| --- | --- | --- |
| `enabled` | false | Master switch. |
| `name` | `Storm` | What it is called everywhere (`{name}` in the texts). |
| `interval` | `[150, 250]` | Turns between storms. |
| `warning_turns` | 10 | How far ahead the header and PDA warn. |
| `duration` | 4 | Turns it lasts. |
| `damage_per_turn` | 20 | To anyone outside a shelter. |
| `refresh_artifacts` | true | Whether it reseeds artifacts when it ends. |
| `warning_text` / `start_text` / `end_text` | | What is announced. |

NPCs who hear the warning head for shelter, and the ones who don't make it die
where they stand.

### `progression` and `reputation`

`progression.ranks` is a list of `{"name", "renown"}` thresholds, lowest
first; the player's rank is the highest one reached. With no ranks, rank is
simply not shown.

`reputation.points_per_step` (100) is how much job goodwill shifts a faction's
regard for the player by one step, and `reputation.max_standing` (2) is the
ceiling.

### `economy`

| Field | Stock | Meaning |
| --- | --- | --- |
| `buy_multiplier` | 1.2 | Player pays `value × this`. |
| `sell_multiplier` | 0.6 | Player receives `value × this`. |
| `currency_name` | `RU` | Displayed everywhere. |

### `population`

| Field | Stock | Meaning |
| --- | --- | --- |
| `enabled` | true | Master switch for quota maintenance. |
| `check_every_turns` | 1 | How often quotas are reconciled. |
| `max_spawns_per_check` | 2 | Throttle, so a wiped map refills gradually. |
| `despawn_over_quota` | true | Cull surplus. |
| `migrant_tolerance` | 2 | How many of a template a map hosts that it has no quota for. This is what lets migration show without population running away. |

### `pda`

| Field | Stock | Meaning |
| --- | --- | --- |
| `max_history` | 200 | Events retained. |
| `default_lines` | 15 | Shown by bare `pda`. |
| `log_npc_movement` | false | Very noisy. |
| `log_npc_combat` | true | |
| `log_spawns` | false | |
| `hearing_radius` | 2 | How many moves away the player hears gunfire (and other local news). Deaths and world news reach the PDA map-wide. `-1` hears everything. |

Muted categories are dropped at write time, so they are invisible to rumours too.

### `ui`

| Field | Stock | Meaning |
| --- | --- | --- |
| `map_radius` | 2 | How many hops `map` shows. |
| `colors` | | Semantic roles → colour names: `neutral`, `hostile`, `friendly`, `warning`, `info`. Any colour rich understands works (`bright_cyan`, `#d4a017`). |
| `fog_of_war` | true | Hide map nodes the player has not been next to yet. |
| `title` | `Terminal Zone` | The banner and header title. |

---

## 14. Layering packs (writing a mod)

A pack can build on another with `requires` and ship only what it changes.

```json
{
  "id": "dark_valley",
  "engine_api": 1,
  "requires": ["core"],
  "files": {
    "items":    ["items.json"],
    "entities": ["entities.json"],
    "maps":     ["maps/dark_valley.json"]
  }
}
```

Required packs load first; the mod is merged on top.

**Merge rules**

| Section | How |
| --- | --- |
| `items`, `entities.templates`, `factions.factions` | Merged by `id`. Same id replaces. |
| `maps` | Merged by map `id`. A whole map file replaces a whole map. |
| `balance`, `loot`, `dialogue`, `entities.roles` | Deep-merged object by object. |
| `start` | Deep-merged. Omit it to inherit the base pack's. |

So overriding one item means shipping **one item**, not a copy of `items.json`.

`content/dark_valley/` is a complete working example: one map, two items, two NPC
templates, three files. It attaches itself to Garbage without touching a single
core file, using the two-way transition described in [§7](#7-maps).

```bash
python main.py --content content/dark_valley --validate
python main.py --content content/dark_valley
```

**Starting your own from scratch:** copy `content/core` to `content/mine`, change
`manifest.json`'s `id`, and edit. **Starting a mod:** make a directory with a
manifest declaring `"requires": ["core"]` and add only your files.

---

## 15. Recipes: how do I…

**Add a new level to the stock game**
1. Write `content/core/maps/swamps.json`. `files.maps` already globs `maps/*.json`.
2. Give one node a `transition` to an existing map's node. It becomes two-way.
3. Add `population.quotas` referencing existing templates.
4. `python main.py --validate`.

**Add a weapon**
1. Add to `items.json` with a `weapon` block. Make sure its `ammo` id exists.
2. Put it in a template `loadout`, a trader's `stock`, or a loot table.

**Add a faction**
1. Add to `factions.json` with a `territory_label` and `color`.
2. Add its relations. With `symmetric_relations` you state each pair once.
3. Add a template using it, and a dialogue in `faction_defaults`.
4. Give it territory: set `owner` on some map nodes, so its NPCs have a home.

**Add a mutant**
1. Add a template with `"role": "beast"`, a `display_type`, `natural_weapon`, and
   `"dialogue": "beast_growl"`.
2. Add it to a map's `ambient_spawns.templates` with a weight.
3. Tag some nodes `mutant_den`.

**Make a faction behave differently**
Copy a role, rename it, change the numbers, point that faction's templates at it.
Do not edit `engine/sim/ai.py`.

**Make the game harder**
Lower `player_scavenge_attempts_per_visit` and `resource_regen_chance`, raise
`anomaly_damage` and `rad_sickness_damage`, lower `sell_multiplier` and trader
`purse`, raise `engage_chance`.

**Make the world busier**
Raise `population.quotas` per map and `max_global_npcs`. Raise `migration.chance`
and `migrant_tolerance` for more cross-map traffic.

**Turn a system off**
Set `population.enabled: false` to freeze the population; `reinforcement.enabled:
false` to stop backup; `migration.chance: 0` per role to seal the levels;
`corpse_decay_turns: 0` to keep every body forever.

---

# Working on the engine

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

---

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

---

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

---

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

See [§12](#12-dialogue-and-rumours). `RumourMill.gather` inspects the PDA feed's
**structured data** — not its prose — plus live occupancy, terrain and trader
state, and returns weighted facts. Recent events weigh more.

---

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

---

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

---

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

---

## 23. Troubleshooting

**`Content error in ...` on startup.**
The message names the file and field. Fix that field. Common causes: a typo in an
id, a `links` entry naming a node that does not exist, a template using a role or
faction that is not defined.

**`unrecognised field(s): X`.**
The engine does not read `X`. Either you misspelled a real field, or you are
inventing one — in which case add it to the schema first ([§20](#20-adding-a-feature-to-the-engine)).
This is deliberate: silently ignoring it would be worse.

**`a role must define a 'default' weight table`.**
Every role needs `weights.default`. The other contexts are optional.

**`weight refers to goal 'X' which this role does not define`.**
Every key in a weights table must name a goal in the same role's `goals`.

**A location is unreachable.**
Validation warns about nodes with no links and no transition. Links are
bidirectional, so declaring it on one side is enough — check you spelled the id
right on that one side.

**My new map exists but I cannot walk to it.**
Something must point at it. Give one of its nodes a `transition` to an existing
node; two-way linking supplies the return trip. Verify with `--validate` — the
gateway count per map is printed.

**Boxes and lines show up as garbage.**
Your terminal is not using UTF-8. Use Windows Terminal (or set your terminal to
UTF-8), or run with `--ascii`.

**The game scrolls instead of filling the screen.**
The terminal is smaller than 80×22, or output is not a terminal. Enlarge the
window; `--plain` is the deliberate way to get scrolling mode.

**NPCs stand still / do nothing.**
Check the role: `mobile: false`, `stationary: true`, a `tether.max_distance` of 0
with `strict: true`, or `weights.default` that is all `idle`.

**NPCs never go to market.**
`trade.target_tags` must be set *and* some node must carry that tag, and
`offload_above_value` must be reachable — weight alone rarely triggers it.

**Population explodes or collapses in `--simulate`.**
Check `migrant_tolerance`, quotas, and whether a template is spawning on a map
that has no allowance for it.

**The game is silent about A-Life.**
`balance.pda` mutes categories. `log_npc_combat` is on by default;
`log_npc_movement` is off because it is overwhelming.

**Python not found on Windows.**
The Microsoft Store aliases in `WindowsApps` are zero-byte stubs. Install a real
Python (`winget install Python.Python.3.12`) and use its full path if `python`
still resolves to the stub.

---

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

---

## Credits and licence

Inspired by GSC Game World's *S.T.A.L.K.E.R.: Shadow of Chernobyl*. This is a
personal, non-commercial project and is not affiliated with GSC Game World.
