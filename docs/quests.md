# Quests, story and dialogue: writer's reference

Everything narrative in **The Hollow** (`content/hollow/`), with each text
**word for word** so you can find and edit it. This page is full of spoilers.
For the player-facing summary, see the [world guide](hollow.md#the-story).

Where each thing lives:

| What | File | Key |
| --- | --- | --- |
| Every job: story and side jobs, endings included | `content/hollow/jobs.json` | `jobs[].id` |
| Who gives which job | `content/hollow/entities.json` | `templates[].jobs` |
| Conversations, choices, rumours | `content/hollow/dialogue.json` | `dialogues.<id>` |
| Quest items (dispatch, sensor, ...) | `content/hollow/items.json` | `category: "quest"` |
| Teodor's cache contents | `content/hollow/loot.json` | `stash_teodor` |
| Story locations | `content/hollow/maps/*.json` | `locations[].id` |

The other two content packs have no quests: `core` (the stock Zone) has
dialogue but no `jobs.json`, and `dark_valley` (the example mod) adds one map
and a few items.

1. [How jobs work](#how-jobs-work)
2. [Story overview](#story-overview)
3. [Act one: Teodor](#act-one-teodor)
4. [Act two: choose a side](#act-two-choose-a-side)
5. [The three endings](#the-three-endings)
6. [Side jobs, by giver](#side-jobs-by-giver)
7. [Dialogue and choices](#dialogue-and-choices)
8. [Rumours](#rumours)
9. [Quest items and story places](#quest-items-and-story-places)
10. [Loose ends and things to consider](#loose-ends-and-things-to-consider)

---

## How jobs work

These rules come from the engine (`engine/sim/jobs.py`). They decide how your
text actually plays out.

**Kinds of job** (`kind`):

| Kind | What the player does | How it completes |
| --- | --- | --- |
| `visit` | Reach a place (`to` = fixed place, `to_tags` = random place with that tag) | Becomes *ready*; report back to the giver. With `complete_on_arrival` or `ending`, pays the moment you arrive. |
| `deliver` | Carry an item (`item`), handed over on accepting | Pays the moment you reach the destination with the item. |
| `fetch` | Bring `count` of one item picked at random from `items` | Hand in to the giver with `jobs`. |
| `kill` | Kill a specific living NPC picked from `target_factions` / `target_templates` (never a unique NPC; prefers the giver's own region) | Becomes ready when the target dies (by anyone's hand); report back. |
| `stash` | `scavenge` at a place; contents rolled from `loot_table` when accepted | Pays the moment you search there. |

**Fields that shape the story:**

- `story: true` jobs are always on the giver's board (they don't count toward
  the 3 random offers), shown in yellow, and tracked on the map first.
- `once: true` means it can only be done once. If abandoned or failed it
  comes back.
- `requires: [...]` means every listed job must be completed first.
- `excludes: [...]` hides this job while any listed job is **taken or
  completed**. This is what makes act two a one-way choice.
- `ending: "..."` means finishing the job ends the game, and this text is
  shown under **THE END** with turns survived, kills and renown.
- `done_text` is shown on completion. `text` is the offer and briefing.
- `reward: [min, max]` in scrip (times the difficulty multiplier). `renown`
  adds to rank. `favor` raises the giver's faction's opinion of you.
- `time_limit` is in turns (10 minutes each). Fail if it runs out.
- Placeholders filled in from the live world: `{target}`, `{place}`,
  `{region}`, `{item}`, `{count}`, `{reward}`, `{giver}`.

**Boards:** each giver shows all eligible story jobs plus up to 3 random side
jobs (weighted by `weight`, default 1), rerolled every 60 turns (10 hours).
If a unique giver dies, a replacement takes over and open jobs carry on.

---

## Story overview

```
Mother Hask (Lowgate, Fenline)
  s1_relay  ->  s2_teodor  ->  s3_hollowtown
                                     |
          +--------------------------+--------------------------+
          |                          |                          |
   Colonel Varga (Corps)    Dr. Brandt (Meridian)       The Cantor (Choir)
   corps1_dispatch          mer1_sensor                 choir1_offering
          |                          |                          |
   corps2_purge  <-- choosing any step 2 locks the other two step 2s -->
          |                  mer2_samples               choir2_silence
   corps3_charge             mer3_vault                 choir3_pilgrim
          |                          |                          |
   corps_end_seal            mer_end_extract            choir_end_join
   ENDING: bury it           ENDING: contain it         ENDING: join it
```

All three step 1s can be done. Taking any step 2 commits the player.

**Total story pay**, before difficulty:

| Path | Scrip | Renown | Favour |
| --- | --- | --- | --- |
| Act one | 210 | 9 | 50 (Runners) |
| Corps | 1,250 | 12 + ending | 400 |
| Meridian | 1,450 | 12 + ending | 400 |
| Choir | 650 | 12 + ending | 420 |

The ending jobs themselves pay nothing.

---

## Act one: Teodor

Given by **Mother Hask** (camp elder, Lowgate, Fenline. Runners).

### 1. A voice on the relay (`s1_relay`)

- **Kind:** visit **Relay Mast** (Fenline), then report back to Hask
- **Reward:** 60 scrip, 2 renown

> **Offer:** The old relay mast on Signal Hill caught a broadcast last night. A
> runner's call-sign: Teodor's. He went north a month ago. Climb up and listen
> for yourself.

> **On completion:** Static, then a voice, looping: "...cache at the hunter's
> blind in Ashwood... if anyone hears this... the door under the Station is
> OPEN..." Then static again.

Note: as a plain `visit`, arriving says "You've reached the place. Report back
to Mother Hask." The broadcast (`done_text`) only plays when you are paid back
at Lowgate, not on the mast. See [loose ends](#loose-ends-and-things-to-consider).

### 2. Teodor's cache (`s2_teodor`)

- **Requires:** `s1_relay`
- **Kind:** stash. `scavenge` at the **Hunter's Blind** (Ashwood). Pays on the spot.
- **Contents:** `stash_teodor` = Teodor's Journal
- **Reward:** 150 scrip, 3 renown

> **Offer:** Teodor was my sister's boy. If he left a cache at the hunter's
> blind in Ashwood, it'll tell us where he went. Search it. Bring back whatever
> you can.

No `done_text`. The Hunter's Blind description sets the scene: *"A camouflaged
hide built into a fallen trunk. Somebody has lived here recently: a bedroll,
ration tins, a carved T on the doorframe."*

The journal item reads: *"Water-stained, half the pages stuck together. The
last entries are about a door under the Station."*

### 3. The door under the Station (`s3_hollowtown`)

- **Requires:** `s2_teodor`
- **Kind:** visit **The Exchange** (Hollowtown). `complete_on_arrival`
- **Reward:** 0 scrip, 4 renown, 50 favour

> **Offer:** Teodor's journal names three people in Hollowtown: a Corps
> colonel, a Meridian doctor and the voice of the Choir. Each of them wants
> what's under the Station. Go to the Exchange in Hollowtown and hear them out.

> **On completion:** Hollowtown. Three powers, one prize. Colonel Varga at the
> Corps blockhouse, Dr. Brandt at the Meridian annex, and the Cantor out in
> Ashwood's chapel all have work for someone who has read Teodor's journal.

---

## Act two: choose a side

All three step 1s require `s3_hollowtown`. Each step 2 has
`excludes` on the other two step 2s.

### Corps path: Colonel Varga (Corps Blockhouse, Hollowtown)

Goal: bury the Heart under the mountain.

**C1. Dispatch to the Spillway (`corps1_dispatch`)**
- deliver **Corps Dispatch** to **Spillway Garrison** (The Spillway)
- 250 scrip, 3 renown, 100 favour

> **Offer:** Signals are down north of the Glasslands. Carry this dispatch to
> the Spillway garrison. Don't open it.

> **On completion:** The duty officer reads the dispatch twice, then looks at
> you like you've grown taller.

**C2. Silence a zealot (`corps2_purge`). COMMITS the player.**
- kill one random living **Choir zealot**, then report back
- excludes `mer2_samples`, `choir2_silence`
- 400 scrip, 4 renown, 150 favour

> **Offer:** The Choir's zealots have been guiding pilgrims past our lines and
> into the Station. {target} leads them. End it. This is the point where you
> choose a side, runner.

**C3. Plant the charge (`corps3_charge`)**
- deliver **Detonator Core** to **Reactor Hall** (Meridian Station)
- 600 scrip, 5 renown, 150 favour

> **Offer:** This is a demolition core. Carry it into the Station's reactor
> hall and leave it where the floor hums loudest. My engineers will arm it
> remotely.

> **On completion:** You wedge the core into a fissure in the reactor floor. A
> red light blinks once. Somewhere below, something notices.

**C4. Bury the Heart (`corps_end_seal`). ENDING.**
- visit **The Heart** (The Deep)

> **Offer:** The last charge needs a hand on the switch, right at the Heart.
> Go down. When you get there, it ends.

### Meridian path: Dr. Ilse Brandt (Meridian Annex, Hollowtown)

Goal: contain the Heart and ship it south.

**M1. Plant a sensor (`mer1_sensor`)**
- deliver **Sensor Package** to **Glass Spire** (The Glasslands)
- 250 scrip, 3 renown, 100 favour

> **Offer:** I need eyes on the field at the Glass Spire. Carry this sensor
> package there and set it down. It will do the rest.

> **On completion:** The sensor unfolds itself and blinks green. Somewhere in
> Hollowtown, Dr. Brandt smiles at a screen.

**M2. Field samples (`mer2_samples`). COMMITS the player.**
- fetch 1 relic, picked at random when offered: Knot, Glasswing or Hush
- excludes `corps2_purge`, `choir2_silence`
- 700 scrip, 4 renown, 150 favour

> **Offer:** The readings are extraordinary. I need a physical sample to
> calibrate: a Knot, a Glasswing or a Hush. Bring me {count} {item}. Work for
> me now and the others will not forgive it.

**M3. The sealed vault (`mer3_vault`)**
- visit **Meridian Vault** (The Underworks), then report back
- 500 scrip, 5 renown, 150 favour

> **Offer:** The Station's deep access codes were stored off-site, in a vault
> under Hollowtown. The Underworks. Get there and the codes will transmit to me
> automatically.

> **On completion:** A dead terminal flickers to life as you enter, spits a
> stream of numbers into the dark and goes quiet.

**M4. Contain the Heart (`mer_end_extract`). ENDING.**
- visit **The Heart** (The Deep)

> **Offer:** The codes open the deep levels. Go down to the Heart. The
> containment rig I've keyed to your counter will do the rest - it was built
> for this.

### Choir path: The Cantor (Chapel of Glass, Ashwood)

Goal: open yourself to the Heart and let it spread.

**K1. An offering (`choir1_offering`)**
- deliver **Choir Offering** to **Choir Cairn** (The Glasslands)
- 150 scrip, 3 renown, 120 favour

> **Offer:** Carry this offering to the cairn in the Glasslands, where the
> stones sing. Lay it down and listen. That is all.

> **On completion:** You set the bundle on the cairn. For a moment - just a
> moment - you hear it too.

**K2. The silencer (`choir2_silence`). COMMITS the player.**
- kill one random living **Corps trooper** or **heavy trooper**, then report back
- excludes `corps2_purge`, `mer2_samples`
- 300 scrip, 4 renown, 150 favour

> **Offer:** The Corps hunt our pilgrims on the road north. {target} has killed
> four of us. We do not ask lightly. Walk with us now, and the soldiers and the
> merchants will call you traitor.

**K3. The pilgrim road (`choir3_pilgrim`)**
- visit **The Atrium** (Meridian Station), then report back
- 200 scrip, 5 renown, 150 favour

> **Offer:** Walk the pilgrim road into the Station. Stand in the atrium under
> the broken dome and let it see you. Then come back and tell me what you
> heard.

> **On completion:** In the atrium the air sings a single note, and you
> understand - for the length of a breath - that it knows your name.

**K4. Answer the song (`choir_end_join`). ENDING.**
- visit **The Heart** (The Deep)

> **Offer:** Go down to the Heart, child. Do not take anything. Do not break
> anything. Just open your hands.

---

## The three endings

Shown when the player reaches **The Heart** on the matching path. The Heart:
*"A point of light hanging in the air at the bottom of the world, folding the
space around it like a hand closing. It is singing. It has always been
singing."* The Warden (420 HP, unique) guards the Deep.

**Corps: bury it** (`corps_end_seal`)

> You throw the switch. The Heart goes white, then silent, and the mountain
> folds in on top of it. You walk out through dust and darkness into a grey
> morning. Within a year the Tides stop. Within five, the Corps move the fence
> in by a kilometre, then another. They never mention your name, and you never
> ask them to. The Hollow is dying, slowly, and you killed it.

**Meridian: contain it** (`mer_end_extract`)

> The flask drinks the light. The Heart shrinks to a point, then to a spark,
> then to a cold weight in your hands. Meridian's helicopter takes you and the
> flask south, past the fence, to a facility with no name. You are paid more
> than you can spend. Ten years later you read about a new energy source, cheap
> and clean, and a new quarantine zone somewhere far away. You do not read the
> rest of the article.

**Choir: join it** (`choir_end_join`)

> You open your hands and the light comes in. It doesn't hurt. You see the
> valley the way the Heart sees it: every runner, every hound, every grain of
> glass, all of it singing. The Tide that follows is the largest anyone
> remembers, and it rolls south through the fence and doesn't stop. The Choir
> say you are still down there, singing. Some nights, on the relay at Signal
> Hill, runners swear they hear you.

The Choir ending calls back to the Signal Hill relay from `s1_relay`.

---

## Side jobs, by giver

Repeatable, generated from the live world. `{...}` is filled in when offered.

### Mother Hask (Lowgate, Fenline)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `fen_bounty_jackal` | Bounty: {target} | kill any Jackal | weight 1.2 | 120-200, 2 renown, 40 favour |
| `fen_hounds` | Hound trouble | kill Gutterhound or Hound Matriarch | | 80-140, 1 renown, 30 favour |
| `fen_fetch_food` | Feed the camp | fetch 2-3 Hardtack / Smoked Meat / Canned Stew | **300-turn limit** | 60-110, 30 favour |
| `fen_scout_marsh` | Scout {place} | visit a random landmark | | 50-90, 1 renown |

- **Bounty:** "{target} has been robbing our runners on the road north. He was last seen near {place}. Make it stop. {reward} scrip."
- **Hound trouble:** "A gutterhound pack keeps circling camp at night. One of them, {target}, is the boldest. Last seen near {place}."
- **Feed the camp:** "We're short on food. Bring me {count} {item} and I'll pay fair."
- **Scout:** "Nobody's been out to {place} in a while. Go and look, then tell me what you saw."

### Old Pell (Lowgate, Fenline. Ledger trader)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `fen_parcel` | Ledger parcel to {place} | deliver Sealed Parcel to a market | | 70-130, 30 favour |
| `fen_fetch_scrap` | Salvage order | fetch 2-4 Scrap Electronics / Battery Cell | | 90-150 |
| `fen_stash` | Dead man's stash at {place} | stash (`stash_small`, 2-3 items) | | 30-50 |

- **Parcel:** "A sealed parcel for the Ledger house at {place}. They'll pay you on arrival. Don't shake it."
- **Salvage:** "The Ledger is buying {item} by the crate. Bring me {count} and I'll pay over the counter price."
- **Stash:** "A runner who owed me money died before he could pay. Said he'd buried a stash at {place}. Dig it up and keep half. All right, keep all of it. Just tell me it was there."

### Old Meeker (Meeker's Hut, Saltmarsh. Runner hermit)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `marsh_fetch_meat` | Meeker's larder | fetch 1-2 Smoked Meat / Gutterhound Pelt | | 60-100 |
| `marsh_bounty_lopers` | The thing in the reeds | kill a Loper | | 180-260, 3 renown |

- **Larder:** "Bring an old man {count} {item}. My legs won't take the reeds any more."
- **Reeds:** "A loper - {target}, I call it, after the man it ate - hunts round {place}. Kill it and I'll give you everything I own. Which is not much."

### Mags (The Bazaar, the Yards. Ledger factor)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `yard_parcel` | Ledger crate to {place} | deliver Sealed Parcel to a market | | 90-160, 30 favour |
| `yard_fetch_batteries` | Power for the Bazaar | fetch 2-4 Battery Cell | | 120-200 |
| `yard_bounty_jackal` | Ledger bounty: {target} | kill any Jackal | **400-turn limit** | 180-260, 2 renown, 50 favour |
| `yard_stash` | Caravan cache at {place} | stash (`stash_good`, 2-3 items) | | 50-80 |

- **Crate:** "Take this to the Ledger at {place}. They're expecting it. They're always expecting it."
- **Batteries:** "The Bazaar's lights run on battery cells. Bring me {count} {item}."
- **Bounty:** "{target} hit one of our caravans near {place}. The Ledger remembers. Settle the account."
- **Cache:** "One of our caravans hid its cargo at {place} before the Jackals caught it. Recover it and it's yours."

### Quill (The Exchange, Hollowtown. Exchange master)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `town_parcel` | Exchange courier to {place} | deliver Sealed Parcel to a market | | 120-200, 40 favour |
| `town_relic_order` | Relic order: {item} | fetch 1 Coldstone / Ember Bead / Hush / Glasswing / Knot | | 550-850, 2 renown, 50 favour |
| `town_bounty_fauna` | Cull: {target} | kill Loper / Pale / Hound Matriarch / Tusker | | 220-360, 3 renown |
| `town_scout_glass` | Survey {place} | visit a random landmark | | 80-140, 1 renown |
| `town_stash` | Exchange cache at {place} | stash (`stash_good`, 2-3 items) | | 60-100 |

- **Courier:** "Ledger correspondence for {place}. Sealed, confidential, and late."
- **Relic order:** "I have a buyer south of the fence who wants a {item}. Bring me {count} and I'll pay well over the counter."
- **Cull:** "A {target} has been taking scavengers near {place}. The Exchange pays for dead monsters."
- **Survey:** "Maps of {place} are out of date. Go and look, come back and tell me."
- **Cache:** "The Exchange hid supplies at {place} before the last Tide. Recover them."

### Quartermaster Dunn (Spillway Garrison. Corps)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `spill_tags` | Bring them home | fetch 2-3 Corps Dog Tags | | 150-220, 2 renown, 60 favour |
| `spill_bounty_fauna` | Perimeter threat: {target} | kill Loper / Pale / Husk | | 200-320, 3 renown, 50 favour |

- **Tags:** "Every set of Corps tags out there is a family that doesn't know. Bring me {count} {item}."
- **Perimeter:** "A {target} has been hitting our patrols near {place}. Put it down."

### Dr. Ilse Brandt (side job alongside the Meridian path)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `mer_relic_buy` | Research sample: {item} | fetch 1 Ember Bead / Coldstone / Mothersalt / Thrum | | 450-650, 1 renown, 50 favour |

- "Meridian research requires a {item}. Bring me {count}. Premium rates."

### The Cantor (side job alongside the Choir path)

| Id | Title | Kind | Details | Reward |
| --- | --- | --- | --- | --- |
| `choir_relics` | A gift for the chapel | fetch 1 Ember Bead / Mothersalt / Thrum | | 300-450, 1 renown, 60 favour |

- "The chapel's song grows faint. A {item} would strengthen it. Bring {count}."

**Kesh** (Jackal boss, Kesh's Yard) has no jobs and uses the generic Jackal
shakedown dialogue.

---

## Dialogue and choices

Each dialogue has `lines` (one picked at random as the greeting) and `options`
(the player's choices). Option actions: `jobs` (job board), `trade`, `rumor`
(random rumour), `say` (one random line from its list), `pay` (pay scrip for an
effect), `attack`, `end`. `repeatable: true` keeps the option available.

**Default dialogue by faction**, used by anyone without their own:

| Faction | Dialogue |
| --- | --- |
| Runners | `runner_talk` |
| Ledger | `ledger_trader` (also Pell, Mags, Quill, Dunn) |
| Corps | `corps_checkpoint` |
| Jackals | `jackal_shakedown` (also Kesh) |
| Meridian | `meridian_talk` |
| Choir | `choir_talk` |
| Creatures | `beast_snarl` (also `beast_buzz` skitters, `husk_moan` husks, `pale_silence` Pale and the Warden) |

### Story characters

**Mother Hask** (`hask_talk`)

Greetings:
- "Sit down before you fall down, child."
- "Lowgate keeps whoever pays their way. Mostly in sweat."
- "Another face through the wire. Let's see if it comes back."
- "The Hollow took my husband, my brother and two good knees. It can wait for the rest."

Choices:
1. **You said you had work** → job board
2. **What is this place?** → one of:
   - "Twelve years ago Meridian Station lit up like a second sun. The Lantern, they called it after. Everything for thirty kilometres... changed. The Corps put a fence around it and called it quarantine."
   - "Runners like us go in for relics - pieces of whatever the Lantern left behind. The Ledger buys them. Meridian wants them back. The Choir prays to them. The Corps wants them all buried."
   - "Fenline is the edge. North is the Yards and the marsh, then Ashwood, then Hollowtown. Past that, the Glasslands, the Spillway and the Station. Nobody goes past the Station."
   - "The Tide comes every couple of days. Purple sky, singing counters. Get under a roof or get cooked."
3. **Heard anything?** → rumour
4. **I'll be going** → end

**Colonel Varga** (`varga_talk`)

Greetings:
- "Runner. You're either useful or you're a liability. Prove which."
- "Twelve years I've held this line. The Hollow grows a little every year. Did they tell you that?"
- "The Station is a wound. Wounds get cauterised."
- "Meridian wants their toy back. The Choir wants to worship it. I want it under a hundred tonnes of concrete."

Choices:
1. **What do you need?** → job board
2. **Why bury it?** → one of:
   - "Because every year the fence moves out another kilometre. Nobody south of it is told. Bury the Heart and the Hollow stops growing. Maybe it even shrinks."
   - "Meridian made this. Meridian would make it again, somewhere with a better fence and worse neighbours."
3. **What's moving out there?** → rumour
4. **Colonel** → end

**Dr. Ilse Brandt** (`brandt_talk`)

Greetings:
- "Ah. A field asset. Good. Wipe your feet, the sensors are delicate."
- "Meridian did not make a disaster, runner. We made a discovery that got loose."
- "The Heart is still producing. Do you understand what that means? Free energy. Medicine. Everything."
- "The Corps would bury the most important thing humanity ever found because it frightens them."

Choices:
1. **Show me what you have** → trade
2. **Have you got work?** → job board
3. **What is the Heart?** → one of:
   - "The core of the Lantern experiment. A point where the field folds back on itself. Everything you see in the Hollow - the relics, the creatures, the Tide - radiates from it."
   - "Contain it, ship it to a proper facility, and the Hollow will fade within a decade. Everyone wins. Especially Meridian, yes - I won't pretend otherwise."
4. **Heard anything?** → rumour
5. **Goodbye, doctor** → end

**The Cantor** (`cantor_talk`)

Greetings:
- "Be still. Listen. Do you hear it singing?"
- "We are not mad, child. We are listening."
- "The Lantern did not destroy this place. It woke it."
- "The soldiers want to bury God and the merchants want to sell Him. We only want to meet Him."

Choices:
1. **Trade** → trade
2. **Is there something I can do?** → job board
3. **What does the Choir believe?** → one of:
   - "That the Heart is a door, not a weapon. That what came through it is not finished. That the Hollow is a promise, and one day it will cover everything, and nobody will be hungry or afraid again."
   - "The Tide is the Heart breathing. Those who die in it are not lost; they are carried."
4. **What do you hear?** → rumour
5. **I'll go** → end

**Old Meeker** (`meeker_talk`)

Greetings:
- "Eh? Oh. A person. Haven't had one of those in a while."
- "Mind the water. It minds you back."
- "Lopers took the Hendriks boy. Took him in the reeds, quiet as you like."

Choices: **Trade**, **Need anything?** (jobs), **Heard anything?** (rumour), **Bye, Meeker**.

### Faction dialogue

**Runners** (`runner_talk`)

Greetings:
- "Another one through the fence. Sit, if you're sitting."
- "Keep your counter on. The quiet ones are the ones that get you."
- "You hear that hum? That's the Station. You stop hearing it after a week."
- "In, out, paid. That's the job. The rest is weather."
- "Don't stand in the open when the sky goes purple. That's all the advice you get free."
- "New boots. You're new. Everybody's new once."

Choices:
1. **Heard anything?** → rumour
2. **Any advice?** → one of:
   - "Throw a bolt before you step anywhere the air looks wrong. Bolts are cheaper than legs."
   - "When your counter starts to sing, you've got a dozen turns to get under a roof. The Tide doesn't care who you are."
   - "Relics don't show without a detector. Even a Tick Counter is better than squinting."
   - "Eat when you can, sleep where there's a roof. Tired hands miss."
   - "Take cover before you shoot, not after. And aim. Spraying is for the Corps."
   - "Carry dressings. It's not the bullet that kills you, it's the walk home leaking."
   - "Mother Hask has work, and the Ledger pays. Between them you'll eat."
3. **Walk safe** → end

**Ledger traders** (`ledger_trader`)

Greetings:
- "The Ledger buys, the Ledger sells, the Ledger remembers."
- "Scrip on the counter and we're friends. No scrip, we're acquaintances."
- "Relics, salvage, tags. Bring me any of it."
- "No credit. The Hollow kills debtors before I can collect."
- "Come to buy or come to look? Looking is free. Barely."

Choices: **Show me your stock**, **Any work?**, **What's the word?**, **Later**.

**Corps** (`corps_checkpoint`)

Greetings:
- "Halt. Quarantine zone. State your business."
- "Papers or payment. The Corps isn't fussy about which."
- "This sector is closed by order of the Quarantine Authority."
- "Keep your hands where I can see them, runner."

Choices:
1. **Pay the toll (120 scrip)**. Paid: "Logged. Move through and don't stop." (pacifies them and lets you through). Can't pay: "Not enough. Turn around."
2. **What's happening out there?** → rumour
3. **Draw on them** → combat
4. **Back away** → end

**Jackals** (`jackal_shakedown`)

Greetings:
- "Well, look. A runner with pockets."
- "Road tax, friend. Pay it or be it."
- "Nice boots. I'm a ten, what are you?"
- "You're on Jackal ground. That's an expensive mistake."

Choices:
1. **Pay them off (60 scrip)**. Paid: "Smart. Now walk before I get greedy." (pacifies them). Can't pay: "Empty? That's insulting."
2. **Open fire** → combat
3. **Back away slowly** → end

**Meridian** (`meridian_talk`). This is the toll at the Station's Main Gate.

Greetings:
- "Restricted research site. Meridian staff and authorised contractors only."
- "Keep moving. This is a Meridian security perimeter."
- "Dr. Brandt pays for samples. Everything else, we don't need."
- "Don't touch anything that hums."

Choices:
1. **Buy site access (200 scrip)**. Paid: "Access logged. Don't wander." (pacifies them and lets you through). Can't pay: "Come back with the fee."
2. **Heard anything?** → rumour
3. **Leave** → end

**Choir** (`choir_talk`)

Greetings:
- "Peace, wanderer. The Heart sees you."
- "Do you hear it? Under everything. Singing."
- "We will not harm you unless you harm the song."
- "Take a token. Someday you'll understand what it means."

Choices:
1. **What do you hear?** → rumour
2. **Tell me of the Heart** → one of:
   - "It is a door. Every Tide it opens a little wider."
   - "The Cantor heard it first. In the chapel in Ashwood, before the fire. Go to the chapel if you would listen."
   - "The soldiers would close it. The merchants would sell it. Only we would walk through."
3. **Go in peace** → end

**Creatures** (no choices, `non_verbal`)

- `beast_snarl`: "\*it drops its head and growls, low and wet\*" / "\*ribs heaving, it circles you, unhurried\*" / "\*a whine, then teeth\*" / "\*it watches you with eyes like spoiled milk\*"
- `beast_buzz`: "\*the air fills with a dry, clicking hum\*" / "\*a cloud of something with too many legs lifts off the ground\*"
- `husk_moan`: "\*it turns its face toward you - or what is left of one\*" / "\*a sound like a word, almost\*" / "\*it shuffles closer, counter-click rising with every step\*"
- `pale_silence`: "\*nothing. Then the light bends where something is standing\*" / "\*you hear breathing that is not yours\*" / "\*every hair on your arms stands up\*"

---

## Rumours

Picked by the engine from what is actually happening in the world
(`dialogue.json` → `rumors`). Placeholders: `{name}`, `{place}`, `{kind}`,
`{faction}`, `{count}`, `{map}`.

| Trigger | Lines |
| --- | --- |
| `death` | "They found {name} at {place}. Counter still clicking on the body." / "{name} didn't come back from {place}. Somebody's already sold his boots." / "Don't go asking after {name}. {place} kept him." / "{name} caught one at {place}. That's the Hollow for you." / "Raise a cup for {name}. {place}, they say. Quick, they say. They always say quick." |
| `beast_kill` | "Somebody dropped a {kind} out at {place}. They never travel alone." / "There's a dead {kind} at {place}. Whatever's eating it isn't." / "{kind} carcasses turning up round {place}. Something's moving them on." / "Shot a {kind} at {place}, the way I heard it. Good riddance." |
| `firefight` | "Heavy shooting at {place} a while back. Then nothing. Nothing's worse." / "Heard rifles from {place}. Didn't go and look. I'm not stupid." / "{place} was loud. Count the shells if you go, not the bodies." / "Somebody had a war at {place}. Not my war." |
| `crowd` | "{faction} are thick at {place} - {count} at least. Walk around." / "Don't go near {place}. The {faction} own it today." / "{count} {faction} dug in at {place}. That's not a patrol, that's a wall." / "{place} belongs to the {faction} right now. Ask again tomorrow." |
| `radiation` | "{place} is hot. Counter screams the second you're in." / "Stay out of {place} unless you've got flush to spare." / "{place}? Mask on, mouth shut, out quick." / "The dust at {place} is the kind you take home in your lungs." |
| `anomaly` | "{place} is full of bent air. Throw something before you step." / "Ground bites at {place}. Bolts, then boots." / "Runner walked into {place} without testing it. Still there, in a manner of speaking." / "{place} shimmers if you look sideways. Look sideways." |
| `rich` | "Nobody's turned over {place} yet. Be first." / "{place} hasn't been picked. Won't last." / "There's still something worth carrying at {place}." / "Short on supplies? {place}. Quiet lately." |
| `stripped` | "{place}? Picked to the studs." / "Don't waste your legs on {place}. Nothing left." / "{place} is empty. I checked. Twice." |
| `border` | "{place} is the road to {map}. It'll cost you, one way or the other." / "Want {map}? Through {place}. Bring scrip or bring nerve." / "The way to {map} runs through {place}. I'd go round. There is no round." |
| `trader` | "{name} still deals at {place}. Fair, for a Ledger shark." / "Got something to sell? {name}, at {place}." / "{name} at {place} was buying when I passed." |
| `broke` | "{name} at {place} is tapped out. Somebody sold half the valley to him." / "Don't haul to {name}. Purse is empty." / "{place} can't pay. Wait for the Ledger caravan." |
| `quiet` | "Nothing. And I don't like nothing." / "Quiet. The Hollow's holding its breath." / "Got nothing for you. Ask someone who leaves the fire." / "No news. Count that as good news and keep walking." |

---

## Quest items and story places

**Quest items** (`items.json`, all weightless in value, `category: "quest"`):

| Id | Name | Used by | Description |
| --- | --- | --- | --- |
| `teodor_journal` | Teodor's Journal | `s2_teodor` (found) | Water-stained, half the pages stuck together. The last entries are about a door under the Station. |
| `corps_dispatch` | Corps Dispatch | `corps1_dispatch` | A sealed signals pouch, red-taped. Reading it would be treason, technically. |
| `detonator_core` | Detonator Core (3 kg) | `corps3_charge` | Corps demolition charge, armed by a key you don't have. Varga's insurance policy. |
| `sensor_package` | Sensor Package (2.5 kg) | `mer1_sensor` | A Meridian field sensor in a padded case. Blinks green when it's happy. |
| `offering_bundle` | Choir Offering | `choir1_offering` | Glass beads, a lock of hair and a photograph, wrapped in grey cloth. |
| `sealed_parcel` | Sealed Parcel | all parcel side jobs | Wax-sealed, Ledger-stamped. Do not open. Do not lose. |

**Story places** (`maps/*.json`):

| Place | Region | Used by | Description |
| --- | --- | --- | --- |
| Lowgate (`lowgate`) | Fenline | Hask | A camp built inside a highway toll plaza. Corrugated walls, a fire in an oil drum, and Mother Hask's chair by the old ticket window. It's the closest thing to safety in the Hollow. |
| Relay Mast (`relay_mast`) | Fenline | `s1_relay` | Signal Hill's relay mast, a hundred metres of lattice steel. On a clear night its dish still catches voices from the north - some of them from people long dead. |
| Hunter's Blind (`hunters_blind`) | Ashwood | `s2_teodor` | A camouflaged hide built into a fallen trunk. Somebody has lived here recently: a bedroll, ration tins, a carved T on the doorframe. |
| The Exchange (`exchange`) | Hollowtown | `s3_hollowtown`, Quill | The old savings bank, now the Ledger's grandest house. Quill runs it from behind bulletproof glass, and every runner in the north comes through here sooner or later. |
| Corps Blockhouse (`corps_blockhouse`) | Hollowtown | Varga | A concrete police station that the Corps have turned into a fortress. Colonel Varga runs the northern quarantine from a desk in the cells. |
| Meridian Annex (`meridian_annex`) | Hollowtown | Brandt | Meridian's town office, re-occupied by the company that caused all of this. Clean, lit, and guarded by men who don't smile. Dr. Brandt works on the second floor. |
| Chapel of Glass (`chapel_of_glass`) | Ashwood | Cantor | A wooden chapel that should have burned and didn't. Its windows fused into sheets of coloured glass that sing when the wind blows. The Choir gather here to listen, and the Cantor leads them. |
| Spillway Garrison (`spillway_base`) | The Spillway | `corps1_dispatch`, Dunn | The Corps' forward base: prefab barracks, a vehicle park with no fuel and a quartermaster who sells to anyone with scrip. The last friendly roof before the Station. |
| Glass Spire (`glass_spire`) | The Glasslands | `mer1_sensor` | A needle of glass forty metres high that rose out of a grain silo the night of the Lantern. The field around it is so strong your teeth ache. |
| Choir Cairn (`choir_cairn`) | The Glasslands | `choir1_offering` | A cairn of glass stones the Choir built and keep building. Each stone hums a slightly different note. Together they almost make a word. |
| Meridian Vault (`meridian_vault`) | The Underworks | `mer3_vault` | A steel door three metres high, standing ajar, MERIDIAN - LEVEL 4 CLEARANCE stencilled across it. Beyond, rows of server racks, one of them still blinking. |
| Main Gate (`main_gate`) | Meridian Station | toll | The station's main gate: a checkpoint of concrete and steel, re-manned by Meridian security who check every face against a list. |
| Reactor Hall (`reactor_hall`) | Meridian Station | `corps3_charge` | The hall where the Lantern was lit. The reactor is a crater ringed by melted machinery, and the floor hums so loudly you feel it in your chest. |
| The Atrium (`atrium`) | Meridian Station | `choir3_pilgrim` | A glass atrium under a dome that shattered and never fell: every shard hangs in the air where it broke. Choir pilgrims come here to listen. Light moves in the hanging glass like it's breathing. |
| The Heart (`heart`) | The Deep | all three endings | A point of light hanging in the air at the bottom of the world, folding the space around it like a hand closing. It is singing. It has always been singing. |
| Kesh's Yard (`kesh_yard`) | The Yards | none | A walled freight yard flying a jackal-skull flag. Kesh runs the Yards from a parlour car in the middle. Nobody walks in uninvited and walks out unchanged. |

---

## Loose ends and things to consider

Found while going through the content. None of these crash anything. They are
story or design gaps you may want to change.

**Story gaps**

1. **Teodor's fate is never resolved.** He sets up the whole story, but after
   the cache he is never mentioned again: no body, no last message, nothing in
   any ending. A natural spot for a payoff would be the Deep, the Warden, or a
   line in each ending.
2. **The journal can't be read.** The player gets "Teodor's Journal" but only
   ever sees its one-line description. `s3_hollowtown`'s offer is the only
   place its contents come through. A `done_text` on `s2_teodor` (it has none)
   could carry the journal's last entry.
3. **Hask never reacts.** Teodor is her nephew ("my sister's boy"), but she
   says nothing when you bring the journal or after you choose a side.
4. **"Three people in Hollowtown"**: `s3_hollowtown`'s offer says all three
   are in Hollowtown, but its `done_text` (correctly) puts the Cantor in
   Ashwood's chapel. Players who go to the Exchange will find only two of them
   nearby.
5. **Varga, Brandt and the Cantor never respond to your choice.** The step 2
   jobs warn that the others "will not forgive it", but the losing givers
   have no new lines, and the dialogue doesn't change as the story moves on.
   Only the kill jobs actually make anyone hostile.
6. **The Warden and the Deep have no story text** beyond the location and
   creature descriptions. Nothing explains what the Warden is.
7. **Kesh has no role.** He is a named unique boss with a guarded yard, but
   no jobs, no dialogue of his own and no part in the story.

**Mechanics worth knowing when editing**

8. **The relay broadcast plays at the wrong moment.** `s1_relay` has no
   `complete_on_arrival`, so on the mast the player only sees "Report back to
   Mother Hask", and Teodor's voice plays later at Lowgate. Adding
   `"complete_on_arrival": true` would play it on the mast. The same goes for
   `mer3_vault` (the terminal "flickers to life as you enter") and
   `choir3_pilgrim` (though that one asks you to come back, so it fits).
9. **The choice can be undone.** `excludes` only counts jobs that are taken
   or completed. If the player accepts a step 2 and then `abandon`s it, the
   job counts as failed and all three paths open again. Leave it if that's
   intended as a safety valve; otherwise the engine needs a change.
10. **Kill-job targets are random and may be far away.** `corps2_purge` and
    `choir2_silence` pick any living zealot or trooper anywhere in the valley
    (preferring the giver's own region). If none are alive the job simply doesn't appear
    until one respawns.
11. **Meridian's samples job asks for one specific relic.** The text lists
    three, but the engine picks one at random when the offer is made ("Bring me
    1 Hush"). It isn't "any of the three".
12. **Rewards are uneven.** The Choir path pays about half what Meridian does
    (650 vs 1,450 scrip). That may be on purpose, since the Choir doesn't care
    about money, but it's worth a deliberate choice.
13. **Gendered placeholders.** The Jackal bounty says "He was last seen", and
    several `death` rumours say "his boots" / "kept him", whatever `{name}`
    turns out to be.
