# Changelog

## 2.0.0

The polish overhaul: from a prototype to a game.

### The game
- **The Hollow**, a new original default world: ten regions (two underground),
  137 places, five factions plus traders and wildlife, 55 items and a main story
  with three mutually exclusive endings. The prototype world is still available
  as `content/core`.
- Full-screen terminal interface: header with clock, storm countdown and
  combat flag, a live minimap, the main panel, a log and a status bar.
  `--plain` and `--ascii` for limited terminals.
- Drawn ASCII maps with fog of war, markers for hostiles, traders, shelters,
  radiation, anomalies and borders.
- Title menu: continue, new game, new hardcore game, load. Standard games save
  anywhere; hardcore games have one life and save themselves.
- Three difficulty presets, defined by the content pack.
- Everything is numbered and every command takes the number; tab completion,
  command history, "did you mean".
- One-time contextual hints, switchable with `hints off`.

### Mechanics
- Combat: hit chance with aiming, cover, wounds, darkness and exhaustion;
  grenades; bleeding; first-contact grace; parting shots when you flee.
- Survival: day and night, hunger, fatigue, sleep, storms that sweep the map.
- Relics: hidden in anomalous places, found with detectors, worn on a belt for
  passive effects.
- Jobs: bounties, deliveries, fetches, scouting and stashes generated from the
  live world; story chains with endings; renown ranks; faction goodwill.
- Armour slots that layer; numbered trading; finite trader purses.

### For modders
- Every new system is optional and off unless a pack switches it on; old packs
  load unchanged.
- New content fields: map `underground`, location `pos`/`map_label`/`art`/
  `cover`/`artifact_table`/`artifact_cap`, item `throwable`/`detector`/
  `passive`/weapon `accuracy`/armour `slot`, template `jobs`/`hazard_immune`,
  `jobs.json`, and the `storms`, `progression` and `difficulties` balance blocks.
- `--new-pack` writes a small working mod. Packs outside `content/` can
  require the shipped packs.
- The validator catches overlapping map positions and warns about unreachable
  places.

### Fixes
- Ambient wildlife now respects `max_global_npcs`.
- NPCs no longer shelter or sell in places held by their enemies.
- Nobody hostile is placed next to the player at the start.
- Plus every jank fix from the playtest: doubled prompts, PDA spam, name
  collisions, guards attacking at restricted borders, and more.

### Development
- Test suite (unit, story, rendering, save/load), a crash-hunting monkey bot, a
  balance bot, headless screenshots, `pyproject.toml` with a `terminal-zone`
  command.
- Documentation: a player's guide, a world guide for The Hollow, a modding
  guide with a five-minute quick start, and an engine guide, all in `docs/`.
- The debug log moved from the current folder to `~/.terminal_zone/tz_debug.log`.
- colorama is no longer used.
