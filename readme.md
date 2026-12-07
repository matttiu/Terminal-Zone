# Terminal Zone

A survival game in your terminal, set in a world that keeps running whether or
not you are watching. Scavengers search, fight, loot the dead, sell salvage and
migrate between regions on their own. You find out what happened from your PDA,
from gunfire in the distance, and from what people tell you around the fire.

```
 ☢ TERMINAL ZONE  Fenline › Willow Farm  │ Day 1 07:40 day   IN COMBAT                              
╭─ Fenline ──────────────────────────────╮╭─ here ─────────────────────────────────────────────────╮
│                                        ││ WILLOW FARM  SHELTER                                   │
│                                        ││ A farmhouse with its roof stove in by a tree that      │
│                                        ││ wasn't there when it was built. The willows grow in a  │
│                                        ││ perfect circle around it.                              │
│[Church !]──[Willow Farm !⌂]────[Bridge]││                                                        │
│                    │               │   ││ EXITS                                                  │
│             [Potato Fiel…]───         ›││ 1 Drowned Church   !1 hostile                          │
│                    │               │   ││ 2 Potato Fields                                        │
│[Sinkhole]───────[Ditch]──────         ›││ 3 Highway Bridge                                       │
│     │                              │   ││                                                        │
│     └─────────[The Wire]───────────┘   ││ PEOPLE                                                 │
│                                        ││ 1 ! Gaunt Hunter Fauna · Gutterhound healthy           │
│                                        ││                                                        │
│                                        ││                                                        │
│                                        ││                                                        │
╰────────────────────────────────────────╯╰────────────────────────────────────────────────────────╯
╭──────────────────────────────────────────────────────────────────────────────────────────────────╮
│ Gunfire in the distance: Scrapyard.                                                              │
│ Tip: Hostiles! 'cover' makes you harder to hit until you move, 'aim' steadies your next shot,    │
│ 'fire' shoots. Running with 'go' gives them a shot at your back.                                 │
│ > cover                                                                                          │
│ You get behind something solid. Incoming fire is 25% less likely to hit until you move.          │
│ Gaunt Hunter (Gutterhound) [Fauna] spots you and gathers itself to charge!                       │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
 HP ██████████ 100 │ RAD ░░░░░░ 0.0 │ Service Pistol 12/12 +30 │ 150 scrip │ 5.9/32 kg │ in cover
```

## The Hollow

Twelve years ago Meridian Station lit up like a second sun. Everything for
thirty kilometres changed, and the Quarantine Corps put a fence around it. You
are a **runner**: you go in for the relics the Lantern left behind and come back
out, if you're careful.

- **Ten regions, 137 places**: the fence line, a drowned marsh, rail yards run
  by the Jackals, a burnt forest, an abandoned company town and the tunnels
  under it, fields turned to glass, a dam, the Station itself, and what lies
  beneath it.
- **A living world.** Over a hundred people and creatures with their own goals
  and their own feuds. The bandit on your bounty board is a real person walking
  around somewhere right now.
- **Fights that are about position.** Shots miss. Take cover, aim, throw a
  grenade or run for it, knowing they get a shot at your back.
- **Survival that matters.** Radiation, anomalies, bleeding, hunger, sleep, and
  the **Tide**: a storm every couple of days that kills anyone caught in the open.
- **A PDA that talks.** Stalkers chat, warn, brag and call for help over the
  radio, all about things that really happened. Places keep the signs: graves,
  blood trails, spent brass, notes on the dead that lead to hidden stashes.
- **Relics** grow in anomalous places. Find them with a detector, wear them on
  your belt, or sell them.
- **A story with three endings.** The Corps want the Heart under the Station
  buried, Meridian want it shipped south, and the Choir want to walk into it.
  You can only help one of them.
- **Your rules.** Standard saves or one-life hardcore, three difficulties,
  hints that switch off when you no longer need them.

## Documentation

