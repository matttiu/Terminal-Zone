from __future__ import annotations
import random
from typing import List
from entities import Entity, NPC, Action, generate_stalker_name, Inventory, Corpse
from world import ZoneMap
import mechanics
import uuid

from items import Item, AK74, Makarov, Bullet, Gasmask

# Faction relations: which factions are hostile to which
FACTION_HOSTILE = {
    'Bandit': ['Loner', 'Military'],
    'Loner': ['Bandit'],
    'Military': ['Bandit']
}

# Territorial allowances per faction (lowercase map names)
FACTION_TERRITORY = {
    'Military': ['cordon', 'agroprom'],
    'Bandit': ['cordon', 'garbage'],
    'Loner': ['cordon', 'garbage', 'rostok']
}


class GlobalPDAFeed:
    """Simple global log for AI actions and events."""

    def __init__(self) -> None:
        self.feed: List[str] = []
        self.max_entries: int = 100  # keep recent history; >= 15 as required

    def log(self, message: str) -> None:
        entry = f"T{self._turn}: {message}" if hasattr(self, "_turn") else message
        self.feed.append(entry)
        # Trim to the most recent entries to preserve memory and ensure buffer >=15
        if len(self.feed) > self.max_entries:
            self.feed = self.feed[-self.max_entries:]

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
                except Exception:
                    pass
            # starter gear: give a weapon and some bullets to each NPC
            try:
                # Mandatory armament for all NPCs: Makarov + 20 rounds
                npc.inventory.add(Makarov())
                npc.inventory.add(Bullet(20))
                # some NPCs may carry a gasmask for resilience
                if random.random() < 0.25:
                    npc.inventory.add(Gasmask())
            except Exception:
                pass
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
                    except Exception:
                        pass
                    if route:
                        npc.patrol_route = route
                        npc.is_patrolling = True
            except Exception:
                pass
            self.engine.npcs.append(npc)
        # Legacy 'Base' seeding removed. If callers need stationary defenders,
        # they should be spawned explicitly via `spawn_group` or by creating
        # NPCs with `is_stationary=True` at shelter locations.


