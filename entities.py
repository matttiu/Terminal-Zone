from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
import random
from world import Location, ZoneMap
from items import Item
try:
    from items import Weapon
except Exception:
    Weapon = None
try:
    from items import Medkit, Vodka, Bullet
except Exception:
    Medkit = None
    Vodka = None
    Bullet = None
import uuid
from enum import IntEnum


class Action(IntEnum):
    MOVE_SHELTER = 1
    MOVE_TOWARDS_SHELTER = 2
    MOVE_RANDOM = 3
    SCAVENGE = 4
    IDLE = 5


def generate_stalker_name() -> str:
    """Generate a Slavic-flavored stalker name by combining first names and nicknames."""
    first = [
        "Ivan", "Boris", "Dmitri", "Sergei", "Mikhail", "Alexei", "Viktor",
        "Yuri", "Nikolai", "Kirill"
    ]
    nick = ["Fox", "Shade", "Hawk", "Wolf", "Rook", "Patch", "Sable"]
    return f"{random.choice(first)} '{random.choice(nick)}'"


class Inventory:
    """Simple inventory holding Item objects and enforcing a weight limit."""

    def __init__(self, weight_limit: float = 30.0):
        self.items: List[Item] = []
        self.weight_limit = weight_limit

    @property
    def total_weight(self) -> float:
        return sum(i.weight for i in self.items)

    def add(self, item: Item) -> bool:
        if self.total_weight + item.weight > self.weight_limit:
            return False
        self.items.append(item)
        return True

    def remove(self, item: Item) -> bool:
        if item in self.items:
            self.items.remove(item)
            return True
        return False

    def list_names(self) -> List[str]:
        return [i.name for i in self.items]

    def get_item_by_name(self, name: str):
        """Return the first item matching `name` (case-insensitive), or None."""
        lname = name.lower()
        for it in self.items:
            if it.name.lower() == lname:
                return it
        return None


@dataclass
class Entity:
    """Base class for living entities (player, NPCs, mutants).

    Attributes:
        name: Display name.
        health: Hit points.
        rads: Accumulated radiation.
        location: Reference to a `Location` node.
        inventory: Simple list of item identifiers.
        faction: String label to group entities.
    """

    name: str
    health: int = 100
    rads: float = 0.0
    location: Optional[Location] = None
    inventory: Inventory = field(default_factory=lambda: Inventory(30.0))
    faction: str = "neutral"
    weight_limit: float = 30.0
    dialogue: List[str] = field(default_factory=list)
    money: int = 0

    def move(self, target_name: Optional[str] = None) -> bool:
        """Move to a neighboring location.

        If `target_name` is provided, attempt to move to that named neighbor.
        If omitted, pick a random neighbor. Returns True if moved.
        """
        if not self.location:
            raise ValueError("Entity has no current location set")

        if target_name:
            neighbor = self.location.neighbors.get(target_name)
            if neighbor:
                self.location = neighbor
                return True
            return False

        neighbors = self.location.get_neighbors()
        if not neighbors:
            return False
        self.location = random.choice(neighbors)
        return True

    def talk(self) -> str:
        """Return a random dialogue line if available."""
        if not self.dialogue:
            return "..."
        return random.choice(self.dialogue)

    def matches_name(self, query: str) -> bool:
        """Return True if `query` fuzzily matches the entity's name.

        This performs a case-insensitive containment check so partial names
        like 'Boris' will match "Boris 'Fox'".
        """
        if not query:
            return False
        return query.lower() in self.name.lower()


class Player(Entity):
    """Player-specific logic can be extended here."""

    def move_to(self, target_name: str, zone_map: ZoneMap) -> bool:
        """Attempt to move to `target_name` if adjacent to current location.

        Returns True on success, False otherwise.
        """
        if not self.location:
            raise ValueError("Player has no current location set")
        if target_name in self.location.neighbors:
            dest = zone_map.get_location(target_name)
            if dest:
                self.location = dest
                return True
        return False
    
class NPC(Entity):
    """NPC with a simple decision policy.

    decide_action(zone_map) inspects the local neighborhood (and optionally the full map)
    and performs an immediate move when appropriate. It returns a short action string
    describing what it did (useful for logging).
    """

    uid: str = field(default_factory=lambda: str(uuid.uuid4()))
    is_stationary: bool = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # unique id for engine bookkeeping
        self.uid = getattr(self, 'uid', str(uuid.uuid4()))
        self.is_stationary = getattr(self, 'is_stationary', False)
        # whether this NPC will actively attack the player on sight
        self.is_hostile_to_player = False
        # Small chance to spawn with a basic consumable so looting feels rewarding
        try:
            if random.random() < 0.5:
                starter = random.choice([Medkit, Vodka, Bullet])
                if starter is not None:
                    # bullets require a count parameter
                    if starter is Bullet:
                        self.inventory.add(Bullet(6))
                    else:
                        self.inventory.add(starter())
        except Exception:
            pass

    def decide_action(self, zone_map: ZoneMap) -> Optional[Action]:
        # Death check
        if getattr(self, 'health', 0) <= 0:
            return Action.IDLE

        # Stationary NPCs (guards, traders) remain idle
        if getattr(self, 'is_stationary', False):
            return Action.IDLE

        # Ensure we have a location
        if not self.location:
            return None

        # Emergency: wounded NPCs strongly prefer moving toward shelter
        if self.health < 50:
            if random.random() < 0.8:
                # immediate move into adjacent shelter if present
                for neighbor in self.location.get_neighbors():
                    if getattr(neighbor, 'is_shelter', False):
                        self.location = neighbor
                        return Action.MOVE_SHELTER
                # otherwise attempt to path toward the nearest shelter
                for name, loc in zone_map.locations.items():
                    if getattr(loc, 'is_shelter', False):
                        path = zone_map.find_path(self.location.name, name)
                        if path and len(path) > 1:
                            next_step_name = path[1]
                            dest = zone_map.get_location(next_step_name)
                            if dest:
                                self.location = dest
                                return Action.MOVE_TOWARDS_SHELTER
        # Location-based weighted behavior
        in_shelter = getattr(self.location, 'is_shelter', False)
        roll = random.random()
        if in_shelter:
            # Shelter weights: Scavenge 70%, Idle 20%, Move 10%
            if roll < 0.7:
                return Action.SCAVENGE
            elif roll < 0.9:
                return Action.IDLE
            else:
                moved = self.move()
                return Action.MOVE_RANDOM if moved else Action.IDLE
        else:
            # Wild weights: Scavenge 60%, Idle 25%, Move 15%
            if roll < 0.6:
                return Action.SCAVENGE
            elif roll < 0.85:
                return Action.IDLE
            else:
                moved = self.move()
                return Action.MOVE_RANDOM if moved else Action.IDLE

    def fire_at_player(self, player: Entity) -> int:
        """Return damage dealt to `player` based on equipped weapon or default."""
        dmg = 10
        if Weapon is not None:
            for it in getattr(self, 'inventory', Inventory()).items:
                try:
                    if isinstance(it, Weapon):
                        dmg = getattr(it, 'damage', dmg)
                        break
                except Exception:
                    pass
        # apply damage directly here is avoided; caller should apply and log
        return dmg
    
class Corpse:
    """" A simple class to represent a corpse left behind by a dead entity. 
    This can be used for scavenging and looting mechanics. """
    def __init__(self, name: str, items: List[Item]):
        self.name = f"Corpse of {name}"
        self.items = items


__all__ = ["Entity", "Player", "NPC", "Action", "generate_stalker_name"]
