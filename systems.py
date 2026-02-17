from __future__ import annotations
import random
from typing import List, TYPE_CHECKING
from entities import Entity, NPC, Action, generate_stalker_name, Inventory, Corpse
from world import ZoneMap
import mechanics
import uuid

if TYPE_CHECKING:
    from items import Item
import items as items_module
from config import RELATION_MATRIX, FACTION_TERRITORY, MAP_QUOTAS, MAP_REGISTRY, PDA_MAX_HISTORY
from config import REINFORCEMENT_DELAY_RANGE

# Guarded logger import: prefer tools.tz_logging, fallback to minimal logger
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


class GlobalPDAFeed:
    """Simple global log for AI actions and events."""

    def __init__(self) -> None:
        # Store structured entries (dicts) to avoid raw-string noise
        self.feed: List[dict] = []
        self.max_entries: int = PDA_MAX_HISTORY  # centralized PDA history limit
        # ensure turn is always present so log() can rely on it
        self._turn = 0

    def log(self, message: str, level_name: str = None) -> None:
        # Accept either a dict/object or a raw string; always store a dict
        try:
            if isinstance(message, dict):
                obj = dict(message)
            else:
                # wrap raw strings into a message object
                text = str(message)
                # if caller provided an explicit level_name, use it; otherwise default to PDA
                lvl = level_name or 'PDA'
                obj = {'event': 'message', 'text': text, 'level': lvl}
            obj['turn'] = getattr(self, '_turn', None)
        except Exception:
            # fallback simple wrapper
            obj = {'event': 'message', 'text': str(message), 'level': level_name or 'PDA', 'turn': getattr(self, '_turn', None)}
        self.feed.append(obj)
        # Trim to the most recent entries to preserve memory
        if len(self.feed) > self.max_entries:
            self.feed = self.feed[-self.max_entries:]

    def render(self, level_name: str = None, lines: int = None) -> List[str]:
        """Render stored PDA objects to human-readable strings.

        If `level_name` is provided, prefer entries tagged for that level.
        """
        out = []
        tag = f"[{level_name.upper()}]" if level_name else None
        for obj in list(self.feed if self.feed else []):
            try:
                if isinstance(obj, dict):
                    lvl = obj.get('level')
                    txt = obj.get('text') or ''
                    # if level filtering requested, skip non-matching entries
                    if tag and (not lvl or f"[{lvl.upper()}]" != tag) and tag not in (txt or ''):
                        continue
                    t = obj.get('turn')
                    if t is not None:
                        out.append(f"{txt} T{t}")
                    else:
                        out.append(str(txt))
                else:
                    out.append(str(obj))
            except Exception:
                try:
                    out.append(str(obj))
                except Exception:
                    continue
        if lines is not None:
            return out[-int(lines):]
        return out

    def set_turn(self, t: int) -> None:
        self._turn = t

    def dump(self, level_name: str = None) -> List[str]:
        """Return feed entries.

        If `level_name` is provided, only return entries explicitly prefixed
        with the level tag (e.g. "[CORDON]"). This makes the PDA strictly
        local to the current level's activity.
        """
        if not level_name:
            return list(self.feed)

        tag = f"[{level_name.upper()}]"
        try:
            return [e for e in self.feed if tag in e]
        except Exception:
            return list(self.feed)


