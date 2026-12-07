"""Actors: the player, NPCs, their inventories, and what they leave behind.

Actors hold no behaviour rules. An NPC knows which :class:`Role` governs it and
carries the mutable state that role needs (goal, timers, target); the decisions
themselves live in :mod:`engine.sim.ai`.
"""
from __future__ import annotations

import itertools
from typing import Iterable, Iterator

from ..model.items import Item, ItemDef
from ..model.roles import Role
from ..model.templates import EntityTemplate
from ..model.world import Location

_ids = itertools.count(1)

# An engine-level safety clamp, not a balance value: however much armour a pack
# stacks on someone, damage still gets through. Content cannot make an actor
# invulnerable and deadlock a fight.
MAX_DAMAGE_REDUCTION = 0.9


class Inventory:
    """A weight-limited bag that merges stackable items automatically.

    ``overload`` lets the bag take more than ``capacity`` (as a fraction of it):
    the player can stagger on under too much, at a price the game charges.
    """

    overload = 0.0  # class default, so bags from older saves have it too

    def __init__(self, capacity: float = 30.0) -> None:
        self.capacity = float(capacity)
        self.items: list[Item] = []

    # --- capacity ---
    @property
    def total_weight(self) -> float:
        return sum(item.weight for item in self.items)

    @property
    def free_capacity(self) -> float:
        return max(0.0, self.capacity - self.total_weight)

    @property
    def load_ratio(self) -> float:
        return self.total_weight / self.capacity if self.capacity > 0 else 1.0

    @property
    def limit(self) -> float:
        """The most this bag can hold at all, overloaded."""
        return self.capacity * (1.0 + max(0.0, self.overload))

    @property
    def overloaded(self) -> bool:
        return self.total_weight > self.capacity + 1e-9

    def can_fit(self, item: Item) -> bool:
        return self.total_weight + item.weight <= self.limit + 1e-9

    # --- mutation ---
    def add(self, item: Item) -> bool:
        """Add a stack, merging into an existing one where possible."""
        if not self.can_fit(item):
            return False
        if item.definition.stackable:
            for existing in self.items:
                if existing.merge(item):
                    return True
        self.items.append(item)
        return True

    def remove(self, item: Item) -> bool:
        if item in self.items:
            self.items.remove(item)
            return True
        return False

    def take_all(self) -> list[Item]:
        emptied, self.items = self.items, []
        return emptied

    # --- lookup ---
    def __iter__(self) -> Iterator[Item]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def find(self, item_id: str) -> Item | None:
        item_id = item_id.lower()
        for item in self.items:
            if item.id == item_id:
                return item
        return None

    def search(self, query: str) -> Item | None:
        """Find by id or by (partial, case-insensitive) display name."""
        query = query.strip().lower()
        if not query:
            return None
        exact = self.find(query)
        if exact is not None:
            return exact
        for item in self.items:
            if item.name.lower() == query:
                return item
        for item in self.items:
            if query in item.name.lower() or query in item.id:
                return item
        return None

    def of_category(self, category: str) -> list[Item]:
        return [item for item in self.items if item.definition.category == category]

    def weapons(self) -> list[Item]:
        return [item for item in self.items if item.definition.is_weapon]

    def armor(self) -> list[Item]:
        return [item for item in self.items if item.definition.is_armor]

    def count_of(self, item_id: str) -> int:
        item_id = item_id.lower()
        return sum(item.count for item in self.items if item.id == item_id)

    def consume(self, item_id: str, amount: int = 1) -> int:
        """Remove up to ``amount`` units of an item; returns how many were taken."""
        item_id = item_id.lower()
        taken = 0
        for item in list(self.items):
            if item.id != item_id:
                continue
            available = min(item.count, amount - taken)
            item.count -= available
            taken += available
            if item.count <= 0:
                self.items.remove(item)
            if taken >= amount:
                break
        return taken

    def labels(self) -> list[str]:
        return [item.label() for item in self.items]


class Corpse:
    """What is left at a node when an actor dies, and what can be looted from it."""

    __slots__ = ("name", "faction", "items", "turn", "money")

    def __init__(
        self, name: str, faction: str | None, items: Iterable[Item], turn: int, money: int = 0
    ) -> None:
        self.name = name
        self.faction = faction
        self.items: list[Item] = list(items)
        self.turn = turn
        # Cash in their pockets; corpses from older saves have none.
        self.money = max(0, int(money))

    @property
    def label(self) -> str:
        return f"Corpse of {self.name}"

    @property
    def cash(self) -> int:
        return getattr(self, "money", 0)

    @property
    def is_empty(self) -> bool:
        return not self.items and not self.cash

    def __repr__(self) -> str:
        return f"<Corpse {self.name} ({len(self.items)} items)>"


