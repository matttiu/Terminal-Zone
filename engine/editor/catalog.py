"""Everything the editor knows about the engine's content, in one place.

Each *kind* (a place, an item, a role, the storm rules ...) lists the fields the
loader reads, with a label, the kind of control to draw, the default the engine
uses when the field is left out, which group of the form it belongs to, and a
plain sentence of help. The page builds every form, tooltip and "add" button
from this, and ``--export-schemas`` turns it into JSON Schema for text editors.

Field lists come from the engine's own constants where they exist
(``LOCATION_KEYS``, ``TEMPLATE_KEYS``, ...); ``tests/test_editor.py`` fails if
the two ever disagree, so the editor cannot drift from what the loader accepts.

Field types:
    text, longtext       one line, or a paragraph
    lines                a list of sentences (one is picked at random, or each is a line)
    int, number          whole or decimal numbers; ``min``/``max``/``step`` bound the slider
    percent              a 0-1 fraction, shown as a percentage
    bool                 a switch
    enum                 one of ``options``
    ref                  the id of something else (``ref`` names the collection)
    refs                 a list of such ids
    tags                 free-form words, with the ones already used suggested
    range                ``[low, high]`` (a single number is accepted too)
    pos                  ``[x, y]``
    color                a colour name the terminal understands
    object               a nested block of kind ``of``
    list                 a list of blocks of kind ``of``
    loadout              a list of ``"item"`` or ``{"item", "count", "chance"}``
    keyed                an object whose keys are ids (``key_ref``) and values are ``value`` type
    dict                 an object of named blocks of kind ``of``
"""
from __future__ import annotations

import dataclasses

from ..content.loader import SECTIONS as LOADER_SECTIONS
from ..model import balance as _balance
from ..model.dialogue import DIALOGUE_ACTIONS, OPTION_KEYS
from ..model.items import EFFECT_OPS
from ..model.jobs import JOB_KEYS, JOB_KINDS
from ..model.roles import ROLE_KEYS, WEIGHT_CONTEXTS
from ..model.templates import TEMPLATE_KEYS, TradeProfile
from ..model.world import LOCATION_KEYS, MAP_KEYS

try:  # the radio (comms.json) arrived with the living-zone engine
    from ..model import comms as _comms
except ImportError:  # an engine without it: the editor simply doesn't offer it
    _comms = None

COLORS = [
    "white", "grey50", "red", "bright_red", "green", "bright_green", "yellow",
    "bright_yellow", "blue", "bright_blue", "magenta", "bright_magenta", "cyan",
    "bright_cyan", "orange1", "dark_orange", "gold1", "purple", "steel_blue", "black",
]
# How the page previews each colour (close to what a terminal shows).
COLOR_HEX = {
    "white": "#e8e6df", "grey50": "#7f7f7f", "red": "#cd3131", "bright_red": "#f14c4c",
    "green": "#3fae49", "bright_green": "#5fe36b", "yellow": "#d7ba30", "bright_yellow": "#f5e050",
    "blue": "#3b72d6", "bright_blue": "#6aa0ff", "magenta": "#b648b6", "bright_magenta": "#e070e0",
    "cyan": "#2fb3c4", "bright_cyan": "#5fe0ef", "orange1": "#ffaf00", "dark_orange": "#ff8700",
    "gold1": "#ffd700", "purple": "#8a4fd8", "steel_blue": "#5f87af", "black": "#3a3a3a",
}

RUMOR_KINDS = {
    "death": ("A person died recently on this map", ["name", "place"]),
    "beast_kill": ("A creature died recently", ["kind", "place"]),
    "firefight": ("There was shooting at a place", ["place"]),
    "crowd": ("3+ hostiles of one faction gathered at a place", ["faction", "place", "count"]),
    "radiation": ("A place is radioactive", ["place"]),
    "anomaly": ("A place has a high anomaly risk", ["place"]),
    "rich": ("A place hasn't been picked over", ["place"]),
    "stripped": ("A place is picked clean", ["place"]),
    "border": ("A place is a border to another region", ["place", "map"]),
    "trader": ("A trader has money", ["name", "place"]),
    "broke": ("A trader is nearly out of money", ["name", "place"]),
    "quiet": ("Nothing worth repeating (fallback)", []),
}

JOB_KIND_HELP = {
    "kill": "Kill a living NPC of the target factions or templates.",
    "fetch": "Bring the giver a number of one of the listed items.",
    "deliver": "Carry the item the giver hands you to the destination.",
    "visit": "Reach the destination.",
    "stash": "Search the destination; you find rolls from the loot table.",
}

ACTION_HELP = {
    "end": "Close the conversation.",
    "trade": "Open this character's shop (they need a trade block).",
    "attack": "Start a fight.",
    "pay": "Take an amount of money; if paid, apply 'on success'.",
    "rumor": "Say something that is really happening in the world right now.",
    "say": "Speak one random line from 'lines'.",
    "jobs": "Open this character's job board (their template lists jobs).",
}

EFFECT_HELP = {
    "heal": "Restore health.",
    "damage": "Deal damage.",
    "add_rads": "Add radiation.",
    "reduce_rads": "Remove radiation.",
    "feed": "Remove hunger.",
    "rest": "Remove fatigue.",
    "stop_bleeding": "Close bleeding wounds.",
}


def f(key: str, type_: str, label: str, help_: str, **extra) -> dict:
    spec = {"key": key, "type": type_, "label": label, "help": help_}
    spec.update(extra)
    return spec


# --------------------------------------------------------------------- world
LOCATION = {
    "label": "Place",
    "help": "One spot in a region the player can stand in. Places join up with links; "
            "a border (transition) leads into another region.",
    "groups": ["Basics", "Connections", "Control", "Danger", "Loot", "People", "Look"],
    "fields": [
        f("id", "text", "Id", "Unique within this region. Used by links, borders and jobs.", required=True, group="Basics"),
        f("name", "text", "Name", "What the player sees.", default="from id", group="Basics"),
        f("description", "longtext", "Description", "Shown when the player looks around.", default="", group="Basics"),
        f("tags", "tags", "Tags", "Words that tell the AI and spawns what kind of place this is "
          "(market, hotspot, mutant_den ...). Roles and jobs look places up by tag, never by name.",
          default=[], group="Basics", example=["market", "camp"]),
        f("links", "refs", "Links", "Neighbouring places on this map. Write a link once: it works both ways.",
          ref="locations", default=[], group="Connections"),
        f("transition", "object", "Border", "Makes this place a crossing into another region.",
          of="transition", group="Connections"),
        f("owner", "ref", "Owner", "The faction holding this place. Shows their territory label; "
          "their enemies avoid it.", ref="factions", group="Control"),
        f("restricted", "bool", "Restricted", "The owner's people stop the player and want a bribe.",
          default=False, group="Control"),
        f("truce", "bool", "Truce", "Neutral ground: nobody starts a fight here, the player included.",
          default=False, group="Control"),
        f("shelter", "bool", "Shelter", "Blocks radiation and storms, lets the player sleep. "
          "Hurt NPCs run here.", default=False, group="Control"),
        f("radiation", "number", "Radiation", "Rads per turn spent here, before armour.",
          default=0.0, min=0, max=5, step=0.1, group="Danger"),
        f("anomaly_risk", "percent", "Anomaly risk", "Chance each turn of walking into an anomaly.",
          default=0.0, group="Danger"),
        f("cover", "percent", "Cover", "How much taking cover here cuts the chance of being hit. "
          "0 uses the combat rules' default.", default=0.0, group="Danger"),
        f("resources", "int", "Finds", "How many successful searches this place holds. Grows back slowly.",
          default=0, min=0, max=10, group="Loot"),
        f("loot_table", "ref", "Loot table", "What searching here can turn up.",
          ref="loot", default="the world default", group="Loot"),
        f("artifact_table", "ref", "Relic table", "Where relics that form here come from. "
          "Without one, none form.", ref="loot", group="Loot"),
        f("artifact_cap", "int", "Relic cap", "Most relics that can lie here at once.",
          default=0, min=0, max=5, group="Loot"),
        f("entities", "list", "Characters placed here", "Named characters or creatures put here "
          "when the world starts (traders, guards, bosses).", of="setpiece", default=[], group="People"),
        f("pos", "pos", "Map position", "Where the place sits on the drawn map. Set by dragging it "
          "on the map.", default="automatic", group="Look"),
        f("map_label", "text", "Short label", "A shorter name for the map box.", default="the name", group="Look"),
        f("art", "lines", "ASCII art", "Art shown beside the place, one line per row.", group="Look"),
    ],
}