class EntityManager:
    """Centralized manager for spawning and tracking entities in the Zone."""

    def __init__(self, engine, zone_map: ZoneMap):
        self.engine = engine
        self.zone_map = zone_map

    def spawn_group(self, count: int, faction: str, location_name: str) -> None:
        """Spawn `count` NPCs of given `faction` at `location_name`.

        Names are generated with `generate_stalker_name()`.
        """
        if not self.zone_map:
            return
        loc = self.zone_map.get_location(location_name)
        if not loc:
            raise KeyError(f"Location '{location_name}' not found")
        for _ in range(count):
            name = generate_stalker_name()
            assigned_level = getattr(loc, 'level_name', getattr(self.zone_map, 'name', None) or 'UNKNOWN')
            npc = NPC(name, level_name=assigned_level, faction=faction, location=loc)
            # assign home shelter for shelter locations or explicit military bases
            if getattr(loc, 'is_shelter', False) or getattr(loc, 'owner', None) == 'Military':
                try:
                    npc.home_shelter = loc
                except Exception as e:
                    print(f"DEBUG ERROR: [assign-home-shelter] {e}")
            # starter gear: give a weapon and some bullets to each NPC
            try:
                # Mandatory armament for all NPCs: Makarov + 20 rounds
                try:
                    npc.inventory.add(items_module.Makarov())
                    npc.inventory.add(items_module.Bullet(20))
                except Exception:
                    # fallback: try registry factory
                    mak = items_module.create_item_by_name('Makarov')
                    if mak:
                        npc.inventory.add(mak)
                    b = items_module.create_item_by_name('Bullet', 20)
                    if b:
                        npc.inventory.add(b)
                # some NPCs may carry a gasmask for resilience
                if random.random() < 0.25:
                    try:
                        npc.inventory.add(items_module.Gasmask())
                    except Exception:
                        gm = items_module.create_item_by_name('Gasmask')
                        if gm:
                            npc.inventory.add(gm)
            except Exception as e:
                print(f"DEBUG ERROR: [starter-gear] {e}")
            # Assign simple patrol routes to Military NPCs (if the map contains the nodes)
            try:
                if faction == 'Military':
                    route = []
                    try:
                        route.append(loc.name)
                        for node in self.zone_map.locations.values():
                            if getattr(node, 'is_checkpoint', False):
                                route.append(node.name)
                            if getattr(node, 'is_crossroads', False):
                                route.append(node.name)
                    except Exception as e:
                        print(f"DEBUG ERROR: [patrol-route-build-inner] {e}")
                    if route:
                        npc.patrol_route = route
                        npc.is_patrolling = True
            except Exception as e:
                print(f"DEBUG ERROR: [patrol-route-build-outer] {e}")
            # assign a home_node for tethering: prefer an owned node or the local location
            try:
                if getattr(loc, 'owner', None) == faction:
                    npc.home_node = loc.name
                else:
                    candidates = [n for n in self.zone_map.locations.values() if getattr(n, 'owner', None) == faction]
                    if candidates:
                        best = None
                        best_len = None
                        for c in candidates:
                            try:
                                path = self.zone_map.find_path(loc.name, c.name)
                            except Exception:
                                path = None
                            if path:
                                l = len(path)
                                if best_len is None or l < best_len:
                                    best_len = l
                                    best = c
                        if best:
                            npc.home_node = best.name
                        else:
                            npc.home_node = loc.name
                    else:
                        npc.home_node = loc.name
            except Exception as e:
                print(f"DEBUG ERROR: [assign-home-node] {e}")
                try:
                    npc.home_node = loc.name
                except Exception as e2:
                    print(f"DEBUG ERROR: [assign-home-node-fallback] {e2}")
            self.engine.npcs.append(npc)
        # Legacy 'Base' seeding removed. If callers need stationary defenders,
        # they should be spawned explicitly via `spawn_group` or by creating
        # NPCs with `is_stationary=True` at shelter locations.


