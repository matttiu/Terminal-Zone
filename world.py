from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, TYPE_CHECKING
from collections import deque
import random
from items import Medkit, Vodka, Artifact, Item

if TYPE_CHECKING:
    from entities import Corpse


@dataclass
class Location:
    """A node in the ZoneMap representing a spatial tile/area.

    Attributes:
        name: Unique name for the location.
        description: Flavor text.
        radiation: Ambient radiation level (damage per turn or arbitrary units).
        anomaly_risk: Probability (0.0-1.0) of triggering an anomaly event.
        is_shelter: If True, reduces or negates emission/radiation effects.
        neighbors: Mapping of neighbor name -> Location instance.
        corpses: List of corpses present at this location.
    """

    name: str
    description: str = ""
    radiation: float = 0.0
    anomaly_risk: float = 0.0
    is_shelter: bool = False
    owner: str = None
    neighbors: Dict[str, "Location"] = field(default_factory=dict)
    corpses: List["Corpse"] = field(default_factory=list)
    
    def connect(self, other: "Location", bidirectional: bool = True) -> None:
        """Connect this location to another location.

        Connections are stored as neighbor name -> Location.
        """
        self.neighbors[other.name] = other
        if bidirectional:
            other.neighbors[self.name] = self

    def get_neighbors(self) -> List["Location"]:
        return list(self.neighbors.values())

    def scavenge(self, for_npc: bool = False) -> Optional[Item]:
        """Attempt to scavenge this location. Returns an Item or None.

        If `for_npc` is True, NPCs get a slightly higher base chance to find something.
        """
        # Increase base find chance slightly for NPCs (pity boost)
        threshold = 0.25 if not for_npc else 0.35
        if random.random() > threshold:
            return None

        choice = random.random()
        if choice < 0.4:
            return Medkit()
        elif choice < 0.8:
            return Vodka()
        else:
            return Artifact()


class ZoneMap:
    """Graph container for all Locations in a zone."""

    def __init__(self) -> None:
        self.locations: Dict[str, Location] = {}

    def add_location(self, loc: Location) -> None:
        if loc.name in self.locations:
            raise KeyError(f"Location '{loc.name}' already exists on the map")
        self.locations[loc.name] = loc

    def connect(self, name_a: str, name_b: str, bidirectional: bool = True) -> None:
        a = self.locations.get(name_a)
        b = self.locations.get(name_b)
        if not a or not b:
            raise KeyError("Both locations must exist to create a connection")
        a.connect(b, bidirectional)

    def get_location(self, name: str) -> Optional[Location]:
        return self.locations.get(name)

    def neighbors(self, name: str) -> List[Location]:
        loc = self.get_location(name)
        return loc.get_neighbors() if loc else []

    def find_path(self, start: str, goal: str) -> Optional[List[str]]:
        """Simple BFS returning a list of location names from start to goal.

        Returns None if no path.
        """
        if start not in self.locations or goal not in self.locations:
            return None

        queue = deque([[start]])
        seen = {start}

        while queue:
            path = queue.popleft()
            current = path[-1]
            if current == goal:
                return path
            for neigh in self.locations[current].neighbors:
                if neigh not in seen:
                    seen.add(neigh)
                    new_path = list(path)
                    new_path.append(neigh)
                    queue.append(new_path)
        return None


__all__ = ["Location", "ZoneMap"]