TRANSITION = {
    "label": "Border",
    "help": "Walking through here takes the player to a place in another region.",
    "fields": [
        f("map", "ref", "Leads to region", "The region on the other side.", ref="maps", required=True),
        f("entry", "ref", "Arrive at", "The place you arrive at. Empty = the first place there.",
          ref="locations@map"),
        f("two_way", "bool", "Two-way", "Add the way back automatically if the other side has no border of its own.",
          default=True),
    ],
}

SETPIECE = {
    "label": "Placed character",
    "help": "A character put here when the world starts.",
    "fields": [
        f("template", "ref", "Character", "Which character or creature.", ref="templates", required=True),
        f("count", "range", "How many", "A number, or a range to roll.", default=[1, 1]),
        f("respawn_turns", "int", "Comes back after", "Turns until a killed one is replaced. 0 = gone for good.",
          default=0, min=0),
    ],
}

AMBIENT = {
    "label": "Wildlife rule",
    "help": "Spawns creatures now and then at every place carrying one of the tags.",
    "fields": [
        f("tags", "tags", "At places tagged", "Where the creatures appear.", default=[]),
        f("templates", "list", "Creatures", "Which ones, and how often each is picked.", of="weighted_template",
          required=True),
        f("chance", "percent", "Chance per turn", "Chance per place per turn of a spawn.", default=0.1),
        f("count", "range", "How many", "Size of each spawn.", default=[1, 1]),
        f("max_per_node", "int", "Most per place", "Stop spawning at a place once this many are there.",
          default=3, min=1),
    ],
}

WEIGHTED_TEMPLATE = {
    "label": "Creature",
    "fields": [
        f("template", "ref", "Character", "Which character or creature.", ref="templates", required=True),
        f("weight", "number", "Weight", "Relative chance of being picked.", default=1.0, min=0, step=0.5),
    ],
}

POPULATION = {
    "label": "Population",
    "help": "Who lives in this region. The engine keeps these numbers topped up: when someone "
            "dies, a replacement walks in from a place with a spawn tag.",
    "fields": [
        f("quotas", "keyed", "Who lives here", "How many of each character this region keeps.",
          key_ref="templates", value="int"),
        f("spawn_tags", "tags", "Arrive at places tagged", "Where replacements walk in.", default=[]),
    ],
}

MAP = {
    "label": "Region",
    "help": "A map of places the player walks between. Regions connect through borders.",
    "fields": [
        f("id", "text", "Id", "Used by borders, jobs and the start point.", required=True),
        f("name", "text", "Name", "Shown in the header.", default="from id"),
        f("description", "longtext", "Description", "What the region is like.", default=""),
        f("underground", "bool", "Underground", "Tunnels and caves: storms can't reach anyone here.", default=False),
        f("population", "object", "Population", POPULATION["help"], of="population"),
        f("ambient_spawns", "list", "Wildlife", "Creatures that appear now and then.", of="ambient", default=[]),
        f("locations", "list", "Places", "The places in this region.", of="location", required=True),
    ],
}

# --------------------------------------------------------------- manifest
LOADOUT_ENTRY = {
    "label": "Item",
    "fields": [
        f("item", "ref", "Item", "Which item.", ref="items", required=True),
        f("count", "range", "How many", "A number, or a range to roll.", default=[1, 1]),
        f("chance", "percent", "Chance", "Chance of having it at all.", default=1.0),
    ],
}

START = {
    "label": "Player start",
    "help": "Who the player is and where a new game begins.",
    "fields": [
        f("name", "text", "Player name", "What the game calls the player.", default="You"),
        f("faction", "ref", "Faction", "The player's faction. Decides who is friendly at first.",
          ref="factions", required=True),
        f("map", "ref", "Region", "The region the game starts in.", ref="maps", required=True),
        f("location", "ref", "Place", "The place the game starts at.", ref="locations@map", required=True),
        f("health", "int", "Health", "Starting health.", default=100, min=1, max=300),
        f("money", "int", "Money", "Starting money.", default=0, min=0),
        f("carry_capacity", "number", "Carry limit (kg)", "How much the player can carry.", default=30.0, min=1, step=0.5),
        f("loadout", "loadout", "Starting gear", "What the player starts with.", default=[]),
    ],
}

MANIFEST = {
    "label": "World",
    "help": "The pack's front door: its name, what it builds on and which files it uses.",
    "fields": [
        f("id", "text", "Id", "The pack's folder name; other packs require it by this.", required=True),
        f("name", "text", "Name", "Shown on the title screen.", default="the id"),
        f("version", "text", "Version", "Your own version number, like 1.0.0.", default=""),
        f("description", "longtext", "Description", "Shown on the title screen.", default=""),
        f("engine_api", "int", "Engine API", "Must match the engine (1).", default=1, advanced=True),
        f("requires", "refs", "Builds on", "Packs loaded before this one. A mod requires the world it changes.",
          ref="packs", default=[]),
        f("files", "object", "Files", "Which files feed which part of the world. The editor keeps this "
          "up to date for you.", of="files", required=True, advanced=True),
        f("start", "object", "Player start", START["help"], of="start"),
    ],
}

# Every section the loader reads, so a new one shows up here by itself.
SECTIONS = list(LOADER_SECTIONS)
FILES = {
    "label": "Files",
    "fields": [f(name, "lines", name.title(), f"Files (or patterns like maps/*.json) for {name}.")
               for name in SECTIONS],
}

# ---------------------------------------------------------------- factions
FACTION = {
    "label": "Faction",
    "help": "A side people belong to. Relations decide who shoots whom.",
    "fields": [
        f("id", "text", "Id", "Used by characters, places and relations.", required=True),
        f("name", "text", "Name", "What the player sees.", default="from id"),
        f("color", "color", "Colour", "Their colour on the map and in the feed.", default="white"),
        f("territory_label", "text", "Territory label", "Shown on places they own, e.g. JACKAL TURF.", default=""),
        f("playable", "bool", "Playable", "Just a label: the player start decides the player's faction.", default=False),
    ],
}

REPUTATION = {
    "label": "Reputation",
    "help": "How the player's standing with each faction moves.",
    "fields": [
        f("attack_penalty", "int", "Attack penalty", "Standing change when you attack one of them.", default=-1),
        f("hostile_threshold", "int", "Hostile at", "At or below this standing they shoot on sight.", default=-1),
        f("spreads_to_allies", "bool", "Spreads to allies", "Attacking a faction also offends its allies.", default=True),
        f("points_per_step", "int", "Goodwill per step", "Job goodwill needed to move standing one step.", default=100, min=1),
        f("max_standing", "int", "Best standing", "The highest standing you can reach.", default=2, min=1),
    ],
}

FACTIONS_FILE = {
    "label": "Faction settings",
    "fields": [
        f("factions", "list", "Factions", "Every faction.", of="faction"),
        f("default_relation", "int", "Default relation", "Relation for any pair you don't set. 0 = neutral.",
          default=0, min=-1, max=1),
        f("symmetric_relations", "bool", "Relations work both ways", "Setting A→B also sets B→A unless "
          "B→A is set separately.", default=True),
        f("relations", "keyed", "Relations", "-1 hostile, 0 neutral, 1 friendly.", key_ref="factions", value="relations_row"),
        f("reputation", "object", "Reputation", REPUTATION["help"], of="reputation"),
    ],
}

