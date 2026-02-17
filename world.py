from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, TYPE_CHECKING
from collections import deque
import random
import items as items_module
from colorama import Fore, Style
from config import FACTION_HOSTILE

if TYPE_CHECKING:
    from entities import Corpse


# Centralized faction display registry
FACTION_DISPLAY = {
    'Loner':     {"label": "STALKER CAMP",    "color": Fore.GREEN},
    'Bandit':    {"label": "BANDIT CONTROLLED", "color": Fore.RED},
    'Military':  {"label": "MILITARY ZONE",   "color": Fore.YELLOW},
    'Duty':      {"label": "DUTY OUTPOST",    "color": Fore.RED},
    'Freedom':   {"label": "FREEDOM CAMP",    "color": Fore.GREEN},
    'Ecologist': {"label": "RESEARCH HUB",    "color": Fore.CYAN}
}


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
    is_restricted: bool = False
    owner: str = None
    transition_to: str = None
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

    def neighbor_names(self) -> List[str]:
        """Return neighbor names for map display and movement hints."""
        return list(self.neighbors.keys())

    def color_label(self, player_faction: str = 'Loner') -> str:
        """Return a colored label based on owner and radiation using SoC-style tags.

        Labels:
        - owner == 'Bandit' -> RED: {name} [BANDIT CONTROLLED]
        - owner == 'Military' -> YELLOW: {name} [MILITARY ZONE]
        - owner == 'Loner' or None -> GREEN: {name} [STALKER CAMP]
        - radiation > 0.1 -> RED override with [RADS]
        """
        try:
            owner = getattr(self, 'owner', None)
            rad = getattr(self, 'radiation', 0.0)
            if rad > 0.1:
                return Fore.RED + f"{self.name} [RADS]" + Style.RESET_ALL

            if owner and owner in FACTION_DISPLAY:
                cfg = FACTION_DISPLAY[owner]
                color = cfg.get('color', Fore.WHITE)
                label = cfg.get('label', owner.upper())
                return color + f"{self.name} [{label}]" + Style.RESET_ALL

            # Unknown owner or neutral
            return Style.DIM + Fore.WHITE + f"{self.name} [NEUTRAL]" + Style.RESET_ALL
        except Exception:
            return self.name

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
            return items_module.Medkit()
        elif choice < 0.8:
            return items_module.Vodka()
        else:
            return items_module.Artifact()


