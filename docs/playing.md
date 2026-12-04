# Playing Terminal Zone

Installing, the commands, how fights and survival work, and what to do when something goes wrong. Back to the [readme](../readme.md).

1. [Install and run](#1-install-and-run)
2. [Your first ten minutes as a player](#2-your-first-ten-minutes-as-a-player)
23. [Troubleshooting](#23-troubleshooting)

---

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

## 23. Troubleshooting

**`Content error in ...` on startup.**
The message names the file and field. Fix that field. Common causes: a typo in an
id, a `links` entry naming a node that does not exist, a template using a role or
faction that is not defined.

**`unrecognised field(s): X`.**
The engine does not read `X`. Either you misspelled a real field, or you are
inventing one — in which case add it to the schema first ([§20](engine.md#20-adding-a-feature-to-the-engine)).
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