class Actor:
    """Anything alive that occupies a node and can be shot."""

    def __init__(
        self,
        name: str,
        faction: str,
        location: Location | None = None,
        health: int = 100,
        max_health: int = 100,
        money: int = 0,
        carry_capacity: float = 30.0,
    ) -> None:
        self.uid = next(_ids)
        self.name = name
        self.faction = faction
        self.location = location
        self.health = health
        self.max_health = max_health
        self.rads = 0.0
        self.money = money
        self.inventory = Inventory(carry_capacity)
        self.equipped_weapon: Item | None = None
        # Armour actually being worn, one piece per slot.
        self.worn: dict[str, Item] = {}
        # Needs climb toward 100; bleeding is HP lost per turn until it clots.
        self.hunger = 0.0
        self.fatigue = 0.0
        self.bleeding = 0
        # Artifacts on the belt (players only, in practice).
        self.belt: list[Item] = []
        # Combat stances that last until the actor moves or fires.
        self.in_cover = False
        self.aiming = False

    # --- position ---
    @property
    def map_id(self) -> str | None:
        return self.location.map_id if self.location else None

    @property
    def location_id(self) -> str | None:
        return self.location.id if self.location else None

    @property
    def alive(self) -> bool:
        return self.health > 0

    def is_at(self, other: "Actor") -> bool:
        """True when both actors stand on the same node of the same map."""
        return (
            self.location is not None
            and other.location is not None
            and self.location is other.location
        )

    # --- gear ---
    def equip_best_weapon(self) -> Item | None:
        """Hold the highest-damage weapon that still has rounds in it."""
        loaded = [w for w in self.inventory.weapons() if w.loaded > 0]
        pool = loaded or self.inventory.weapons()
        if not pool:
            self.equipped_weapon = None
            return None
        self.equipped_weapon = max(pool, key=lambda w: w.definition.weapon.damage)
        return self.equipped_weapon

    def ensure_weapon(self) -> Item | None:
        """Return the held weapon, re-picking one if it is gone or empty."""
        weapon = self.equipped_weapon
        if weapon is None or weapon not in self.inventory.items or weapon.loaded <= 0:
            return self.equip_best_weapon()
        return weapon

    # --- armour ---
    def worn_items(self) -> list[Item]:
        """Worn pieces still in the bag; selling or dropping one takes it off."""
        for slot, item in list(self.worn.items()):
            if item not in self.inventory.items:
                del self.worn[slot]
        return list(self.worn.values())

    def wear(self, item: Item) -> Item | None:
        """Put on a piece of armour, returning whatever it replaced."""
        spec = item.definition.armor
        if spec is None:
            return None
        previous = self.worn.get(spec.slot)
        self.worn[spec.slot] = item
        return previous if previous is not item else None

    def wear_best_armor(self) -> list[Item]:
        """Wear the best piece carried for every slot."""
        best: dict[str, Item] = {}
        for item in self.inventory.armor():
            spec = item.definition.armor
            current = best.get(spec.slot)
            if current is None or spec.rating > current.definition.armor.rating:
                best[spec.slot] = item
        self.worn = best
        return list(best.values())

    def belt_items(self) -> list[Item]:
        """Belted artifacts still carried."""
        self.belt = [item for item in self.belt if item in self.inventory.items]
        return list(self.belt)

    def _layers(self, attribute: str) -> list[float]:
        values = [getattr(item.definition.armor, attribute) for item in self.worn_items()]
        values += [getattr(item.definition.passive, attribute) for item in self.belt_items()]
        return values

    @property
    def rad_protection(self) -> float:
        """Combined protection of everything worn, as a 0..1 fraction.

        Layers multiply rather than add: a 50% mask over a 10% jacket lets
        45% of the dose through, never a negative amount. An artifact with a
        negative value makes things worse, but never below zero protection.
        """
        through = 1.0
        for value in self._layers("rad_protection"):
            through *= 1.0 - max(-1.0, min(1.0, value))
        return max(0.0, 1.0 - through)

    @property
    def damage_reduction(self) -> float:
        through = 1.0
        for value in self._layers("damage_reduction"):
            through *= 1.0 - max(-1.0, min(1.0, value))
        return max(0.0, min(MAX_DAMAGE_REDUCTION, 1.0 - through))

    def refresh_capacity(self, base: float) -> None:
        """Recompute carry capacity from the base plus belted artifacts."""
        bonus = sum(item.definition.passive.carry for item in self.belt_items())
        self.inventory.capacity = max(1.0, base + bonus)

    # --- state ---
    def take_damage(self, amount: int) -> int:
        """Apply damage after armor, returning the amount actually dealt."""
        dealt = max(0, int(round(amount * (1.0 - self.damage_reduction))))
        self.health -= dealt
        return dealt

    def heal_to_max(self) -> None:
        self.health = self.max_health

    def make_corpse(self, turn: int, extra: Iterable[Item] = (), money: int = 0) -> Corpse:
        self.worn = {}
        self.equipped_weapon = None
        return Corpse(self.name, self.faction, self.inventory.take_all() + list(extra), turn, money)

    @property
    def display_name(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name} ({self.faction})>"