class ZoneMap:
    """Graph container for all Locations in a zone."""
    def __init__(self, name: str = None) -> None:
        self.locations: Dict[str, Location] = {}
        # optional human-readable name for map matching against MAP_QUOTAS
        self.name = name or 'Unknown'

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

    def get_path(self, start: str, goal: str) -> Optional[List[str]]:
        """Alias/explicit BFS for NPC navigation.

        Returns the list of node names from `start` to `goal`, or None.
        This is provided as a clearer API for NPC movement code.
        """
        return self.find_path(start, goal)

    def display_map(self, current_location_name: str, player_faction: str = 'Loner') -> None:
        """Display a concise relative map using BFS distances.

        Parameters:
        - current_location_name: anchor node name
        - player_faction: either a faction string or a Player object (we accept both)

        Sections shown: LOCAL, NEARBY (distance 1), DISTANT (distance 2).
        Nodes with `transition_to` are highlighted with a cyan [BORDER EXIT] tag.
        Hostile tags: Bandit-owned nodes show [Hostile]. Military-owned nodes
        show [Hostile] only if the player object indicates they've provoked
        military (via player.has_attacked membership) or player is not Military and
        the node owner is Military and provoked flag set.
        """
        try:
            loc = self.get_location(current_location_name)
            if not loc:
                print(Fore.YELLOW + "Syncing local map coordinates...")
                return
            cur = loc
            # allow player_faction to be a Player object
            player_obj = None
            player_fac = None
            try:
                if hasattr(player_faction, 'faction'):
                    player_obj = player_faction
                    player_fac = getattr(player_faction, 'faction', None)
                else:
                    player_fac = str(player_faction)
            except Exception:
                player_fac = str(player_faction)

            if not cur:
                print(Fore.BLUE + Style.BRIGHT + "LOCAL: Unknown" + Style.RESET_ALL)
                return

            # BFS to compute distances up to 2
            dist = {cur.name: 0}
            q = deque([cur.name])
            while q:
                node = q.popleft()
                if dist.get(node, 0) >= 2:
                    continue
                for neigh in self.locations.get(node).neighbors:
                    if neigh not in dist:
                        dist[neigh] = dist[node] + 1
                        q.append(neigh)

            # LOCAL
            print(Fore.BLUE + Style.BRIGHT + f"LOCAL: {cur.name}" + Style.RESET_ALL)
            try:
                print(Style.DIM + f"  Desc: {getattr(cur, 'description', '')}" + Style.RESET_ALL)
                print(Style.DIM + f"  Radiation: {getattr(cur, 'radiation', 0.0)} | Anomaly risk: {getattr(cur, 'anomaly_risk', 0.0)}" + Style.RESET_ALL)
                owner = getattr(cur, 'owner', None)
                print(Style.DIM + f"  Owner: {owner if owner else 'None'}" + Style.RESET_ALL)
            except Exception as e:
                print(f"DEBUG ERROR: [print-local-info] {e}")
            print('')

            # NEARBY (distance 1)
            nearby_out = []
            # Hostility logic: rely on systems.FACTION_HOSTILE when possible
            for name, loc in self.locations.items():
                if dist.get(name) == 1:
                    try:
                        label = loc.color_label(player_fac if player_fac else 'Loner')
                        hostile = ''
                        owner = getattr(loc, 'owner', None)

                        if owner and player_fac:
                            try:
                                if player_fac in FACTION_HOSTILE.get(owner, []):
                                    hostile = Fore.RED + ' [Hostile]' + Style.RESET_ALL
                                else:
                                    if owner == 'Military' and player_obj is not None:
                                        attacked = getattr(player_obj, 'has_attacked', set())
                                        if 'Military' in attacked and player_fac != 'Military':
                                            hostile = Fore.RED + ' [Hostile]' + Style.RESET_ALL
                            except Exception as e:
                                print(f"DEBUG ERROR: [hostility-check] {e}")

                        border = ''
                        if getattr(loc, 'transition_to', None):
                            border = Fore.CYAN + ' [BORDER EXIT]' + Style.RESET_ALL
                        nearby_out.append(f"{label}{hostile}{border}")
                    except Exception as e:
                        print(f"DEBUG ERROR: [nearby-listing] {e}")
                        nearby_out.append(name)
            print(Style.DIM + "NEARBY:" + Style.RESET_ALL, ', '.join(nearby_out) if nearby_out else 'None')
            print('')

            # DISTANT (distance 2)
            distant_out = []
            for name, loc in self.locations.items():
                if dist.get(name) == 2:
                    try:
                        label = loc.color_label(player_fac if player_fac else 'Loner')
                        border = ''
                        if getattr(loc, 'transition_to', None):
                            border = Fore.CYAN + ' [BORDER EXIT]' + Style.RESET_ALL
                        distant_out.append(f"{label}{border}")
                    except Exception:
                        distant_out.append(name)
            print(Style.DIM + "DISTANT:" + Style.RESET_ALL, ', '.join(distant_out) if distant_out else 'None')
        except Exception:
            print("Unable to display map.")


def register_map(zone_map: ZoneMap) -> None:
    try:
        from config import MAP_REGISTRY
        if zone_map and getattr(zone_map, 'name', None):
            # Validate graph connectivity: ensure neighbor links are bi-directional.
            try:
                for name, loc in list(zone_map.locations.items()):
                    try:
                        neighs = getattr(loc, 'neighbors', {}) or {}
                        # neighs may be dict of name->Location or name->str
                        if isinstance(neighs, dict):
                            for nname, val in list(neighs.items()):
                                # ensure the neighbor exists in the map
                                if nname not in zone_map.locations:
                                    # attempt to resolve if val is a Location with a name
                                    try:
                                        if hasattr(val, 'name') and getattr(val, 'name', None) in zone_map.locations:
                                            nname = getattr(val, 'name')
                                        else:
                                            continue
                                    except Exception:
                                        continue
                                other = zone_map.locations.get(nname)
                                if other is None:
                                    continue
                                # if reverse link missing, add it
                                try:
                                    if name not in getattr(other, 'neighbors', {}):
                                        other.neighbors[name] = loc
                                except Exception:
                                    try:
                                        other.neighbors = getattr(other, 'neighbors', {})
                                        other.neighbors[name] = loc
                                    except Exception:
                                        pass
                        else:
                            # defensive: use get_neighbors and ensure reverse exists
                            try:
                                for v in loc.get_neighbors():
                                    nname = getattr(v, 'name', None) if not isinstance(v, str) else v
                                    if not nname or nname not in zone_map.locations:
                                        continue
                                    other = zone_map.locations.get(nname)
                                    if other and name not in getattr(other, 'neighbors', {}):
                                        other.neighbors[name] = loc
                            except Exception:
                                pass
                    except Exception:
                        continue
            except Exception:
                pass
            MAP_REGISTRY[getattr(zone_map, 'name').lower()] = zone_map
    except Exception as e:
        print(f"DEBUG ERROR: [register_map] {e}")


__all__ = ["Location", "ZoneMap"]
