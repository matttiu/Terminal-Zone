# Changelog

## 2.2.0

- **Content editor 2: build a world without writing JSON.** The editor is
  rebuilt around the parts of a world instead of its files: regions and
  places, people and creatures, factions, items, loot, dialogue, story and
  jobs, the radio and the rules, each with two lines on how the engine uses
  it and a Guide of short articles behind it. Every field explains itself,
  and an empty one shows the default the engine will use.
  - **New world wizard:** a mod of an existing world or a new standalone one,
    with factions, a first region, the player start and optionally a starter
    trader, checked and ready to play in a minute.
  - **The whole pack is open at once.** Undo and redo across everything, and
    **Save all** checks and saves every changed file in one step. Hand
    formatting and line endings survive, and each file is backed up as before.
  - **Graphs and tables:** a map you link by dragging, a region graph, each
    conversation as a graph with an in-game preview, the storyline as a graph
    (drag to add a requirement), a faction relations grid, item tables you
    edit in place, loot odds with a test roll.
  - **Mods:** the base world's entries appear greyed; **Override** copies one
    into your mod and **Use hollow's** goes back. Base packs are never written.
  - **A health checklist** on the World view (no shelter, no trader, a place
    nobody can reach, a job nobody offers, ...), each item linking to the fix.
  - **Ctrl+K** jumps to anything.
  - **Play shows the heart beating:** beside the terminal, a pulse line that
    beats every turn, spikes on fights and flatlines on deaths; a live map of
    any region with every character moving on it; an inspector for any
    character or place; the world feed, radio included; population by faction.
    Let the world run by itself, skip 10 or 100 turns, heal, give items, spawn
    characters, teleport.
  - **Radio pages** for `comms.json`: chatter by kind with faction voices and
    replies, signs, ambience and notes.
  See [docs/editor.md](docs/editor.md).
- **`--export-schemas DIR`** writes JSON Schema files for every kind of pack
  file, built from the editor's field list, plus a VS Code snippet: autocomplete,
  help on hover and typo warnings when editing JSON by hand.
- **The PDA is a radio.** Stalkers talk on it in their own faction's voice:
  small talk, warnings about nearby gangs, fights, deaths, finds, restocks and
  storms, and they answer each other. The lines come from the real simulation
  (if someone reports a death at the Bus Depot, the body is there). Tabs:
  `pda` (radio), `pda log`, `pda contacts`, `pda sos`, `pda notes`. Radio lines
  also appear in the log; `pda quiet` turns that off.
- **Contacts.** Anyone you talk to joins your contacts: you hear them from
  anywhere and are told when one dies.
- **Calls for help.** A friendly stalker losing a fight on your map may call
  for help. Get there in time and they pay, with goodwill and a new contact.
- **Places remember.** Graves, blood trails, fresh brass and footprints show
  what happened where, and fade with time. Arriving somewhere sometimes gives
  a line of atmosphere.
- **Notes.** Bodies and scavenged corners can hold a last entry, a letter or
  a dead drop; some mark a real hidden stash on your map.
- **Stashes.** Camps marked `STASH` hold your things: `store`, `retrieve`,
  `stash`. Free, no turn spent.
- **Junk.** `junk <item>` marks a kind of item: `loot` leaves it, and
  `sell junk`, `drop junk` and `store junk` deal with all of it at once.
- **Smarter looting.** `loot` takes cash, then what matters (story items, your
  ammo, medicine, food, relics, then value per kilo), stops at a full pack and
  lists what's left; `take` picks from it.
- **Overload.** You can carry up to 30% more than your capacity, at the cost of
  an extra turn and extra fatigue per move.
- **Traders have tastes.** Each pays more for some things, less for others, and
  refuses some outright; the trade screen shows offers per item. Full shelves
  no longer refuse sales (surplus ships out at restock), and traders keep half
  their purse back from NPC sellers so you can still sell. Fixed: NPCs selling
  a stack were paid for one.