class Npc(Actor):
    """A simulated inhabitant, driven by its role's behaviour data."""

    def __init__(
        self,
        template: EntityTemplate,
        role: Role,
        name: str,
        location: Location,
        content,
    ) -> None:
        super().__init__(
            name=name,
            faction=template.faction,
            location=location,
            health=template.health,
            max_health=template.health,
            money=template.money,
            carry_capacity=template.carry_capacity,
        )
        self.template = template
        self.role = role
        self.dialogue_id = template.dialogue
        self.natural_damage = template.natural_weapon_damage

        # Where this NPC belongs; set by the spawner once the map is known.
        self.home_id: str | None = None

        # Goal state, all driven by the role's goal definitions.
        self.goal: str | None = None
        self.goal_target: str | None = None
        self.goal_ticks = 0
        self.patrol_index = 0

        # Combat and survival timers.
        self.target: Actor | None = None
        self.retreat_ticks = 0
        self.hostile_to_player = role.hostile_to_player_on_sight
        self.pacified = False
        # The tick on which this NPC first noticed the player; see first contact.
        self.spotted_turn = -1

        # Trader state; only meaningful when the template defines a trade profile.
        self.stock: list[Item] = []
        self.restock_timer = template.trade.restock_turns if template.trade else 0

    @property
    def is_trader(self) -> bool:
        return self.template.trade is not None

    @property
    def type_name(self) -> str:
        """What to call this kind of thing: 'Blind Dog' rather than a role id."""
        return self.template.display_type or self.role.id.title()

    @property
    def display_name(self) -> str:
        if self.template.display_type:
            return f"{self.name} ({self.template.display_type})"
        return self.name

    def matches(self, query: str) -> bool:
        """Loose name matching for player commands, ignoring quotes and case."""
        query = query.strip().lower().replace("'", "")
        if not query:
            return False
        name = self.name.lower().replace("'", "")
        return query == name or query in name or name.startswith(query)

    def clear_goal(self) -> None:
        self.goal = None
        self.goal_target = None
        self.goal_ticks = 0

    def set_goal(self, goal_id: str, target_id: str | None, ticks: int) -> None:
        self.goal = goal_id
        self.goal_target = target_id
        self.goal_ticks = max(0, ticks)


class Player(Actor):
    """The one actor the simulation does not decide for."""

    def __init__(
        self,
        name: str,
        faction: str,
        location: Location,
        health: int,
        money: int,
        carry_capacity: float,
    ) -> None:
        super().__init__(
            name=name,
            faction=faction,
            location=location,
            health=health,
            max_health=health,
            money=money,
            carry_capacity=carry_capacity,
        )
        # Nodes searched this visit, so a node cannot be farmed indefinitely.
        self.scavenge_attempts: dict[str, int] = {}
        # Rising chance of a find after repeated failures; reset on success.
        self.scavenge_luck = 0.0
        # Restricted nodes whose owners have been paid off, as (map_id, location_id).
        self.passage: set[tuple[str, str]] = set()
        self.kills = 0
        self.turns_survived = 0
        # Nodes stood on, as (map_id, location_id); drives the map's fog of war.
        self.visited: set[tuple[str, str]] = set()
        # Nodes whose anomalies a thrown bolt has revealed.
        self.probed: set[tuple[str, str]] = set()
        self.base_capacity = float(carry_capacity)
        # Standing earned by deeds; ranks are thresholds of it.
        self.renown = 0
        # Item ids the player has marked as junk: 'loot' leaves them, 'sell junk' sells them.
        self.junk: set[str] = set()
        self.visit(location)

    @property
    def junk_ids(self) -> set[str]:
        """Junk marks; players from older saves start with none."""
        return self.__dict__.setdefault("junk", set())

    def visit(self, location: Location | None) -> None:
        if location is not None:
            self.visited.add((location.map_id, location.id))

    def has_visited(self, location: Location) -> bool:
        return (location.map_id, location.id) in self.visited

    def visited_in(self, map_id: str) -> set[str]:
        return {node for zone, node in self.visited if zone == map_id}

    def has_probed(self, location: Location) -> bool:
        return (location.map_id, location.id) in self.probed

    def has_passage(self, location: Location) -> bool:
        return (location.map_id, location.id) in self.passage

    def grant_passage(self, location: Location) -> None:
        self.passage.add((location.map_id, location.id))