# ------------------------------------------------------------------- items
EFFECT = {
    "label": "Effect",
    "fields": [
        f("op", "enum", "Does", "What using it does.", options=sorted(EFFECT_OPS), option_help=EFFECT_HELP, required=True),
        f("amount", "number", "Amount", "How much.", default=0, step=0.5),
    ],
}
WEAPON = {
    "label": "Weapon",
    "help": "Makes the item a gun or blade the player can fire.",
    "fields": [
        f("damage", "int", "Damage", "Base damage per hit, before armour.", required=True, min=1, max=200),
        f("accuracy", "number", "Accuracy", "Multiplies the chance to hit. 0.8 for a sawn-off, 1.1 for a rifle.",
          default=1.0, min=0.1, max=2, step=0.05),
        f("ammo", "ref", "Ammo", "The item it fires. Empty = needs no ammo.", ref="items"),
        f("magazine", "int", "Magazine", "Rounds per reload.", default=1, min=1),
        f("loaded", "int", "Spawns loaded with", "Rounds in it when found.", default="the magazine", min=0),
    ],
}
ARMOR = {
    "label": "Armour",
    "help": "Makes the item wearable protection.",
    "fields": [
        f("damage_reduction", "percent", "Damage blocked", "Share of damage it stops (capped at 90%).", default=0.0),
        f("rad_protection", "percent", "Radiation blocked", "Share of radiation it stops.", default=0.0),
        f("slot", "enum", "Slot", "One piece is worn per slot. Any word works.", options=["body", "head"],
          default="body", free=True),
    ],
}
THROWABLE = {
    "label": "Grenade",
    "help": "Makes the item something you throw into a fight.",
    "fields": [
        f("damage", "range", "Damage", "Damage range per target.", required=True),
        f("targets", "int", "Targets", "How many it hits.", default=3, min=1),
        f("indiscriminate", "bool", "Hits everyone", "Also hits friends standing there.", default=True),
    ],
}
DETECTOR = {
    "label": "Detector",
    "help": "Makes the scan command work.",
    "fields": [f("chance", "percent", "Find chance", "Chance per scan of spotting a relic that's there.", default=0.5)],
}
PASSIVE = {
    "label": "Belt effect",
    "help": "Works while worn on the belt (needs belt slots in the survival rules).",
    "fields": [
        f("per_turn", "list", "Every turn", "Effects applied each turn.", of="effect", default=[]),
        f("damage_reduction", "percent", "Damage blocked", "Extra damage protection.", default=0.0),
        f("rad_protection", "percent", "Radiation blocked", "Extra radiation protection.", default=0.0),
        f("carry", "number", "Extra carry (kg)", "Added to carry capacity.", default=0.0, step=0.5),
    ],
}
ITEM = {
    "label": "Item",
    "help": "Anything that can be carried, used, worn, sold or found. An item becomes a weapon, "
            "armour, grenade, detector or relic by having that block.",
    "groups": ["Basics", "Use", "Kind"],
    "fields": [
        f("id", "text", "Id", "Used by loot tables, loadouts, shops and jobs.", required=True, group="Basics"),
        f("name", "text", "Name", "What the player sees.", default="from id", group="Basics"),
        f("category", "tags", "Category", "A label for grouping: weapon, armor, ammo, consumable, artifact, misc ...",
          default="misc", single=True, group="Basics", ref="categories"),
        f("description", "longtext", "Description", "Shown in the inventory.", default="", group="Basics"),
        f("weight", "number", "Weight (kg)", "Per unit.", default=1.0, min=0, step=0.05, group="Basics"),
        f("value", "int", "Value", "Base price per unit; traders apply the economy multipliers.", default=0, min=0, group="Basics"),
        f("stackable", "bool", "Stacks", "Many become one stack with a count. Use for ammo.", default=False, group="Basics"),
        f("effects", "list", "When used", "What using it does.", of="effect", default=[], group="Use"),
        f("consume_on_use", "bool", "Used up", "Using it destroys one.", default="yes if it has effects", group="Use"),
        f("weapon", "object", "Weapon", WEAPON["help"], of="weapon", group="Kind"),
        f("armor", "object", "Armour", ARMOR["help"], of="armor", group="Kind"),
        f("throwable", "object", "Grenade", THROWABLE["help"], of="throwable", group="Kind"),
        f("detector", "object", "Detector", DETECTOR["help"], of="detector", group="Kind"),
        f("passive", "object", "Belt effect", PASSIVE["help"], of="passive", group="Kind"),
    ],
}

# -------------------------------------------------------------------- loot
LOOT_ENTRY = {
    "label": "Possible find",
    "fields": [
        f("item", "ref", "Item", "Which item.", ref="items", required=True),
        f("weight", "number", "Weight", "Relative chance against the other entries.", default=1.0, min=0, step=1),
        f("count", "range", "How many", "A number, or a range to roll.", default=[1, 1]),
    ],
}
LOOT_TABLE = {
    "label": "Loot table",
    "help": "A weighted list of finds, rolled when someone searches, dies or opens a stash.",
    "fields": [
        f("nothing_weight", "number", "Chance of nothing", "Weight of finding nothing. This is how you make things scarce.",
          default=0.0, min=0, step=1),
        f("entries", "list", "Finds", "What can turn up.", of="loot_entry", required=True),
    ],
}

# ---------------------------------------------------------------- entities
TRADE_PROFILE = {
    "label": "Shop",
    "help": "Makes the character a trader.",
    "fields": [
        f("stock", "loadout", "Stock", "What the shop restocks.", default=[]),
        f("purse", "int", "Money on hand", "Cash to buy from the player. Finite, refilled on restock.", default=0, min=0),
        f("restock_turns", "int", "Restocks every", "Turns between restocks.", default=50, min=1),
        f("max_stock", "int", "Shelf limit", "Most items on the shelf.", default=12, min=1),
    ],
}
TEMPLATE = {
    "label": "Character",
    "help": "A kind of person or creature: who they are, what they carry and how they behave (their role).",
    "groups": ["Basics", "Behaviour", "Gear", "Talk & work", "Advanced"],
    "fields": [
        f("id", "text", "Id", "Used by population, placements and jobs.", required=True, group="Basics"),
        f("name", "text", "Fixed name", "For one named character. Leave empty to roll a name.", group="Basics"),
        f("name_generator", "ref", "Random name from", "A name generator, for ordinary people.",
          ref="name_generators", group="Basics"),
        f("display_type", "text", "Kind label", "Shown with the name: 'camp guard', 'Glass Hound'.", group="Basics"),
        f("faction", "ref", "Faction", "Who they side with.", ref="factions", required=True, group="Basics"),
        f("role", "ref", "Behaviour (role)", "How they act: wander, guard, trade, hunt ...", ref="roles",
          required=True, group="Behaviour"),
        f("health", "int", "Health", "Starting and maximum health.", default=100, min=1, max=1000, group="Behaviour"),
        f("unique", "bool", "Unique", "Never removed as surplus.", default=False, group="Behaviour"),
        f("hazard_immune", "bool", "Hazard immune", "Radiation, anomalies and storms leave them alone.",
          default=False, group="Behaviour"),
        f("natural_weapon", "object", "Claws / bite", "Damage when they have no gun.", of="natural_weapon", group="Gear"),
        f("loadout", "loadout", "Carries", "What they spawn with.", default=[], group="Gear"),
        f("money", "int", "Money", "Cash they spawn with.", default=0, min=0, group="Gear"),
        f("carry_capacity", "number", "Carry limit (kg)", "How much they can haul.", default=30.0, min=0, step=1, group="Gear"),
        f("dialogue", "ref", "Dialogue", "What they say when spoken to. Empty = their faction's default.",
          ref="dialogues", group="Talk & work"),
        f("trade", "object", "Shop", TRADE_PROFILE["help"], of="trade_profile", group="Talk & work"),
        f("jobs", "refs", "Jobs offered", "Jobs on their board.", ref="jobs", default=[], group="Talk & work"),
        f("tags", "tags", "Tags", "Free-form words for your own use.", default=[], group="Advanced"),
    ],
}
NATURAL_WEAPON = {"label": "Claws", "fields": [f("damage", "int", "Damage", "Per hit.", default=0, min=0)]}

NAME_GENERATOR = {
    "label": "Name generator",
    "help": "Builds random names from word lists: format '{first} \"{nick}\"' with parts first and nick.",
    "fields": [
        f("format", "text", "Format", "Use {part} for each word list.", default="{name}"),
        f("parts", "keyed", "Word lists", "Each list is picked from at random.", value="lines"),
    ],
}

