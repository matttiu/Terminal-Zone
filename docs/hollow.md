# The Hollow: world guide

A guide to the default world: the setting, the factions, every region, the
people worth knowing, the story, and tables of every item and creature. For how
to play, see the [player's guide](playing.md).

Story spoilers are kept inside fold-out sections marked **Spoiler**.

1. [The setting](#the-setting)
2. [Factions](#factions)
3. [Regions](#regions)
4. [People worth knowing](#people-worth-knowing)
5. [The story](#the-story)
6. [Side jobs](#side-jobs)
7. [Weapons](#weapons)
8. [Armour](#armour)
9. [Medicine and food](#medicine-and-food)
10. [Grenades, detectors and salvage](#grenades-detectors-and-salvage)
11. [Relics](#relics)
12. [Creatures](#creatures)
13. [Numbers](#numbers)

---

## The setting

Twelve years ago **Meridian Station**, a research station in a quiet valley,
lit up like a second sun. People who were there call it **the Lantern**.
Everything for thirty kilometres changed: farmland turned to glass, a forest
burned black and never grew back, animals became something else, and pockets
of the valley started killing anyone who walked into them.

The **Quarantine Corps** put a fence around the valley and called it the
Hollow. Nobody is supposed to go in. People go in anyway, because the Lantern
left **relics** behind: strange objects that heal, shield, or lighten a load,
and that sell for a fortune outside.

You are a **runner**: one of the people who go in for relics. You start at
**Lowgate**, the runners' camp just inside the southern fence, with a pistol, a
respirator, a jacket, some bandages and food, a cheap detector and 150 scrip
(the valley's money).

Every couple of days a storm the runners call **the Tide** rolls across the
valley. Anyone caught outside a shelter when it breaks doesn't come back.

## Factions

| Faction | Who they are | Not hostile to | Hostile to |
| --- | --- | --- | --- |
| **Runners** (your faction) | Freelance relic hunters. They hold Lowgate, Meeker's hut and the Ranger Station, and look out for each other. | everyone but Jackals | Jackals, creatures |
| **Jackals** | Bandits. They run the Yards from Kesh's Yard and rob runners on the roads south. | Ledger (business is business) | Runners, Corps, Meridian, creatures |
| **Quarantine Corps** | The soldiers who hold the fence. A garrison on the Spillway dam and a blockhouse in Hollowtown. They want the valley sealed for good. | Runners, Ledger, Meridian | Jackals, the Choir, creatures |
| **The Ledger** | Traders. They keep the Bazaar in the Yards, the Exchange in Hollowtown and a stall at Lowgate. They sell to anyone, and each pays best for different things (see *Traders* below). | everyone | creatures |
| **Meridian** | The company that ran the Station, back with guns and lab coats. They want what is under the Station, intact. | Runners, Corps, Ledger | Jackals, the Choir, creatures |
| **The Choir** | A cult that worships the Lantern. They hand out tokens of fused glass, sing in the Glasslands and believe the light under the Station is calling them home. | Runners, Ledger | Corps, Meridian, creatures |
| **Creatures** | Everything the Lantern changed. Most are immune to radiation and storms. | nobody | everyone |

How a faction sees **you** starts from these relations and changes with what
you do: jobs for them earn goodwill, and shooting their people makes them (and
their allies) hostile. `status` shows where you stand.

## Regions

```
                          [ The Deep ]
                               |
     [ The Underworks ] -- [ Meridian Station ] -- [ The Spillway ]
             |                                            |
       [ Hollowtown ] ---------- [ The Glasslands ] -------+
         |        \                   /
    [ The Yards ]  [ Ashwood ] -------+
         |              |
    [ Fenline ] -- [ Saltmarsh ]
```

The further north, the more radioactive and dangerous. Roughly:

| Region | Places | Danger | Worst radiation | Shelters | Traders |
| --- | --- | --- | --- | --- | --- |
| **Fenline** | 16 | low | 0.8 | Lowgate, Willow Farm, Scrapyard | Old Pell (Lowgate) |
| **Saltmarsh** | 14 | low to medium | 1.2 | Meeker's Hut, Stilt Houses, Pumping Station | Old Meeker |
| **The Yards** | 15 | medium | 0.9 | The Bazaar, Foundry, Signal Box, Kesh's Yard | Mags (Bazaar) |
| **Ashwood** | 15 | medium | 0.6 | Chapel of Glass, Sawmill, Ranger Station | The Cantor (Chapel) |
| **Hollowtown** | 16 | medium | 0.4 | The Exchange, Meridian Annex, Corps Blockhouse, Town Hall, Apartment Blocks | Quill (Exchange), Dr. Brandt (Annex) |
| **The Underworks** | 13, underground | high | 1.0 | Ticket Hall (and no storms reach underground) | none |
| **The Glasslands** | 14 | high | 2.5 | Weather Station, Meridian Outpost | none |
| **The Spillway** | 13 | high | 1.2 | Spillway Garrison, Pilgrim Camp, Turbine Hall | Quartermaster Dunn (Garrison) |
| **Meridian Station** | 14 | very high | 3.5 | Admin Block | none |
| **The Deep** | 7, underground | extreme | 5.0 | none (but storm-proof) | none |

**Fenline.** The southern edge of the Hollow, inside the quarantine wire.
Potato fields gone to seed, a dead highway, a drowned church, and the camp at
Lowgate. Jackals and gutterhounds are the main trouble. Corps soldiers man
Checkpoint Nine.

**Saltmarsh.** Drowned lowlands west of Fenline: a fishing village under the
water, reed beds taller than a man, and lights in the bog that are not
lanterns. Old Meeker lives out here and trades with runners. Lopers hunt the
reeds; Jackals hold the Pumping Station.

**The Yards.** Rail yards and foundries north of Fenline. The Ledger's Bazaar
keeps one corner lit and safe; the rest belongs to the Jackals and their boss,
Kesh, whose yard is guarded.

**Ashwood.** A pine forest burned black the night of the Lantern. The Choir
keep their Chapel of Glass here, runners keep a Ranger Station, and tuskers
keep everything else.

**Hollowtown.** Meridian's company town, evacuated in a night and never
reclaimed. The Exchange (Ledger), the Corps Blockhouse and the Meridian Annex
all keep an office here, and all three sides of the story are found here.

**The Underworks.** Service tunnels, a metro line and storm drains under
Hollowtown, with a back way into Meridian Station. No storm reaches down here.
Other things do.

**The Glasslands.** Farmland the Lantern turned to glass, singing when the wind
crosses it. Relics grow here like mushrooms after rain, and so does radiation:
bring a mask.

**The Spillway.** A hydroelectric dam holding back a slate-coloured reservoir.
The Corps' forward garrison squats on the crest, and the road north runs
straight to the Station.

**Meridian Station.** Cooling towers, laboratories and the reactor hall where
the Lantern was lit. Meridian security holds the Main Gate (you'll be asked for
a toll). The radiation is brutal: a gas mask at least, a hazmat suit if you can
afford one.

**The Deep.** Bedrock under the Station, where the Lantern's light still burns.
The story ends here. Something very old guards the way.

## People worth knowing

| Person | Where | Faction | Trades | Offers work |
| --- | --- | --- | --- | --- |
| **Mother Hask**, camp elder | Fenline, Lowgate | Runners | | yes: the start of the story, plus bounties and errands |
| **Old Pell** | Fenline, Lowgate | Ledger | yes | yes |
| **Old Meeker**, hermit | Saltmarsh, Meeker's Hut | Runners | yes | yes |
| **Mags**, Ledger factor | The Yards, The Bazaar | Ledger | yes | yes |
| **Kesh**, Jackal boss | The Yards, Kesh's Yard | Jackals | | no, and he doesn't want visitors |
| **Quill**, Exchange master | Hollowtown, The Exchange | Ledger | yes | yes |
| **Colonel Varga**, Corps commander | Hollowtown, Corps Blockhouse | Corps | | yes: the Corps story path |
| **Dr. Ilse Brandt**, Meridian lead | Hollowtown, Meridian Annex | Meridian | yes | yes: the Meridian story path |
| **The Cantor**, Choir voice | Ashwood, Chapel of Glass | Choir | yes | yes: the Choir story path |
| **Quartermaster Dunn** | The Spillway, Spillway Garrison | Corps | yes | yes |

If one of them is killed, someone takes their place after a while, and your
jobs with them carry on.

## The story

The main story is a chain of **story jobs** (shown in yellow on job boards and
in the journal). Each one unlocks the next. Between steps, the world carries on
and you can do whatever you like for as long as you like.

**Act one** is three jobs for Mother Hask at Lowgate. It starts with a voice on
the runners' relay and takes you from Fenline through Ashwood to Hollowtown.

<details>
<summary><b>Spoiler:</b> act one in detail</summary>

1. **A voice on the relay** (Mother Hask): the relay mast on Signal Hill
   picked up the call-sign of Teodor, a runner who went north a month ago and
   never came back. Climb up to the **Relay Mast** in Fenline. Pays on arrival.
2. **Teodor's cache**: Teodor left something at the **Hunter's Blind** in
   Ashwood. Go there and `scavenge` to dig it up; that completes the job on the spot.
3. **The door under the Station**: Teodor's journal names three people in
   Hollowtown who all want what is under the Station. Go to **The Exchange**
   in Hollowtown and hear them out.

</details>

**Act two: choose a side.** In Hollowtown three people want what lies under
the Station, and each offers a story path:

- **Colonel Varga** (Corps) wants it buried for good.
- **Dr. Ilse Brandt** (Meridian) wants it contained and shipped south.
- **The Cantor** (Choir) wants to walk into it.

You can do the **first** job for more than one of them while you make up your
mind. **Taking a path's second job locks the other two paths for good.** Save
first (in standard mode).

<details>
<summary><b>Spoiler:</b> the three paths, step by step</summary>

**Corps (Colonel Varga)**
1. *Dispatch to the Spillway*: carry orders to the **Spillway Garrison**.
2. *Silence a zealot*: kill a Choir zealot. (Locks the other paths.)
3. *Plant the charge*: carry a demolition charge to the **Reactor Hall** in
   Meridian Station.
4. *Bury the Heart*: go down to **the Heart** in the Deep. Ending.

**Meridian (Dr. Ilse Brandt)**
1. *Plant a sensor*: carry a sensor to the **Glass Spire** in the Glasslands.
2. *Field samples*: bring her one each of three relics: Knot, Glasswing and
   Hush. (Locks the other paths.)
3. *The sealed vault*: reach **Meridian's vault** in the Underworks.
4. *Contain the Heart*: go down to **the Heart** in the Deep. Ending.

**Choir (The Cantor)**
1. *An offering*: carry an offering to the **Choir Cairn** in the Glasslands.
2. *The silencer*: kill a Corps trooper or heavy trooper. (Locks the other
   paths.)
3. *The pilgrim road*: reach **The Atrium** of Meridian Station.
4. *Answer the song*: go down to **the Heart** in the Deep. Ending.

Each path's kill job will make the victim's faction hostile to you, and the
last steps go through the most dangerous places in the valley. Something called
the Warden waits in the Deep.

</details>

Writers and modders: the [quests and story reference](quests.md) has every
story text, choice and ending word for word.

**The ending** comes the moment you reach the Heart on your chosen path. Each
of the three is different. After it, the game returns to the title screen.

## Side jobs

Each job-giver keeps a board of up to three offers that changes every hour or
so of play. The jobs are built from the live world: a bounty names a real
person or creature that is out there now.

| Giver | Kinds of work |
| --- | --- |
| Mother Hask | Jackal bounties, gutterhound culls, bringing food, scouting Saltmarsh |
| Old Pell | Parcels, scrap electronics, stashes |
| Old Meeker | Bringing meat, loper bounties |
| Mags | Parcels, battery cells, Jackal bounties, stashes |
| Quill | Parcels, relic orders, creature bounties, scouting the Glasslands, stashes |
| Quartermaster Dunn | Bringing back Corps dog tags, creature bounties |
| Dr. Ilse Brandt | Buying relics |
| The Cantor | Buying relics |

## Traders

Every trader pays the usual price for most things, more for what they want and
less (or nothing) for what they don't. The trade screen shows each offer.

| Trader | Where | Pays well for | Pays little for or refuses |
| --- | --- | --- | --- |
| Old Pell | Lowgate, Fenline | food x1.2, medicine x1.1 | relics x0.8 |
| Mags | the Bazaar, Yards | salvage x1.25, weapons x1.2, ammo x1.1 | |
| Quill | the Exchange, Hollowtown | tools x1.2, relics x1.15, armour x1.1 | |
| Quartermaster Dunn | Spillway Garrison | Corps dog tags x1.6, weapons x1.1 | won't touch relics or Choir tokens |
| Dr. Ilse Brandt | Meridian Annex, Hollowtown | relics x1.4, tools x1.3, salvage x1.2 | food x0.5 |
| The Cantor | Chapel of Glass, Ashwood | Choir tokens x1.5, relics x1.25 | weapons x0.6, won't touch Corps tags |
| Old Meeker | Meeker's Hut, Saltmarsh | hound pelts x1.6, food x1.3 | relics x0.9 |

**Stashes** for your things are at Lowgate (Fenline), Meeker's Hut
(Saltmarsh), the Bazaar (Yards), the Ranger Station (Ashwood) and the Exchange
(Hollowtown), 150 kg each.

## Weapons

| Weapon | Damage | Ammo | Magazine | Accuracy | Weight | Price |
| --- | --- | --- | --- | --- | --- | --- |
| **Service Pistol** | 13 | Pistol Rounds | 12 | 1.00 | 1.1 kg | 140 |
| **Coach Gun** | 32 | Shotgun Shells | 2 | 0.80 | 3.0 kg | 220 |
| **Long Revolver** | 24 | Pistol Rounds | 6 | 1.05 | 1.5 kg | 260 |
| **Pump Shotgun** | 29 | Shotgun Shells | 6 | 0.85 | 3.6 kg | 420 |
| **Scav Carbine** | 30 | Rifle Rounds | 20 | 0.95 | 3.4 kg | 520 |
| **Corps Rifle** | 40 | Rifle Rounds | 30 | 1.00 | 3.9 kg | 780 |
| **Marksman Rifle** | 70 | Heavy Rounds | 5 | 1.25 | 4.6 kg | 1100 |
| **Battle Rifle** | 55 | Heavy Rounds | 20 | 1.05 | 4.9 kg | 1500 |

Accuracy multiplies your chance to hit. Ammunition is sold by the Ledger
traders and found on bodies.

## Armour

| Armour | Slot | Damage reduction | Radiation protection | Weight | Price |
| --- | --- | --- | --- | --- | --- |
| **Work Jacket** | body | 8% | 5% | 1.8 kg | 70 |
| **Padded Coat** | body | 20% | 10% | 3.5 kg | 340 |
| **Choir Vestments** | body | 10% | 35% | 2.5 kg | 400 |
| **Hazmat Suit** | body | 5% | 60% | 4.0 kg | 750 |
| **Corps Plate Vest** | body | 35% | 10% | 6.5 kg | 900 |
| **Meridian Field Rig** | body | 35% | 50% | 7.0 kg | 2200 |
| **Respirator** | head | 0% | 30% | 0.6 kg | 90 |
| **Full Filter Mask** | head | 5% | 55% | 1.2 kg | 260 |
| **Corps Helmet** | head | 15% | 20% | 1.6 kg | 320 |

You wear one piece per slot, and the layers combine. Body armour is for
bullets and claws; masks and suits are for radiation.

## Medicine and food

| Item | Effect | Weight | Price |
| --- | --- | --- | --- |
| **Rotgut** | -3 rads, -5 fatigue | 0.6 kg | 8 |
| **Hardtack** | -25 hunger | 0.3 kg | 6 |
| **Chicory Coffee** | -25 fatigue, -5 hunger | 0.2 kg | 9 |
| **Smoked Meat** | -35 hunger, +0.5 rads | 0.4 kg | 10 |
| **Canned Stew** | -45 hunger, +3 HP | 0.5 kg | 14 |
| **Field Dressing** | stops bleeding, +5 HP | 0.1 kg | 12 |
| **Iodine Tablets** | -4 rads | 0.05 kg | 15 |
| **Combat Stim** | +15 HP, -30 fatigue | 0.1 kg | 55 |
| **Rad Flush** | -12 rads, -3 HP | 0.3 kg | 60 |
| **Trauma Kit** | stops bleeding, +40 HP | 0.8 kg | 70 |

## Grenades, detectors and salvage

**Grenades** (`throw`) hit several people in the room, friend or foe:

| Item | Blast damage | Hits up to | Price |
| --- | --- | --- | --- |
| **Pipe Bomb** | 20-45 | 3 | 45 |
| **Frag Grenade** | 40-70 | 4 | 110 |

**Detectors** let you `scan` for relics:

| Detector | Chance to find a relic per scan | Price |
| --- | --- | --- |
| **Tick Counter** | 30% | 120 |
| **Echo Detector** | 60% | 650 |
| **Meridian Lens** | 90% | 1800 |

**Salvage** is worth nothing to you except money. Sell it:

| Item | Price | Notes |
| --- | --- | --- |
| **Choir Token** | 20 | A disc of fused glass, pierced for a cord. They hand them out like prayers. |
| **Scrap Electronics** | 25 | Boards, chips, a fistful of copper. The Ledger buys it by weight. |
| **Corps Dog Tags** | 30 | Somebody's name, somebody's number. The Corps pay to have them back. |
| **Gutterhound Pelt** | 35 | Patchy, stinking, and wanted by every tanner south of the fence. |
| **Battery Cell** | 40 | Still holds a charge. Everything out here runs on these. |

## Relics

Found with a detector in anomalous places (`≈` on the map), mostly in the
Glasslands, Saltmarsh's bog and around the Station. Wear up to three on your
belt with `wear`; effects apply every turn.

| Relic | On your belt | Price |
| --- | --- | --- |
| **Mothersalt** | -0.1 hunger/turn | 300 |
| **Thrum** | -0.1 fatigue/turn, armour -5% | 340 |
| **Coldstone** | -0.3 rads/turn | 380 |
| **Ember Bead** | +1 HP/turn, +0.15 rads/turn | 420 |
| **Hush** | rad protection +20% | 480 |
| **Glasswing** | +0.1 rads/turn, carry +10 kg | 520 |
| **Knot** | +0.1 rads/turn, armour +12% | 600 |
| **Lantern Shard** | +1 HP/turn, -0.2 rads/turn, armour +5%, rad protection +10% | 2500 |

## Creatures

| Creature | Health | Bite | Found in |
| --- | --- | --- | --- |
| **Skitter Swarm** | 30 | 6 | Fenline, Saltmarsh, the Yards, the Underworks |
| **Gutterhound** | 45 | 8 | Almost everywhere outside the north; hunts in packs |
| **Husk** | 70 | 12 | Hollowtown, Ashwood, the Underworks, the Spillway, the Station |
| **Hound Matriarch** | 90 | 15 | Ashwood, the Glasslands |
| **Tusker** | 95 | 18 | Ashwood |
| **Loper** | 115 | 22 | Saltmarsh, the Glasslands, the Spillway |
| **Pale** | 150 | 28 | The north: Ashwood's depths, the Glasslands, the Spillway, the Underworks, the Station |
| **The Warden** | 420 | 34 | The Deep |

Creatures appear around dens and come out almost twice as often at night. They don't feel
radiation or storms, so a storm is no protection from them.

## Numbers

| Rule | Value |
| --- | --- |
| One turn | 10 minutes |
| Night | 21:00 to 05:00 (harder to hit anything) |
| Carry limit | 32 kg, up to 30% more overloaded (each move then costs an extra turn and fatigue) |
| Belt slots | 3 |
| Radiation sickness starts at | 12 rads |
| Storm (the Tide) | every 180-300 turns (30-50 hours), 12 turns' warning, lasts 5 turns, 18 damage a turn outside |
| Trader prices | you pay 125% of an item's value, and get 55% when selling (before difficulty and each trader's tastes) |
| Cash on the dead | 4-40 scrip per person; worn armour survives half the time |
| Calls for help | pay 60-180 scrip, plus goodwill with the caller's faction |

**Ranks** (renown comes from jobs and from killing people who were hostile to
you):

| Rank | Renown |
| --- | --- |
| Fresh Meat | 0 |
| Runner | 8 |
| Seasoned | 25 |
| Pathfinder | 50 |
| Legend of the Hollow | 90 |

**Difficulty:**

| Preset | Damage taken | Enemy accuracy | Hunger/fatigue | Prices | Job rewards |
| --- | --- | --- | --- | --- | --- |
| **Wanderer** | x0.6 | -10% | x0.6 | x0.85 | x1.25 |
| **Runner** | x1 | +0% | x1 | x1 | x1 |
| **Pathfinder** | x1.35 | +8% | x1.3 | x1.2 | x0.85 |
