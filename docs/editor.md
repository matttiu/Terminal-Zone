# Content editor

A browser page for editing content packs with forms instead of a text editor,
with a map you can drag places around on and a Play tab that runs your changes
on the spot. Back to the [readme](../readme.md). For what each field means,
see the [modding guide](modding.md).

1. [Starting it](#starting-it)
2. [Edit tab](#edit-tab)
3. [Map tab](#map-tab)
4. [Play tab](#play-tab)
5. [Saving, checks and backups](#saving-checks-and-backups)
6. [Renaming and "Used in"](#renaming-and-used-in)
7. [Making new things](#making-new-things)
8. [Mods: changing a pack without touching it](#mods-changing-a-pack-without-touching-it)
9. [Limits](#limits)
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

Your browser opens at `http://127.0.0.1:8765/`. The page only works while the
editor's terminal window is open; press Ctrl+C there (or close it) to stop.
The editor lists every pack in the folder that holds `--content`, so picking
another pack is the **Pack** dropdown at the top.

When you open one of the packs that ship with the game, a banner offers
**Make a mod** instead: see [Mods](#mods-changing-a-pack-without-touching-it).
Editing the shipped packs directly works too; every save is backed up.

The server listens on your own machine only (`127.0.0.1`) and refuses
requests that don't come from the page it served, so other websites can't
use it to change your files.

## Edit tab

Three columns:

- **Files**: the pack's manifest and every file it lists, by section.
- **Entries**: what is in the open file. A file is split into groups:
  lists of entries with an `id` (items, jobs, templates, map locations),
  objects of named entries (loot tables, roles, dialogues), **Sections**
  (other nested blocks such as `world` or `population`) and **General** (the
  file's plain top-level values). **+** next to a group adds an entry
  (a small one that already loads, for items, jobs, factions, templates, loot
  tables, dialogues and places); the search box filters by id and name.
- **The form** for the selected entry.

The forms are built from the data itself, so a mod's own files open too.
On top of that the editor knows the engine's rules:

- **Fields that name another id** (`item`, `faction`, `owner`, `loot_table`,
  `links`, `template`, `dialogue`, `jobs`, ...) get a dropdown of the ids that
  exist, and turn **red** when they name something that doesn't.
  `links`, `entry` and `location` offer the places on the right map.
- **Fields with a fixed set of values** are dropdowns: effect `op`, job
  `kind`, dialogue `action`.
- **Ranges** like `count` or `reward` are two number boxes; `pos` is x and y.
- **Lists of short ids** (`tags`, `links`, `jobs`) are chips: type and press
  Enter to add, × to remove.
- **Lists of small entries** (loot entries, loadouts, effects) are one row
  each; bigger ones (dialogue options, locations) are cards you can fold.
  Every list item has ↑ ↓ to reorder, ⧉ to duplicate and × to remove.
- **add field…** at the bottom of an object suggests the fields this kind of
  entry can have but doesn't use yet. A field name in amber is one the engine
  doesn't read there; the loader will reject it.
- **JSON** (top right) shows the entry as raw JSON for pasting or big edits.
  The form comes back when you switch to **Form**.

Above the form: **Rename…** (see [below](#renaming-and-used-in)),
**Duplicate**, and **Delete**, which first lists whatever still uses the
entry. Typing in the `id` box changes only the id, not the references to it.

**Undo** and **Redo** (the arrows in the top bar, or Ctrl+Z and Ctrl+Y while
you aren't typing in a box) step through your changes to the open file. A
dragged place or a burst of typing is one step.

In dialogs, Enter picks the highlighted button and a double-click on a list
entry picks it.

## Map tab

The open map, drawn from each location's `pos` and `links`.

- **Move**: drag a place to move it (it snaps to the grid; hold Alt for half
  steps). Drag the background to pan, use the wheel to zoom, and **Fit** to see
  everything. Two places can't share a spot.
- **Link**: click one place, then another, to add the link between them, or to
  remove it if they're already linked. Links are two-way, so the editor writes
  each link on one side only, as the shipped maps do.
- **+ Place** adds a place in the middle of the view. **Delete** removes the
  selected place and the links to it from this map.
- Click a place to edit all its fields on the right. Borders (`transition`)
  show in amber with where they lead. Places with no `pos` are lined up
  underneath, marked "(no pos)".
- **Play from here** starts a test run standing on the selected place;
  **Rename…** and **Delete** work as in the Edit tab.
- Click empty space for the map's own settings (`name`, `population`,
  `ambient_spawns`, ...).

## Play tab

A real game of the selected pack, drawn exactly as the terminal would draw it.
Type commands in the box at the bottom; ↑ and ↓ go through what you typed,
and Enter on an empty line turns the page of a long screen.

- **Start / Restart** begins a new run. **Seed** makes runs repeatable.
  **Start at** puts you on any place in any map.
- The Play tab plays the **saved** files. If the open file has unsaved
  changes, you're asked whether to save first. After you save during a run, a
  note says to press Restart to play the new version.
- Test runs never touch your saves: autosave is off, and `save`, `load` and
  `quit` are answered by the editor instead.

## Saving, checks and backups

Every change is checked as you make it: about a second later the editor loads
the pack (and every pack built on it) with your change in, using the game's
own loader, and shows the result in the top bar and at the bottom of the form.
A ✓ means the pack loads; warnings (an unreachable place, a job nobody
offers) are listed under it. A ✗ shows the same message
`--validate` would, with a link to the entry it names, even in another file.

**Save** (Ctrl+S) runs the same check first:

- If the pack loads, the file is written.
- If it doesn't, nothing is written and you see why. **Save anyway** is there
  for changes that span files, for example a loot entry for an item you'll
  add next. Until you fix it, the game won't start that pack.

What a save changes:

- **Only what you changed.** The shipped files are laid out by hand (short
  entries on one line, related fields grouped). A save rewrites just the
  values you edited, and writes new entries in the style of their neighbours,
  so a one-number change is a one-line diff. Line endings (CRLF or LF) are
  kept.
- **The old version is backed up** to `~/.terminal_zone/editor_backups/<pack>/`
  (`%USERPROFILE%\.terminal_zone\editor_backups` on Windows), timestamped. The
  last 30 per file are kept, plus the **original**: the first version the
  editor ever replaced, which is never deleted. Nothing is written inside the content folder
  except the file you saved.
- **Changes made elsewhere are safe.** If the file changed on disk after you
  opened it (say, in a text editor), the save is refused rather than
  overwriting it. Reload to see the other version.

**History** lists a file's backups. Opening one loads it as unsaved changes,
so you can look it over and save it, or undo. (A rename changes several files
at once, so an older copy of one file may no longer fit the others; the check
says so.)

**Revert** throws away unsaved changes to the open file. The editor also
warns before you switch files, packs or close the tab with unsaved changes.

## Renaming and "Used in"

Under every form, **Used in** lists the places that refer to the entry, from
the saved files, each a link to that spot. **Rename…** changes an id and every
one of those references in one go: in this pack and in every pack built on it
(renaming a `core` item also fixes `dark_valley`). Everything is checked
together and saved only if it all still loads, with a backup of each file it
touches. Your unsaved changes to the open file are saved along with it.
Undo can't step back over a rename, since other files changed too; use
History, or rename it back.

Places are renamed on their own map, including the borders on other maps
that lead to them.

## Making new things

- **+ New file** starts a file for a section the pack doesn't have yet
  (factions, dialogue, balance, ...), or copies a map from a pack this one
  builds on. Either way it is added to the manifest.
- **+ New map** creates `maps/<id>.json` with one place, and adds it to the
  manifest if the manifest lists maps by name rather than `maps/*.json`. A new
  map is unreachable until a place on it has a `transition` to the rest of the
  world (or one on an existing map points to it).
- **+ New pack** is the same as `--new-pack`: a small working mod built on
  the pack you choose, with one map, item, character, job and loot table.

## Mods: changing a pack without touching it

A mod is a pack that `requires` another and overrides parts of it: an entry
with the same id replaces the original whenever the mod is played. To make one,
use **+ New pack** (or **Make a mod** on the banner) and pick the pack it
builds on. Then, in any of the mod's files:

- **Copy from hollow…** (above the entry list; it names your base pack) copies
  an entry from the base pack into this file. Change it there; the entry list
  marks it **overrides hollow**. **Used in** shows where the base pack uses it
  ("gets your version"). Deleting your copy goes back to the original.
- **+ New file** copies a whole map to change.

The base pack's files are never written, so the original stays as it shipped.

## Limits

- One file is open at a time; save it before editing another.
- Comments aren't possible in JSON, so the editor has none to keep.
- A file that isn't valid JSON can't be opened in the forms. Fix it in a text
  editor first (the error says where).

## How it works

All in `engine/editor/`, standard library only:

| File | Does |
| --- | --- |
| `workspace.py` | Lists packs and files, builds the id index, checks a change by loading a temporary copy of the content folder, saves, backs up, renames and copies from base packs. No web code, so it is easy to test. |
| `refs.py` | Finds every reference to an id, and renames them, using the field lists in `hints.py`. |
| `jsontext.py` | Parses JSON keeping the position of every value, and writes an edit back by replacing only the values that changed. |
| `hints.py` | Which fields name ids, which take fixed values, which are long text. Built from the engine's own constants (`LOCATION_KEYS`, `JOB_KINDS`, `EFFECT_OPS`, ...) so it can't drift from the loader. |
| `live.py` | A live run: a normal `Game` driven by the full-screen front end, whose console records into a buffer that is exported as HTML. |
| `server.py` | A `ThreadingHTTPServer` on 127.0.0.1 with a small JSON API. Every call must carry the token printed into the page, and the `Host` header must be local. |
| `static/` | The page: `index.html`, `editor.css`, `editor.js`. Plain JavaScript, no build step. |

The tests are in `tests/test_editor.py`. When you add a field to the engine,
add it to the right `*_KEYS` constant (the loader needs that anyway), and add
it to `hints.REFS` if it names an id.