TETHER = {"label": "Home range", "help": "How far they stray from home.", "fields": [
    f("max_distance", "int", "Max distance", "Steps from home they tolerate.", default=2, min=0),
    f("return_chance_at_edge", "percent", "Turn back chance", "Chance per turn of heading home at the edge.", default=0.4),
    f("strict", "bool", "Always go home", "Walk straight home whenever away. Guards.", default=False),
]}
SURVIVAL_HABITS = {"label": "Self-preservation", "help": "When they run, hide and heal.", "fields": [
    f("retreat_below_health", "int", "Retreat below health", "Drop everything and run for shelter.", default=0, min=0, max=100),
    f("retreat_ticks", "int", "Retreat for (turns)", "How long they run.", default=0, min=0),
    f("seek_shelter_below_health", "int", "Seek shelter below health", "Softer trigger.", default=0, min=0, max=100),
    f("seek_shelter_above_rads", "number", "Seek shelter above rads", "Radiation that sends them indoors.", default=999.0, step=0.5),
    f("seek_shelter_chance", "percent", "Seek shelter chance", "Chance per turn of acting on those.", default=0.0),
    f("use_healing_below_health", "int", "Heal below health", "Use carried medicine below this.", default=0, min=0, max=100),
    f("use_rad_cure_above_rads", "number", "Cure rads above", "Use a rad cure above this.", default=999.0, step=0.5),
]}
TRADE_HABITS = {"label": "Market runs", "help": "When they go and sell what they found.", "fields": [
    f("target_tags", "tags", "Markets are tagged", "Where they sell. Empty = they never trade.", default=[]),
    f("offload_above_weight_ratio", "percent", "Sell when this full", "Share of carry capacity.", default=1.0),
    f("offload_above_value", "int", "Sell above value", "Total value that triggers a market run.", default=0, min=0),
    f("sells_at_market", "bool", "Sells", "Actually hand goods over.", default=True),
    f("restock_ammo", "bool", "Buys ammo", "Spend earnings on rounds.", default=True),
]}
PATROL = {"label": "Patrol", "help": "A beat they walk.", "fields": [
    f("target_tags", "tags", "Stops are tagged", "Which places are stops. Empty = no patrol.", default=[]),
    f("max_stops", "int", "Stops", "Route length, nearest first.", default=4, min=1),
]}
MIGRATION = {"label": "Migration", "help": "Leaving for another region.", "fields": [
    f("chance", "percent", "Chance per turn", "Keep it small: 1.5% is already visible.", default=0.0),
    f("min_health", "int", "Only above health", "Won't travel wounded.", default=0, min=0, max=100),
]}
SQUAD = {"label": "Squads", "help": "Travelling in company.", "fields": [
    f("chance", "percent", "Join chance", "Chance of tagging along with a faction-mate.", default=0.0),
    f("max_size", "int", "Max size", "Group cap.", default=4, min=1),
]}
GOAL = {"label": "Goal", "help": "Something they can decide to do. scavenge, wander, idle and patrol have built-in "
        "behaviour; any other name means 'go to a place with these tags and stay a while'.", "fields": [
    f("commit_ticks", "int", "Sticks with it for", "Turns they keep at it once chosen.", default=0, min=0),
    f("target_tags", "tags", "At places tagged", "Where it happens. Empty = right here.", default=[]),
    f("allow_current_node", "bool", "Here counts", "Whether where they stand can satisfy it.", default=True),
]}
ROLE = {
    "label": "Role",
    "help": "A complete behaviour: what someone wants to do and when they run, trade, patrol or fight. "
            "Every character has one; the engine has no other AI code.",
    "groups": ["Basics", "Goals", "Habits", "Combat"],
    "fields": [
        f("mobile", "bool", "Moves", "Whether they move at all.", default=True, group="Basics"),
        f("stationary", "bool", "Stays put", "Pinned in place and never flees. Traders.", default=False, group="Basics"),
        f("hostile_to_player_on_sight", "bool", "Attacks the player on sight", "Whatever the relations. Creatures.",
          default=False, group="Basics"),
        f("goals", "dict", "Goals", GOAL["help"], of="goal", required=True, group="Goals"),
        f("weights", "keyed", "How often each goal", "Per situation (most specific first: at_home_shelter, at_home, "
          "in_shelter, default). A default table is required.", key_options=list(WEIGHT_CONTEXTS), value="weights_row",
          required=True, group="Goals"),
        f("tether", "object", "Home range", TETHER["help"], of="tether", group="Habits"),
        f("survival", "object", "Self-preservation", SURVIVAL_HABITS["help"], of="survival_habits", group="Habits"),
        f("trade", "object", "Market runs", TRADE_HABITS["help"], of="trade_habits", group="Habits"),
        f("patrol", "object", "Patrol", PATROL["help"], of="patrol", group="Habits"),
        f("migration", "object", "Migration", MIGRATION["help"], of="migration", group="Habits"),
        f("squad", "object", "Squads", SQUAD["help"], of="squad", group="Habits"),
        f("can_trade", "bool", "Deals with traders", "", default=True, group="Habits"),
        f("can_use_items", "bool", "Uses medicine", "", default=True, group="Habits"),
        f("loots_corpses", "bool", "Loots bodies", "Strips the dead where they stand.", default=False, group="Habits"),
        f("avoid_hostile_owned_nodes", "bool", "Avoids enemy turf", "Won't walk into places enemies own.", default=True, group="Combat"),
        f("avoid_hostile_crowd_size", "int", "Avoids crowds of", "Won't enter a place with this many enemies. 0 = never avoids.",
          default=2, min=0, group="Combat"),
        f("holds_ground", "bool", "Holds ground", "Stays and fights while the target is there.",
          default="the combat rules' setting", group="Combat"),
        f("breaks_contact", "bool", "May flee when hurt", "Off for creatures that fight to the death.", default=True, group="Combat"),
        f("pursue_chance", "percent", "Chases the player", "Chance to follow a player who runs from a fight.",
          default=0.0, group="Combat"),
    ],
}

# ---------------------------------------------------------------- dialogue
OUTCOME = {"label": "On success", "fields": [
    f("pacify", "bool", "Calms them", "They stop being hostile.", default=False),
    f("grant_passage", "bool", "Lets you pass", "Permanent passage through the place they guard.", default=False),
]}
OPTION = {
    "label": "Choice",
    "help": "A numbered choice the player can pick.",
    "fields": [
        f("text", "text", "Player says", "{amount} is filled in.", required=True),
        f("action", "enum", "Then", "What happens.", options=list(DIALOGUE_ACTIONS), option_help=ACTION_HELP, required=True),
        f("lines", "lines", "Replies", "For 'say': one is picked at random.", show_if={"action": ["say"]}),
        f("amount", "int", "Amount", "For 'pay': how much money.", default=0, min=0, show_if={"action": ["pay"]}),
        f("success_line", "text", "If paid", "For 'pay'.", default="", show_if={"action": ["pay"]}),
        f("fail_line", "text", "If broke", "For 'pay'.", default="", show_if={"action": ["pay"]}),
        f("on_success", "object", "On success", "For 'pay'.", of="outcome", show_if={"action": ["pay"]}),
        f("repeatable", "bool", "Keep talking", "The conversation stays open afterwards.", default=False),
    ],
}
DIALOGUE = {
    "label": "Dialogue",
    "help": "What a character says when the player talks to them: an opening line, then choices.",
    "fields": [
        f("lines", "lines", "Opening lines", "One is picked at random.", required=True),
        f("options", "list", "Choices", "What the player can answer.", of="option", default=[]),
        f("non_verbal", "bool", "Wordless", "Creatures: prints a line and offers nothing.", default=False),
    ],
}

