# Modding guide

Everything about content packs: the rule the engine follows, every JSON file
and field, layering mods on other packs, and recipes. Back to the
[readme](../readme.md). For how the code works, see the
[engine guide](engine.md); for the default world's content, the
[world guide](hollow.md).

1. [Your first mod in five minutes](#1-your-first-mod-in-five-minutes)
2. [The design rule everything follows](#2-the-design-rule-everything-follows)
3. [Repository layout](#3-repository-layout)
4. [Content packs: the mental model](#4-content-packs-the-mental-model)
5. [manifest.json: the pack front door](#5-manifestjson-the-pack-front-door)
6. [Maps](#6-maps)
7. [Factions](#7-factions)
8. [Items](#8-items)
9. [Loot tables](#9-loot-tables)
10. [Entities: roles, templates, names](#10-entities-roles-templates-names)
11. [Dialogue and rumours](#11-dialogue-and-rumours)
12. [Balance](#12-balance)
13. [Layering packs (writing a mod)](#13-layering-packs-writing-a-mod)
14. [Recipes: how do I…](#14-recipes-how-do-i)
15. [Troubleshooting content](#15-troubleshooting-content)

---

## 1. Your first mod in five minutes

> **Playing the Windows exe?** Everything here works the same: open a terminal in
> the game folder and type `TerminalZone.exe` wherever this guide says
> `python main.py`. The `content` folder sits next to the exe.

> **Prefer forms to JSON?** `python main.py --editor` opens the
> [content editor](editor.md) in your browser: every part of a world by what it
> is, forms that explain each field, a wizard that starts a new world or mod,
> and a Play tab that shows the simulation running. It edits the same files, so
> everything in this guide still applies: the forms just fill in the JSON.
> Editing by hand? `python main.py --export-schemas schemas` gives your code
> editor autocomplete and help for every file ([how](editor.md#editing-json-by-hand)).

```bash
python main.py --new-pack content/my_mod
```

This writes a small, complete, working mod built on The Hollow (add
`--content content/core` before `--new-pack` to build on the classic world
instead):

```
content/my_mod/
  manifest.json      requires "hollow"; lists the files below
  maps/my_mod_map.json  three new places; the first has a two-way border to the start location
  items.json         one new item
  loot.json          a loot table for scavenging your places
  entities.json      a hermit trader who offers a job
  jobs.json          a fetch job
  README.md          what each file is for
```

Play it, then change it:

```bash
python main.py --content content/my_mod             # walk out of the start camp into your places
python main.py --content content/my_mod --validate  # after every edit
```

Good first edits:

1. **Rename the places** and rewrite their descriptions in `maps/my_mod_map.json`.
2. **Add a fourth place:** copy a location object, give it a new `id`, a `pos`
   and add its id to a neighbour's `links`.
3. **Change what the hermit sells** (`stock` in `entities.json`) using any item
   id from the base pack's `items.json`.
4. **Put a monster in:** add `{"template": "gutterhound", "respawn_turns": 80}`
   to a location's `entities`.
5. **Give the hermit a second job:** add one to `jobs.json` and its id to his
   `jobs` list.

`--validate` names the file and the field of every mistake, and the game refuses
to start a broken pack, so you can't break anything by experimenting. Your mod
never edits the base pack's files, so updates to the base pack won't clobber it.

From here, the rest of this guide documents every file and field.

## 2. The design rule everything follows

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

## 3. Repository layout

```
main.py                     entry point: parses args, loads a pack, starts the game
readme.md                   the front page
CHANGELOG.md                what changed in each version
pyproject.toml              packaging: pip install -e . gives a terminal-zone command
requirements.txt            rich and prompt_toolkit
docs/
  playing.md                player's guide
  hollow.md                 the default world: places, people, items, story
  modding.md                this file
  engine.md                 how the code works
  editor.md                 the browser content editor (--editor)
  quests.md                 every job, choice and ending, word for word (spoilers)
.github/
  copilot-instructions.md   rules for AI agents working on this repo
  workflows/release.yml     a v* tag builds the Windows zip and publishes a Release

content/                    THE GAME WORLDS: all of the "what"
  hollow/                   THE DEFAULT WORLD: ten maps, jobs and story, every system on
    manifest.json           what this pack ships, its name, and where a new game starts
    balance.json            every tunable number, plus difficulty presets
    factions.json           factions and the relation matrix
    items.json              items, weapons, armour, grenades, detectors, relics
    loot.json               weighted loot tables
    entities.json           AI roles, NPC templates, name generators
    dialogue.json           dialogue trees and rumour phrasings
    jobs.json               the story chain and the procedural jobs
    maps/*.json             one file per region
  core/                     the small classic prototype world (two maps, most systems off)
  dark_valley/              an example mod that builds on core

engine/                     THE RULES: knows how, never what
  __init__.py               __version__ and ENGINE_API
  errors.py                 ZoneError, ContentError, CommandError
  log.py                    file logging to ~/.terminal_zone/tz_debug.log
  rng.py                    the single seeded random source
  save.py                   save files: header + compressed pickle of the world
  settings.py               ~/.terminal_zone/settings.json
  scaffold.py               --new-pack
  paths.py                  where content/ is: checkout, pip install, or next to the exe

  content/                  loading and validating packs
    schema.py               typed JSON accessors; every read reports its path
    loader.py               pack resolution, merging, cross-validation
    registry.py             Content: the only object the simulation is given

  model/                    content parsed into typed Python objects
    balance.py              the tunables and difficulty presets
    factions.py             factions, relations, reputation
    items.py                item definitions, stacks, effect operations
    loot.py                 loot tables
    roles.py                AI behaviour profiles
    templates.py            NPC blueprints and name generators
    dialogue.py             dialogue trees and rumour phrasings
    jobs.py                 job templates
    world.py                Location, ZoneMap, map parsing, pathfinding

  sim/                      the living world
    actors.py               Player, Npc, Inventory, Corpse
    ai.py                   role-driven decisions
    combat.py               one attack path for everybody: hit chance, damage, bleeding
    environment.py          radiation, anomalies, hunger, fatigue
    clock.py                time of day
    storms.py               the storm cycle
    jobs.py                 the job board and the player's journal
    population.py           quotas, wildlife, setpiece respawn, reinforcements
    rumors.py               turns live world state into things NPCs can say
    spawner.py              templates into NPCs
    pda.py                  the event feed
    engine.py               the tick

  editor/                   --editor: the browser content editor (see docs/editor.md)
    catalog.py              every field the engine reads: forms, help, refs, schemas
    workspace.py            packs, files, checks, saves, backups, renames
    jsontext.py             writes edits back without reformatting the file
    refs.py                 finds and renames every reference to an id
    newworld.py             the new world wizard
    live.py                 a real game drawn to HTML, plus a snapshot of its world
    schemas.py              JSON Schema files (--export-schemas)
    server.py               the 127.0.0.1 web server and its JSON API
    static/                 the page: HTML, CSS, JavaScript modules

  ui/                       presentation only
    session.py              title menu, new game, load, death
    game.py                 one game in progress: lookups, the turn contract
    commands.py             every player verb, and the command table
    render.py               every screen, as rich renderables
    mapview.py              the ASCII map: layout, edge routing, fog of war
    frontend.py             full-screen, plain and headless front ends
    completion.py           context-aware tab completion
    hints.py                one-time tips
    style.py                colours and text helpers
    art.py                  banner font and built-in art
    conversation.py         dialogue sessions

tests/                      pytest suite (python -m pytest)
  packs/systems/            a tiny test pack with every optional system on
tools/
  monkey.py                 random-input crash hunter
  survivor.py               careful-player balance bot
  screenshot.py             render the full-screen layout to text
  build_exe.py              build the Windows exe folder and zip into dist/
```

### Where is X documented?

| Looking for | Go to |
| --- | --- |
| How to play | [Player's guide](playing.md) |
| The default world's content | [World guide](hollow.md) |
| Starting a mod quickly | [Your first mod in five minutes](#1-your-first-mod-in-five-minutes) |
| Editing with forms instead of JSON | [Content editor](editor.md) |
| Adding a level | [Maps](#6-maps), [Recipes](#14-recipes-how-do-i) |
| Changing how an NPC behaves | [Roles](#10-entities-roles-templates-names), [How an NPC decides](engine.md#3-how-one-npc-decides-what-to-do) |
| Adding an item or weapon | [Items](#8-items) |
| Writing dialogue | [Dialogue](#11-dialogue-and-rumours) |
| Tuning difficulty | [Balance](#12-balance), [`difficulties`](#difficulties) |
| Writing a story or quests | [Jobs](#jobs) |
| Writing a mod | [Layering packs](#13-layering-packs-writing-a-mod) |
| Understanding the code | [Engine guide](engine.md#1-architecture) |
| Something broke | [Troubleshooting content](#15-troubleshooting-content) |
| What a word means | [Glossary](engine.md#8-glossary) |

## 4. Content packs: the mental model

Two words get confused constantly. They are not the same thing.

- A **map** is one level (a region): one JSON file in `maps/`. Fenline and
  Saltmarsh are two maps *in the same pack*. Adding an eleventh region to The
  Hollow means dropping `maps/quarry.json` into `content/hollow/maps/` and
  linking one of its places to an existing one. That is all.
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

## 5. manifest.json: the pack front door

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
| `name`, `description`, `version` | no | Human-facing. The title screen shows the name and description of the pack you started. |
| `engine_api` | no (default 1) | Must match the engine's `ENGINE_API`, or loading fails. |
| `requires` | no | Pack ids to load first. Looked up as sibling directories. |
| `files` | yes | Which files feed which section. Glob patterns allowed. |
| `start` | yes for a playable pack | Where a new game begins. Inherited from a required pack if omitted. |

The nine sections are `balance`, `factions`, `items`, `loot`, `entities`,
`dialogue`, `jobs`, `comms`, `maps`. A section you do not list simply
contributes nothing.

`requires` looks for sibling folders first. A pack kept somewhere else (say,
in your Documents folder) can still require the shipped packs `hollow` and
`core`; they are found in the game's own `content/` folder.

**Loadout entries** appear in several places and always take the same shape:
`"medkit"` for one, or `{"item": "medkit", "count": [1,3], "chance": 0.4}`.
`count` accepts a number or a `[low, high]` range; `chance` is 0–1.

## 6. Maps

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
| `shelter` | `false` | Blocks radiation and storms, allows `sleep`; NPCs flee here when hurt. |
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
| `stash` | `false` | The player has a stash box here: `store` and `retrieve` move things in and out without taking a turn. Its size is `balance.world.stash_capacity`. Put it in camps and safe houses. |
| `truce` | `false` | Neutral ground: nobody starts a fight here, the player included (`fire` and `throw` are refused, and NPC targets are dropped on arrival). Good for traders that every faction visits. |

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

## 7. Factions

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

## 8. Items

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

## 9. Loot tables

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

## 10. Entities: roles, templates, names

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
| `holds_ground` | from `balance.combat.npcs_hold_ground` | Stays and fights while its target is in the room. Retreating (below `survival.retreat_below_health`) and storms still win. |
| `breaks_contact` | `true` | Whether badly wounded NPCs may bolt mid-fight (`break_contact_below_health`). Set `false` for creatures that fight to the death. |
| `pursue_chance` | `0` | Chance to follow a player who runs from a fight with it, to the next place on the same map. Pursuers hold fire on the turn they arrive. |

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
| `max_stock` | `12` | Shelf size. A full shelf still buys; at each restock the trader ships out the oldest goods they bought until their own stock fits again. |
| `buys` | `{}` | What this trader pays more or less for, as a multiplier on the sell price: `{"relic": 1.4, "food": 0.5, "corps_tags": 0}`. Keys are item ids or item categories; an item id wins over its category. `0` means "won't buy". The trade screen tells the player. |

Giving each trader different tastes is what makes it worth carrying a relic to
the one who pays for relics instead of dumping it at the nearest counter.

## 11. Dialogue and rumours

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

### The radio, signs and notes (`comms.json`)

A pack's `comms` section makes the Zone talk. Without one the PDA still keeps
its log and its notices, but nobody chats on it. Everything is optional.

```json
{
  "player_handle": "the new runner",
  "chatter": {
    "ambient": {
      "lines": [
        "Quiet on {here}. Too quiet.",
        {"text": "Ledger frequency. Buying relics.", "factions": ["ledger"]}
      ],
      "replies": ["Copy that, {to}."]
    },
    "sos": {"lines": ["This is {me} at {place}, {enemy} all over me! {reward} {currency} if you come!"]}
  },
  "traces": {
    "grave": ["A shallow grave, the earth still dark. Somebody scratched '{short}' on a board, {ago}."]
  },
  "ambience": {"map:fenline": ["Frogs in the ditches, loud."], "tag:anomalous": ["Your ears pop."], "night": ["..."]},
  "notes": {
    "runner_last_entry": {
      "title": "A runner's PDA, last entry",
      "text": "Cached the extra kit at {place}. If anyone reads this, it's yours. Signed {short}.",
      "source": "corpse",
      "loot": "stash_small"
    }
  }
}
```

A **line** is a string, or `{"text", "factions"}` to restrict it to speakers of
those factions (a faction's voice). `{field}` placeholders are filled in; one
that opens a sentence gets a capital letter. A placeholder that doesn't exist
is printed as written, so typos are easy to spot.

**`player_handle`** is what people on the radio call the player.

**`chatter`**: one entry per kind, each with `lines` and optional `replies`
(somebody answering a line a turn or two later; `{to}` is who they answer).
Every line can use `{player}`, `{me}` (the speaker's short name), `{here}`,
`{map}`, `{faction}` and `{currency}`. Who hears what: contacts (people the
player has talked to) are heard from anywhere; other friendly and neutral
people only on the player's map; hostile factions only within
`balance.comms.intercept_radius` moves, shown as *overheard*.

| Kind | When | Extra fields |
| --- | --- | --- |
| `ambient` / `ambient_night` | Now and then (`ambient_chance`). Night falls back to `ambient`. | |
| `warning` | Instead of small talk, a friend warns about the biggest hostile crowd around. | `enemy`, `place`, `count` |
| `firefight` | Someone is in a fight. | `place`, `enemy` |
| `death_ally` / `death_enemy` | One of their own died / they killed someone. | `name`, `short`, `place`, `killer`, `victim_faction`, `kind` |
| `beast_kill` | They put down a creature. | same as above |
| `find` | They scavenged something worth having. | `item`, `place` |
| `restock` | A trader got a delivery. | `place` |
| `storm_warning` / `storm_start` / `storm_end` | The storm cycle. | |
| `sos` | A friendly person on the player's map is losing a fight: a **call for help**. | `place`, `enemy`, `reward` |
| `sos_thanks` / `sos_lost` | The player came in time / didn't (`name`, `short`). | `place`, `reward` |
| `player_kill` / `player_murder` | The player killed one of the speaker's enemies / one of their friends. | as for deaths |
| `player_region` / `player_rank` | The player reached a new map / rank. | `rank` |

Unknown kinds or keys are load errors.

**`traces`** are the signs a place keeps of what happened there, shown when
the player stands in it. Kinds: `firefight` (`{factions}`, `{ago}`), `grave`
and `carcass` (`{name}`, `{short}`, `{kind}`, `{ago}`), `blood` (someone
retreated wounded, `{toward}`), `tracks` (people passed through, `{faction}`,
`{toward}`). Signs fade: footprints in hours, graves never.

**`ambience`**: a line now and then on arriving somewhere. Keys are
`map:<map id>`, `tag:<location tag>`, `night`, `day` and `any`.

**`notes`** are found on bodies (`source: "corpse"`), while scavenging
(`"scavenge"`) or either (`"any"`). Each is read once unless
`"repeatable": true`. A note with a `loot` table hides a real stash two to six
moves away on the player's map and marks it; `scavenge` there digs it up. Note
text can use `{place}` (where the stash is), `{map}`, `{name}`/`{short}` (the
dead writer) and `{player}`.

Tune how chatty it is with the `comms` block in balance (below).

## 12. Balance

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
| `stash_capacity` | 0 | Kilograms each `stash` location holds for the player. `0` means no limit. |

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
| `overload_allowance` | 0 | How far past `carry_capacity` the player can load up, as a fraction (`0.3` = 30% more). Only a deliberate `take` or `retrieve <item>` goes over; `loot` stops at capacity. `0` turns overload off. |
| `overload_fatigue` | 0 | Extra fatigue per move while overloaded. Every overloaded move also costs an extra turn. |

A node's `anomaly_risk` is the *chance of triggering*; damage comes from this
range and is deliberately independent of it.

### `combat`

| Field | Stock | Meaning |
| --- | --- | --- |
| `unarmed_damage` | 2 | Damage with no weapon and no claws. |
| `hit_variance` | 0.25 | ±25% damage spread. |
| `engage_chance` | 0.35 | Per-turn chance two hostiles at a node start shooting. |
| `break_contact_below_health` | 30 | Below this, a mobile NPC may flee. |
| `break_contact_chance` | 0.5 | Chance it does. Stationary roles, and roles with `breaks_contact: false`, never flee. |
| `npcs_hold_ground` | false | NPCs stay and fight while their target is in the room, instead of carrying on with their goals mid-firefight. Roles can override it with `holds_ground`. The Hollow turns it on. |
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
| `corpse_cash` | `[0, 0]` | Money in a dead person's pockets (not creatures). Traders drop their purse instead. |
| `corpse_armor_survival` | 1.0 | Chance worn armour comes off a body in one piece. Lower it so the dead don't outfit everybody. |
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

### `difficulties`

A list of presets the player chooses from when starting a new game. Every
field but `id` is optional; numbers are relative to normal play.

```json
"difficulties": [
  {"id": "easy", "name": "Wanderer", "description": "For learning the valley.",
   "damage_taken": 0.6, "enemy_accuracy": -0.1, "needs": 0.6, "prices": 0.85, "rewards": 1.25},
  {"id": "normal", "name": "Runner", "description": "As intended."},
  {"id": "hard", "name": "Pathfinder", "damage_taken": 1.35, "enemy_accuracy": 0.08}
]
```

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | required | Stored in saves. |
| `name` / `description` | `Normal` / `""` | Shown in the menu. |
| `damage_taken` | 1.0 | Multiplies damage the player takes from attacks. |
| `enemy_accuracy` | 0.0 | Added to everyone's chance to hit the player (`0.1` = 10 points more). Only matters when `base_hit_chance` is below 1. |
| `needs` | 1.0 | Multiplies hunger and fatigue gain. |
| `prices` | 1.0 | Multiplies what traders charge the player. |
| `rewards` | 1.0 | Multiplies job money. |

The preset with id `normal` is the default (or the first, if there is none
called that). With fewer than two presets the menu is skipped. Packs without
`difficulties` get a single normal preset.

### `economy`

| Field | Stock | Meaning |
| --- | --- | --- |
| `buy_multiplier` | 1.2 | Player pays `value × this`. |
| `sell_multiplier` | 0.6 | Player receives `value × this`. |
| `currency_name` | `RU` | Displayed everywhere. |
| `trader_reserve` | 0 | Share of a trader's purse kept back from NPC sellers, so the player can still sell after a busy day. |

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

### `comms`

How chatty the radio is (see `comms.json` above). Only matters for packs with chatter.

| Field | Stock | Meaning |
| --- | --- | --- |
| `ambient_chance` | 0.05 | Per-turn chance of small talk. |
| `react_chance` | 0.6 | Chance someone remarks on a death, fight, find or call ending. |
| `reply_chance` | 0.4 | Chance somebody answers a line. |
| `cooldown_turns` | 6 | Before the same kind of message repeats on a map. |
| `max_per_turn` | 2 | Chatter lines per turn (calls for help and direct messages don't count). |
| `notify_lines` | 2 | Radio lines echoed in the game log per turn (`pda quiet` turns this off). |
| `max_history` | 150 | Messages kept. |
| `intercept_radius` | 2 | How close a hostile faction's speaker must be for the player to overhear. |
| `distress_chance` | 0.35 | Chance a friendly person losing a fight on the player's map calls for help. |
| `distress_turns` | 24 | How long a call stays open. |
| `distress_reward` | `[60, 180]` | What they pay if the player gets there and the fight is over. |
| `distress_goodwill` | 2 | Faction goodwill for answering. |
| `max_distress` | 2 | Open calls at once. |
| `note_chance` / `scavenge_note_chance` | 0.15 / 0.04 | Chance of a note on a dead person / while scavenging. |
| `ambience_chance` | 0.3 | Chance of an ambience line on arriving somewhere. |

### `ui`

| Field | Stock | Meaning |
| --- | --- | --- |
| `map_radius` | 2 | How many hops `map` shows. |
| `colors` | | Semantic roles → colour names: `neutral`, `hostile`, `friendly`, `warning`, `info`. Any colour rich understands works (`bright_cyan`, `#d4a017`). |
| `fog_of_war` | true | Hide map nodes the player has not been next to yet. |
| `title` | `Terminal Zone` | The banner and header title. |

## 13. Layering packs (writing a mod)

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

The quickest way to start one is `python main.py --new-pack <folder>` (see
[your first mod](#1-your-first-mod-in-five-minutes)). Mods for The Hollow
declare `"requires": ["hollow"]`.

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
core file, using the two-way transition described in [Maps](#6-maps).

```bash
python main.py --content content/dark_valley --validate
python main.py --content content/dark_valley
```

**Starting a whole new world:** copy `content/hollow` (everything on) or
`content/core` (small, most systems off) to `content/mine`, change
`manifest.json`'s `id` and `name`, and edit. **Starting a mod:** use
`--new-pack`, or make a folder with a manifest declaring `"requires": ["hollow"]`
and add only your files. In the [content editor](editor.md#mods-changing-a-world-without-touching-it),
**✦ New world…** makes either kind, and **Override** on any entry of the base
world copies it into your mod to change.

**Saves and mods.** A save contains the whole world, so changing a pack never
breaks an existing save; the change shows up in new games. Saves are listed
per pack id.

## 14. Recipes: how do I…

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

**Add a region to The Hollow**
1. Write `content/hollow/maps/quarry.json` (or put it in a mod with
   `"requires": ["hollow"]`).
2. Give every location a `pos` so the map draws neatly.
3. Give one node a `transition` to an existing node, e.g.
   `{"map": "yards", "entry": "slag_heaps", "two_way": true}`.
4. Add `population.quotas` with Hollow templates (`runner_scav`,
   `jackal_thug`, `gutterhound`...).
5. `python main.py --validate` and walk there.

**Add a story chapter**
1. In `jobs.json`, add a job with `"story": true, "once": true` and
   `"requires": ["<the job before it>"]`.
2. List its id in the giver's template `jobs`.
3. To branch, give rival jobs each other's ids in `excludes`.
4. To end the game, give the last job an `ending` text.

**Add a relic**
1. Add an item with `"category": "artifact"` and a `passive` block, e.g.
   `{"per_turn": [{"op": "heal", "amount": 1}], "rad_protection": 0.1}`.
2. Add it to the loot table named by some locations' `artifact_table`.

**Add a difficulty level**
Add an entry to `balance.difficulties` (see [`difficulties`](#difficulties)).

**Turn on storms, hunger or bleeding in a pack**
Set `storms.enabled: true`, `survival.hunger_per_turn: 0.1`, or
`survival.bleed_chance: 0.15`. Give the player food and dressings to answer
them, and make sure there are shelters.

**Turn a system off**
Set `population.enabled: false` to freeze the population; `reinforcement.enabled:
false` to stop backup; `migration.chance: 0` per role to seal the levels;
`corpse_decay_turns: 0` to keep every body forever.

## 15. Troubleshooting content

**`Content error in ...` on startup.**
The message names the file and field. Fix that field. Common causes: a typo in
an id, a `links` entry naming a node that does not exist, a template using a
role or faction that is not defined.

**`unrecognised field(s): X`.**
The engine does not read `X`. Either you misspelled a real field, or you are
inventing one, in which case the engine needs to learn it first
([adding a feature](engine.md#5-adding-a-feature-to-the-engine)). This is
deliberate: silently ignoring it would be worse.

**`two locations share pos [x, y]`.**
Every `pos` in a map must be unique, or the boxes would draw on top of each
other.

**`a role must define a 'default' weight table`.**
Every role needs `weights.default`. The other contexts are optional.

**`weight refers to goal 'X' which this role does not define`.**
Every key in a weights table must name a goal in the same role's `goals`.

**`WARN ... unreachable`.**
The player can never walk to that place from the start. Links are
bidirectional, so declaring one on either side is enough: check the spelling of
the id on that side, or that a border `transition` points into the map.

**My new map exists but I cannot walk to it.**
Something must point at it. Give one of its nodes a `transition` to an existing
node with `"two_way": true`. `--validate` prints the gateway count per map.

**`WARN job 'X' is offered by nobody`.**
Add the job id to some template's `jobs` list.

**NPCs stand still or do nothing.**
Check the role: `mobile: false`, `stationary: true`, a `tether.max_distance` of
0 with `strict: true`, or a `weights.default` that is all `idle`.

**NPCs never go to market.**
`trade.target_tags` must be set *and* some node must carry that tag, and
`offload_above_value` must be reachable: weight alone rarely triggers it.

**Population explodes or collapses in `--simulate`.**
Check `migrant_tolerance`, quotas, `max_global_npcs`, and whether a template is
spawning on a map that has no allowance for it.

**Everyone dies in the storm.**
NPCs only survive storms if a shelter (or an underground map) is within reach
of the warning. Add shelters, or raise `storms.warning_turns`.

**The game is silent about A-Life.**
`balance.pda` mutes categories. `log_npc_combat` is on by default;
`log_npc_movement` is off because it is overwhelming.

**Testing balance.** `python -m tools.survivor --pack <folder name> --games 20`
plays your pack with a careful bot and reports how long it lives and what
killed it. See the [engine guide](engine.md#7-testing-and-verification).