| Guide | For |
| --- | --- |
| **[Player's guide](docs/playing.md)** | Installing, the screen, every command, combat, survival, trading, jobs, saving, settings, troubleshooting, FAQ. |
| **[The Hollow: world guide](docs/hollow.md)** | The setting, factions, regions, people, the story (spoilers folded away), and tables of every item and creature. |
| **[Quests and story reference](docs/quests.md)** | Every story and side job, all dialogue choices, the three endings and rumours, word for word, with notes on loose ends. Full spoilers. |
| **[Modding guide](docs/modding.md)** | Your first mod in five minutes, then every content file and field, layering, recipes and troubleshooting. |
| **[Content editor](docs/editor.md)** | Building and editing worlds in your browser without JSON: a new-world wizard, explained forms, map, dialogue and story graphs, and a Play tab that shows the world running. |
| **[Engine guide](docs/engine.md)** | How the code works, how to add features, and how to test them. |
| **[Changelog](CHANGELOG.md)** | What changed in each version. |

## Play

**Windows:** grab the zip from the Releases page, unzip, double-click
`TerminalZone.exe`. No Python needed, and the worlds stay plain JSON in
`content\` for modding.

**From source:** Python 3.10 or newer.

```bash
pip install -r requirements.txt
python main.py
```

Or install it as a command: `pip install -e .`, then run `terminal-zone` from
anywhere.

The game draws a full-screen layout in any terminal of at least 80x22 (Windows
Terminal, iTerm2, any modern Linux terminal). Use `--plain` for scrolling text
and `--ascii` for terminals that can't draw box characters.

Everything on screen is numbered: `go 2`, `fire 1`, `talk 3`, `buy 4`. Tab
completes names, `help` lists every command, and `map` shows where you are.
Start by talking to Mother Hask.

**[The player's guide](docs/playing.md)** covers every command, how combat and
survival work, and troubleshooting.

## Make your own

The engine knows *how* the world works, never *what* is in it. Every faction,
item, creature, place, line of dialogue, job and balance number is JSON under
`content/`. Change it and you are playing a different game, without touching
Python.

```bash
python main.py --new-pack content/my_mod     # a small working mod to start from
python main.py --content content/my_mod      # play it
python main.py --content content/my_mod --validate
python main.py --editor                      # edit packs in your browser
```

The validator names the file and field of every mistake. Mods layer on top of
other packs without editing them.

Rather not edit JSON by hand? The editor opens in your browser: a wizard starts
a new world or a mod, every part of it has explained forms, maps, dialogue and
the storyline are graphs you edit by dragging, and the Play tab runs your world
while you watch every character, fight and storm. Every save is checked by the
game's own loader first, keeps the files' layout, and is backed up. See
[the editor guide](docs/editor.md).

**[The modding guide](docs/modding.md)** documents every file and field, with
recipes.

## Shipped content

| Pack | What it is |
| --- | --- |
| `content/hollow` | **The Hollow**, the default world. |
| `content/core` | The small original prototype world (two maps), kept as a classic. |
| `content/dark_valley` | An example mod that adds a map on top of `core`. |

## For developers

```bash
pip install -e ".[dev]"
python -m pytest                              # the test suite
python -m tools.monkey --games 20             # a bot that mashes random commands hunting crashes
python -m tools.survivor --games 20           # a careful bot, for balance: how long does it live?
python -m tools.screenshot "map" "status"     # render screens without a terminal
python main.py --simulate 1000 --seed 1       # run the world with no player and report
```

**[The engine guide](docs/engine.md)** covers the architecture, the turn
contract, the AI, and how to add a feature. Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

## Credits and licence

- **The engine** (everything outside `content/`) is licensed under the
  [GNU GPL v3](LICENSE). Use it, change it, build your own game on it; if you
  distribute a version, share its source under the same licence.
- **The game content** (`content/`) is licensed under
  [CC BY-NC-SA 4.0](content/LICENSE.txt). Mod it and share your mods with
  credit, but don't sell it.

The original prototype world in `content/core` is a fan tribute to GSC Game
World's *S.T.A.L.K.E.R.: Shadow of Chernobyl*; names from those games belong to
GSC Game World. The Hollow is an original setting. This is a personal,
non-commercial project and is not affiliated with GSC Game World.