# -------------------------------------------------------------------- jobs
JOB = {
    "label": "Job",
    "help": "Work a character hands out. Chain jobs with 'requires' to tell a story; "
            "an 'ending' finishes the game.",
    "groups": ["Basics", "Target", "Reward", "Story"],
    "fields": [
        f("id", "text", "Id", "Characters list it under 'jobs offered'.", required=True, group="Basics"),
        f("kind", "enum", "Kind", "What the player has to do.", options=list(JOB_KINDS), option_help=JOB_KIND_HELP,
          required=True, group="Basics"),
        f("title", "text", "Title", "{target} {place} {region} {item} {count} {reward} {giver} are filled in.",
          default="from id", group="Basics"),
        f("text", "longtext", "Briefing", "What the giver says.", default="", group="Basics"),
        f("done_text", "longtext", "When done", "What they say when you finish.", default="", group="Basics"),
        f("target_factions", "refs", "Kill someone from", "For kill jobs.", ref="factions", default=[], group="Target",
          show_if={"kind": ["kill"]}),
        f("target_templates", "refs", "Kill one of", "For kill jobs.", ref="templates", default=[], group="Target",
          show_if={"kind": ["kill"]}),
        f("items", "refs", "Bring one of", "For fetch jobs.", ref="items", default=[], group="Target", show_if={"kind": ["fetch"]}),
        f("count", "range", "How many", "For fetch and stash jobs.", default=[1, 1], group="Target",
          show_if={"kind": ["fetch", "stash"]}),
        f("item", "ref", "Package", "For deliver jobs: what the giver hands you.", ref="items", group="Target",
          show_if={"kind": ["deliver"]}),
        f("to", "object", "Exact destination", "One particular place.", of="job_target", group="Target",
          show_if={"kind": ["deliver", "visit", "stash"]}),
        f("to_tags", "tags", "Or any place tagged", "Nearby ones preferred.", default=[], group="Target",
          show_if={"kind": ["deliver", "visit", "stash"]}),
        f("loot_table", "ref", "Stash holds", "For stash jobs.", ref="loot", group="Target", show_if={"kind": ["stash"]}),
        f("complete_on_arrival", "bool", "Pays on arrival", "Visit jobs finish the moment you arrive.",
          default=False, group="Target", show_if={"kind": ["visit"]}),
        f("reward", "range", "Money", "Paid on completion.", default=[0, 0], group="Reward"),
        f("renown", "int", "Renown", "Toward the player's rank.", default=0, min=0, group="Reward"),
        f("favor", "int", "Goodwill", "With the giver's faction.", default=0, group="Reward"),
        f("time_limit", "int", "Time limit (turns)", "0 = no limit.", default=0, min=0, group="Reward"),
        f("weight", "number", "How often offered", "For ordinary jobs on the board.", default=1.0, min=0, step=0.5, group="Reward"),
        f("story", "bool", "Story job", "Always shown, highlighted, when available.", default=False, group="Story"),
        f("once", "bool", "Only once", "Never offered again once done.", default=False, group="Story"),
        f("requires", "refs", "After", "Offered only once these jobs are done.", ref="jobs", default=[], group="Story"),
        f("excludes", "refs", "Not with", "Never offered once any of these is taken or done. For branching paths.",
          ref="jobs", default=[], group="Story"),
        f("ending", "longtext", "Ends the game", "Finishing this job ends the game with this text.", group="Story"),
    ],
}
JOB_TARGET = {"label": "Destination", "fields": [
    f("map", "ref", "Region", "", ref="maps", required=True),
    f("location", "ref", "Place", "", ref="locations@map", required=True),
]}

# ----------------------------------------------------------------- balance
def _rules(label: str, help_: str, *fields: dict) -> dict:
    return {"label": label, "help": help_, "fields": list(fields)}