class SimulationEngine:
    """Runs A-Life: moves NPCs, handles scavenging, and logs events."""

    def __init__(self, npcs: List[Entity], zone_map: ZoneMap) -> None:
        # Start with an empty NPC list; callers should spawn via EntityManager
        self.npcs = []
        # Maximum NPC cap for this engine to avoid uncontrolled spawning
        self.max_npcs = 20
        self.turn = 0
        self.pda = GlobalPDAFeed()
        # track damage sources for reporting
        self.anomaly_hp_lost = 0
        self.combat_hp_lost = 0
        self.zone_map = zone_map # store map reference for NPC desicions
        # population manager handles spawning/migration across this map
        try:
            self.pop_manager = PopulationManager(self, self.zone_map)
        except Exception:
            self.pop_manager = None
        # give PDA a backref so other systems can increment counters
        try:
            self.pda.engine = self
        except Exception:
            pass

    def _prefixed(self, message: str, actor: Entity = None) -> str:
        """Return message prefixed with actor.level_name in brackets when available."""
        try:
            if actor is not None and getattr(actor, 'level_name', None):
                return f"[{getattr(actor, 'level_name').upper()}] {message}"
            # fallback to engine zone_map owner or GLOBAL
            return message
        except Exception:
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
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass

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
        """Canonical NPC death handling: log, create corpse on the canonical ZoneMap Location, and remove from engine."""
        try:
            # Resolve actual location object via zone_map to avoid instance mismatch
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
                    # Copy the inventory items so corpse preserves gear independent of the NPC
                    corpse_items = list(npc.inventory.items) if getattr(npc, 'inventory', None) else []
                    # Always ensure a small pile of bullets so corpses are not completely empty
                    try:
                        from items import Bullet
                        corpse_items.append(Bullet(random.randint(5, 15)))
                    except Exception:
                        pass
                    new_corpse = Corpse(npc.name, corpse_items)
                    actual_loc.corpses.append(new_corpse)
                    try:
                        self.pda.log(self._prefixed(f"DEBUG: Dropped corpse {npc.display_name} at {actual_loc.name}. Total corpses there: {len(actual_loc.corpses)}", npc))
                    except Exception:
                        pass
                except Exception:
                    pass
            else:
                try:
                    self.pda.log(self._prefixed(f"{npc.display_name} has died (location unknown).", npc))
                except Exception:
                    pass

            # Remove from active simulation
            try:
                if npc in self.npcs:
                    self.npcs.remove(npc)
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
            except Exception:
                pass
            # clear pending_target markers on any attackers that were targeting this victim
            try:
                for a in list(self.npcs):
                    try:
                        if getattr(a, 'pending_target', None) is victim:
                            a.pending_target = None
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass

    def cleanup_dead(self) -> None:
        """Move health-based pruning into a dedicated method.

        This drops corpses and ensures dead NPCs are removed from active lists.
        """
        try:
            dead_npcs = [n for n in self.npcs if getattr(n, 'health', 0) <= 0]
            for dead in dead_npcs:
                try:
                    self.handle_death(dead)
                except Exception:
                    pass
            # ensure only alive remain
            self.npcs = [n for n in self.npcs if getattr(n, 'health', 0) > 0]
        except Exception:
            pass

    def tick(self) -> None:
        # 1. Spawner Check
        if hasattr(self, 'pop_manager') and getattr(self, 'pop_manager', None):
            # call the maintain_population hook directly
            self.pop_manager.maintain_population()

        # 2. Advance Clock
        self.turn += 1
        self.pda.set_turn(self.turn)

        # 3. "3-LONER" REST TRIGGER: If shelter has >= 3 Loners, disable scavenge for 3 turns
        for loc in self.zone_map.locations.values():
            if not getattr(loc, 'is_shelter', False):
                continue
            loners_present = [n for n in self.npcs if getattr(n, 'location', None) and getattr(n.location, 'name', None) == loc.name and getattr(n, 'faction', None) == 'Loner']
            if len(loners_present) >= 3:
                for loner in loners_present:
                    # Set rest_timer to 3 if not already set
                    if getattr(loner, 'rest_timer', 0) == 0:
                        loner.rest_timer = 3

        # 4. Debug report
        print(f"DEBUG: ENGINE TICK {self.turn} | TOTAL POP: {len(self.npcs)}")
        # snapshot previous health for break-contact detection
        for n in self.npcs:
            try:
                n.last_health = getattr(n, 'health', 0)
            except Exception:
                pass
        # centralized cleanup of dead NPCs
        self.cleanup_dead()
        # Iterate through every NPC currently tracked by the engine using a copy
        for npc in self.npcs[:]:
            # ensure uid exists for bookkeeping (but don't de-duplicate)
            if not getattr(npc, 'uid', None):
                npc.uid = str(uuid.uuid4())
            if not npc.location:
                continue
            # skip already-dead NPCs (should be pruned already)
            if getattr(npc, 'health', 1) <= 0:
                continue

            # RETALIATION: if this NPC has a pending target in the same location, attack them first
            pending = getattr(npc, 'pending_target', None)
            if pending and getattr(pending, 'location', None) and getattr(pending.location, 'name', None) == getattr(npc.location, 'name', None):
                try:
                    # do not retaliate against same-faction actors
                    if getattr(npc, 'faction', None) == getattr(pending, 'faction', None):
                        npc.pending_target = None
                    else:
                        dmg = npc.fire_at_player(pending)
                        prev_hp = getattr(pending, 'last_health', getattr(pending, 'health', 0))
                        pending.health -= dmg
                        try:
                            self.combat_hp_lost += dmg
                        except Exception:
                            pass
                        self.pda.log(self._prefixed(f"{npc.display_name} retaliates against {pending.display_name} for {dmg} dmg (hp={pending.health})", npc))
                        # clear pending target after retaliation
                        try:
                            npc.pending_target = None
                        except Exception:
                            pass
                        # credit kill if applicable
                        if getattr(pending, 'health', 1) <= 0:
                            try:
                                if hasattr(npc, 'kills'):
                                    npc.kills += 1
                            except Exception:
                                pass
                            try:
                                self.handle_death(pending)
                            except Exception:
                                pass
                        else:
                            try:
                                if prev_hp > 0 and (prev_hp - pending.health) > (0.25 * prev_hp):
                                    # heavy damage taken: attempt to retreat immediately
                                    self.attempt_retreat(pending)
                                    try:
                                        npc.pending_target = None
                                    except Exception:
                                        pass
                            except Exception:
                                pass
                except Exception:
                    pass
                # used action for this tick
                continue

            # If this actor is an NPC and has a smarter decision method, use it.
            if isinstance(npc, NPC):
                # capture previous location for change detection
                prev_loc = npc.location
                decision = npc.decide_action(self.zone_map, self.pda)
                # Military-specific situational hostility: become hostile if player is in restricted area or attacked military
                try:
                    if getattr(npc, 'faction', None) == 'Military' and getattr(self, 'player', None):
                        if getattr(getattr(self.player, 'location', None), 'is_restricted', False) or getattr(self.player, 'has_attacked_military', False):
                            try:
                                npc.is_hostile_to_player = True
                            except Exception:
                                pass
                except Exception:
                    pass

                # If this NPC is hostile to the player and shares the same location, fire at player
                if getattr(self, 'player', None) and getattr(npc, 'is_hostile_to_player', False) and npc.location and self.player.location and npc.location.name == self.player.location.name:
                    try:
                        dmg = npc.fire_at_player(self.player)
                        # apply damage to player and log
                        self.player.health -= dmg
                        try:
                            self.combat_hp_lost += dmg
                        except Exception:
                            pass
                        try:
                            player_label = getattr(self.player, 'display_name', getattr(self.player, 'name', 'Player'))
                        except Exception:
                            player_label = 'Player'
                        self.pda.log(self._prefixed(f"{npc.display_name} fires at {player_label} for {dmg} dmg (hp={self.player.health})", npc))
                        # if player died, log it (engine-level cleanup elsewhere)
                        if getattr(self.player, 'health', 1) <= 0:
                            self.pda.log(self._prefixed("Player has died.", self.player))
                    except Exception:
                        pass
                    # NPC used its action to fire; continue to next NPC
                    # mark retaliation on the player (not needed here)
                    continue
                # Movement handling: only log if location actually changed
                if decision in (Action.MOVE_SHELTER, Action.MOVE_TOWARDS_SHELTER, Action.MOVE_RANDOM):
                    if npc.location is not prev_loc:
                        if decision == Action.MOVE_SHELTER:
                            self.pda.log(self._prefixed(f"{npc.display_name} moved to {npc.location.name} (shelter)", npc))
                        elif decision == Action.MOVE_TOWARDS_SHELTER:
                            self.pda.log(self._prefixed(f"{npc.display_name} moved toward shelter to {npc.location.name}", npc))
                        else:
                            self.pda.log(self._prefixed(f"{npc.display_name} moved to {npc.location.name}", npc))
                    else:
                        self.pda.log(self._prefixed(f"{npc.display_name} tried to move but stayed at {npc.location.name}", npc))
                elif decision == Action.SCAVENGE:
                    # Log search intent and attempt to scavenge; scavenge returns (item, added)
                    self.pda.log(self._prefixed(f"{npc.display_name} is searching the area...", npc))
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(self._prefixed(f"{npc.display_name} found a {found_item.name}!", npc))
                    elif found_item and not added:
                        self.pda.log(self._prefixed(f"{npc.display_name} found a {found_item.name} but couldn't carry it", npc))
                    else:
                        self.pda.log(self._prefixed(f"{npc.display_name} searched but found nothing", npc))
                else:
                    self.pda.log(self._prefixed(f"{npc.display_name} idles at {npc.location.name}", npc))
            else:
                # fallback for generic Entity: keep previous random behavior
                action_roll = random.random()
                if action_roll < 0.6:
                    moved = npc.move()
                    if moved:
                        self.pda.log(self._prefixed(f"{npc.display_name} moved to {npc.location.name}", npc))
                    else:
                        self.pda.log(self._prefixed(f"{npc.display_name} tried to move but is stuck at {npc.location.name}", npc))
                else:
                    # Scavenge attempt for generic Entity
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(self._prefixed(f"{npc.display_name} found a {found_item.name}!", npc))
                    elif found_item and not added:
                        self.pda.log(self._prefixed(f"{npc.display_name} found a {found_item.name} but couldn't carry it", npc))
                    else:
                        self.pda.log(self._prefixed(f"{npc.display_name} searched the area but found nothing", npc))

            # Environment effects
            mechanics.process_environment(npc, self.pda)
            # Anomaly check when in high-risk areas
            mechanics.check_anomaly(npc, self.pda)
                # per-NPC death handling moved to cleanup_dead()

        # Generic shelter defender enforcement: stationary defenders at any
        # location with `is_shelter=True` will attack hostile factions present.
        for loc in self.zone_map.locations.values():
            if not getattr(loc, 'is_shelter', False):
                continue
            defenders = [g for g in self.npcs if g.location and g.location.name == loc.name and getattr(g, 'is_stationary', False)]
            if not defenders:
                continue
            present = [n for n in list(self.npcs) if n.location and n.location.name == loc.name and getattr(n, 'health', 0) > 0]
            if not present:
                continue
            for defender in defenders:
                for target in list(present):
                    if defender is target:
                        continue
                    # skip same-faction targets
                    if getattr(defender, 'faction', None) == getattr(target, 'faction', None):
                        continue
                    # only attack factions that are hostile to the defender's faction
                    hostile = FACTION_HOSTILE.get(getattr(defender, 'faction', ''), [])
                    if getattr(target, 'faction', None) not in hostile:
                        continue
                    # don't attack dead or dying targets
                    if getattr(defender, 'health', 0) <= 0 or getattr(target, 'health', 0) <= 0:
                        continue
                    # apply damage
                    try:
                        prev_hp = getattr(target, 'last_health', getattr(target, 'health', 0))
                        target.health -= 50
                        try:
                            self.combat_hp_lost += 50
                        except Exception:
                            pass
                        # mark defender as having attacked this faction
                        try:
                            defender.hostile_actions.add(getattr(target, 'faction', None))
                        except Exception:
                            pass
                        self.pda.log(self._prefixed(f"{defender.display_name} shoots {target.display_name} for 50 damage (hp={target.health})", defender))
                        if target.health <= 0:
                            try:
                                self.handle_death(target)
                            except Exception:
                                pass
                        else:
                            try:
                                if prev_hp > 0 and (prev_hp - target.health) > (0.25 * prev_hp):
                                    self.attempt_retreat(target)
                            except Exception:
                                pass
                    except Exception:
                        pass

        # Global faction skirmish resolver across all locations
        for loc in self.zone_map.locations.values():
            # find present actors
            present = [n for n in self.npcs if n.location and n.location.name == loc.name]
            if not present:
                continue
            bandits = [p for p in present if getattr(p, 'faction', None) == 'Bandit']
            loners = [p for p in present if getattr(p, 'faction', None) == 'Loner']
            # include player if set on engine
            player_present = getattr(self, 'player', None) and getattr(self.player, 'location', None) and getattr(self.player, 'location', None).name == loc.name
            # Generalized hostile skirmish resolver: if any two hostile factions
            # are present, there's an 80% chance per tick of a skirmish.
            present_factions = {}
            for p in present:
                fac = getattr(p, 'faction', None)
                if fac not in present_factions:
                    present_factions[fac] = []
                present_factions[fac].append(p)

            hostile_pairs = []
            for fa, members_a in present_factions.items():
                for fb, members_b in present_factions.items():
                    if fa == fb or fa is None or fb is None:
                        continue
                    if fb in FACTION_HOSTILE.get(fa, []):
                        hostile_pairs.append((fa, fb))

            if hostile_pairs and random.random() < 0.8:
                # pick a random hostile pair
                attacker_fac, target_fac = random.choice(hostile_pairs)
                attackers = [p for p in present if getattr(p, 'faction', None) == attacker_fac]
                targets = [p for p in present if getattr(p, 'faction', None) == target_fac]
                # include player as a possible target if present and factions allow
                if player_present and getattr(self, 'player', None) and getattr(self.player, 'faction', None) == target_fac:
                    targets.append(self.player)
                if not attackers or not targets:
                    continue
                attacker = random.choice(attackers)
                target = random.choice(targets)
                if getattr(target, 'health', 1) <= 0 or getattr(attacker, 'health', 1) <= 0:
                    continue
                # SPECIAL DIPLOMACY: Military vs Loner is neutral unless in Military zone or Loner initiated
                try:
                    if attacker_fac == 'Military' and target_fac == 'Loner':
                        loc_owner = getattr(loc, 'owner', None)
                        loner_initiated = getattr(target, 'hostile_actions', set()) and 'Military' in getattr(target, 'hostile_actions', set())
                        if not (loc_owner == 'Military' or loner_initiated):
                            continue
                except Exception:
                    pass
                # damage determination
                dmg = 5
                try:
                    for it in getattr(attacker, 'inventory', Inventory()).items if hasattr(attacker, 'inventory') else []:
                        try:
                            from items import Weapon
                            if isinstance(it, Weapon):
                                dmg = getattr(it, 'damage', dmg)
                                break
                        except Exception:
                            pass
                except Exception:
                    pass
                # do not auto-attack the Player unless attacker hostile to player
                if getattr(target, 'faction', None) == 'Player' and not getattr(attacker, 'is_hostile_to_player', False):
                    pass
                else:
                    if getattr(loc, 'is_shelter', False):
                        # skip skirmishes inside shelters
                        pass
                    else:
                        # prevent friendly fire
                        if getattr(attacker, 'faction', None) == getattr(target, 'faction', None):
                            continue
                        # apply damage and bookkeeping
                        try:
                            prev_hp = getattr(target, 'last_health', getattr(target, 'health', 0))
                            target.health -= dmg
                            try:
                                self.combat_hp_lost += dmg
                            except Exception:
                                pass
                            # mark attacker as having initiated hostile action against the target's faction
                            try:
                                attacker.hostile_actions.add(getattr(target, 'faction', None))
                            except Exception:
                                pass
                            # set retaliation marker on victim
                            try:
                                target.pending_target = attacker
                            except Exception:
                                pass
                            self.pda.log(self._prefixed(f"Skirmish: {attacker.display_name} hits {target.display_name} for {dmg} dmg (hp={target.health})", attacker))
                            if getattr(target, 'health', 1) <= 0:
                                try:
                                    # credit kill to attacker
                                    if hasattr(attacker, 'kills'):
                                        attacker.kills += 1
                                except Exception:
                                    pass
                                if isinstance(target, NPC):
                                    try:
                                        self.handle_death(target)
                                    except Exception:
                                        pass
                                else:
                                    self.pda.log(self._prefixed(f"{target.display_name} has died.", target))
                            else:
                                try:
                                    if prev_hp > 0 and (prev_hp - target.health) > (0.25 * prev_hp):
                                        self.attempt_retreat(target)
                                except Exception:
                                    pass
                        except Exception:
                            pass

        # Dead NPCs are pruned at the start of the next tick via health-based pruning

        # Finalize: update last_health snapshot for next tick
        for n in self.npcs:
            try:
                n.last_health = getattr(n, 'health', 0)
            except Exception:
                pass

        

        # Squad processing: form/dissolve squads among idle stalkers
        try:
            self.process_squads()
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
                        except Exception:
                            pass
        except Exception:
            pass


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
        # SOUL OF THE ZONE: Hard faction quotas per level
        # Cordon: 6 Loners, 4 Bandits, 4 Military
        # Garbage: 4 Loners, 10 Bandits, 0 Military
        
        # Count current faction populations
        faction_counts = {'Loner': 0, 'Bandit': 0, 'Military': 0}
        for npc in self.engine.npcs:
            fac = getattr(npc, 'faction', None)
            if fac in faction_counts:
                faction_counts[fac] += 1
        
        # Determine if we can spawn more of any faction
        can_spawn = {}
        for fac, target in self.targets.items():
            if faction_counts.get(fac, 0) < target:
                can_spawn[fac] = True
        
        if not can_spawn:
            return
        
        # EDGE SPAWNING: Only spawn at nodes with transition_to != None
        zone = getattr(self, 'zone_map', None) or getattr(self.engine, 'zone_map', None)
        if not zone:
            return
        
        edge_locs = [l for name, l in zone.locations.items() if getattr(l, 'transition_to', None) is not None]
        if not edge_locs:
            return
        
        # Pick a random faction that needs spawning
        spawn_factions = [f for f in can_spawn.keys()]
        if not spawn_factions:
            return

        chosen_faction = random.choice(spawn_factions)

        # Gateways filtered by faction territory unless node explicitly owned by faction
        zone_name_lower = (getattr(zone, 'name', '') or '').lower()
        allowed_gateways = [l for l in edge_locs if (zone_name_lower in FACTION_TERRITORY.get(chosen_faction, [])) or getattr(l, 'owner', None) == chosen_faction]

        spawn_loc = None
        if allowed_gateways:
            spawn_loc = random.choice(allowed_gateways)
        else:
            # fallback: if there are owned nodes for this faction, spawn there (guards/spawn points)
            owned_nodes = [loc for loc in zone.locations.values() if getattr(loc, 'owner', None) == chosen_faction]
            if owned_nodes:
                spawn_loc = random.choice(owned_nodes)
            else:
                # nothing suitable to spawn at
                return

        from entities import generate_stalker_name, NPC
        new_name = generate_stalker_name()
        # stamp NPC with level name at birth
        assigned_level = getattr(spawn_loc, 'level_name', getattr(zone, 'name', None) or self.level)
        new_npc = NPC(new_name, level_name=assigned_level, faction=chosen_faction, location=spawn_loc)

        # If spawned at a gateway (transition_to present), find the nearest owned node for migration goal
        try:
            if getattr(spawn_loc, 'transition_to', None):
                owned = [loc for loc in zone.locations.values() if getattr(loc, 'owner', None) == chosen_faction]
                if owned:
                    best = None
                    best_len = None
                    for c in owned:
                        try:
                            path = zone.find_path(spawn_loc.name, c.name)
                        except Exception:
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
        except Exception:
            pass

        self.engine.npcs.append(new_npc)

        # PDA log must use NPC internal level_name and show goal info
        try:
            goal = new_npc.current_goal or {}
            gtype = goal.get('type', 'none')
            target = goal.get('target', 'none')
            self.engine.pda.log(f"[PDA] {new_npc.level_name} | {new_npc.name} ({new_npc.faction}) detected near {getattr(spawn_loc, 'name', 'unknown')}. Goal: {gtype} to {target}.")
        except Exception:
            pass
        try:
            print(f"DEBUG: SPAWNED {new_name} [{chosen_faction}] at {spawn_loc.name}")
        except Exception:
            pass

    def update(self) -> None:
        """New update() wrapper called each tick by the engine.

        Provides a lightweight debug line and delegates to the existing
        maintain_population behavior. Keeps spawn activity behind a single
        public method so the engine can call it safely.
        """
        try:
            try:
                print(f"DEBUG: ALife Spawner checking... Population: {len(self.engine.npcs)}/{self.engine.max_npcs}")
            except Exception:
                pass
            # delegate to legacy logic
            try:
                self.maintain_population()
            except Exception:
                pass
        except Exception:
            pass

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
