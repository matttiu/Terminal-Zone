# Content editor

Build and change worlds in your browser without writing JSON: every part of a
pack organised by what it is (regions, characters, factions, items, dialogue,
story), forms that explain each field, graphs for maps, conversations and the
storyline, a wizard that starts a new world, and a Play tab that runs it while
showing the simulation underneath. Back to the [readme](../readme.md). The
[modding guide](modding.md) is the full reference for every field.

1. [Starting it](#starting-it)
2. [Finding your way around](#finding-your-way-around)
3. [Starting a new world](#starting-a-new-world)
4. [The views](#the-views)
5. [Play: watching the world run](#play-watching-the-world-run)
6. [Saving, checks and backups](#saving-checks-and-backups)
7. [Mods: changing a world without touching it](#mods-changing-a-world-without-touching-it)
8. [Renaming and "Used in"](#renaming-and-used-in)
9. [Editing JSON by hand](#editing-json-by-hand)
10. [How it works](#how-it-works)

---

## Starting it

```bash
python main.py --editor                          # edit the packs beside content/hollow
python main.py --content content/my_mod --editor # open with your own pack selected
python main.py --editor --port 9000              # if 8765 is taken
```

In the Windows build, double-click **Content Editor.bat** (or run
`TerminalZone.exe --editor`).

Your browser opens at `http://127.0.0.1:8765/`. The page works while the
editor's terminal window is open; press Ctrl+C there (or close it) to stop.
Every pack in the folder that holds `--content` is listed under the pack
button at the top left.

The server listens on your own machine only (`127.0.0.1`) and refuses requests
that don't come from the page it served, so other websites can't use it to
change your files.

## Finding your way around

- **The sidebar** lists the parts of a world: **World**, **Regions & Places**,
  **People & Creatures**, **Factions**, **Items**, **Loot**, **Dialogue**,
  **Story & Jobs**, **Radio**, **Rules**, then **Play** and the **Guide**. A
  red dot marks the part holding the problem that stops the pack loading.
- **Every view opens with two lines** on what the thing is and how the engine
  uses it, and a **Learn more** link into the Guide.
- **Forms explain themselves.** Each field has an ⓘ with what it does and an
  example. A field you leave empty shows the engine's default greyed out, so
  you can see what will happen without filling anything in. Rarely used
  fields sit under **Advanced**.
- **Ctrl+K** (or the search box at the top) jumps to anything: an item, a
  place, a character, a guide article, or an action such as "New item" or
  "Play from the start".
- **Undo and Redo** (Ctrl+Z, Ctrl+Y) work across the whole pack, with the step
  named in the tooltip ("Moved Lowgate", "Added Rusty Knife").
- **Advanced** at the bottom of the sidebar also shows **Files**: the JSON
  behind everything, with earlier versions of each file.

The Guide is a set of short articles on how a world is built and how the
engine runs it: regions and borders, tags, A-Life, factions and reputation,
items and loot, dialogue and rumours, jobs and story, the radio, rules, mods
and playtesting.

## Starting a new world

**✦ New world…** (bottom of the sidebar) walks you through it, with a live
preview, and every step has defaults so **Next** always works:

1. **Name** and a short description.
2. **Kind.** A *mod of an existing world* builds on it (its regions,
   characters and items stay, and yours join them). A *new standalone world*
   starts empty but copies the rules the engine can't run without (AI roles,
   name generators, balance) from a world you pick, so it plays at once.
3. **Factions**: the player's and a few others, with colours and who is
   hostile to whom.
4. **First region**: three to five places laid out as a path, a loop or a hub,
   one of them a shelter. A mod links it to the world it builds on.
5. **Player start**: where, with how much money and health, and what gear.
   Optionally a starter trader with a dialogue and a first job.

The world is created, checked with the game's loader and opened on the World
view, whose checklist then lists what to add next (creatures, a trader, a
first job).

## The views

**World.** The pack's name, description and version, what it builds on, the
player start and starting gear, a graph of the regions joined by their
borders, and a **health checklist**: anything the loader warns about, plus a
region with no shelter, no trader in the world, a place nobody can reach, a job
nobody offers, a faction with no members. Each item links to the fix.

**Regions & Places.** A region is a map. Drag places to arrange them; drag from
the ◦ handle on a place to another place to link or unlink them. Owner
colours, shelters, radiation, anomalies, traders and stashes show on the map.
A border to another region is drawn as a portal: click it to jump there.
**+ Place**, **Delete**, **▶ Play here** (start a test run standing there),
and the place's full form on the right. Click empty map for the region's own
settings: population quotas and wandering spawns.

**People & Creatures.** Characters grouped by faction as cards: health, gear,
behaviour, what they say, the jobs they offer and the shop they keep (stock,
cash, and what they pay extra for, by item or category). **Where they appear**
lists population quotas, placed characters and wandering spawns.
**Behaviours (roles)** are the AI presets, with their settings grouped
(movement, survival, trading, migration, squads). **Name generators** make
names.

**Factions.** The list, and a **relations grid**: click a square to cycle
hostile, neutral, friendly (both ways at once when relations are symmetric).
Colour, reputation settings and members.

**Items.** A table per category (weapons, armour, medicine, relics, ...) that
sorts by any column and edits numbers in place; click a row for the full form.
**Used in** shows the loot tables, shops, loadouts and jobs it turns up in.

**Loot.** Weighted tables, with each entry's weight shown as its chance and a
**roll 100 times** preview. "Where it's rolled" lists the places, characters and
jobs that use it.

**Dialogue.** Each conversation as a graph: the opening lines, then the
player's choices coloured by what they do (reply, trade, jobs, rumour, pay,
attack, leave) and what happens next. Click a choice to edit it; **+ Choice**
adds one. A preview shows how it reads in the game. **Rumours** (gossip that
reads the live world, with placeholder chips) and **Faction defaults** (who
says what when a character has no dialogue) have their own pages.

**Story & Jobs.** The jobs as a graph from top to bottom: an arrow for "only
after", a red dashed line for "not with", endings at the bottom, story jobs
highlighted. Drag from the handle under one job to another to add or remove a
requirement. **Board jobs** (random work) are listed in a table with weights.

**Radio** (when the engine has one). What the Zone says, from `comms.json`:
- **Chatter**: one card per kind of message (small talk, warnings, deaths,
  calls for help, storms, ...), with the placeholders that kind can use. Write
  one line per row; start a line with `[runner, ledger]` so only those
  factions say it. **Preview as** shows what one faction would say.
- **Replies**: someone answering a line a turn or two later.
- **Signs**: what a place shows of what happened there.
- **Ambience**: a line on arriving somewhere, by region, tag, day or night.
- **Notes**: found on bodies or while scavenging, with a preview. A note with
  a loot table points to a real stash.

**Rules.** Every tunable number, grouped (world, survival, combat, storms,
economy, population, ranks, difficulties, PDA, radio, screen), with sliders
where a range makes sense. Anything you leave out uses the engine's default,
shown greyed.

## Play: watching the world run

A real game of the pack, drawn in a terminal exactly as the game draws it.
Type commands in the box under it; ↑ and ↓ go through what you typed, and
Enter on an empty line turns the page of a long screen.

- **Start / Restart**. **Seed** makes runs repeatable; the drop-down starts you
  on any place in any region.
- Play uses the **saved** files. With unsaved changes you're asked whether to
  save first.
- Test runs never touch your saves: autosave is off, and `save`, `load` and
  `quit` are answered by the editor instead.

Beside the terminal, the world underneath:

- **Pulse.** A heartbeat line that beats once per turn, spikes when fights
  break out and goes flat when someone dies. The clock, day or night, the
  storm countdown, and your health, rads, food and money.
- **Live map** of any region (yours by default): every character is a dot in
  their faction's colour that moves as they travel; hostiles have a red ring,
  fighters flash. Click a dot or a place to inspect it.
- **Inspector.** For a character: what they are doing and where they're going,
  health, gear, money, what they carry and sell, their standing with you. For a
  place: who is there, finds, relics, bodies, radiation. **Teleport here**,
  **Spawn here…** and **Open in editor ↗** on anything you inspect.
- **World feed.** Everything that happens, near and far, including radio
  traffic, filtered by kind and region.
- **Population** by faction and by region.
- **Controls.** **▶ Run** lets the world tick by itself at 1×, 2× or 4× (it
  pauses while you type). **+10** and **+100** skip turns. **Heal**, **Give**
  (any item) and **Spawn** (any character, anywhere) set up a test without
  walking there.

## Saving, checks and backups

Every change is checked as you make it: a moment later the editor loads the
pack (and every pack built on it) with your change in, using the game's own
loader. The pill in the top bar shows ✓ (it loads), ⚠ (it loads, with
warnings) or ✗ (it doesn't, and why). Click it for the list; each problem links
to the field it names.

**Save all** (Ctrl+S) saves every changed file in one checked step:

- If the pack loads, the files are written and the button shows how many.
- If it doesn't, nothing is written and you see why. **Save anyway** is there
  for work in progress; the game won't start that pack until it's fixed.

What a save changes:

- **Only what you changed.** The shipped files are laid out by hand (short
  entries on one line, related fields grouped). A save rewrites just the values
  you edited, and writes new entries in the style of their neighbours, so a
  one-number change is a one-line diff. Line endings (CRLF or LF) are kept.
- **The old version is backed up** to `~/.terminal_zone/editor_backups/<pack>/`
  (`%USERPROFILE%\.terminal_zone\editor_backups` on Windows). The last 30 per
  file are kept, plus the first original forever. Files (under Advanced) opens
  earlier versions as unsaved changes you can look over, save or undo.
- **Changes made elsewhere are safe.** If a file changed on disk after you
  opened the pack (say, in a text editor), the save is refused rather than
  overwriting it.

The editor warns before you switch packs or close the tab with unsaved changes.

## Mods: changing a world without touching it

A mod is a pack that builds on another and overrides parts of it: an entry with
the same id replaces the original whenever the mod is played. Make one with the
wizard, or **Make a mod** on the banner that shows when you open a world that
ships with the game.

In a mod, the base world's entries appear greyed, marked with where they come
from. **Override** copies one into your mod to change; it is then marked
**overrides hollow**, and **Use hollow's** removes your copy again. The same
goes for rumours, radio lines and rules. The base pack's files are never
written, so the original stays as it shipped.

You can also edit the shipped worlds directly (a banner says so). Every save is
backed up.

## Renaming and "Used in"

Under every form, **Used in** lists everything that refers to the entry, in
this pack and in the packs it builds on, each a link. **Rename…** changes an id
and every one of those references at once, here and in every pack built on this
one (renaming a `core` item also fixes `dark_valley`). It is all checked
together and saved only if everything still loads, with a backup of each file
it touches. Places are renamed on their own map, including the borders on other
maps that lead to them.

## Editing JSON by hand

The editor and a text editor can share a pack: the editor keeps your layout,
and refuses to overwrite a file you changed elsewhere. For autocomplete and
inline help in your code editor:

```bash
python main.py --export-schemas schemas
```

writes a JSON Schema per kind of pack file into `schemas/`, built from the same
field list the editor uses (so the help text is the same), and
`schemas/vscode-settings.json`. Copy its `json.schemas` list into your
`.vscode/settings.json` to get completion, help on hover and a warning on a
misspelt field or a wrong type. The schemas check shape only; the loader still
has the last word on whether an id exists.

## How it works

All in `engine/editor/`, standard library only; the page is plain JavaScript
modules with no build step.

| File | Does |
| --- | --- |
| `catalog.py` | Every field the engine reads, by kind: label, control, default, group and help. Forms, the ⓘ help, "Used in", rename and the schemas all come from it. Built on the engine's own constants (`LOCATION_KEYS`, `JOB_KINDS`, the rule dataclasses, ...); a newer engine feature is offered only when the engine has it. |
| `workspace.py` | Lists packs, opens a whole pack at once, checks and saves sets of files together by loading a temporary copy with the real loader, backs up, renames, makes packs. No web code, so it is easy to test. |
| `jsontext.py` | Parses JSON keeping the position of every value, and writes an edit back by replacing only the values that changed. |
| `refs.py` | Finds every reference to an id, and renames them. |
| `newworld.py` | The new world wizard: a mod or a standalone world, checked before it is kept. |
| `live.py` | A live run: a normal `Game` whose console records into HTML, plus a snapshot of the simulation (map, characters, events, radio) and the test controls. |
| `schemas.py` | JSON Schema files from the catalog (`--export-schemas`). |
| `server.py` | A `ThreadingHTTPServer` on 127.0.0.1 with a small JSON API. Every call must carry the token printed into the page, and the `Host` header must be local. |
| `static/` | The page: `index.html`, `css/app.css`, and `js/` (`app.js` the shell; `core/` the store, undo and API; `ui/` the field controls and graphs; `views/` one per part of a world; `guide/` the articles). |

Tests: `tests/test_editor.py`, `tests/test_catalog.py` (the catalog matches
what the engine reads) and `tests/test_schemas.py` (every shipped file fits its
schema and uses only fields the editor knows). When you add a field to the
engine, add it to the catalog too; those tests say where.