WORLD_RULES = _rules(
    "World", "Population cap, how loot regrows, and the clock.",
    f("max_global_npcs", "int", "Most NPCs alive", "Hard cap across every region.", default=60, min=1),
    f("resource_regen_chance", "percent", "Finds regrow chance", "Per place, per turn.", default=0.05),
    f("resource_regen_cap", "int", "Finds regrow up to", "", default=3, min=0),
    f("default_loot_table", "ref", "Default loot table", "For places with none.", ref="loot"),
    f("corpse_decay_turns", "int", "Bodies vanish after", "0 = never.", default=0, min=0),
    f("player_scavenge_attempts_per_visit", "int", "Searches per visit", "Before the player must move on.", default=3, min=1),
    f("player_scavenge_pity_step", "percent", "Bad-luck bonus", "Added per failed search.", default=0.05),
    f("player_scavenge_pity_cap", "percent", "Bad-luck bonus cap", "", default=0.5),
    f("minutes_per_turn", "int", "Minutes per turn", "0 turns the clock and day/night off.", default=0, min=0),
    f("start_hour", "number", "Start hour", "", default=8.0, min=0, max=23.99, step=0.5),
    f("night_start_hour", "number", "Night falls at", "", default=21.0, min=0, max=23.99, step=0.5),
    f("night_end_hour", "number", "Night ends at", "", default=5.0, min=0, max=23.99, step=0.5),
    f("night_spawn_multiplier", "number", "Night wildlife ×", "2 = twice the creatures after dark.", default=1.0, min=0, step=0.25),
    f("artifact_regen_chance", "percent", "Relic forms chance", "Per place, per turn (up to its relic cap).", default=0.0),
)
SURVIVAL_RULES = _rules(
    "Survival", "Health, radiation, anomalies, hunger, sleep and bleeding.",
    f("max_health", "int", "Player max health", "", default=100, min=1),
    f("rad_damage_per_point", "number", "Damage per rad", "", default=1.0, min=0, step=0.1),
    f("rad_sickness_threshold", "number", "Sick at rads", "", default=10.0, min=0, step=0.5),
    f("rad_sickness_damage", "int", "Sickness damage", "Per turn while sick.", default=2, min=0),
    f("rad_decay_per_turn", "number", "Rads shed per turn", "", default=0.05, min=0, step=0.01),
    f("shelter_blocks_radiation", "bool", "Shelters block radiation", "", default=True),
    f("anomaly_damage", "range", "Anomaly damage", "", default=[4, 14]),
    f("anomaly_avoid_chance", "percent", "Dodge anomaly chance", "", default=0.5),
    f("bolt_reveals_anomaly", "bool", "Bolts reveal anomalies", "", default=True),
    f("hunger_per_turn", "number", "Hunger per turn", "Out of 100. 0 turns hunger off.", default=0.0, min=0, step=0.1),
    f("starving_at", "number", "Starving at", "", default=80.0, min=0, max=100),
    f("starvation_damage", "int", "Starving damage", "", default=1, min=0),
    f("fatigue_per_turn", "number", "Fatigue per turn", "0 turns fatigue off.", default=0.0, min=0, step=0.1),
    f("exhausted_at", "number", "Exhausted at", "", default=80.0, min=0, max=100),
    f("exhausted_accuracy_penalty", "percent", "Exhausted aim penalty", "", default=0.15),
    f("sleep_fatigue_recovery", "number", "Sleep recovers", "Fatigue per turn of sleep.", default=10.0, min=0),
    f("sleep_heal", "int", "Sleep heals", "Health per turn of sleep.", default=2, min=0),
    f("sleep_requires_shelter", "bool", "Sleep needs shelter", "", default=True),
    f("bleed_chance", "percent", "Bleed chance", "Per hit. 0 turns bleeding off.", default=0.0),
    f("bleed_damage", "int", "Bleed damage", "", default=1, min=0),
    f("bleed_clot_chance", "percent", "Stops bleeding chance", "Per turn.", default=0.1),
    f("belt_slots", "int", "Belt slots", "Relics the player can wear.", default=0, min=0),
)
REINFORCEMENT = _rules(
    "Reinforcements", "Backup that arrives when someone dies.",
    f("enabled", "bool", "On", "", default=False),
    f("on_death_of_factions", "refs", "For factions", "", ref="factions", default=[]),
    f("delay_turns", "range", "Arrive after (turns)", "", default=[3, 6]),
    f("count", "range", "How many", "", default=[1, 2]),
)
COMBAT_RULES = _rules(
    "Combat", "Hit chances, fleeing, cover and reinforcements.",
    f("base_hit_chance", "percent", "Base hit chance", "1 = nobody ever misses.", default=1.0),
    f("min_hit_chance", "percent", "Lowest hit chance", "", default=0.05),
    f("max_hit_chance", "percent", "Highest hit chance", "", default=1.0),
    f("aim_bonus", "percent", "Aim bonus", "", default=0.25),
    f("cover_bonus", "percent", "Cover bonus", "", default=0.3),
    f("wounded_accuracy_penalty", "percent", "Wounded aim penalty", "", default=0.0),
    f("night_accuracy_penalty", "percent", "Night aim penalty", "", default=0.0),
    f("unarmed_damage", "int", "Unarmed damage", "", default=2, min=0),
    f("hit_variance", "percent", "Damage spread", "±", default=0.0),
    f("engage_chance", "percent", "Fight starts chance", "Per turn, for hostiles in one place.", default=0.35),
    f("break_contact_below_health", "int", "May flee below health", "", default=0, min=0, max=100),
    f("break_contact_chance", "percent", "Flee chance", "", default=0.0),
    f("npcs_hold_ground", "bool", "NPCs hold ground", "Stay and fight while the target is there.", default=False),
    f("aggro_spreads_to_faction_at_node", "bool", "Friends join in", "Shooting one angers their mates there.", default=True),
    f("corpse_bonus_table", "ref", "Extra corpse loot", "", ref="loot"),
    f("first_contact_grace", "bool", "Grace turn", "Hostiles who just noticed you hold fire that turn.", default=True),
    f("free_actions_in_combat", "bool", "Free actions in combat", "Equipping and reloading cost no turn.", default=False),
    f("parting_shot_chance", "percent", "Parting shot chance", "When you leave a fight.", default=0.5),
    f("renown_per_kill", "int", "Renown per kill", "", default=1, min=0),
    f("reinforcement", "object", "Reinforcements", REINFORCEMENT["help"], of="reinforcement"),
)
ECONOMY_RULES = _rules(
    "Economy", "Money and prices.",
    f("currency_name", "text", "Currency", "Shown everywhere.", default="RU"),
    f("buy_multiplier", "number", "Player pays ×", "Of an item's value.", default=1.0, min=0, step=0.05),
    f("sell_multiplier", "number", "Player gets ×", "Of an item's value.", default=1.0, min=0, step=0.05),
)
POPULATION_RULES = _rules(
    "Population", "How regions keep their numbers up.",
    f("enabled", "bool", "On", "", default=True),
    f("check_every_turns", "int", "Check every (turns)", "", default=1, min=1),
    f("max_spawns_per_check", "int", "Most arrivals per check", "So a wiped region refills gradually.", default=2, min=1),
    f("despawn_over_quota", "bool", "Remove surplus", "", default=True),
    f("migrant_tolerance", "int", "Visitors tolerated", "Extra of a kind a region hosts without a quota.", default=2, min=0),
)
PDA_RULES = _rules(
    "PDA", "The feed of world news the player reads.",
    f("max_history", "int", "Events kept", "", default=200, min=1),
    f("default_lines", "int", "Lines shown", "", default=15, min=1),
    f("log_npc_movement", "bool", "Log movement", "Very noisy.", default=False),
    f("log_npc_combat", "bool", "Log fights", "", default=True),
    f("log_spawns", "bool", "Log arrivals", "", default=False),
    f("hearing_radius", "int", "Hearing radius", "Steps away gunfire is heard. -1 = everything.", default=2, min=-1),
)
UI_RULES = _rules(
    "Screen", "Title, map size and colours.",
    f("title", "text", "Title", "The banner and header title.", default="Terminal Zone"),
    f("map_radius", "int", "Map radius", "How many steps the map shows.", default=2, min=1),
    f("fog_of_war", "bool", "Fog of war", "Hide places the player hasn't been near.", default=True),
    f("colors", "keyed", "Colours", "neutral, hostile, friendly, warning, info.",
      key_options=["neutral", "hostile", "friendly", "warning", "info"], value="color"),
)
STORM_RULES = _rules(
    "Storms", "A deadly storm that sweeps the surface now and then.",
    f("enabled", "bool", "On", "", default=False),
    f("name", "text", "Name", "{name} in the texts.", default="Storm"),
    f("interval", "range", "Every (turns)", "", default=[150, 250]),
    f("warning_turns", "int", "Warning (turns)", "", default=10, min=0),
    f("duration", "int", "Lasts (turns)", "", default=4, min=1),
    f("damage_per_turn", "int", "Damage per turn", "To anyone outside a shelter.", default=20, min=0),
    f("refresh_artifacts", "bool", "Reseeds relics", "", default=True),
    f("warning_text", "text", "Warning text", ""),
    f("start_text", "text", "Start text", ""),
    f("end_text", "text", "End text", ""),
)
RANK = {"label": "Rank", "fields": [
    f("name", "text", "Name", "", required=True), f("renown", "int", "Renown needed", "", default=0, min=0)]}
PROGRESSION_RULES = _rules("Ranks", "Titles the player earns with renown.",
                           f("ranks", "list", "Ranks", "Lowest first.", of="rank", default=[]))
DIFFICULTY = {"label": "Difficulty", "help": "A preset the player picks at a new game. Numbers are relative to normal.", "fields": [
    f("id", "text", "Id", "'normal' is the default.", required=True),
    f("name", "text", "Name", "", default="from id"),
    f("description", "text", "Description", "", default=""),
    f("damage_taken", "number", "Damage taken ×", "", default=1.0, min=0, step=0.05),
    f("enemy_accuracy", "number", "Enemy accuracy +", "", default=0.0, step=0.01),
    f("needs", "number", "Hunger & fatigue ×", "", default=1.0, min=0, step=0.05),
    f("prices", "number", "Prices ×", "", default=1.0, min=0, step=0.05),
    f("rewards", "number", "Job money ×", "", default=1.0, min=0, step=0.05),
]}
# ------------------------------------------------------ newer engine features
# Fields added to the engine after the catalog above was written. Each one is
# offered only when the engine actually reads it, so the editor works with
# both older and newer engines and lights up as soon as a feature lands.

def _engine_has(cls, name: str) -> bool:
    return name in {fld.name for fld in dataclasses.fields(cls)}


def _add(kind: dict, cls, *specs: dict, before: str | None = None) -> None:
    """Add the specs the engine knows to ``kind``, before field ``before`` if given."""
    fields = kind["fields"]
    for spec in specs:
        if not _engine_has(cls, spec["key"]) or any(x["key"] == spec["key"] for x in fields):
            continue
        at = next((i for i, x in enumerate(fields) if x["key"] == before), len(fields))
        fields.insert(at, spec)


if "stash" in LOCATION_KEYS and not any(x["key"] == "stash" for x in LOCATION["fields"]):
    LOCATION["fields"].insert(
        next(i for i, x in enumerate(LOCATION["fields"]) if x["key"] == "radiation"),
        f("stash", "bool", "Stash box", "The player can store things here and take them back later "
          "(store / retrieve, no turn spent). Its size is the World rules' stash capacity. "
          "Put one in camps and safe houses.", default=False, group="Control"))

_add(TRADE_PROFILE, TradeProfile,
     f("buys", "keyed", "Pays extra for", "What this trader pays more or less for, as a multiplier on "
       "the sell price: relic 1.4 pays 40% more, food 0.5 half, 0 won't buy it at all. Keys are item "
       "ids or categories; an item beats its category.", key_ref="goods", value="number", default={}))
_add(WORLD_RULES, _balance.WorldRules,
     f("stash_capacity", "number", "Stash capacity (kg)", "What each stash box holds. 0 = no limit.",
       default=0.0, min=0, step=5))
_add(SURVIVAL_RULES, _balance.SurvivalRules,
     f("overload_allowance", "percent", "Overload allowance", "How far past their carry capacity the "
       "player may load up. Over capacity, every move takes an extra turn.", default=0.0),
     f("overload_fatigue", "number", "Overload fatigue", "Extra fatigue per move while overloaded.",
       default=0.0, min=0, step=0.5))
_add(COMBAT_RULES, _balance.CombatRules,
     f("corpse_cash", "range", "Cash on bodies", "Money in a dead person's pockets on top of what they "
       "earned.", default=[0, 0]),
     f("corpse_armor_survival", "percent", "Armour survives", "Chance each piece a dead person wore is "
       "still worth taking.", default=1.0),
     before="reinforcement")