class SimulationEngine:
    """Runs A-Life: moves NPCs, handles scavenging, and logs events."""

    def __init__(self, npcs: List[Entity], zone_map: ZoneMap, seed: int = None) -> None:
        # Start with an empty NPC list; callers should spawn via EntityManager
        self.npcs = []
        # Maximum NPC cap for this engine to avoid uncontrolled spawning
        self.max_npcs = 20
        self.turn = 0
        self.pda = GlobalPDAFeed()
        # Optional deterministic seeding for tests
        try:
            if seed is not None:
                import random as _rnd
                _rnd.seed(seed)
        except Exception:
            pass
        # track damage sources for reporting
        self.anomaly_hp_lost = 0
        self.combat_hp_lost = 0
        self.zone_map = zone_map # store map reference for NPC desicions
        # population manager handles spawning/migration across this map
        try:
            self.pop_manager = PopulationManager(self, self.zone_map)
            # Perform an initial population seeding/maintenance for every map
            # in the shared MAP_REGISTRY so all zones are bootstrapped.
            try:
                for key, zone in MAP_REGISTRY.items():
                    try:
                        pm = PopulationManager(self, zone)
                        pm.maintain_population()
                    except Exception as e:
                        print(f"DEBUG ERROR: [initial-seed-map-{key}] {e}")
            except Exception:
                pass
        except Exception:
            self.pop_manager = None
        # Entity manager for controlled spawns (used by reinforcement scheduling)
        try:
            self.entity_manager = EntityManager(self, self.zone_map)
        except Exception:
            self.entity_manager = EntityManager(self, self.zone_map) if hasattr(self, 'zone_map') else None
        # reinforcement queue: list of {'turn': int, 'faction': str, 'location': str, 'count': int}
        self.reinforcement_queue = []
        # give PDA a backref so other systems can increment counters
        try:
            self.pda.engine = self
        except Exception as e:
            print(f"DEBUG ERROR: [pda-backref] {e}")

    def _prefixed(self, message: str, actor: Entity = None) -> str:
        """Return message prefixed with actor.level_name in brackets when available."""
        try:
            if actor is not None and getattr(actor, 'level_name', None):
                return f"[{getattr(actor, 'level_name').upper()}] {message}"
            # fallback to engine zone_map owner or GLOBAL
            return message
        except Exception as e:
            print(f"DEBUG ERROR: [_prefixed] {e}")
            return message

    def update_world_map(self, new_map) -> None:
        """Attach a new ZoneMap to the engine and ensure PopulationManager references it.

        This keeps NPCs and spawners synchronized when the active map is swapped
        by `main.py` during player transitions.
        """
        try:
            self.world_map = new_map
            self.zone_map = new_map
            try:
                if getattr(self, 'pop_manager', None) is None:
                    self.pop_manager = PopulationManager(self, new_map)
                else:
                    # update existing manager to reference the new map
                    try:
                        self.pop_manager.zone_map = new_map
                    except Exception as e:
                        print(f"DEBUG ERROR: [update-pop-manager-zone] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [update-pop-manager] {e}")
        except Exception as e:
            print(f"DEBUG ERROR: [update_world_map] {e}")

    def scavenge(self, npc: Entity):
        # Use location's scavenge method if available
        if not npc.location:
            return (None, False)
        if hasattr(npc.location, "scavenge"):
            try:
                item = npc.location.scavenge(for_npc=True)
            except TypeError:
                # backward compatibility if signature hasn't been updated
                item = npc.location.scavenge()
            if item:
                try:
                    added = npc.inventory.add(item)
                except Exception:
                    added = False
                if added:
                    return (item, True)
                else:
                    return (item, False)
        return (None, False)

    def handle_death(self, npc) -> None:
        try:
            loc_name = getattr(npc.location, 'name', None) if getattr(npc, 'location', None) else str(getattr(npc, 'location', ''))
            actual_loc = None
            try:
                if loc_name:
                    actual_loc = self.zone_map.get_location(loc_name)
            except Exception:
                actual_loc = None

            if actual_loc:
                try:
                    from entities import Corpse
                    corpse_items = list(npc.inventory.items) if getattr(npc, 'inventory', None) else []
                    try:
                        corpse_items.append(items_module.Bullet(random.randint(5, 15)))
                    except Exception:
                        pass
                    new_corpse = Corpse(npc.name, corpse_items)
                    actual_loc.corpses.append(new_corpse)
                except Exception:
                    pass

            try:
                if npc in self.npcs:
                    self.npcs.remove(npc)
            except Exception:
                pass
            try:
                if getattr(npc, 'faction', None) == 'Military':
                    import random as _rnd
                    delay = int(_rnd.randint(*REINFORCEMENT_DELAY_RANGE))
                    loc_name = getattr(npc, 'location', None) and getattr(npc.location, 'name', None)
                    if loc_name and self.entity_manager:
                        self.schedule_reinforcement('Military', loc_name, _rnd.randint(1, 2), delay)
            except Exception:
                pass
        except Exception:
            pass

    def attempt_retreat(self, victim) -> None:
        """Try to move `victim` to a neighboring node immediately (break-contact)."""
        try:
            loc = getattr(victim, 'location', None)
            if not loc:
                return
            neighbors = loc.get_neighbors()
            if not neighbors:
                return
            # prefer shelters if available
            shelter_candidates = [n for n in neighbors if getattr(n, 'is_shelter', False)]
            dest = None
            if shelter_candidates:
                dest = random.choice(shelter_candidates)
            else:
                dest = random.choice(neighbors)
            victim.location = dest
            try:
                self.pda.log(self._prefixed(f"{victim.display_name} breaks contact and retreats to {dest.name}!", victim))
            except Exception as e:
                print(f"DEBUG ERROR: [pda-log-retreat] {e}")
            # clear pending_target markers on any attackers that were targeting this victim
            try:
                for a in list(self.npcs):
                    try:
                        if getattr(a, 'pending_target', None) is victim:
                            a.pending_target = None
                    except Exception as e:
                        print(f"DEBUG ERROR: [clear-pending-target-inner] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [clear-pending-target-outer] {e}")
        except Exception:
            print(f"DEBUG ERROR: [attempt_retreat] unexpected error")

    def cleanup_dead(self):
        # We use list(self.npcs) to avoid modification errors while iterating
        for npc in list(self.npcs):
            if getattr(npc, 'health', 0) <= 0:
                # Call the new die method we added to entities.py
                if hasattr(npc, 'die'):
                    npc.die()
                # Remove from engine tracking
                if npc in self.npcs:
                    self.npcs.remove(npc)

    def tick(self, player: Entity = None) -> None:
        """The heartbeat of the Zone. Handles spawning, AI decisions, and movement logs."""
        # Advance the clock
        self.turn += 1
        if hasattr(self, 'pda') and self.pda:
            self.pda.set_turn(self.turn)
        # If a live player object was provided, use it as the canonical player
        if player is not None:
            try:
                self.player = player
            except Exception:
                pass

        # PHASE A: Environment (radiation/anomalies) - process first so deaths happen immediately
        for npc in list(self.npcs):
            try:
                if not npc.location or getattr(npc, 'health', 0) <= 0:
                    continue
                # Resolve the appropriate zone map for this NPC based on its level_name
                try:
                    nlevel = (getattr(npc, 'level_name', '') or '').lower()
                    zone_for_npc = MAP_REGISTRY.get(nlevel, self.zone_map)
                except Exception:
                    zone_for_npc = self.zone_map

                if hasattr(mechanics, 'process_environment'):
                    try:
                        mechanics.process_environment(npc, self.pda)
                    except Exception as e:
                        print(f"DEBUG ERROR: [process_environment] {e}")
                if hasattr(mechanics, 'check_anomaly'):
                    try:
                        mechanics.check_anomaly(npc, self.pda)
                    except Exception as e:
                        print(f"DEBUG ERROR: [check_anomaly] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [phase-A-loop] {e}")

        # PHASE B: AI Agency - NPC decision making
        for npc in list(self.npcs):
            try:
                if not npc.location or getattr(npc, 'health', 0) <= 0:
                    continue
                old_loc = npc.location
                # Resolve the appropriate zone map for this NPC based on its level_name
                try:
                    nlevel = (getattr(npc, 'level_name', '') or '').lower()
                    zone_for_npc = MAP_REGISTRY.get(nlevel, self.zone_map)
                except Exception:
                    zone_for_npc = self.zone_map
                # NPC calculates their next action (Migration, Scavenging, or Idling)
                try:
                    npc.decide_action(zone_for_npc, self.pda)
                except Exception as e:
                    print(f"DEBUG ERROR: [decide_action] {e}")

                try:
                    if npc.location != old_loc:
                        if hasattr(old_loc, 'npcs') and npc in old_loc.npcs:
                            old_loc.npcs.remove(npc)
                        if hasattr(npc.location, 'npcs') and npc not in npc.location.npcs:
                            npc.location.npcs.append(npc)
                        try:
                            player = getattr(self, 'player', None)
                            if player and getattr(player, 'location', None) is npc.location and getattr(player, 'level_name', None) == getattr(npc, 'level_name', None):
                                try:
                                    npc.state = 'INTERACTING'
                                except Exception:
                                    npc.state = 'IDLE'
                        except Exception:
                            pass
                except Exception:
                    pass
            except Exception as e:
                print(f"DEBUG ERROR: [phase-B-loop] {e}")

        # PHASE C: Conflict / Player Priority - detect encounters and mark targets
        try:
            loc_map = {}
            for n in list(self.npcs):
                try:
                    if not getattr(n, 'location', None) or getattr(n, 'health', 0) <= 0:
                        continue
                    loc_name = getattr(n.location, 'name', None)
                    if not loc_name:
                        continue
                    loc_map.setdefault(loc_name, []).append(n)
                except Exception:
                    pass

            player = getattr(self, 'player', None)
            for loc_name, npcs_here in loc_map.items():
                if len(npcs_here) > 1:
                    for a in npcs_here:
                        for b in npcs_here:
                            if a is b:
                                continue
                            try:
                                rel = RELATION_MATRIX.get(getattr(a, 'faction', None), {}).get(getattr(b, 'faction', None), 0)
                                if rel == -1 and random.random() < 0.3:
                                    a.pending_target = b
                            except Exception:
                                pass

                try:
                    if player and getattr(player, 'location', None) and getattr(player.location, 'name', None) == loc_name:
                        for a in npcs_here:
                            try:
                                p_level = str(getattr(player, 'level_name', '') or '').lower()
                                a_level = str(getattr(a, 'level_name', '') or '').lower()
                                if p_level != a_level:
                                    continue
                                try:
                                    player_faction = getattr(player, 'faction', None)
                                    attacker_faction = getattr(a, 'faction', None)
                                    rel = RELATION_MATRIX.get(attacker_faction, {}).get(player_faction, 0)
                                    is_hostile = (rel == -1)
                                    a.is_hostile_to_player = bool(is_hostile)
                                    if is_hostile:
                                        a.pending_target = getattr(self, 'player', None)
                                        try:
                                            zone_for_a = MAP_REGISTRY.get((getattr(a, 'level_name', '') or '').lower(), self.zone_map)
                                            a.move(zone_for_a, engine=self)
                                        except Exception:
                                            pass
                                    else:
                                        try:
                                            zone_for_a = MAP_REGISTRY.get((getattr(a, 'level_name', '') or '').lower(), self.zone_map)
                                            a.move(zone_for_a, engine=self)
                                        except Exception:
                                            pass
                                except Exception:
                                    pass
                            except Exception:
                                pass
                except Exception:
                    pass
                try:
                    if player and getattr(player, 'location', None):
                        loc_owner = getattr(player.location, 'owner', None)
                        is_restricted = bool(getattr(player.location, 'is_restricted', False))
                        player_fac = getattr(player, 'faction', None)
                        if loc_owner and is_restricted and player_fac and str(player_fac).lower() != str(loc_owner).lower():
                            for npc in list(self.npcs):
                                try:
                                    if getattr(npc, 'faction', None) and str(getattr(npc, 'faction', '')).lower() == str(loc_owner).lower():
                                        npc.is_hostile_to_player = True
                                except Exception:
                                    continue
                except Exception:
                    pass
        except Exception:
            pass

        # PHASE C.5: Simple combat resolution for NPC-vs-NPC and NPC-vs-player
        try:
            # For each NPC with a pending_target, perform one attack
            for attacker in list(self.npcs):
                try:
                    target = getattr(attacker, 'pending_target', None)
                    if not target:
                        continue
                    if getattr(attacker, 'health', 0) <= 0:
                        continue
                    if getattr(target, 'health', 0) <= 0:
                        attacker.pending_target = None
                        continue
                    # Only resolve if co-located
                    if not getattr(attacker, 'location', None) or not getattr(target, 'location', None):
                        continue
                    if attacker.location.name != target.location.name:
                        continue
                    # Prevent friendly-fire: ensure attacker considers this target hostile
                        try:
                            attacker_faction = getattr(attacker, 'faction', None)
                            target_faction = getattr(target, 'faction', None)
                            hostile_to_target = False
                            # If target is the canonical player, use the explicit hostility flag or relation matrix
                            player = getattr(self, 'player', None)
                            if target is player:
                                rel = RELATION_MATRIX.get(attacker_faction, {}).get(getattr(player, 'faction', None), 0)
                                hostile_to_target = bool(getattr(attacker, 'is_hostile_to_player', False) or rel == -1)
                            else:
                                rel = RELATION_MATRIX.get(attacker_faction, {}).get(target_faction, 0)
                                hostile_to_target = (rel == -1)
                            if not hostile_to_target:
                                log.debug("Skipping attack: %s would attack non-hostile %s at %s", getattr(attacker, 'name', '<unk>'), getattr(target, 'name', '<unk>'), getattr(attacker.location, 'name', '<nowhere>'))
                                attacker.pending_target = None
                                continue
                        except Exception:
                            pass
                    # Determine weapon/damage
                    dmg = None
                    used_weapon = None
                    try:
                        attacker_inv = getattr(attacker, 'inventory', None)
                        if attacker_inv and hasattr(attacker_inv, 'items'):
                            for it in attacker_inv.items:
                                try:
                                    if hasattr(it, 'damage') and getattr(it, 'ammo_count', 0) > 0:
                                        dmg = getattr(it, 'damage', None)
                                        used_weapon = it
                                        break
                                except Exception:
                                    continue
                    except Exception:
                        pass
                    if dmg is None:
                        dmg = 10
                    # consume ammo if weapon present
                    try:
                        if used_weapon and getattr(used_weapon, 'ammo_count', 0) > 0:
                            used_weapon.ammo_count = max(0, used_weapon.ammo_count - 1)
                        else:
                            # fallback: try to consume any Bullet item (best-effort)
                            attacker_inv = getattr(attacker, 'inventory', None)
                            if attacker_inv and hasattr(attacker_inv, 'items'):
                                for it in list(attacker_inv.items):
                                    if getattr(it, 'name', '').lower().startswith('bullet'):
                                        try:
                                            # reduce weight as a proxy for count
                                            attacker.inventory.items.remove(it)
                                        except Exception:
                                            pass
                                        break
                    except Exception:
                        pass
                    try:
                        target.health -= int(dmg)
                        player = getattr(self, 'player', None)
                        if target is player or attacker is player:
                            self.pda.log(self._prefixed(f"{attacker.name} fires at {target.name} for {int(dmg)} dmg", attacker))
                        if getattr(target, 'health', 1) <= 0:
                            self.handle_death(target)
                            attacker.pending_target = None
                            try:
                                attacker.kills = getattr(attacker, 'kills', 0) + 1
                            except Exception:
                                pass
                    except Exception:
                        pass
                except Exception:
                    pass
        except Exception:
            pass

        # PHASE D: World State maintenance - cleanup and population adjustments
        try:
            try:
                self.cleanup_dead()
            except Exception as e:
                print(f"DEBUG ERROR: [cleanup_dead] {e}")
            if hasattr(self, 'pop_manager') and self.pop_manager:
                try:
                    self.pop_manager.maintain_population()
                except Exception as e:
                    print(f"DEBUG ERROR: [maintain_population] {e}")
                # A-Life migration: if specific maps declare spawn_weights and a
                # location is overpopulated with mutant factions, move excess
                # mutants to neighboring nodes to avoid stagnation.
                try:
                    for mk, zone in MAP_REGISTRY.items():
                        try:
                            spawn_weights = getattr(zone, 'spawn_weights', None)
                            if not spawn_weights:
                                continue
                            # For each location, check mutant counts
                            for loc_name, loc in zone.locations.items():
                                try:
                                    # count mutants by faction listed in spawn_weights
                                    mutant_npcs = [n for n in list(self.npcs) if getattr(n, 'location', None) and getattr(n.location, 'name', None) == loc_name and getattr(n, 'faction', None) in spawn_weights.keys()]
                                    if not mutant_npcs:
                                        continue
                                    for fac, weight in spawn_weights.items():
                                        fac_members = [n for n in mutant_npcs if getattr(n, 'faction', None) == fac]
                                        # capacity heuristic: scale weight to a small per-node capacity
                                        cap = max(1, int(round(5 * float(weight))))
                                        if len(fac_members) > cap:
                                            excess = len(fac_members) - cap
                                            moved = 0
                                            # resolve neighbors robustly
                                            neighs = []
                                            try:
                                                raw = getattr(loc, 'neighbors', {})
                                            except Exception:
                                                raw = {}
                                            if isinstance(raw, dict):
                                                for k, v in raw.items():
                                                    if isinstance(v, str):
                                                        r = zone.get_location(v)
                                                        if r:
                                                            neighs.append(r)
                                                    else:
                                                        neighs.append(v)
                                            else:
                                                try:
                                                    for v in loc.get_neighbors():
                                                        if isinstance(v, str):
                                                            r = zone.get_location(v)
                                                            if r:
                                                                neighs.append(r)
                                                        else:
                                                            neighs.append(v)
                                                except Exception:
                                                    neighs = []
                                            if not neighs:
                                                continue
                                            for victim in fac_members[:excess]:
                                                try:
                                                    dest = random.choice(neighs)
                                                    victim.location = dest
                                                    moved += 1
                                                    try:
                                                        self.pda.log(self._prefixed(f"Migration: {victim.name} moved from {loc_name} to {getattr(dest,'name',None)} due to overpopulation", victim))
                                                    except Exception:
                                                        pass
                                                except Exception:
                                                    continue
                                            if moved:
                                                # small break: continue to next location
                                                continue
                                except Exception:
                                    continue
                        except Exception:
                            continue
                except Exception:
                    pass
        except Exception as e:
            print(f"DEBUG ERROR: [phase-D] {e}")

        # Trader restock hook
        try:
            try:
                import spawns as sp
                try:
                    sp.restock_traders(self)
                except Exception:
                    pass
            except Exception:
                pass
        except Exception:
            pass

        # 4. SQUAD SYSTEMS (kept after world maintenance to reflect up-to-date pop)
        if hasattr(self, 'process_squads'):
            try:
                self.process_squads()
            except Exception as e:
                print(f"DEBUG ERROR: [process_squads] {e}")

        # Process reinforcements queue: spawn groups whose scheduled turn has arrived
        try:
            pending = []
            for job in list(self.reinforcement_queue):
                try:
                    if int(job.get('turn', 0)) <= self.turn:
                        # perform spawn
                        fac = job.get('faction')
                        loc = job.get('location')
                        cnt = int(job.get('count', 1))
                        try:
                            if self.entity_manager:
                                # spawn as a small group at the requested location
                                self.entity_manager.spawn_group(cnt, fac, loc)
                                try:
                                    self.pda.log(self._prefixed(f"Reinforcements: {cnt} {fac} arrived at {loc}"))
                                except Exception:
                                    pass
                        except Exception as e:
                            print(f"DEBUG ERROR: [reinforce-spawn] {e}")
                        pending.append(job)
                except Exception:
                    continue
            # remove processed jobs
            for j in pending:
                try:
                    self.reinforcement_queue.remove(j)
                except Exception:
                    pass
        except Exception:
            pass

    def schedule_reinforcement(self, faction: str, location_name: str, count: int = 1, delay: int = 3) -> None:
        """Schedule `count` NPCs of `faction` to spawn at `location_name` after `delay` turns."""
        try:
            job = {'turn': self.turn + int(delay), 'faction': faction, 'location': location_name, 'count': int(count)}
            self.reinforcement_queue.append(job)
            try:
                self.pda.log(self._prefixed(f"[PDA] Reinforcements scheduled: {count} {faction} in {delay} turns at {location_name}"))
            except Exception:
                pass
        except Exception:
            pass

    def process_squads(self) -> None:
        """Form temporary squads of IDLE STALKERS of the same faction at a node.

        30% chance to form when multiple eligible stalkers co-locate. Squads pick a
        nearby POI (shelter or neutral) as a shared `goal_node` and adopt state SQUAD.
        Squads dissolve when a member dies or reaches the major base.
        """
        try:
            # group stalkers by location+faction
            loc_groups = {}
            for n in [x for x in self.npcs if getattr(x, 'role', '').upper() in ('STALKER','LONER')]:
                if not n.location:
                    continue
                if getattr(n, 'state', 'IDLE') != 'IDLE':
                    continue
                key = (n.location.name, getattr(n, 'faction', None))
                loc_groups.setdefault(key, []).append(n)

            for (loc_name, fac), members in loc_groups.items():
                if len(members) < 2:
                    continue
                if random.random() >= 0.3:
                    continue
                # form a squad
                sid = str(uuid.uuid4())
                # pick a shared goal: prefer neighboring shelter or neutral POI
                origin = self.zone_map.get_location(loc_name)
                candidates = []
                if origin:
                    for neigh in origin.get_neighbors():
                        if getattr(neigh, 'is_shelter', False) or getattr(neigh, 'owner', None) is None:
                            candidates.append(neigh.name)
                if not candidates and origin:
                    candidates = [n.name for n in origin.get_neighbors()]
                if not candidates:
                    continue
                goal = random.choice(candidates)
                for m in members:
                    m.squad_id = sid
                    m.state = 'SQUAD'
                    m.goal_node = goal

            # dissolve squads that have arrived or lost members
            squads = {}
            for n in list(self.npcs):
                sid = getattr(n, 'squad_id', None)
                if not sid:
                    continue
                squads.setdefault(sid, []).append(n)

            for sid, members in squads.items():
                # if any dead member or any member at major base, dissolve
                dissolve = False
                for m in members:
                    if getattr(m, 'health', 1) <= 0:
                        dissolve = True
                        break
                    if getattr(m, 'goal_node', None) and getattr(m.location, 'name', None) == m.goal_node:
                        dissolve = True
                        break
                if dissolve:
                    for m in members:
                        try:
                            m.squad_id = None
                            m.state = 'IDLE'
                            m.goal_node = None
                        except Exception as e:
                            print(f"DEBUG ERROR: [dissolve-squad-member] {e}")
        except Exception as e:
            print(f"DEBUG ERROR: [process_squads] {e}")

