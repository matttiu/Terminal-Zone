# Player's guide

Everything you need to play Terminal Zone: installing it, starting a game,
reading the screen, every command, and how fighting, surviving, trading and jobs
work. For the default world's places, people, items and story, see
**[The Hollow: world guide](hollow.md)**.

1. [Installing and starting](#1-installing-and-starting)
2. [Starting a game](#2-starting-a-game)
3. [Reading the screen](#3-reading-the-screen)
4. [How turns work](#4-how-turns-work)
5. [Commands](#5-commands)
6. [Moving around](#6-moving-around)
7. [Fighting](#7-fighting)
8. [Staying alive](#8-staying-alive)
9. [Gear](#9-gear)
10. [Relics](#10-relics)
11. [People, talking and trading](#11-people-talking-and-trading)
12. [Jobs, rank and reputation](#12-jobs-rank-and-reputation)
13. [The PDA and rumours](#13-the-pda-and-rumours)
14. [Saving, loading and settings](#14-saving-loading-and-settings)
15. [Advice for your first hours](#15-advice-for-your-first-hours)
16. [Troubleshooting](#16-troubleshooting)
17. [FAQ](#17-faq)

---

## 1. Installing and starting

### Windows, no Python needed

Download `TerminalZone-<version>-windows.zip` from the repository's
**Releases** page, unzip it anywhere, and double-click `TerminalZone.exe`.

Windows may say *"Windows protected your PC"* the first time, because the exe
is not signed. Click **More info**, then **Run anyway**. The options below work
the same way: `TerminalZone.exe --ascii`, `TerminalZone.exe --plain`, and so on.

The worlds are plain JSON in the `content\` folder next to the exe, so
[modding](modding.md) works exactly as it does from source. Saves live in
`%USERPROFILE%\.terminal_zone`, so you can swap in a newer version of the
folder without losing them.

### With Python (any system)

You need **Python 3.10 or newer**. From the game folder:

```bash
pip install -r requirements.txt     # installs rich and prompt_toolkit
python main.py
```

To get a `terminal-zone` command that works from any folder:

```bash
pip install -e .
terminal-zone
```

Or, without cloning, if you have access to the repository:

```bash
pipx install git+<repository URL>
terminal-zone
```

### Your terminal

The game fills the terminal with a fixed layout when the window is at least
**80 columns by 22 rows**. Bigger is better: 120x36 or more shows a lot more map.

- **Windows:** use **Windows Terminal** (the default on Windows 11). The old
  `cmd.exe` window works but may draw lines badly; add `--ascii` if it does.
- **macOS / Linux:** any modern terminal works.
- If the window is too small, or output is piped, the game switches to scrolling
  text automatically.

### Command-line options

| Option | What it does |
| --- | --- |
| *(none)* | Play the default world, The Hollow. |
| `--plain` | Scrolling text instead of the full-screen layout. Good for screen readers and small windows. |
| `--ascii` | Draw only plain ASCII characters, for terminals that show boxes as garbage. |
| `--seed <number>` | Make the world reproducible: same seed and same commands, same game. |
| `--content <folder>` | Play a different content pack, e.g. `--content content/core` for the small classic world. |
| `--validate` | Check a content pack for mistakes and exit (for modders). |
| `--simulate <turns>` | Run the world with no player and print a report (for modders). |
| `--new-pack <folder>` | Create a starter mod (see the [modding guide](modding.md)). |
| `--editor` | Open the [content editor](editor.md) in your browser, for the packs beside `--content`. |
| `--port <number>` | With `--editor`: the port to use, if 8765 is taken. |
| `--version` | Print the version. |

You can make `--plain` and `--ascii` permanent in the settings file
([section 14](#14-saving-loading-and-settings)).

---

## 2. Starting a game

The title screen offers:

| Choice | What it means |
| --- | --- |
| **Continue** | Load your most recent save. Only shown if you have one. |
| **New game** | **Standard** mode: save whenever you like with `save`. When you die you can load your last save. |
| **New hardcore game** | **One life.** You cannot save by hand; the game saves itself when you sleep, cross into a new region or quit to the menu. When you die, the save is deleted. If a hardcore run is already going, the game asks before replacing it. |
| **Saves** | Every save made with this content pack: pick one to **load** or **delete** it. Only shown if you have saves. |
| **Quit** | Leave. |

Type the number of a choice and press Enter.

### Difficulty

After choosing a mode you pick a difficulty (if the world offers more than one).
The Hollow has three:

| Difficulty | For whom | Changes |
| --- | --- | --- |
| **Wanderer** | Learning the game, or here for the story | You take 40% less damage, enemies aim worse, hunger and tiredness build slower, trade is cheaper, jobs pay more. |
| **Runner** *(recommended)* | The intended experience | No changes. |
| **Pathfinder** | Veterans | You take 35% more damage, enemies aim better, needs build faster, trade is dearer, jobs pay less. |

Difficulty is stored in your save and shown on the `status` screen.

---

## 3. Reading the screen

```
 ☢ TERMINAL ZONE  Fenline › Willow Farm  │ Day 1 07:30 day   TIDE IN 8   IN COMBAT     <- header
╭─ Fenline ──────────────────╮╭─ here ──────────────────────────────────╮
│                            ││ WILLOW FARM  SHELTER                    │
│ [Church]──[Willow Farm !⌂] ││ A farmhouse with its roof stove in...   │
│              │             ││                                         │
│        [Potato Fields]     ││ EXITS                                   │   <- main panel
│   minimap                  ││ 1 Drowned Church                        │
│                            ││ 2 Potato Fields                         │
│                            ││ PEOPLE                                  │
│                            ││ 1 ! Rook the Ear  Jackal  healthy       │
╰────────────────────────────╯╰─────────────────────────────────────────╯
╭───────────────────────────────────────────────────────────────────────╮
│ You move to Willow Farm.                                              │   <- log
│ Rook the Ear [Jackal] spots you and takes aim!                        │
╰───────────────────────────────────────────────────────────────────────╯
 HP ██████████ 100 │ RAD ░░░░░░ 0.0 │ Service Pistol 12/12 +30 │ 150 scrip │ 5.9/32 kg   <- status bar
>                                                                                       <- your prompt
```

### Header

- **Where you are:** region › place.
- **Clock:** day, time and phase (dawn, day, dusk, night). Each turn is 10 minutes
  in The Hollow.
- **Storm warning:** a yellow `TIDE IN 8` counts down the turns until the storm
  hits; a red `TIDE` means it is happening now.
- **IN COMBAT:** somebody here wants you dead.

### Minimap (left)

The area around you, centred on where you stand (highlighted). Lines are the
paths between places. Places you haven't visited or been next to stay hidden
(fog of war). An arrow `›` at the edge means the map continues that way;
type `map` for the whole area.

| Mark | Meaning |
| --- | --- |
| highlighted box | You are here |
| `!` | Somebody hostile is there |
| `$` | A trader |
| `⌂` | A shelter: blocks radiation and storms, and you can sleep there |
| `☢` | Radiation |
| `≈` | Anomalies (invisible traps) |
| `»` | A border into another region |
| `◆` | Where your tracked job wants you to go: the place itself, or the border that leads toward it. Shown even if you haven't been there. |
| grey box | Not visited yet |

With `--ascii` the marks become `R` (radiation), `~` (anomalies), `^`
(shelter), `>` (border) and `*` (job).

### Main panel (right)

Usually **where you are**: the description, who owns it, numbered **exits**
(with warnings like `!1 hostile`) and numbered **people**. Commands like
`inventory`, `status`, `help`, `jobs` and `journal` fill the whole width while
you read them (`map` too); the next command that does something brings back the
place view.

**Long screens have pages.** When something doesn't fit, the last line says
`▼ press Enter for more (page 1/3)` and the panel title shows `1/3`. Press
**Enter on an empty line** to turn the page; after the last page it goes back
to the first. Nothing is ever cut off.

**The job marker.** With a job taken, the header shows `◆ Relay Mast · 4 moves`,
and the exit that leads there is marked `◆` with the job's name. Follow the
diamonds. `track` chooses which job they point to.

### Log (bottom)

Your last commands and everything that happened: shots, wounds, news, tips.

### Status bar

| Part | Meaning |
| --- | --- |
| `HP ██████ 100` | Health. You die at 0. |
| `RAD ░░░░ 0.0` | Radiation in your body. Past the sickness threshold it hurts every turn. |
| `Service Pistol 12/12 +30` | Weapon in hand, rounds loaded / magazine size, + spare rounds carried. |
| `150 scrip` | Your money. |
| `5.9/32 kg` | Weight carried / what you can carry. Turns yellow, then red, as you fill up. |
| flags | `BLEEDING`, `hungry`/`STARVING`, `tired`/`EXHAUSTED`, `in cover`, `aiming`. |

---

## 4. How turns work

The world moves **only when you spend a turn**, and then everyone acts: people
walk, fight, loot, trade, and storms move in. Nothing happens while you're
reading.

- **Free** (no turn passes): `look`, `map`, `status`, `inventory`, `examine`,
  `pda`, `journal`, `help`, `bolt`, opening `trade` or `jobs`, and saving.
- **Free unless enemies are present:** `equip`, `wear`, `remove` and `reload`.
  In a fight, they cost a turn.
- **Always a turn:** moving, `wait`, `scavenge`, `loot`, `use`, `fire`,
  `aim`, `cover`, `throw`, `scan`, `sleep` (one turn per 10 minutes slept),
  and finishing a conversation.

**Confirmations.** Risky commands ask first: leaving a fight, shooting someone
who isn't hostile, throwing a grenade near bystanders, quitting, abandoning a
job. Type the same command again to go ahead.

---

## 5. Commands

Type a command and press Enter. **Everything on screen with a number takes the
number:** `go 2`, `fire 1`, `talk 3`, `loot 1`, `use 4`, `buy 2 20`, `accept 1`.
Names work too and can be partial: `go potato`, `fire rook`, `use dressing`.

- **Tab** completes commands and the names around you.
- **Up arrow** brings back earlier commands (history is kept between sessions).
- A typo gets a suggestion: `Unknown command 'scavange'. Did you mean 'scavenge'?`

### Looking

| Command | Short | What it does |
| --- | --- | --- |
| `look [thing]` | `l` | Show this place again, or look at someone or something. |
| `map` | `m` | The whole map of this region, with a legend. |
| `examine <thing>` | `x` | A person here (health, weapon, armour, attitude) or one of your items (full stats). |
| `status` | `st` | Health, radiation, protection, hunger, fatigue, rank, renown, difficulty, and how every faction regards you. |
| `pda [tab]` | `log` | Your PDA: `pda` (radio), `pda log` (news), `pda contacts`, `pda sos` (calls for help), `pda notes`. `pda quiet` stops radio lines appearing in the log; `pda loud` brings them back. |
| `bolt` | `b` | Throw a bolt to see whether this place has anomalies. Free. |

### Moving

| Command | Short | What it does |
| --- | --- | --- |
| `go <exit>` | `g`, `move` | Walk to a connected place: `go 2`, `go bus depot`, or `go` plus a region name to cross a border. You can also use the shorter name printed on the map. |
| `wait [turns]` | `z` | Let time pass, up to 20 turns. A long wait stops early if trouble arrives. |
| `scavenge` | `s`, `search` | Search this place. Each place has limited supplies that slowly come back, and you get a few tries per visit. Searching is also how you dig up a stash for a job. |
| `loot [# or all]` | | Strip a body, or `loot all` for every body and anything on the ground. Takes cash, then the most useful things first (story items, your ammo, medicine, food, relics, then whatever is worth most per kilo), stops when your pack is full, and leaves junk behind. |
| `take [#]` | `pick` | What's still lying here after looting, numbered; `take 3` picks one. This can overload you. |
| `junk [item]` | | Mark a kind of item as junk: `loot` leaves it, and `sell junk`, `drop junk` and `store junk` deal with all of it at once. Again to unmark. |
| `sleep [hours]` | `rest` | Sleep in a shelter (default 6 hours, maximum 12). Recovers fatigue and some health. You wake up early if something attacks or a storm starts. |

### Fighting

| Command | Short | What it does |
| --- | --- | --- |
| `fire [target]` | `f`, `shoot` | Shoot someone. With only one hostile here you can leave out the target. |
| `aim` | `a` | Spend a turn steadying your aim; your next shot is much more likely to hit. |
| `cover` | `c` | Get behind something solid; you are harder to hit until you move. |
| `throw [item]` | | Throw a grenade into the room. It hits several people, friend or foe. |
| `reload` | `r` | Reload from your spare ammunition. |

### Gear

| Command | Short | What it does |
| --- | --- | --- |
| `inventory` | `i`, `inv` | Everything you carry, numbered, with what's in hand, worn and belted. |
| `use <item>` | `u` | Eat, drink, bandage, inject. |
| `equip [item]` | `wield` | Hold a weapon, or the best one you have. |
| `wear [item]` | | Put on armour (or the best you have for every slot), or clip a relic to your belt. |
| `remove <item>` | `unequip` | Take off armour or unclip a relic. |
| `drop <item> [n]` | | Leave something on the ground. |
| `scan` | | Sweep this place for relics with a detector. |

### People

| Command | Short | What it does |
| --- | --- | --- |
| `talk [person]` | `t` | Start a conversation. Answer with the option numbers; `0` ends it. |
| `trade` | | Open a trader's shelf next to your pack, with what this trader pays for each of your things. |
| `buy <item> [n]` | | Buy, using the numbers on the trade screen: `buy 3`, `buy 2 20` for twenty of item 2. |
| `sell <item> [n]` | | Sell, the same way. `sell junk` sells everything marked as junk. |
| `stash` | | At a camp with a stash box, see what you've left there and in your other stashes. |
| `store <item> [n]` | `deposit` | Put things in this camp's stash: `store 3`, `store junk`, `store all` (keeps what you're using). Free. |
| `retrieve <item> [n]` | `withdraw` | Take things back out; `retrieve all`. Free. |
| `leave` | `0` while trading | Close the trade screen. |

### Jobs

| Command | Short | What it does |
| --- | --- | --- |
| `jobs [person]` | `work` | See what work someone here offers. Also pays you for finished jobs. |
| `accept <#>` | | Take job number # from the board you're looking at. |
| `journal` | `j` | Your open jobs, what's left to do for each, your rank and renown. |
| `track [#]` | | Choose which job the `◆` markers point to (numbered as in the journal). `track off` hides them; `track` alone shows what's tracked. |
| `abandon <#>` | | Give up on a job (numbered as in the journal). |

### System

| Command | Short | What it does |
| --- | --- | --- |
| `help [topic]` | `?`, `h` | Every command. `help gear` shows one group (looking, moving, fighting, gear, people, jobs, system); `help wear` explains one command in detail. |
| `save [name]` | | Save to a named slot (standard mode only). Default name `quicksave`. |
| `hints on` / `hints off` | | Turn the one-time tips on or off. |
| `quit` | `q`, `exit` | Back to the title menu (asks first). In hardcore mode this saves. |

---

## 6. Moving around

- **Exits are numbered** in the place view. An exit marked `!2 hostile` has two
  people who will shoot you on sight.
- **Borders** (`»` on the map) lead to another region; the exit shows the
  region's name. Crossing autosaves.
- **Territory.** Places can belong to a faction (`RUNNER CAMP`, `JACKAL TURF`,
  `QUARANTINE LINE`...). Walking into hostile territory is asking for a fight.
- **Restricted places** are guarded checkpoints. The guards stop you and ask for
  a toll. Pay, and you can pass through for good. Refuse, and you can turn back
  or fight your way in.
- **Fog of war.** You see places you've been to and the places next to them.
  Exploring reveals the map.
- **Underground regions** are dark and dangerous, but storms can't reach you
  there.

---

## 7. Fighting

Fights happen in the place you're standing in, one turn at a time.

**First contact.** Someone who has only just noticed you spends that turn taking
aim, so you always get the first action when you walk in on somebody.

**Fights are a commitment.** Once a fight starts, people stand their ground
until it's settled. Only the badly wounded break off and fall back (the log
says where to: `Sly breaks off and falls back toward Scrapyard.`), and they
move one place at a time, so you can chase them down. Creatures fight to the
death.

**Neutral ground.** Places marked `NEUTRAL GROUND` (Lowgate, Meeker's hut and
the Ledger's trading houses in The Hollow) are under a truce: nobody fights
there, you included. Enemies may be standing right next to you; settle it
outside.

**Hitting.** Every shot has a chance to miss. Your chance goes **up** when you
`aim` first or use an accurate weapon. It goes **down** when the target is in
cover, at night, when you are badly wounded, and when you are exhausted. The
same rules apply to them shooting at you, so take cover.

**A good routine:** `cover` on your first turn, then `aim` and `fire`
alternately against tough targets, or just `fire` at weak ones. Reload when
there is a lull.

**Damage.** Armour reduces every hit. Hits can make you **bleed** (see below).

**Grenades** hit up to several people in the room, **including friends and
bystanders**, who will remember it. The game asks first if non-hostiles are
present.

**Running away.** Leaving a place with hostiles in it asks for confirmation,
and each of them may get a **parting shot** at your back. Some will **come
after you** (hounds most of all): they arrive with you and fight on next turn.
Running for neutral ground or a camp is often the right call.

**Shooting the wrong people.** Shooting someone who wasn't hostile asks first.
If you go ahead, their whole faction (and its allies) turn hostile to you, and
that's very hard to undo. That includes your own side.

**Creatures** don't negotiate, don't take cover and can't be bribed. Many are
born of the field and shrug off radiation and storms.

---

## 8. Staying alive

| Danger | What happens | What to do |
| --- | --- | --- |
| **Wounds** | Health drops; at 0 you die. Badly wounded, you aim worse. | `use` medicine. Sleep in a shelter heals slowly. |
| **Bleeding** | A hit can open a wound that costs health every turn (`BLEEDING` on the status bar). It sometimes clots on its own. | `use` a field dressing or trauma kit. Always carry some. |
| **Radiation** | Hot places add radiation to your body (`Detector clicking. +0.4 rads.`). Past the sickness threshold (12 in The Hollow) you take damage every turn. It drains away slowly by itself. | Leave the hot place, wear masks and suits, `use` iodine, rotgut or rad flush. Shelters block it. |
| **Anomalies** | Invisible traps in some places (`≈`). Each turn there is a chance one goes off. | `bolt` tells you, for free, whether the ground is dangerous. Don't linger. |
| **Hunger** | Rises slowly. When it's high you're `hungry`; past the limit you're `STARVING` and lose health every turn. | `use` food. |
| **Fatigue** | Rises slowly. When you're `EXHAUSTED` your aim suffers badly. | `sleep` in a shelter, or `use` chicory or a stim. |
| **Storms (the Tide)** | Every couple of in-game days the header warns `TIDE IN 12`. When it breaks, anyone outside a shelter takes heavy damage every turn for several turns. | Get to a shelter (`⌂`) or go underground before the countdown ends. Afterwards, new relics appear. |
| **Weight** | Over your limit you can't pick more up. | Sell or drop salvage. Some relics let you carry more. |

---

## 9. Gear

**Weapons.** You hold one at a time (`equip`). Each fires its own kind of
ammunition, has a magazine and an accuracy rating. Pistols are light, shotguns
hit hard up close but miss more, and rifles are accurate and heavy.

**Armour** goes in **slots**: one item per slot (`head`, `body`). Worn pieces
**stack**. A 30% mask over a 5% jacket blocks about 33% of radiation (each
layer blocks its share of what gets past the last). `wear` with no item puts on
the best piece for every slot. Armour has two numbers: **damage reduction** and
**radiation protection**. Masks and hazmat suits are for radiation; vests and
coats are for bullets.

**Consumables** (food, medicine, drink): `use` them. `examine` shows exactly
what they do.

**Grenades:** see [Fighting](#7-fighting).

**Detectors** let you `scan` for relics. Better detectors find them more often.

`examine <item>` always shows full stats. The [world guide](hollow.md) has
tables of every item in The Hollow.

---

## 10. Relics

The field leaves strange objects in anomalous places (the game's commands call
them *artifacts*). You **can't see them** without a detector.

1. Go somewhere anomalous (`≈` on the map). `bolt` first.
2. `scan`. Your detector has a chance to find what's there. If it finds
   something you pull it out, but reaching into the field can hurt.
3. `wear` a relic to clip it to your **belt** (3 slots in The Hollow). Belted
   relics work every turn: they can heal you, drain radiation, add armour, let
   you carry more, or stave off hunger, and some have a price, like slowly
   adding radiation.
4. Or sell them: relics are worth a lot.

Relics grow back slowly over time, and every storm leaves fresh ones behind.

---

## 11. People, talking and trading

**Who's who.** The place view lists everyone here with their faction, role and
condition. `examine` shows more, including whether they're hostile. A `!` means
hostile.

**Talking.** `talk <person>`, then pick options by number. People can share
**rumours** (true news about the world), give advice, offer **work**, open
**trade**, or demand money. Guards and bandits may ask for a toll: paying makes
them leave you alone.

**Trading.** `trade` opens the trader's shelf beside your pack, both numbered.
`buy 2`, `sell 5`, `buy 1 30` (thirty of a stackable item). Traders charge more
than they pay. **They have limited money**, refilled over time, and their
shelves restock from what the world actually sells them. Trading is refused in
the middle of a fight.

**Each trader wants different things.** The trade screen shows what they pay
well for, what they pay little for and what they won't touch, and every item
in your pack shows this trader's offer. Relics fetch far more from a
researcher than from a camp cook; some traders refuse goods from the wrong
side altogether. A full shelf doesn't stop a sale: traders ship surplus out
with the next convoy.

**Stashes.** Camps and safe houses marked `STASH` (`▣` on the map) have a box
for you. `store` and `retrieve` take no time. `stash` also lists what you've
left in your other stashes, so you know where your spare armour is.

**Carrying too much.** You can load up to about a third past your capacity,
but only on purpose (`take` or `retrieve <item>`): `loot` stops at full.
Overloaded, every move takes an extra turn and tires you, which matters a lot
when you're running from something. The status bar says `OVERLOADED`.

---

## 12. Jobs, rank and reputation

**Getting work.** Some people offer jobs: camp leaders, traders, faction
officers. `jobs` (or the "work" option when talking) shows their **board**: up
to three offers that change every so often. `accept 2` takes the second one.

**Kinds of job:**

| Kind | What to do | How it completes |
| --- | --- | --- |
| **Bounty** | Kill a named person or creature. The target is a real NPC somewhere in the world; the journal says where it was last seen. | When they die (by anyone's hand), go back to the giver. |
| **Fetch** | Bring a number of a certain item. | Have them in your pack when you talk to the giver. |
| **Delivery** | Carry a package you're given to a place. | Paid on arrival. Don't lose the package. |
| **Scouting** | Reach a place. | Go back to the giver (some story steps pay on arrival). |
| **Stash** | Something is hidden at a place. | `scavenge` there to dig it up; you keep it. |

Some jobs have a **time limit** (shown in turns). `journal` lists every open
job, what's left, and for the tracked job which way to go
(`next: Old Highway, 4 moves away`); `READY` means go and collect. To collect,
find the giver and type `jobs`.

**Finding the way.** One job at a time is **tracked**: a new story job is
tracked automatically, otherwise the newest one. The `◆` on the map, the
exits list and the header point to where it wants you: the destination, the
bounty target's current position, or the giver when it's time to collect.
Across regions they point to the right border first. `track 2` follows another
job; `track off` turns the markers off.

**Story jobs** are shown in **yellow**. They unlock one at a time, and the last
ones end the game. At one point you must choose a side, and the other sides'
story jobs disappear. The [world guide](hollow.md#the-story) explains the
story without spoiling the ending text.

**Renown and rank.** Completed jobs and killing people who were hostile to you
earn **renown**. Renown raises your **rank** (shown in `status` and the
journal): Fresh Meat, Runner, Seasoned, Pathfinder, Legend of the Hollow.

**Reputation.** Each faction has an attitude toward you (`status` lists them).
Jobs earn goodwill with the giver's faction, and enough of it improves how they
regard you. Attacking someone of a faction makes it (and its allies) hostile.

---

## 13. The PDA and rumours

Your PDA is a radio. Stalkers talk on it: small talk, warnings about who's
camped where, reports of fights and deaths, the odd joke, answers to each
other. A couple of lines a turn appear in your log (`pda quiet` turns that off;
they're still on the PDA). The status bar shows `PDA n` for unread messages.

- **Who you hear.** Friendly and neutral people on your map. People you've
  talked to become **contacts** and you hear them anywhere; `pda contacts`
  shows whether each is alive and where. Hostile factions you only overhear
  when they're close, marked *overheard*: that's how you learn a gang is
  next door.
- **Calls for help.** When someone friendly on your map is losing a fight,
  they may call for help (`✚` on the map, `✚SOS` in the status bar,
  `pda sos` for the list). Get there while they're alive, make sure the fight
  is over, and they pay what they offered, plus goodwill with their faction
  and a new contact. Waiting and sleeping stop when a new call comes in.
- **The news.** `pda log` is the old PDA: firefights within earshot (about
  two places away), deaths, storms and faction news.
- **Notes.** Bodies, and now and then a scavenged corner, can hold something
  written down: a last entry, a dead drop, a letter. Some mark a hidden stash
  on your map (`✉`); `scavenge` there to dig it up. `pda notes` keeps all of
  them.

**Places remember.** Walk into a place and you may see what happened there:
fresh brass from a firefight and whose it was, a grave with a name scratched on
a board, a blood trail heading for the next place, boot prints. These are real
events from the simulation, and they fade with time.

It's all real. If it says a runner died at the Bus Depot, that person existed,
and his body (and gear) is lying there. Ask people "heard anything?" and they
tell you the same facts in their own words: who's camped where, which place
hasn't been picked over, where the radiation is bad, which trader is broke.

---

## 14. Saving, loading and settings

| | Standard | Hardcore |
| --- | --- | --- |
| Save by hand | `save` or `save <name>` | not allowed |
| Automatic saves | on starting, crossing a border, sleeping; each run has its own (`autosave-1`, `autosave-2`...), so a new game never overwrites an old one | the one `hardcore` slot: on starting, crossing a border, sleeping, quitting |
| On death | choose **Load your last save** | the save is deleted |
| Deleting | **Saves** in the title menu, pick a save, **Delete**, then type its name to confirm | the same, or by dying |

**When saves are deleted:** only when you delete one yourself from the Saves
menu (and type its name), when a hardcore character dies, or when you confirm
starting a new hardcore game over an existing one. Nothing else removes a
save.

**Saves never go into git.** They live in your home folder, not in the game
folder, and the game folder's `.gitignore` ignores `*.tzsave` files anyway.

**Where things are kept:** in a `.terminal_zone` folder in your home folder
(on Windows `C:\Users\<you>\.terminal_zone`):

| File | What it is |
| --- | --- |
| `saves/*.tzsave` | Your saves. Each one contains the whole world, so it keeps working even if the content pack changes later. |
| `settings.json` | Your preferences (below). |
| `history` | Commands you've typed, for the up arrow. |
| `tz_debug.log` | A technical log. Attach it when you report a bug. |

Set the `TZ_HOME` environment variable to keep all of this somewhere else.

**Do not load save files from other people.** Like any Python pickle, a crafted
save can run code on your computer.

**settings.json:**

```json
{
  "hints": true,
  "ascii": false,
  "plain": false
}
```

| Setting | Meaning |
| --- | --- |
| `hints` | Show one-time tips (also `hints on` / `hints off` in game). |
| `ascii` | Always behave as if `--ascii` was given. |
| `plain` | Always behave as if `--plain` was given. |

A missing or broken settings file is ignored; the defaults apply.

---

## 15. Advice for your first hours

1. **Talk to Mother Hask** at Lowgate and take *A voice on the relay*. It's a
   short, safe walk and starts the story.
2. **Check exits before moving.** `!1 hostile` means a fight. Go around if you
   can.
3. **Open every fight with `cover`.** Then shoot. Use `aim` against anything
   with a lot of health.
4. **Carry dressings and food.** Bleeding and hunger kill more runners than
   bullets do.
5. **Watch the header.** When `TIDE IN` appears, stop what you're doing and
   head for a `⌂`.
6. **`bolt` in any `≈` place**, and don't sleep or wait there.
7. **Sell salvage** (scrap, batteries, pelts, tags) to the Ledger traders.
   Money buys better armour, which matters more than a better gun at first.
8. **Take side jobs.** Bounties and deliveries pay well and earn renown, and
   faction goodwill opens doors.
9. **Get a mask before going north.** The Glasslands, the Station and the Deep
   are very radioactive.
10. **Save before big decisions** (standard mode). Choosing a side is final.

---

## 16. Troubleshooting

**Boxes and lines appear as garbage characters.**
Your terminal isn't using UTF-8. Use Windows Terminal, or run with `--ascii`
(or set `"ascii": true` in settings).

**The game scrolls instead of filling the screen.**
The window is smaller than 80x22. Make it bigger, or use `--plain` on purpose.

**The screen flickers or redraws oddly.**
Try a different terminal (Windows Terminal is the most reliable on Windows), or
use `--plain`.

**Tab completion or the up arrow doesn't work.**
These need `prompt_toolkit` and a real terminal. Run
`pip install -r requirements.txt`; in some IDE consoles they won't work, so use
a normal terminal.

**`python` isn't found, or opens the Microsoft Store (Windows).**
The `python` in `WindowsApps` is a stub. Install Python from python.org or with
`winget install Python.Python.3.13`, and tick "Add to PATH".

**`ModuleNotFoundError: No module named 'rich'`.**
Run `pip install -r requirements.txt` with the same Python you use to start the
game.

**`Content error in ...` on start-up.**
The content pack has a mistake; the message names the file and field. If you
didn't edit anything, run `git status` to see what changed. Modders: see the
[modding guide's troubleshooting](modding.md#15-troubleshooting-content).

**My save doesn't show up in Load.**
Saves only list for the content pack they were made with. Start the game with
the same `--content` you used then.

**Reporting a bug.** Note what you typed, and attach `tz_debug.log` from your
`.terminal_zone` folder. If you started with `--seed`, include the seed: the
same seed and commands reproduce the game exactly.

---

## 17. FAQ

**Does the world keep going when I'm not looking?**
Only when you spend turns, but then everywhere at once, not just near you.
People in other regions fight, loot, trade and travel.

**Can I make enemies friendly again?**
Some can be paid off for a while (`talk`, then pay). Faction hostility from
shooting their people is very hard to undo. Jobs for a faction slowly improve
its opinion of you.

**Why did a trader stop buying?**
They're out of money. Wait for their purse to refill, or sell elsewhere.

**Something killed a story character.**
Important characters come back after a while. Your jobs with them are kept.

**How long is the story?**
A careful first playthrough of The Hollow's story takes several hours. The
sandbox keeps going as long as you like before you take the last step.

**Can I play a different world?**
Yes: `--content content/core` for the small classic world, or make your own
([modding guide](modding.md)).