_add(ECONOMY_RULES, _balance.EconomyRules,
     f("trader_reserve", "percent", "Trader keeps back", "Share of a trader's purse NPCs leave alone when "
       "they sell, so there is still cash for the player.", default=0.0))

# The radio: chatter, the signs places keep, ambience and notes (comms.json).
CHATTER_HELP = {
    "ambient": ("Idle talk on the open channel, now and then.", []),
    "ambient_night": ("Idle talk after dark (falls back to ambient).", []),
    "warning": ("A friend warns about the biggest hostile crowd around.", ["enemy", "faction", "place", "count"]),
    "firefight": ("Someone calls in a fight.", ["place", "enemy"]),
    "death_ally": ("One of their own is down.", ["name", "short", "place", "killer"]),
    "death_enemy": ("They killed someone.", ["name", "short", "place", "victim_faction"]),
    "beast_kill": ("They put down a creature.", ["kind", "place"]),
    "find": ("A lucky find while scavenging.", ["item", "place"]),
    "restock": ("A trader announces a delivery.", ["place"]),
    "storm_warning": ("The storm is coming.", []),
    "storm_start": ("The storm hits.", []),
    "storm_end": ("The storm has passed.", []),
    "sos": ("A friendly person on the player's map is losing a fight: a call for help.", ["place", "enemy", "reward"]),
    "sos_thanks": ("The player came in time.", ["place", "reward"]),
    "sos_lost": ("Nobody came in time.", ["name", "short", "place"]),
    "player_kill": ("The player killed one of the speaker's enemies.", ["name", "short", "place"]),
    "player_murder": ("The player killed one of the speaker's friends.", ["name", "short", "place"]),
    "player_region": ("The player turned up in a new region.", ["map"]),
    "player_rank": ("The player's name is going round.", ["rank"]),
}
CHATTER_COMMON = ["player", "me", "here", "map", "faction", "currency"]
TRACE_HELP = {
    "firefight": ("Signs of a gunfight.", ["factions", "ago"]),
    "grave": ("A person died here and was buried or picked up.", ["name", "short", "ago"]),
    "carcass": ("A creature died here.", ["kind", "ago"]),
    "blood": ("Somebody wounded fled.", ["toward", "ago"]),
    "tracks": ("People passed through.", ["faction", "toward", "count", "ago"]),
}
NOTE_SOURCE_HELP = {"any": "On bodies or while scavenging.", "corpse": "On bodies.", "scavenge": "While scavenging."}

if _comms is not None:
    COMMS_LINE = {"label": "Line", "help": "A line, optionally only said by some factions.", "fields": [
        f("text", "text", "Text", "What is said. {placeholders} are filled in.", required=True),
        f("factions", "refs", "Only for", "Only speakers of these factions say it (a faction's voice).",
          ref="factions", default=[]),
    ]}
    CHATTER = {"label": "Chatter", "help": "One kind of radio message.", "fields": [
        f("lines", "voicelines", "Lines", "One is picked each time.", required=True),
        f("replies", "voicelines", "Replies", "Somebody answering a turn or two later; {to} is who they answer.",
          default=[]),
    ]}
    NOTE = {"label": "Note", "help": "Something written down and left behind: found on bodies or while "
            "scavenging, read once. With a loot table it points to a real stash nearby.", "fields": [
        f("title", "text", "Title", "", default="A note"),
        f("text", "longtext", "Text", "{place} is where the stash is; also {map}, {name}, {short} and {player}.",
          required=True),
        f("loot", "ref", "Stash holds", "Hides a real stash two to six moves away, marked on the map.", ref="loot"),
        f("source", "enum", "Found", "", options=list(_comms.NOTE_SOURCES), option_help=NOTE_SOURCE_HELP,
          default="any"),
        f("repeatable", "bool", "Can turn up again", "", default=False),
    ]}
    COMMS_FILE = {"label": "Radio", "help": "What the Zone says: chatter, signs and notes.", "fields": [
        f("player_handle", "text", "Player's handle", "What people on the radio call the player.",
          default="the new face"),
        f("chatter", "keyed", "Chatter", "Lines by kind of message.", key_options=list(_comms.CHATTER_KINDS),
          value="chatter", default={}),
        f("traces", "keyed", "Signs", "What a place shows of what happened in it.",
          key_options=list(_comms.TRACE_KINDS), value="lines", default={}),
        f("ambience", "keyed", "Ambience", "A line on arriving. Keys: map:<region>, tag:<tag>, night, day, any.",
          value="lines", default={}),
        f("notes", "dict", "Notes", NOTE["help"], of="note", default={}),
    ]}
    rules = vars(_balance.CommsRules())
    COMMS_RULES = _rules(
        "Radio", "How chatty the radio is. Only matters for packs with chatter.",
        *[spec for spec in (
            f("ambient_chance", "percent", "Small talk chance", "Per turn.", default=0.05),
            f("react_chance", "percent", "Reaction chance", "Someone remarks on a death, fight, find or storm.", default=0.6),
            f("reply_chance", "percent", "Reply chance", "Somebody answers a line.", default=0.4),
            f("cooldown_turns", "int", "Repeat after (turns)", "Before the same kind repeats on a map.", default=6, min=0),
            f("max_per_turn", "int", "Most lines per turn", "Calls for help and direct messages don't count.", default=2, min=1),
            f("notify_lines", "int", "Lines in the log", "Radio lines echoed in the game log per turn.", default=2, min=0),
            f("max_history", "int", "Messages kept", "", default=150, min=10),
            f("intercept_radius", "int", "Overhear hostiles within", "Moves away.", default=2, min=0),
            f("distress_chance", "percent", "Call for help chance", "A friend losing a fight on your map calls for help.", default=0.35),
            f("distress_turns", "int", "Call stays open (turns)", "", default=24, min=1),
            f("distress_reward", "range", "Help pays", "", default=[60, 180]),
            f("distress_goodwill", "int", "Goodwill for helping", "", default=2, min=0),
            f("max_distress", "int", "Open calls at once", "", default=2, min=0),
            f("note_chance", "percent", "Note on a body", "", default=0.15),
            f("scavenge_note_chance", "percent", "Note while scavenging", "", default=0.04),
            f("ambience_chance", "percent", "Ambience chance", "On arriving somewhere.", default=0.3),
        ) if spec["key"] in rules],
        # anything newer than this list still gets a plain field
        *[f(k, "range" if isinstance(v, tuple) else "int" if isinstance(v, int) and not isinstance(v, bool)
            else "number", k.replace("_", " ").capitalize(), "", default=list(v) if isinstance(v, tuple) else v)
          for k, v in rules.items() if k not in {
              "ambient_chance", "react_chance", "reply_chance", "cooldown_turns", "max_per_turn", "notify_lines",
              "max_history", "intercept_radius", "distress_chance", "distress_turns", "distress_reward",
              "distress_goodwill", "max_distress", "note_chance", "scavenge_note_chance", "ambience_chance"}],
    )


BALANCE = {
    "label": "Rules",
    "help": "Every tunable number in the game. Leave a field out to use the engine default.",
    "fields": [
        f("world", "object", "World", WORLD_RULES["help"], of="world_rules"),
        f("survival", "object", "Survival", SURVIVAL_RULES["help"], of="survival_rules"),
        f("combat", "object", "Combat", COMBAT_RULES["help"], of="combat_rules"),
        f("storms", "object", "Storms", STORM_RULES["help"], of="storm_rules"),
        f("economy", "object", "Economy", ECONOMY_RULES["help"], of="economy_rules"),
        f("population", "object", "Population", POPULATION_RULES["help"], of="population_rules"),
        f("progression", "object", "Ranks", PROGRESSION_RULES["help"], of="progression_rules"),
        f("difficulties", "list", "Difficulties", DIFFICULTY["help"], of="difficulty", default=[]),
        f("pda", "object", "PDA", PDA_RULES["help"], of="pda_rules"),
        *([f("comms", "object", "Radio", COMMS_RULES["help"], of="comms_rules")]
          if _comms is not None and _engine_has(_balance.Balance, "comms") else []),
        f("ui", "object", "Screen", UI_RULES["help"], of="ui_rules"),
    ],
}