class PopulationManager:
    """Maintain population targets and spawn migrants at gateways."""

    def __init__(self, engine: SimulationEngine, zone_map: ZoneMap):
        self.engine = engine
        self.zone_map = zone_map
        # Determine which level this manager is for via signature nodes
        if 'Rookie Village' in self.zone_map.locations:
            self.level = 'Cordon'
            self.targets = {'Loner': 6, 'Bandit': 4, 'Military': 4}
        elif 'Flea Market' in self.zone_map.locations or 'Depot' in self.zone_map.locations:
            self.level = 'Garbage'
            self.targets = {'Loner': 4, 'Bandit': 8}
        else:
            self.level = 'Unknown'
            self.targets = {}
        # map faction -> main base
        self.main_base = {'Loner': 'Rookie Village', 'Bandit': 'Depot', 'Military': 'Military Base'}

    def _find_gateways(self) -> List[str]:
        # gateway nodes are locations with a transition_to set
        return [name for name, loc in self.zone_map.locations.items() if getattr(loc, 'transition_to', None)]

    def maintain_population(self) -> None:
        # Clean up any NPCs missing a valid `level_name` (they are ghosts).
        # Traders are preserved and assigned a sensible level_name where possible.
        try:
            for n in list(self.engine.npcs):
                lvl = getattr(n, 'level_name', None)
                if not lvl or str(lvl).strip() == '' or lvl.lower() == 'unknown':
                    # preserve traders but assign them to their current engine map if possible
                    if getattr(n, 'is_trader', False) or getattr(n, 'role', '').upper() == 'TRADER':
                        try:
                            n.level_name = getattr(getattr(n, 'location', None), 'level_name', None) or getattr(self.zone_map, 'name', None) or n.level_name or 'unknown'
                        except Exception as e:
                            print(f"DEBUG ERROR: [assign-trader-levelname] {e}")
                            n.level_name = getattr(self.zone_map, 'name', None) or 'unknown'
                        continue
                    # otherwise remove ghost entries
                    try:
                        self.engine.pda.log(f"[PDA] LOST/REMOVED: Removed ghost NPC {getattr(n, 'name', 'unknown')} (no level_name)")
                    except Exception as e:
                        print(f"DEBUG ERROR: [pda-log-ghost-remove] {e}")
                    try:
                        if n in self.engine.npcs:
                            self.engine.npcs.remove(n)
                    except Exception as e:
                        print(f"DEBUG ERROR: [remove-ghost-npc] {e}")

        except Exception as e:
            print(f"DEBUG ERROR: [maintain_population-cleanup] {e}")

        # Ensure each registered map in MAP_REGISTRY meets its configured quotas.
        for mk, zone in MAP_REGISTRY.items():
            try:
                if not mk or not zone:
                    continue
                # Normalize key for MAP_QUOTAS lookup
                quota = MAP_QUOTAS.get(mk) or MAP_QUOTAS.get(str(mk).lower(), {})
                if not quota:
                    continue

                # Count NPCs assigned to this zone (by npc.level_name)
                counts = {fac: 0 for fac in quota.keys()}
                for npc in self.engine.npcs:
                    try:
                        nlevel = (getattr(npc, 'level_name', '') or '').lower()
                        if nlevel == str(mk).lower() and getattr(npc, 'health', 0) > 0:
                            fac = getattr(npc, 'faction', None)
                            if fac in counts:
                                counts[fac] += 1
                    except Exception:
                        continue

                # Determine spawn gateways for this zone
                edge_locs = [l for name, l in zone.locations.items() if getattr(l, 'transition_to', None) is not None]
                if not edge_locs:
                    try:
                        depot = zone.get_location('Depot')
                        if depot:
                            edge_locs = [depot]
                    except Exception:
                        edge_locs = []
                if not edge_locs:
                    continue

                # For each faction under quota, spawn the deficit at this zone's gateways
                for fac, targ in quota.items():
                    try:
                        deficit = targ - counts.get(fac, 0)
                        # If this faction has a setpiece NPC present in this zone (e.g., static traders),
                        # do not attempt to spawn replacements here. This allows world-built traders
                        # and unique NPCs to remain authoritative.
                        try:
                            setpiece_present = False
                            for n in list(self.engine.npcs):
                                try:
                                    if getattr(n, 'faction', None) == fac and getattr(n, 'is_setpiece', False):
                                        # match by level_name normalized
                                        nlevel = (getattr(n, 'level_name', '') or '').lower()
                                        if nlevel == str(mk).lower():
                                            setpiece_present = True
                                            break
                                except Exception:
                                    continue
                            if setpiece_present:
                                deficit = 0
                        except Exception:
                            pass
                        if deficit <= 0:
                            continue
                        spawn_count = deficit
                        allowed_gateways = [l for l in edge_locs if (str(mk).lower() in FACTION_TERRITORY.get(fac, [])) or getattr(l, 'owner', None) == fac]
                        spawn_loc = random.choice(allowed_gateways) if allowed_gateways else random.choice(edge_locs)
                        from entities import generate_stalker_name, NPC
                        for _ in range(spawn_count):
                            new_name = generate_stalker_name()
                            assigned_level = getattr(spawn_loc, 'level_name', getattr(zone, 'name', None) or mk)
                            new_npc = NPC(new_name, level_name=assigned_level, faction=fac, location=spawn_loc)
                            # if spawned at gateway, set migration goal toward nearest owned node
                            try:
                                if getattr(spawn_loc, 'transition_to', None):
                                    owned = [loc for loc in zone.locations.values() if getattr(loc, 'owner', None) == fac]
                                    if owned:
                                        best = None
                                        best_len = None
                                        for c in owned:
                                            try:
                                                path = zone.find_path(spawn_loc.name, c.name)
                                            except Exception as e:
                                                print(f"DEBUG ERROR: [find-path-spawn] {e}")
                                                path = None
                                            if path:
                                                l = len(path)
                                                if best_len is None or l < best_len:
                                                    best_len = l
                                                    best = c
                                        if best:
                                            new_npc.current_goal = {'type': 'migration', 'target': best.name}
                                            new_npc.goal_node = best.name
                                            new_npc.state = 'MOVING'
                            except Exception as e:
                                print(f"DEBUG ERROR: [spawn-migration-goal] {e}")
                            # ensure home_node is set
                            try:
                                if getattr(new_npc, 'home_node', None) is None:
                                    if getattr(spawn_loc, 'owner', None) == fac:
                                        new_npc.home_node = spawn_loc.name
                                    else:
                                        owned_nodes = [n for n in zone.locations.values() if getattr(n, 'owner', None) == fac]
                                        new_npc.home_node = owned_nodes[0].name if owned_nodes else spawn_loc.name
                            except Exception as e:
                                print(f"DEBUG ERROR: [assign-new-home-node] {e}")
                                try:
                                    new_npc.home_node = spawn_loc.name
                                except Exception as e2:
                                    print(f"DEBUG ERROR: [assign-new-home-node-fallback] {e2}")
                            try:
                                if getattr(new_npc, 'is_trader', False):
                                    new_npc.level_name = getattr(zone, 'name', None) or assigned_level
                            except Exception as e:
                                print(f"DEBUG ERROR: [preserve-trader-flag] {e}")
                            self.engine.npcs.append(new_npc)
                            try:
                                target_loc_name = getattr(spawn_loc, 'name', None)
                                present_count = len([nn for nn in self.engine.npcs if getattr(nn, 'location', None) and getattr(nn.location, 'name', None) == target_loc_name])
                            except Exception as e:
                                print(f"DEBUG ERROR: [spawn-present-count] {e}")
                                present_count = 0
                            if present_count == 0:
                                try:
                                    if hasattr(spawn_loc, 'npcs'):
                                        spawn_loc.npcs.append(new_npc)
                                except Exception as e:
                                    print(f"DEBUG ERROR: [spawn-append-local] {e}")
                            try:
                                self.engine.pda.log(f"[PDA] {new_npc.level_name} | {new_npc.name} ({new_npc.faction}) spawned at {getattr(spawn_loc, 'name', 'unknown')}.")
                            except Exception as e:
                                print(f"DEBUG ERROR: [pda-log-spawn] {e}")
                    except Exception as e:
                        print(f"DEBUG ERROR: [spawn-faction-outer] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [maintain_population-map-loop] {e}")

        # Simple trader restock: ensure stationary traders have stock when empty
        try:
            for n in list(self.engine.npcs):
                try:
                    if getattr(n, 'role', '').upper() == 'TRADER' and getattr(n, 'is_stationary', False):
                        stock = getattr(n, 'stock', None)
                        if not stock:
                            try:
                                n.stock = [items_module.Medkit(), items_module.Vodka()]
                                try:
                                    self.engine.pda.log(self._prefixed(f"Trader {n.name} restocked at {getattr(n.location,'name','unknown')}", n))
                                except Exception:
                                    pass
                            except Exception:
                                n.stock = []
                except Exception:
                    continue
        except Exception as e:
            print(f"DEBUG ERROR: [trader-restock] {e}")

    def update(self) -> None:
        """New update() wrapper called each tick by the engine.

        Provides a lightweight debug line and delegates to the existing
        maintain_population behavior. Keeps spawn activity behind a single
        public method so the engine can call it safely.
        """
        try:
            try:
                print(f"DEBUG: ALife Spawner checking... Population: {len(self.engine.npcs)}/{self.engine.max_npcs}")
            except Exception as e:
                print(f"DEBUG ERROR: [spawner-print] {e}")
            # delegate to legacy logic
            try:
                self.maintain_population()
            except Exception as e:
                print(f"DEBUG ERROR: [maintain_population-call] {e}")
        except Exception:
            print(f"DEBUG ERROR: [PopulationManager.update] unexpected error")

    # PopulationManager persistence removed; use SimulationEngine.save_state/load_state

    def scavenge(self, npc: Entity):
        # Use location's scavenge method if available
        if not npc.location:
            return (None, False)
        if hasattr(npc.location, "scavenge"):
            try:
                item = npc.location.scavenge(for_npc=True)
            except TypeError:
                # backward compatibility if signature hasn't been updated
                item = npc.location.scavenge()
            if item:
                try:
                    added = npc.inventory.add(item)
                except Exception:
                    added = False
                if added:
                    return (item, True)
                else:
                    return (item, False)
        return (None, False)


__all__ = ["SimulationEngine", "GlobalPDAFeed"]
