from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, TYPE_CHECKING
import random
from world import Location, ZoneMap
import items as items_module
if TYPE_CHECKING:
    # avoid circular import at runtime; used only for type hints
    from systems import SimulationEngine
    # import item classes for type checkers (Pylance) without incurring runtime import
    from items import Item, Weapon
import uuid
from enum import IntEnum

# Guarded logger: prefer tools.tz_logging when available
try:
    from tools import tz_logging as log
except Exception:
    class _FallbackLog:
        @staticmethod
        def debug(msg, *args, **kwargs):
            pass
        
        @staticmethod
        def info(msg):
            print(f"[INFO] {msg}")
        
        @staticmethod
        def warning(msg):
            print(f"[WARN] {msg}")
        
        @staticmethod
        def error(msg):
            print(f"[ERROR] {msg}")
        
        @staticmethod
        def log_exception(msg, e=None):
            try:
                import traceback
                if e:
                    print(f"[EXCEPTION] {msg}: {e}")
                else:
                    print(f"[EXCEPTION] {msg}")
                traceback.print_exc()
            except Exception:
                print(f"[EXCEPTION] {msg}")

    log = _FallbackLog()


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
    level_name: str = 'UNKNOWN'
    weight_limit: float = 30.0
    dialogue: List[str] = field(default_factory=list)
    money: int = 0

    @property
    def display_name(self) -> str:
        return f"{self.name} [{self.faction}]"

    def move(self, target_location: Location, engine: Optional['SimulationEngine'] = None) -> bool:
        """Move the entity to `target_location`.

        This signature accepts a `Location` object as the canonical target. For
        backward compatibility callers may pass a `ZoneMap` object; in that
        case the entity will perform its legacy random-neighbor behaviour using
        the provided map.
        """
        if target_location is None:
            return False

        # If a ZoneMap was passed, preserve legacy behaviour (choose a neighbor)
        try:
            if isinstance(target_location, ZoneMap):
                # pick a random neighbor of current location
                if not self.location:
                    raise ValueError("Entity has no current location set")
                neighs = self.location.get_neighbors()
                if not neighs:
                    return False
                self.location = random.choice(neighs)
                return True
        except Exception:
            # fall through to treating target_location as a Location
            pass

        # Otherwise expect a Location instance and move directly
        try:
            if not isinstance(target_location, Location):
                raise ValueError("target_location must be a Location")
            self.location = target_location
            return True
        except Exception:
            return False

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

    def __init__(self, *args, **kwargs):
        # Delegate dataclass initialization to Entity
        super().__init__(*args, **kwargs)
        # Track which factions the player has attacked (per-instance set)
        self.has_attacked = set()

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

    def __init__(self, name: str, level_name: str, faction: str, location: Optional[Location] = None, **kwargs):
        # Identity at birth: require level_name and faction and stamp NPC with map name
        super().__init__(name=name, location=location, faction=faction, level_name=level_name, **kwargs)
        # unique id for engine bookkeeping
        self.uid = getattr(self, 'uid', str(uuid.uuid4()))
        # Weapon currently held in hand (preferred for combat resolution)
        self.equipped_weapon = None
        self.is_stationary = getattr(self, 'is_stationary', False)
        # Role / state system
        self.role = kwargs.get('role', getattr(self, 'role', 'STALKER'))
        self.state = kwargs.get('state', getattr(self, 'state', 'IDLE'))
        self.home_node = kwargs.get('home_node', getattr(self, 'home_node', None))
        self.goal_node = kwargs.get('goal_node', getattr(self, 'goal_node', None))
        self.squad_id = kwargs.get('squad_id', getattr(self, 'squad_id', None))
        # guard helper
        self._returning_home = False
        # retreat timer for wounded NPCs (SOUL OF THE ZONE)
        self.retreat_timer = 0
        # whether this NPC will actively attack the player on sight
        self.is_hostile_to_player = False
        # preferred home shelter (can be set by EntityManager when spawning)
        self.home_shelter = None
        # retaliation / combat bookkeeping
        self.pending_target = None
        # kill count
        self.kills = 0
        # rest & goal-oriented planning
        self.rest_timer = 0
        self.current_goal = None
        self.goal_ticks = 0
        # patrol support: list of location names and index
        self.patrol_route = []
        self.patrol_index = 0
        self.is_patrolling = False
        # track last health for break-contact detection
        self.last_health = getattr(self, 'health', 100)
        # record hostile actions initiated by this NPC (store target faction names)
        self.hostile_actions = set()
        # Small chance to spawn with a basic consumable so looting feels rewarding
        if random.random() < 0.5:
            starter = random.choice([items_module.Medkit, items_module.Vodka, items_module.Bullet])
            if starter is not None:
                # bullets require a count parameter
                if starter is items_module.Bullet:
                    try:
                        self.inventory.add(items_module.Bullet(6))
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-starter-bullets] {e}")
                else:
                    try:
                        self.inventory.add(starter())
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-starter-item] {e}")

        # ensure these core identity fields are present and normalized
        try:
            self.level_name = (level_name or getattr(location, 'level_name', None) or getattr(location, 'map_name', None) or getattr(self, 'level_name', None) or 'unknown')
            if isinstance(self.level_name, str):
                self.level_name = self.level_name.lower()
        except Exception as e:
            log.log_exception("entities: failed to normalize level_name", e)
            self.level_name = (level_name or 'unknown').lower()
        try:
            self.faction = faction
        except Exception as e:
            log.log_exception("entities: failed to assign faction", e)

        # If spawned with a Location object, register this NPC on that Location's npc list (helps visibility)
        try:
            if getattr(self, 'location', None) and hasattr(self.location, 'npcs'):
                if self not in self.location.npcs:
                    self.location.npcs.append(self)
        except Exception as e:
            log.log_exception("entities: failed to register NPC on location.npcs", e)

    def equip(self, item) -> None:
        """Equip an item: set as `equipped_weapon` if it's a weapon and ensure it's in inventory."""
        try:
            # add to inventory if not present
            if item is None:
                return
            if item not in self.inventory.items:
                try:
                    self.inventory.add(item)
                except Exception:
                    # best-effort: append
                    try:
                        self.inventory.items.append(item)
                    except Exception:
                        pass
            # prefer to mark as equipped if it exposes weapon-like attrs
            if hasattr(item, 'damage'):
                self.equipped_weapon = item
        except Exception:
            pass

    def die(self) -> None:
        """Lightweight death cleanup executed on the entity instance.

        This removes the entity from its Location.npcs list when possible.
        The engine is responsible for creating corpses and further bookkeeping.
        """
        try:
            if getattr(self, 'location', None) and hasattr(self.location, 'npcs') and self in self.location.npcs:
                try:
                    self.location.npcs.remove(self)
                except Exception:
                    pass
        except Exception:
            pass

    def move(self, target_location: Location, engine: Optional['SimulationEngine'] = None) -> bool:
        """Robust NPC move implementation.

        Behavior:
        - Accepts either a `ZoneMap` (legacy) or `Location` as `target_location`.
        - Resolves neighbor entries that may be stored as strings using the
          provided `zone_map` or `engine.zone_map`.
        - If NPC has an active migration goal, it will path toward it.
        - If NPC is at a scavenge/patrol `current_goal` with `goal_ticks>0`,
          it performs a local action and only moves once ticks reach zero.
        - Stationary actors (traders or those with `is_stationary=True`) do
          not move.
        - Non-stationary stalkers attempt movement ~70% of the time.
        """
        # determine zone_map
        zone_map = None
        if isinstance(target_location, ZoneMap):
            zone_map = target_location
        else:
            zone_map = getattr(engine, 'zone_map', None) if engine is not None else None

        if not getattr(self, 'location', None):
            return False

        # helper to resolve neighbors into Location objects
        def _resolve_neighbors(loc):
            out = []
            try:
                raw = getattr(loc, 'neighbors', {})
            except Exception:
                raw = {}
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, str):
                        if zone_map:
                            r = zone_map.get_location(v)
                            if r:
                                out.append(r)
                    else:
                        out.append(v)
            else:
                try:
                    for v in loc.get_neighbors():
                        if isinstance(v, str):
                            if zone_map:
                                r = zone_map.get_location(v)
                                if r:
                                    out.append(r)
                        else:
                            out.append(v)
                except Exception:
                    pass
            return out

        role = getattr(self, 'role', 'STALKER')

        # Stationary actors (explicit flag) do not move
        if getattr(self, 'is_stationary', False):
            return False
        # Traders explicitly do not move
        if str(role).upper() == 'TRADER':
            return False

        # MIGRATION: if set, path one step toward target
        if getattr(self, 'current_goal', None) and isinstance(self.current_goal, dict) and self.current_goal.get('type') == 'migration':
            target = self.current_goal.get('target')
            if not target:
                return False
            if getattr(self.location, 'name', None) == target:
                self.current_goal = None
                self.goal_ticks = 0
                return False
            try:
                if zone_map:
                    path = zone_map.get_path(getattr(self.location, 'name', None), target)
                else:
                    path = None
            except Exception:
                path = None
            if path and len(path) > 1:
                next_step = path[1]
                dest = zone_map.get_location(next_step) if zone_map else None
                if dest:
                    self.location = dest
                    return True
            # fallback: try a neighbor
            neighs = _resolve_neighbors(self.location)
            if neighs:
                self.location = random.choice(neighs)
                return True
            return False

        # If we have a goal with ticks and are at the goal, perform local action
        if getattr(self, 'current_goal', None) and getattr(self, 'goal_ticks', 0) > 0:
            goal = self.current_goal
            if isinstance(goal, dict):
                gtype = goal.get('type')
                gtarget = goal.get('target')
            else:
                gtype = None
                gtarget = None
            if gtarget and getattr(self.location, 'name', None) == gtarget:
                # Local action: scavenge or idle
                try:
                    if gtype == 'scavenge' and engine is not None:
                        try:
                            engine.scavenge(self)
                        except Exception:
                            pass
                    # decrement tick
                    self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                except Exception:
                    # defensive: still decrement
                    try:
                        self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                    except Exception:
                        self.goal_ticks = 0
                # if ticks exhausted, force a move to a neighbor/hotspot
                if self.goal_ticks <= 0:
                    neighs = _resolve_neighbors(self.location)
                    if neighs:
                        self.location = random.choice(neighs)
                        return True
                    # teleport fallback
                    try:
                        hotspots = getattr(zone_map, 'hotspots', None) if zone_map else None
                        if hotspots:
                            dest = zone_map.get_location(random.choice(hotspots))
                            if dest:
                                self.location = dest
                                return True
                    except Exception:
                        pass
                return False

        # Guards: preserve simple home tether behaviour but still allow movement
        if str(role).upper() == 'GUARD':
            home = getattr(self, 'home_node', None)
            if home and getattr(self.location, 'name', None) == home:
                if random.random() < 0.9:
                    return False
            # otherwise attempt a neighbor move
            neighs = _resolve_neighbors(self.location)
            if neighs:
                self.location = random.choice(neighs)
                return True
            return False

        # General movement: 70% chance to try moving
        if random.random() > 0.7:
            return False
        neighs = _resolve_neighbors(self.location)
        if not neighs:
            # teleport to hotspot or random node to break deadlock
            try:
                if zone_map:
                    hotspots = getattr(zone_map, 'hotspots', None)
                    if hotspots:
                        cand = zone_map.get_location(random.choice(hotspots))
                        if cand:
                            self.location = cand
                            return True
                    # final fallback
                    if zone_map.locations:
                        self.location = random.choice(list(zone_map.locations.values()))
                        return True
            except Exception:
                return False
        # pick a neighbor and move
        self.location = random.choice(neighs)
        return True

    def decide_action(self, zone_map: ZoneMap, pda_feed=None) -> Optional[Action]:
        # Death check
        if getattr(self, 'health', 0) <= 0:
            return Action.IDLE

        # GUARD LOCK: If role == GUARD and not at home_node, ONLY action is MOVE_TOWARDS home
        role = getattr(self, 'role', 'STALKER')
        if role == 'GUARD' or role == 'Guard':
            home = getattr(self, 'home_node', None)
            if home and getattr(self.location, 'name', None) != home:
                # Must return to home_node
                path = zone_map.find_path(self.location.name, home)
                if path and len(path) > 1:
                    next_step = zone_map.get_location(path[1])
                    if next_step:
                        self.location = next_step
                        return Action.MOVE_TOWARDS_SHELTER
                return Action.IDLE
            # At home: stay idle (no scavenging for guards)
            return Action.IDLE

        # RETREAT MEMORY: If HP < 30, set retreat_timer = 3 and move to shelter
        if getattr(self, 'health', 0) < 30 and getattr(self, 'retreat_timer', 0) == 0:
            self.retreat_timer = 3
        
        # If retreat_timer active, move toward nearest shelter and cannot initiate combat
        if getattr(self, 'retreat_timer', 0) > 0:
            self.retreat_timer = max(0, self.retreat_timer - 1)
            # Find nearest shelter and move toward it
            best_shelter = None
            best_path = None
            for name, loc in zone_map.locations.items():
                if getattr(loc, 'is_shelter', False):
                    path = zone_map.find_path(self.location.name, name)
                    if path and len(path) > 1:
                        if best_path is None or len(path) < len(best_path):
                            best_path = path
                            best_shelter = name
            if best_path and len(best_path) > 1:
                next_step = zone_map.get_location(best_path[1])
                if next_step:
                    self.location = next_step
                    return Action.MOVE_TOWARDS_SHELTER
            return Action.IDLE

        # If resting inside home shelter, remain and decrement rest timer
        if getattr(self, 'rest_timer', 0) > 0:
            # Any NPC with rest_timer > 0 is forced to rest
            try:
                self.rest_timer = max(0, int(self.rest_timer) - 1)
            except Exception:
                self.rest_timer = 0
            return Action.IDLE

        # Stationary NPCs (traders) remain idle
        if getattr(self, 'is_stationary', False):
            return Action.IDLE

        # Ensure we have a location
        if not self.location:
            return None

        # MIGRATION PRIORITY: if we have a migration goal, move toward it and do not scavenge/idle
        try:
            if getattr(self, 'current_goal', None) and isinstance(self.current_goal, dict) and self.current_goal.get('type') == 'migration':
                target = self.current_goal.get('target')
                if not target:
                    # invalid goal: clear
                    self.current_goal = None
                    self.goal_ticks = 0
                    return Action.IDLE
                # If at target, clear goal
                if getattr(self.location, 'name', None) == target:
                    # Handshake: set `home_node` when a migrant reaches its destination
                    try:
                        self.home_node = target
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-handshake-home_node] {e}")
                    self.current_goal = None
                    self.goal_ticks = 0
                    return Action.IDLE
                # move one step toward the migration target
                path = zone_map.find_path(self.location.name, target)
                if path and len(path) > 1:
                    next_step = path[1]
                    dest = zone_map.get_location(next_step)
                    if dest:
                        self.location = dest
                        return Action.MOVE_TOWARDS_SHELTER
                # if no path, attempt a neighbor move to explore
                neighs = self.location.get_neighbors()
                if neighs:
                    self.location = random.choice(neighs)
                    return Action.MOVE_RANDOM
                return Action.IDLE
        except Exception as e:
            print(f"DEBUG ERROR: [entities-migration-priority] {e}")
            # on error, clear goal to avoid deadlock
            self.current_goal = None
            self.goal_ticks = 0

        # Emergency: wounded NPCs strongly prefer moving toward shelter
        if self.health < 50 or getattr(self, 'rads', 0.0) > 2.0:
            if random.random() < 0.9:
                # prefer returning to a faction-specific home shelter if set
                home = getattr(self, 'home_shelter', None)
                if home and getattr(home, 'name', None) != getattr(self.location, 'name', None):
                    path = zone_map.find_path(self.location.name, home.name)
                    if path and len(path) > 1:
                        next_step_name = path[1]
                        dest = zone_map.get_location(next_step_name)
                        if dest:
                            self.location = dest
                            return Action.MOVE_TOWARDS_SHELTER
                # immediate move into adjacent shelter if present
                for neighbor in self.location.get_neighbors():
                    if getattr(neighbor, 'is_shelter', False):
                        self.location = neighbor
                        return Action.MOVE_SHELTER
                # otherwise attempt to find any shelter in the map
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
        # Faction tethering: home_node proximity influences weights
        at_home = False
        try:
            if getattr(self, 'home_node', None) and getattr(self, 'location', None):
                path_to_home = zone_map.find_path(self.location.name, self.home_node)
                if path_to_home is not None:
                    dist = max(0, len(path_to_home) - 1)
                else:
                    dist = None
            else:
                dist = None
        except Exception:
            dist = None
        # If far away (2+), prioritize moving back home unless in combat
        if dist is not None and dist >= 2 and not getattr(self, 'pending_target', None):
            try:
                path = zone_map.find_path(self.location.name, self.home_node)
            except Exception:
                path = None
            if path and len(path) > 1:
                next_step_name = path[1]
                dest = zone_map.get_location(next_step_name)
                if dest:
                    self.location = dest
                    return Action.MOVE_TOWARDS_SHELTER
        # If one node away, begin to prefer returning
        if dist is not None and dist == 1:
            if random.random() < 0.4 and not getattr(self, 'pending_target', None):
                try:
                    path = zone_map.find_path(self.location.name, self.home_node)
                except Exception:
                    path = None
                if path and len(path) > 1:
                    next_step_name = path[1]
                    dest = zone_map.get_location(next_step_name)
                    if dest:
                        self.location = dest
                        return Action.MOVE_TOWARDS_SHELTER
        if dist == 0:
            at_home = True
        # Restlessness: small chance for settled NPCs to patrol an adjacent neutral node
        try:
            if at_home and not getattr(self, 'current_goal', None) and random.random() < 0.05:
                neighs = [n for n in self.location.get_neighbors() if getattr(n, 'owner', None) is None]
                if not neighs:
                    neighs = self.location.get_neighbors()
                if neighs:
                    target = random.choice(neighs)
                    self.current_goal = {'type': 'patrol', 'target': target.name}
                    self.goal_ticks = 3
                    # take one step toward the patrol target immediately if possible
                    try:
                        path = zone_map.find_path(self.location.name, target.name)
                    except Exception:
                        path = None
                    if path and len(path) > 1:
                        next_step_name = path[1]
                        dest = zone_map.get_location(next_step_name)
                        if dest:
                            self.location = dest
                            return Action.MOVE_TOWARDS_SHELTER
        except Exception as e:
            print(f"DEBUG ERROR: [entities-patrol-find-path-outer] {e}")
        # Autonomous consumption of healing/rad items
        try:
            if getattr(self, 'health', 0) < 70:
                med = self.inventory.get_item_by_name('Medkit')
                if med:
                    try:
                        msg = med.use(self)
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-med-use] {e}")
                        msg = None
                    try:
                        self.inventory.remove(med)
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-remove-med] {e}")
                    if pda_feed:
                        pda_feed.log(f"{self.name} used {med.name} (Emergency Recovery)")
                    return Action.IDLE
        except Exception as e:
            print(f"DEBUG ERROR: [entities-med-consume-outer] {e}")
        try:
            if getattr(self, 'rads', 0.0) > 2.0:
                vod = self.inventory.get_item_by_name('Vodka')
                if vod:
                    try:
                        msg = vod.use(self)
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-vod-use] {e}")
                        msg = None
                    try:
                        self.inventory.remove(vod)
                    except Exception as e:
                        print(f"DEBUG ERROR: [entities-remove-vod] {e}")
                    if pda_feed:
                        pda_feed.log(f"{self.name} used {vod.name} (Emergency Recovery)")
                    return Action.IDLE
        except Exception as e:
            print(f"DEBUG ERROR: [entities-vod-consume-outer] {e}")
        roll = random.random()
        # helper to exclude specific targets based on home_node tethering rules
        def _exclude_rookie(target_name: str) -> bool:
            try:
                if getattr(self, 'home_node', None) in ('ATP', 'Factory') and target_name == 'Rookie Village':
                    return True
            except Exception as e:
                print(f"DEBUG ERROR: [entities-exclude-rookie] {e}")
            return False
        # PATROL: if assigned a patrol route, move between nodes without search delay
        if getattr(self, 'is_patrolling', False) and self.patrol_route:
            try:
                target_name = self.patrol_route[self.patrol_index % len(self.patrol_route)]
                if getattr(self.location, 'name', None) == target_name:
                    # arrived: advance index for next tick
                    self.patrol_index = (self.patrol_index + 1) % len(self.patrol_route)
                    return Action.IDLE
                # move along path toward patrol node
                path = zone_map.find_path(self.location.name, target_name)
                if path and len(path) > 1:
                    next_step_name = path[1]
                    dest = zone_map.get_location(next_step_name)
                    if dest:
                        self.location = dest
                        return Action.MOVE_RANDOM
            except Exception as e:
                print(f"DEBUG ERROR: [entities-patrol] {e}")

        # GOAL PERSISTENCE: if we have a committed goal, follow it for goal_ticks
        if getattr(self, 'current_goal', None) and getattr(self, 'goal_ticks', 0) > 0:
            # Panic override: if HP < 30% (of assumed 100), abandon goal
            try:
                if getattr(self, 'health', 0) < 30:
                    self.current_goal = None
                    self.goal_ticks = 0
                else:
                    # follow scavenge target
                    goal = self.current_goal
                    if goal and goal.get('type') == 'scavenge':
                        target_name = goal.get('target')
                        if getattr(self.location, 'name', None) == target_name:
                            # arrived: attempt scavenge
                            self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                            return Action.SCAVENGE
                        path = zone_map.find_path(self.location.name, target_name)
                        if path and len(path) > 1:
                            next_step_name = path[1]
                            dest = zone_map.get_location(next_step_name)
                            if dest:
                                self.location = dest
                                self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                                return Action.MOVE_TOWARDS_SHELTER
                    # handle temporary patrol goals (restlessness)
                    elif goal and goal.get('type') == 'patrol':
                        target_name = goal.get('target')
                        if getattr(self.location, 'name', None) == target_name:
                            # arrived: decrement patrol ticks
                            self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                            if self.goal_ticks <= 0:
                                # pull tether: return home once patrol complete
                                if getattr(self, 'home_node', None):
                                    self.current_goal = {'type': 'migration', 'target': self.home_node}
                                    self.goal_ticks = 0
                                else:
                                    self.current_goal = None
                            return Action.IDLE
                        path = zone_map.find_path(self.location.name, target_name)
                        if path and len(path) > 1:
                            next_step_name = path[1]
                            dest = zone_map.get_location(next_step_name)
                            if dest:
                                self.location = dest
                                self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                                return Action.MOVE_TOWARDS_SHELTER
                    # decrement ticks as a fallback
                    self.goal_ticks = max(0, int(self.goal_ticks) - 1)
                    if self.goal_ticks <= 0:
                        self.current_goal = None
                    return Action.IDLE
            except Exception as e:
                print(f"DEBUG ERROR: [decide_action-goal-failure] {e}")
                self.current_goal = None
                self.goal_ticks = 0
        if in_shelter:
            # WEIGHT MANAGEMENT: check inventory before scavenging
            if self.inventory.total_weight > 20.0:
                # Must go to trader to offload
                # Find nearest TRADER role NPC
                best_trader_path = None
                best_trader_loc = None
                for name, loc in zone_map.locations.items():
                    # Avoid selecting Rookie Village for certain tethered NPCs
                    try:
                        if _exclude_rookie(name):
                            continue
                    except Exception as e:
                        print(f"DEBUG ERROR: [_exclude_rookie-check] {e}")
                    # Check if location has a trader NPC (need to query engine NPCs, but we can't access engine here)
                    # Instead, check if location name suggests trader presence
                    if 'Village' in name or 'Market' in name or 'Depot' in name:
                        path = zone_map.find_path(self.location.name, name)
                        if path and len(path) > 1:
                            if best_trader_path is None or len(path) < len(best_trader_path):
                                best_trader_path = path
                                best_trader_loc = name
                if best_trader_path and len(best_trader_path) > 1:
                    self.state = 'GO_TO_TRADER'
                    next_step = zone_map.get_location(best_trader_path[1])
                    if next_step:
                        self.location = next_step
                        return Action.MOVE_TOWARDS_SHELTER
            # Shelter weights: Scavenge 70%, Idle 20%, Move 10%
            # If at home_node, bias toward idling and squad formation and slightly reduce scavenge
            if at_home:
                # Increase movement chance to reduce permanent loitering at home nodes
                if roll < 0.4:
                    self.current_goal = {'type': 'scavenge', 'target': getattr(self.location, 'name', None)}
                    self.goal_ticks = 5
                    return Action.SCAVENGE
                elif roll < 0.7:
                    return Action.IDLE
                else:
                    moved = self.move(zone_map)
                    return Action.MOVE_RANDOM if moved else Action.IDLE
            else:
                # Slightly increase exploration when not strictly at home
                if roll < 0.6:
                    # commit to scavenge for 5 ticks
                    self.current_goal = {'type': 'scavenge', 'target': getattr(self.location, 'name', None)}
                    self.goal_ticks = 5
                    return Action.SCAVENGE
                elif roll < 0.8:
                    return Action.IDLE
                else:
                    moved = self.move(zone_map)
                    return Action.MOVE_RANDOM if moved else Action.IDLE
        else:
            # WEIGHT MANAGEMENT: check inventory before scavenging in wild
            if self.inventory.total_weight > 20.0:
                # Must go to trader to offload
                best_trader_path = None
                best_trader_loc = None
                for name, loc in zone_map.locations.items():
                    try:
                        if _exclude_rookie(name):
                            continue
                    except Exception as e:
                        print(f"DEBUG ERROR: [_exclude_rookie-check] {e}")
                    if 'Village' in name or 'Market' in name or 'Depot' in name:
                        path = zone_map.find_path(self.location.name, name)
                        if path and len(path) > 1:
                            if best_trader_path is None or len(path) < len(best_trader_path):
                                best_trader_path = path
                                best_trader_loc = name
                if best_trader_path and len(best_trader_path) > 1:
                    self.state = 'GO_TO_TRADER'
                    next_step = zone_map.get_location(best_trader_path[1])
                    if next_step:
                        self.location = next_step
                        return Action.MOVE_TOWARDS_SHELTER
            # Wild weights: Scavenge 60%, Idle 25%, Move 15%
            # If at_home, bias toward idling/squad formation
            if at_home:
                # When at home in the wild, increase chance to move (less loitering)
                if roll < 0.4:
                    # prefer a short local scavenge
                    self.current_goal = {'type': 'scavenge', 'target': getattr(self.location, 'name', None)}
                    self.goal_ticks = 3
                    return Action.SCAVENGE
                elif roll < 0.65:
                    return Action.IDLE
                else:
                    moved = self.move(zone_map)
                    return Action.MOVE_RANDOM if moved else Action.IDLE
            else:
                if roll < 0.5:
                    # choose target hotspots and commit to a scavenge goal
                    # Data-driven hotspots: prefer explicitly marked POIs or high-risk/interesting nodes
                    targets = [name for name, l in zone_map.locations.items() if getattr(l, 'is_poi', False) or getattr(l, 'is_hotspot', False) or getattr(l, 'is_checkpoint', False) or getattr(l, 'is_crossroads', False) or getattr(l, 'anomaly_risk', 0.0) > 0.15 or getattr(l, 'radiation', 0.0) > 0.1]
                    # fallback to legacy names if map contains them
                    if not targets:
                        for fallback in ('Factory', 'Field'):
                            if fallback in zone_map.locations:
                                targets.append(fallback)
                    best_path = None
                    best_target = None
                    for t in targets:
                        path = zone_map.find_path(self.location.name, t)
                        if path and len(path) > 1:
                            if _exclude_rookie(t):
                                continue
                            if best_path is None or len(path) < len(best_path):
                                best_path = path
                                best_target = t
                    if best_target:
                        self.current_goal = {'type': 'scavenge', 'target': best_target}
                        self.goal_ticks = 5
                        # move one step toward target immediately
                        next_step_name = best_path[1]
                        dest = zone_map.get_location(next_step_name)
                        if dest:
                            self.location = dest
                            return Action.MOVE_TOWARDS_SHELTER
                        return Action.SCAVENGE
                    else:
                        self.current_goal = None
                        self.goal_ticks = 0
                        return Action.SCAVENGE
                elif roll < 0.7:
                    return Action.IDLE
                else:
                    # prefer moving toward scavenging hotspots (Factory or Field)
                    # Data-driven hotspots (same logic as above)
                    targets = [name for name, l in zone_map.locations.items() if getattr(l, 'is_poi', False) or getattr(l, 'is_hotspot', False) or getattr(l, 'is_checkpoint', False) or getattr(l, 'is_crossroads', False) or getattr(l, 'anomaly_risk', 0.0) > 0.15 or getattr(l, 'radiation', 0.0) > 0.1]
                    if not targets:
                        for fallback in ('Factory', 'Field'):
                            if fallback in zone_map.locations:
                                targets.append(fallback)
                    best_path = None
                    for t in targets:
                        path = zone_map.find_path(self.location.name, t)
                        if path and len(path) > 1:
                            if _exclude_rookie(t):
                                continue
                            if best_path is None or len(path) < len(best_path):
                                best_path = path
                    if best_path and len(best_path) > 1:
                        next_step_name = best_path[1]
                        dest = zone_map.get_location(next_step_name)
                        if dest:
                            self.location = dest
                            return Action.MOVE_TOWARDS_SHELTER
                # fallback: random move
                moved = self.move(zone_map)
                return Action.MOVE_RANDOM if moved else Action.IDLE

    def fire_at_player(self, player: Entity) -> int:
        """Return damage dealt to `player` based on equipped weapon or default."""
        # Determine hostility via the relation matrix (data-driven)
        try:
            from config import RELATION_MATRIX
            player_fac = getattr(player, 'faction', None)
            my_fac = getattr(self, 'faction', None)
            relation = RELATION_MATRIX.get(my_fac, {}).get(player_fac, 0) if my_fac is not None else 0
            if relation != -1 and not getattr(self, 'is_hostile_to_player', False):
                return 0
        except Exception:
            if not getattr(self, 'is_hostile_to_player', False):
                return 0

        # Weapon-driven damage: prefer equipped_weapon.damage; fallback to light unarmed hit
        default_unarmed = 2
        try:
            if getattr(self, 'equipped_weapon', None) is not None and hasattr(self.equipped_weapon, 'damage'):
                return int(getattr(self.equipped_weapon, 'damage', default_unarmed))
        except Exception:
            pass
        # final fallback: scan inventory for a weapon-like item (very rare now)
        try:
            for it in getattr(self, 'inventory', Inventory()).items:
                try:
                    if hasattr(it, 'damage') and getattr(it, 'damage', None) is not None:
                        return int(getattr(it, 'damage'))
                except Exception:
                    continue
        except Exception:
            pass
        return int(default_unarmed)


class Corpse:
    """A simple class to represent a corpse left behind by a dead entity."""
    def __init__(self, name: str, items: List[Item]):
        self.name = f"Corpse of {name}"
        self.items = items


__all__ = ["Entity", "Player", "NPC", "Action", "generate_stalker_name"]