- **Bodies carry cash, and armour is often too shot up to take.**
- **Modding:** a new `comms` section (`comms.json`), the location field
  `stash`, `trade.buys`, and new balance fields (`comms`, `stash_capacity`,
  `overload_allowance`, `corpse_cash`, `corpse_armor_survival`,
  `trader_reserve`). All optional; old packs and saves keep working.
- **Survivor bot:** it no longer reports a stuck bot as a survivor (it could
  stand at a trader with a full shelf, waiting, for the whole run), it runs for
  it properly, and it warns if it ever had to wait because it was stuck.

## 2.1.0

- **Content editor:** `python main.py --editor` (or **Content Editor.bat** in
  the Windows build) opens a browser page for editing packs with forms: id
  dropdowns that turn red on a bad reference, a map you can drag places around
  and link up, and a Play tab that runs the game on your saved changes,
  starting from any place. Every save is checked by the real loader first,
  rewrites only what you changed (hand formatting and line endings survive),
  and backs up the old file to `~/.terminal_zone/editor_backups` (the last
  30, plus the first original forever, with a History to restore them).
  **Rename…** changes an id and every reference to it across files and
  dependent packs; **Used in** lists them; undo and redo; **Copy from…** and
  **+ New file** make mods that override a base pack without touching it.
  See [docs/editor.md](docs/editor.md).

- **Licensed:** the engine under the GNU GPL v3 (`LICENSE`), the game content
  under CC BY-NC-SA 4.0 (`content/LICENSE.txt`). The Windows zip now carries
  both, plus `THIRD_PARTY_LICENSES.txt` for Python and the bundled libraries.

## 2.0.2

First downloadable release.

- **Windows build:** a zip with `TerminalZone.exe`, no Python needed. The
  worlds ship as plain JSON in `content\` next to the exe, so modding works
  exactly as from source. Built by `tools/build_exe.py`; pushing a `v*` tag
  builds it on GitHub and attaches it to a Release.
- **`pip install` / `pipx install` now include the worlds.** Before, only an
  editable install (`pip install -e .`) could find `content/`.
- **Wounded NPCs retreat sensibly:** breaking off a fight, they fall back only
  to places they would normally walk into, never into hostile turf.
- **One toll covers a whole border crossing:** paying at a gateway also opens
  the matching gate on the far map.
- **New doc:** [quests and story reference](docs/quests.md), every job, choice
  and ending word for word, with a list of story loose ends.

## 2.0.1

Fixes from the first playtest.

- **Nothing on screen is cut off any more.** Long screens (help, inventory,
  status, jobs, journal, the place view) page with Enter instead of losing
  their bottom lines; reading screens use the full width.
- **Help** opens with an index of every command; `help gear` shows one group
  and `help wear` explains a command. A one-time tip points at the inventory.
- **Quest guidance:** the tracked job is marked with a diamond on the map, in
  the exits list and in the header, across regions; `track` picks the job.
  The journal says which way to go.
- **Fights are a commitment:** NPCs no longer wander off mid-fight. Only the
  badly wounded break off (and you see where they go), creatures fight to the
  death, and some enemies chase you when you run. In the Hollow, fights that
  end with a dead enemy went from 15% to about 40%; enemies walking off went
  from 73% to under 10%.
- **Neutral ground:** new location field `truce`. Lowgate, Meeker's hut and
  the Ledger's houses are safe from fighting.
- **Saves:** each standard run has its own autosave, a Saves menu loads or
  deletes (typing the name to confirm), and starting a new hardcore game asks
  before replacing the old run. `.gitignore` fixed and ignores save files.
- New role fields `holds_ground`, `breaks_contact`, `pursue_chance`; balance
  `combat.npcs_hold_ground`. All default to the old behaviour.
- Hollow balance: people are less tough, the starting pistol hits harder,
  cover protects more and Jackal thugs rarely carry coach guns.
- The survivor bot buys ammunition, resupplies at markets and reports how
  each fight ended.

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