KINDS = {
    "manifest": MANIFEST, "files": FILES, "start": START, "loadout_entry": LOADOUT_ENTRY,
    "map": MAP, "location": LOCATION, "transition": TRANSITION, "setpiece": SETPIECE,
    "ambient": AMBIENT, "weighted_template": WEIGHTED_TEMPLATE, "population": POPULATION,
    "faction": FACTION, "factions_file": FACTIONS_FILE, "reputation": REPUTATION,
    "item": ITEM, "effect": EFFECT, "weapon": WEAPON, "armor": ARMOR, "throwable": THROWABLE,
    "detector": DETECTOR, "passive": PASSIVE,
    "loot_table": LOOT_TABLE, "loot_entry": LOOT_ENTRY,
    "template": TEMPLATE, "trade_profile": TRADE_PROFILE, "natural_weapon": NATURAL_WEAPON,
    "name_generator": NAME_GENERATOR,
    "role": ROLE, "tether": TETHER, "survival_habits": SURVIVAL_HABITS, "trade_habits": TRADE_HABITS,
    "patrol": PATROL, "migration": MIGRATION, "squad": SQUAD, "goal": GOAL,
    "dialogue": DIALOGUE, "option": OPTION, "outcome": OUTCOME,
    "job": JOB, "job_target": JOB_TARGET,
    "balance": BALANCE, "world_rules": WORLD_RULES, "survival_rules": SURVIVAL_RULES,
    "combat_rules": COMBAT_RULES, "reinforcement": REINFORCEMENT, "economy_rules": ECONOMY_RULES,
    "population_rules": POPULATION_RULES, "pda_rules": PDA_RULES, "ui_rules": UI_RULES,
    "storm_rules": STORM_RULES, "progression_rules": PROGRESSION_RULES, "rank": RANK,
    "difficulty": DIFFICULTY,
}
if _comms is not None:
    KINDS.update({"comms_file": COMMS_FILE, "chatter": CHATTER, "comms_line": COMMS_LINE, "note": NOTE,
                  "comms_rules": COMMS_RULES})

# The engine's own field lists for the kinds that have one; the tests compare.
ENGINE_KEYS = {
    "location": LOCATION_KEYS, "map": MAP_KEYS, "template": TEMPLATE_KEYS,
    "job": JOB_KEYS, "role": ROLE_KEYS, "option": OPTION_KEYS,
}

# Where each concept lives: the manifest section, the top-level key in the file,
# whether that holds a list of entries with ids or an object of named entries,
# and the kind of each entry.
COLLECTIONS = {
    "items": {"section": "items", "key": "items", "shape": "list", "kind": "item", "label": "Items"},
    "factions": {"section": "factions", "key": "factions", "shape": "list", "kind": "faction", "label": "Factions"},
    "loot": {"section": "loot", "key": "tables", "shape": "dict", "kind": "loot_table", "label": "Loot tables"},
    "templates": {"section": "entities", "key": "templates", "shape": "list", "kind": "template", "label": "Characters"},
    "roles": {"section": "entities", "key": "roles", "shape": "dict", "kind": "role", "label": "Roles"},
    "name_generators": {"section": "entities", "key": "name_generators", "shape": "dict", "kind": "name_generator",
                        "label": "Name generators"},
    "dialogues": {"section": "dialogue", "key": "dialogues", "shape": "dict", "kind": "dialogue", "label": "Dialogues"},
    "jobs": {"section": "jobs", "key": "jobs", "shape": "list", "kind": "job", "label": "Jobs"},
    "maps": {"section": "maps", "key": None, "shape": "file", "kind": "map", "label": "Regions"},
}
if _comms is not None:
    COLLECTIONS["notes"] = {"section": "comms", "key": "notes", "shape": "dict", "kind": "note", "label": "Notes"}

# What a new entry starts as: the smallest entry the loader accepts. "$faction"
# and friends are filled in by the page with an id that exists.
NEW_ENTRY = {
    "items": {"name": "New Item", "category": "misc", "weight": 1.0, "value": 10, "description": "Describe the item."},
    "factions": {"name": "New Faction", "color": "white"},
    "loot": {"entries": [{"item": "$item", "weight": 10}]},
    "templates": {"name": "New Character", "faction": "$faction", "role": "$role", "health": 100},
    "roles": {"mobile": True, "goals": {"wander": {}, "idle": {}}, "weights": {"default": {"wander": 0.5, "idle": 0.5}}},
    "name_generators": {"format": "{first}", "parts": {"first": ["Alex", "Sam", "Robin"]}},
    "dialogues": {"lines": ["Say something."], "options": [{"text": "Goodbye.", "action": "end"}]},
    "jobs": {"kind": "visit", "title": "New job", "text": "Describe the job.", "to_tags": ["$tag"], "reward": [50, 100]},
    "locations": {"name": "New Place", "description": "Describe this place.", "tags": [], "links": []},
}
if _comms is not None:
    NEW_ENTRY["notes"] = {"title": "A note", "text": "Write what it says.", "source": "corpse"}

# Field names whose value names an id, wherever they appear (for "Used in" and
# rename). Derived from the catalog plus the keys of keyed objects.
def _refs() -> dict:
    out: dict[str, str] = {}
    for name, kind in KINDS.items():
        if name == "manifest":  # "requires" names packs there, jobs everywhere else
            continue
        for spec in kind["fields"]:
            ref = spec.get("ref")
            if ref:
                out.setdefault(spec["key"], ref.split("@")[0])
            elif spec["type"] == "tags" and spec["key"] != "category":
                out.setdefault(spec["key"], "tags")
    out["stock"] = "items"  # loadout entries inside a shop
    return out


REFS = _refs()
# Objects whose keys (not values) are ids.
KEY_REFS = {"quotas": "templates", "relations": "factions", "faction_defaults": "factions",
            "buys": "items"}  # buys may also name a category, which simply never matches an item
# The same field name meaning something else in a manifest.
FILE_REFS = {"manifest": {"requires": "packs", "items": None, "jobs": None, "maps": None,
                          "dialogue": None, "loot": None, "factions": None}}
# Which collection the entries of each section's groups define.
DEFINES = {
    "items": {"items": "items"},
    "jobs": {"jobs": "jobs"},
    "factions": {"factions": "factions"},
    "entities": {"templates": "templates", "roles": "roles", "name_generators": "name_generators"},
    "loot": {"tables": "loot"},
    "dialogue": {"dialogues": "dialogues"},
    "maps": {"locations": "locations"},
}
if _comms is not None:
    DEFINES["comms"] = {"notes": "notes"}


def bundle() -> dict:
    """Everything the page needs, as one JSON-ready object."""
    return {
        "kinds": KINDS,
        "collections": COLLECTIONS,
        "newEntry": NEW_ENTRY,
        "refs": REFS,
        "keyRefs": KEY_REFS,
        "fileRefs": FILE_REFS,
        "defines": DEFINES,
        "colors": COLOR_HEX,
        "rumorKinds": {k: {"help": v[0], "placeholders": v[1]} for k, v in RUMOR_KINDS.items()},
        "jobKinds": JOB_KIND_HELP,
        "actions": ACTION_HELP,
        "effects": EFFECT_HELP,
        "weightContexts": list(WEIGHT_CONTEXTS),
        "comms": _comms_bundle(),
    }


def _comms_bundle() -> dict | None:
    """What the Radio page needs, or None when the engine has no radio."""
    if _comms is None:
        return None
    return {
        "chatter": {k: {"help": CHATTER_HELP.get(k, ("", []))[0],
                        "placeholders": CHATTER_COMMON + CHATTER_HELP.get(k, ("", []))[1]} for k in _comms.CHATTER_KINDS},
        "traces": {k: {"help": TRACE_HELP.get(k, ("", []))[0], "placeholders": TRACE_HELP.get(k, ("", []))[1]}
                   for k in _comms.TRACE_KINDS},
        "noteSources": NOTE_SOURCE_HELP,
    }
