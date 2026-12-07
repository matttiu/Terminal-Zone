"""The loaded world of content, and the lookups the engine performs against it.

:class:`Content` is the only thing the simulation is handed. Everything it can
ever know about the Zone — factions, items, maps, dialogue, tuning — comes from
here, which is what keeps the engine free of Zone-specific knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..errors import ContentError, ContentNotFound
from ..model.balance import Balance
from ..model.comms import EMPTY as NO_COMMS, CommsContent
from ..model.dialogue import DialogueRegistry
from ..model.factions import FactionRegistry
from ..model.items import Item, ItemDef
from ..model.jobs import JobTemplate
from ..model.loot import LootRegistry
from ..model.roles import Role
from ..model.templates import EntityTemplate, LoadoutEntry, NameGenerator
from ..model.world import Location, ZoneMap


@dataclass(frozen=True)
class StartConfig:
    """Where and how a new game begins, straight from the manifest."""

    name: str
    faction: str
    map_id: str
    location_id: str
    health: int
    money: int
    carry_capacity: float
    loadout: tuple[LoadoutEntry, ...]


@dataclass
class Content:
    """Everything one or more content packs contributed, cross-checked."""

    packs: tuple[str, ...]
    balance: Balance
    factions: FactionRegistry
    items: Mapping[str, ItemDef]
    loot: LootRegistry
    roles: Mapping[str, Role]
    templates: Mapping[str, EntityTemplate]
    name_generators: Mapping[str, NameGenerator]
    dialogue: DialogueRegistry
    maps: Mapping[str, ZoneMap]
    start: StartConfig
    source: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)
    jobs: Mapping[str, JobTemplate] = field(default_factory=dict)
    name: str = ""
    description: str = ""
    # PDA chatter, place signs and notes (comms.json); empty keeps them quiet.
    comms: CommsContent = NO_COMMS

    # --- items ---
    def item_def(self, item_id: str) -> ItemDef:
        definition = self.items.get(item_id.lower())
        if definition is None:
            raise ContentNotFound(f"unknown item '{item_id}'", self.source)
        return definition

    def make_item(self, item_id: str, count: int = 1) -> Item:
        """Instantiate one stack of an item by id."""
        definition = self.item_def(item_id)
        return Item(definition, count if definition.stackable else 1)

    def roll_loadout(self, entries, rng) -> list[Item]:
        """Turn loadout entries into concrete stacks, honouring chance and count."""
        made: list[Item] = []
        for entry in entries:
            if entry.chance < 1.0 and not rng.chance(entry.chance):
                continue
            quantity = rng.randint(*entry.count)
            if quantity <= 0:
                continue
            definition = self.item_def(entry.item)
            if definition.stackable:
                made.append(Item(definition, quantity))
            else:
                made.extend(Item(definition) for _ in range(quantity))
        return made

    def roll_loot(self, table_id: str | None, rng) -> Item | None:
        """Draw one item from a loot table, or None when the table rolls empty."""
        table = self.loot.get(table_id or self.balance.world.default_loot_table)
        if table is None:
            return None
        entry = table.roll(rng)
        if entry is None:
            return None
        return self.make_item(entry.item, rng.randint(*entry.count))

    # --- entities ---
    def is_person(self, faction_id: str | None) -> bool:
        """Whether a faction talks: has dialogue, and not the wordless kind.

        Everything that reads people apart from wildlife (gossip, the radio,
        pocket money on a body) asks this, so content decides it once.
        """
        if not faction_id:
            return False
        dialogue = self.dialogue.for_faction(faction_id)
        return dialogue is not None and not dialogue.non_verbal

    def template(self, template_id: str) -> EntityTemplate:
        template = self.templates.get(template_id.lower())
        if template is None:
            raise ContentNotFound(f"unknown entity template '{template_id}'", self.source)
        return template

    def role(self, role_id: str) -> Role:
        role = self.roles.get(role_id.lower())
        if role is None:
            raise ContentNotFound(f"unknown role '{role_id}'", self.source)
        return role

    def generate_name(self, template: EntityTemplate, rng) -> str:
        """A fixed name if the template has one, otherwise a generated one."""
        if template.name:
            return template.name
        generator = self.name_generators.get((template.name_generator or "").lower())
        if generator is None:
            raise ContentNotFound(
                f"template '{template.id}' uses name generator "
                f"'{template.name_generator}', which is not defined",
                self.source,
            )
        return generator.generate(rng)

    # --- maps ---
    def zone(self, map_id: str) -> ZoneMap:
        zone = self.maps.get(map_id.lower())
        if zone is None:
            raise ContentNotFound(f"unknown map '{map_id}'", self.source)
        return zone

    def resolve_transition(self, location: Location) -> Location | None:
        """The node a gateway leads to, on the other side.

        Falls back to the destination map's own gateway back, then to any node,
        so a half-finished map still works instead of stranding the player.
        """
        if location.transition is None:
            return None
        destination = self.zone(location.transition.map_id)
        if location.transition.entry:
            entry = destination.get(location.transition.entry)
            if entry is not None:
                return entry
        for gateway in destination.gateways():
            if gateway.transition and gateway.transition.map_id == location.map_id:
                return gateway
        return next(iter(destination.locations.values()), None)

    def route(self, start: Location, goal: Location) -> list[Location] | None:
        """The shortest walk from one place to another, across borders.

        Uses the same moves the player has: links to neighbours, and a
        gateway's crossing to the other map. Returns every place on the way,
        start and goal included, or None if the goal can't be reached.
        """
        from collections import deque

        def key(location: Location) -> tuple[str, str]:
            return (location.map_id, location.id)

        if key(start) == key(goal):
            return [start]
        came_from: dict[tuple[str, str], Location | None] = {key(start): None}
        queue = deque([start])
        while queue:
            here = queue.popleft()
            steps = list(here.neighbor_list())
            if here.is_gateway:
                across = self.resolve_transition(here)
                if across is not None:
                    steps.append(across)
            for step in steps:
                if key(step) in came_from:
                    continue
                came_from[key(step)] = here
                if key(step) == key(goal):
                    path = [step]
                    while came_from[key(path[-1])] is not None:
                        path.append(came_from[key(path[-1])])
                    return path[::-1]
                queue.append(step)
        return None

    def describe(self) -> str:
        """A one-line summary used by the loader CLI and startup banner."""
        return (
            f"{' + '.join(self.packs)}: {len(self.maps)} maps, {len(self.items)} items, "
            f"{len(self.templates)} templates, {len(self.factions.all())} factions"
        )
