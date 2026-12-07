// The built-in Guide: short articles on how the engine thinks, condensed from
// docs/modding.md and docs/engine.md. Written in a tiny markdown subset
// (## headings, paragraphs, "- " lists, **bold**, `code`, [links](#/route),
// and "> " tip lines) that guide.js renders.

export const ARTICLES = [
  {
    id: "start", glyph: "✦", title: "Start here",
    summary: "What a world is made of, and the order to build it in.",
    body: `
A world for Terminal Zone is a **pack**: a folder of JSON files the game reads at start. This editor writes those files for you, checks every change with the game's own loader, and keeps a backup of everything it overwrites.

## The pieces

- **Regions** are maps. Each holds **places** joined by paths. A border at the edge of a region leads into another one. → [Regions & Places](#/places)
- **Factions** are who belongs with whom. Relations decide who shoots on sight. → [Factions](#/factions)
- **Characters** are kinds of people and creatures: what they carry, how they behave (their **role**) and what they say. → [People & Creatures](#/people)
- **Items** and **loot tables** are what can be found, carried, traded and used. → [Items](#/items)
- **Dialogue** and **jobs** give characters a voice and the player something to do. → [Story & Jobs](#/story)
- **Rules** are the numbers behind everything: hunger, combat, storms, prices. → [Rules](#/rules)

## A good order

- Make one region with a shelter and a start place.
- Add a trader (a character with a stock) at the shelter.
- Add a few creatures to the region's population.
- Give the trader a job.
- Press ▶ Play and walk around. Then grow it.

> The [New world wizard](#/new) does the first two steps for you, and the World page's health list tells you what is still missing.

## How saving works

Changes stay in the editor until you press **Save all** (Ctrl+S). The pill at the top shows whether the game can load your pack as it is now: ✓ Loads, ⚠ loads with warnings, ✗ won't load (click it to jump to the problem). **Undo** (Ctrl+Z) works across everything you changed, in every file.
`,
  },
  {
    id: "world", glyph: "⌖", title: "Regions, places and borders",
    summary: "How maps are built and how the player gets from one to the next.",
    body: `
## Regions

A region is one map. It has a name, a description, a **population** (who lives here and how many) and its places. Underground regions are always storm-proof and are drawn differently.

## Places

A place is a spot the player can stand on. The important parts:

- **Links** join places with a path, both ways. Drag from the ◦ handle on a place to another place to join or unjoin them.
- **Shelter** places are safe from storms and let the player sleep.
- **Owner** is the faction holding the place. Characters avoid places held by factions hostile to them.
- **Danger**: radiation per turn, anomaly risk, cover in a fight.
- **Loot**: how many finds a place has (resources), which loot table they roll from, and whether relics grow there.
- **People**: setpiece characters always placed here, like a trader or a guard.
- **Tags** are labels the AI reads. See [Tags](#/guide/tags).

## Borders

A place can have a **border** (a transition) to a place in another region. Borders are two-way by default: the place at the other end gets the return trip automatically. That is how a mod joins a new region onto an existing world without touching the original map.

> On the map canvas a border shows as ⇢ with the region it leads to. Click the label to jump there.

## Positions

Places have grid positions. If none are set the game lays the map out itself. Drag a place on the canvas and the editor pins every place where it is drawn, so the layout stays as you see it. Hold Alt while dragging for half steps.
`,
  },
  {
    id: "tags", glyph: "#", title: "Tags",
    summary: "The labels that tell the AI what a place is for.",
    body: `
The engine never knows what a "Factory" or a "Bar" is. Instead places carry **tags**, and behaviour points at tags. A role that says "scavenge at places tagged hotspot" heads for whatever *your* map tags as a hotspot.

## Tags the stock roles read

- \`hotspot\`: stalkers scavenge here, beasts hunt here.
- \`anomalous\`: stalkers scavenge here too.
- \`market\`: where laden characters go to sell their finds.
- \`home\`: where a region's population spawns (with \`gateway\`).
- \`gateway\`: the way in. Patrols visit it; new arrivals spawn at it.
- \`crossroads\`: patrol routes pass through.
- \`mutant_den\`: ambient spawn rules can place creatures here.

## Your own

Invent tags freely and point a role, a job (\`to_tags\`) or a region's spawn rules at them. Every tag you use anywhere shows up as a suggestion when you type in a tag field.
`,
  },
  {
    id: "people", glyph: "☺", title: "Characters and roles",
    summary: "Templates are who someone is; roles are how they behave.",
    body: `
## Characters (templates)

A character is a kind of person or creature: name, faction, health, what they carry, what they say, which jobs they offer and whether they trade. One character can appear many times (every "Jackal Thug" is the same template), unless it is marked **unique**.

Where a character appears:

- in a region's **population** quotas: "keep 3 of these here";
- as a **setpiece** on a place: "always one of these at the camp";
- as an **ambient spawn**: wildlife that turns up on tagged places.

The character sheet's "Appears in" lists all three.

## Roles

A role is a complete behaviour, shared by everyone who has it. There is no behaviour code per character: a bandit behaves like a bandit because of its role's numbers.

- **Goals** are things to do (scavenge, wander, hunt, patrol, idle), each with how long to stick with it and where.
- **Weights** say how likely each goal is, per situation (default, in a shelter, at home, at night…).
- **Survival** says when to retreat, seek shelter and use medicine.
- **Trading**, **migration**, **squads** and a **tether** (how far from home) fill in the rest.

> Want a swamp-only behaviour? Duplicate a role, change it, and point that region's characters at the copy.

## Names

Name generators build random names from word lists, so a hundred stalkers don't all share one name. Characters pick one by id.
`,
  },
  {
    id: "alife", glyph: "♥", title: "A-Life: how the world moves",
    summary: "What every character does each turn, whether you see it or not.",
    body: `
The whole world runs every turn, not just the region the player is in. Each character decides, in this order, and the first thing that applies wins:

- use medicine if hurt (role: survival);
- retreat if badly hurt, and keep running for a few turns;
- strip a body here if the role loots corpses;
- seek shelter if hurt or irradiated;
- go to a market to sell if carrying too much;
- head for a border and migrate to another region (a small chance);
- drift back if too far from home (the tether);
- keep at the current goal, or roll a new one from the role's weights.

A storm warning sends everyone off a storm-proof place to the nearest one. Nobody walks into a place held by a faction hostile to them, or into a crowd of enemies.

## Population

Each region keeps its own numbers. Every so often it counts who is there, spawns what is missing (a few at a time), and removes extras above its quotas plus setpieces. Unique and stationary characters are never removed, and nothing spawns on the player's place.

## Gear goes round

Fights leave bodies with their kit. Looters strip them, then sell at a market, and the trader's purse really goes down. Walk in after that and the trader may not afford your salvage until their next restock.

> In ▶ Play the pulse beats once per turn, spikes on combat and flatlines on a death. The world feed shows every event, including the ones far away.
`,
  },
  {
    id: "factions", glyph: "⚑", title: "Factions and reputation",
    summary: "Who is with whom, and how the player's standing changes.",
    body: `
## Relations

Every pair of factions is **hostile** (-1), **neutral** (0) or **friendly** (1). Pairs you don't set use the **default relation**. With **symmetric relations** on, setting A → B also sets B → A, unless you set the reverse yourself.

Click a square in the [relations matrix](#/factions) to cycle it.

## Reputation

The player is tracked on their own, not as their faction: shooting your own faction-mates still costs you.

- **Attack penalty**: how much an attack worsens a faction's view of you.
- **Hostile threshold**: at or below this, they shoot on sight.
- **Spreads to allies**: attacking a faction also offends its friends.

With the default numbers it takes two attacks to turn your own (friendly) faction hostile, and one to turn a neutral one. Turning hostile is permanent for the run.

## Colour and territory

A faction's colour is used everywhere in the game: names, map markers, territory. Its territory label is shown on places it owns.
`,
  },
  {
    id: "items", glyph: "⚒", title: "Items and loot",
    summary: "What things are, what they do, and where they turn up.",
    body: `
## Items

Every item has a name, a category, a weight and a value. What it *does* comes from the blocks it has:

- **Weapon**: damage, accuracy, the ammo it fires, magazine size.
- **Armour**: protection, and resistances to radiation and anomalies.
- **Throwable**: a grenade.
- **Detector**: finds relics.
- **Passive**: a relic's effect while carried on the belt.
- **When used**: effects like heal, feed, rest, cure radiation.

Stackable items (ammo, food) share one slot. The [Items table](#/items) lets you balance numbers side by side; click a row for the full form.

## Loot tables

A loot table is a weighted list. When something rolls it, each entry's chance is its weight divided by the total, including the **chance of nothing**. Raising "nothing" is how you make things scarce.

Tables are rolled when a place is scavenged, a body is searched, a stash job pays out, and as the world's default finds. The Loot page shows the chances as percentages and can roll a table 100 times so you see what really comes out.

## Trading

A character with a trade block sells their stock and buys from the player, limited by their purse, which refills when they restock.
`,
  },
  {
    id: "dialogue", glyph: "❝", title: "Dialogue and rumours",
    summary: "What characters say, the choices the player gets, and gossip that reads the world.",
    body: `
## Dialogues

A dialogue has **opening lines** (one is picked when you talk) and **options**. Each option has an action:

- **say**: a reply, then back to the options;
- **trade**: open the character's stock;
- **jobs**: open their job board;
- **rumor**: hear something true about this region (repeatable);
- **pay**: give money for something;
- **attack**: start a fight;
- **end**: leave.

A character uses its own dialogue, or else its faction's default.

## Rumours

Rumours are not written news. The engine asks the live world what is true near the speaker (a recent death, a firefight, a crowd of hostiles, a picked-over place, a broke trader) and picks one of your phrasings for that kind of fact. Placeholders like \`{name}\` and \`{place}\` are filled in.

When someone says "Word is Yuri stopped a bullet at the depot", Yuri really existed and really died there. A speaker only knows about its own region and never repeats itself in one conversation.
`,
  },
  {
    id: "story", glyph: "✎", title: "Jobs and story",
    summary: "Work characters offer, and how chained jobs become a storyline.",
    body: `
## Jobs

A character offers the jobs listed on it. Kinds:

- **kill**: a real living character of the given factions or templates;
- **fetch**: bring some of an item;
- **deliver**: carry an item to a place;
- **visit**: reach a place;
- **stash**: search a place and find loot.

Text can use \`{target}\`, \`{place}\`, \`{item}\`, \`{count}\`, \`{reward}\` and \`{giver}\`; the game fills them in from the live world when the job is offered.

## Story

- **requires**: only offered after these jobs are done. Chain them for a storyline.
- **excludes**: never offered once one of these is taken. Use it for branching paths.
- **story**: always shown (highlighted) when it is available.
- **once**: never repeats.
- **ending**: finishing it ends the game with this text.

> The Story graph draws requires as arrows and excludes as red dashed lines, so you can see the whole plot at once.
`,
  },
  {
    id: "radio", glyph: "☏", title: "The radio, signs and notes", requires: "comms",
    summary: "PDA chatter, what places remember, and notes on the dead.",
    body: `
## Who talks, and when

The engine decides when somebody gets on the radio: a friend died, a storm is coming, a trader got a delivery, someone is pinned down and calls for help. It also decides what is true: who, where, which faction. Your pack only says **how** people talk about it, in \`comms.json\`. A kind with no lines is never said, so start small.

- **Contacts** (people the player has talked to) are heard from anywhere.
- Other friendly and neutral people are heard on the player's map.
- Hostile factions talk on their own channel; the player **overhears** them only when close.

## Lines

Each kind has **lines** (one is picked each time) and optional **replies** (someone answering a turn or two later; \`{to}\` is who they answer). Every line can use \`{player}\`, \`{me}\`, \`{here}\`, \`{map}\`, \`{faction}\` and \`{currency}\`; each kind adds its own, shown as chips on its card.

> Start a line with [runner, ledger] in the editor and only those factions say it. That's how a faction gets its own voice.

## Calls for help

When a friendly person on the player's map is losing a fight, they may call for help (\`sos\`). Get there while it's open and the fight is over, and they pay and their faction remembers. The Radio rules set how often and how much.

## Signs, ambience, notes

- **Signs** are what a place shows of what happened there: a grave, blood leading off, fresh tracks. They fade with time.
- **Ambience** is a line on arriving: for a region (\`map:fenline\`), a tag (\`tag:anomalous\`), \`day\`, \`night\` or \`any\`.
- **Notes** turn up on bodies or while scavenging. A note with a loot table hides a real stash nearby and marks it; \`{place}\` names it.
`,
  },
  {
    id: "rules", glyph: "⚙", title: "Rules and balance",
    summary: "The numbers: time, needs, combat, storms, economy, difficulty.",
    body: `
Everything tunable lives in the balance file, shown under [Rules](#/rules) as explained forms.

- **World**: how many characters the whole world may hold, how fast places regrow their finds, the default loot table, and the clock (minutes per turn, start hour, when night falls).
- **Survival**: maximum health, radiation and radiation sickness, anomaly damage, hunger and starvation.
- **Combat**: hit chances, cover, aiming, wounds and bleeding, and reinforcements when certain factions lose people.
- **Storms**: how often, how long the warning lasts, how long they rage, damage away from shelter, and the messages shown.
- **Economy**: the currency's name and the buy and sell multipliers.
- **Population**: how often regions are counted, how many spawn at once, whether extras are removed, how many migrants are tolerated.
- **Progression**: renown ranks.
- **Difficulties**: multipliers on damage taken, enemy accuracy, needs, prices and rewards, side by side.

> A mod changes just the numbers it sets; everything else keeps the base world's values.
`,
  },
  {
    id: "mods", glyph: "⊕", title: "Mods and layering",
    summary: "Change a world without touching its files.",
    body: `
A mod is a pack that **requires** another. The base loads first, then the mod is laid on top:

- items, characters and factions merge **by id**: same id replaces;
- a region replaces the whole region with the same id;
- rules, loot tables, dialogue and roles merge field by field;
- the player start merges too: leave it out to keep the base world's.

So overriding one item means shipping one item, not a copy of the whole file.

## In the editor

Everything from the base world shows in italics with its pack's name. Pick it and press **Override** to make a copy in your mod that replaces the original whenever the mod is played. An overridden entry shows a badge and a **Use the original** button to undo that. A mod never writes the base world's files.

To add a region, make it in your mod and give one of its places a border to a place in the base world; the way back appears on its own.

## Saves

A save holds the whole world, so changing a pack never breaks an existing save. Changes show up in new games.
`,
  },
  {
    id: "play", glyph: "▶", title: "Playing and testing",
    summary: "Run your world inside the editor and watch it work.",
    body: `
**▶ Play** runs your pack as it is saved, in a terminal right in the editor. Beside it you see the world underneath:

- the **pulse**: one beat per turn, spikes on combat, a flatline on a death;
- a **live map** of the region you are in, with everyone on it;
- an **inspector** for any character or place you click;
- the **world feed** of every event, near and far.

Time controls let you skip ahead, let the world run on its own, teleport, spawn a character or give yourself an item, so you can test a job or a fight without walking there.

> Play from any place: on a place's inspector press "▶ Play here".
`,
  },
];

export const byId = Object.fromEntries(ARTICLES.map((a) => [a.id, a]));
/** The articles this engine has the features for (the radio only when it has one). */
export const available = (catalog) => ARTICLES.filter((a) => !a.requires || catalog?.[a.requires]);
