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

        If `level_name` is provided, include entries that reference that level
        or entries that appear to be global/system messages (i.e., they do not
        contain any known location names from the current zone_map). This
        prevents the PDA from hiding global feedback while still focusing on
        the current level's activity.
        """
        if not level_name:
            return list(self.feed)

        try:
            loc_names = set()
            if hasattr(self, 'engine') and getattr(self.engine, 'zone_map', None):
                try:
                    loc_names = set(self.engine.zone_map.locations.keys())
                except Exception:
                    loc_names = set()
            out = []
            for e in self.feed:
                try:
                    # include if explicit mention of the current level
                    if level_name in e:
                        out.append(e)
                        continue
                    # include if message does not mention any known location -> treat as global
                    if not any(loc in e for loc in loc_names):
                        out.append(e)
                except Exception:
                    out.append(e)
            return out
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
            npc = NPC(name, location=loc)
            npc.faction = faction
            # assign home shelter for camp and military base actors
            if loc.name in ("The Camp", "Military Base"):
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
                        if 'Checkpoint' in self.zone_map.locations:
                            route.append('Checkpoint')
                        if 'Crossroads' in self.zone_map.locations:
                            route.append('Crossroads')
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
        self.turn = 0
        self.pda = GlobalPDAFeed()
        # track damage sources for reporting
        self.anomaly_hp_lost = 0
        self.combat_hp_lost = 0
        self.zone_map = zone_map # store map reference for NPC desicions
        # give PDA a backref so other systems can increment counters
        try:
            self.pda.engine = self
        except Exception:
            pass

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
                        self.pda.log(f"DEBUG: Dropped corpse {npc.display_name} at {actual_loc.name}. Total corpses there: {len(actual_loc.corpses)}")
                    except Exception:
                        pass
                except Exception:
                    pass
            else:
                try:
                    self.pda.log(f"{npc.display_name} has died (location unknown).")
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
                self.pda.log(f"{victim.display_name} breaks contact and retreats to {dest.name}!")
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

    def tick(self) -> None:
        self.turn += 1
        # ensure PDA knows current turn immediately
        self.pda.set_turn(self.turn)
        # snapshot previous health for break-contact detection
        for n in self.npcs:
            try:
                n.last_health = getattr(n, 'health', 0)
            except Exception:
                pass
        # Handle deaths and prune dead NPCs: drop corpses at last-known location before removal
        dead_npcs = [n for n in self.npcs if getattr(n, 'health', 0) <= 0]
        for dead in dead_npcs:
            try:
                self.handle_death(dead)
            except Exception:
                pass
        # prune dead NPCs from active list (handle_death already removes, but ensure consistency)
        self.npcs = [n for n in self.npcs if getattr(n, 'health', 0) > 0]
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
                        self.pda.log(f"{npc.display_name} retaliates against {pending.display_name} for {dmg} dmg (hp={pending.health})")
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
                        self.pda.log(f"{npc.display_name} fires at {player_label} for {dmg} dmg (hp={self.player.health})")
                        # if player died, log it (engine-level cleanup elsewhere)
                        if getattr(self.player, 'health', 1) <= 0:
                            self.pda.log("Player has died.")
                    except Exception:
                        pass
                    # NPC used its action to fire; continue to next NPC
                    # mark retaliation on the player (not needed here)
                    continue
                # Movement handling: only log if location actually changed
                if decision in (Action.MOVE_SHELTER, Action.MOVE_TOWARDS_SHELTER, Action.MOVE_RANDOM):
                    if npc.location is not prev_loc:
                        if decision == Action.MOVE_SHELTER:
                            self.pda.log(f"{npc.display_name} moved to {npc.location.name} (shelter)")
                        elif decision == Action.MOVE_TOWARDS_SHELTER:
                            self.pda.log(f"{npc.display_name} moved toward shelter to {npc.location.name}")
                        else:
                            self.pda.log(f"{npc.display_name} moved to {npc.location.name}")
                    else:
                        self.pda.log(f"{npc.display_name} tried to move but stayed at {npc.location.name}")
                elif decision == Action.SCAVENGE:
                    # Log search intent and attempt to scavenge; scavenge returns (item, added)
                    self.pda.log(f"{npc.display_name} is searching the area...")
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(f"{npc.display_name} found a {found_item.name}!")
                    elif found_item and not added:
                        self.pda.log(f"{npc.display_name} found a {found_item.name} but couldn't carry it")
                    else:
                        self.pda.log(f"{npc.display_name} searched but found nothing")
                else:
                    self.pda.log(f"{npc.display_name} idles at {npc.location.name}")
            else:
                # fallback for generic Entity: keep previous random behavior
                action_roll = random.random()
                if action_roll < 0.6:
                    moved = npc.move()
                    if moved:
                        self.pda.log(f"{npc.display_name} moved to {npc.location.name}")
                    else:
                        self.pda.log(f"{npc.display_name} tried to move but is stuck at {npc.location.name}")
                else:
                    # Scavenge attempt for generic Entity
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(f"{npc.display_name} found a {found_item.name}!")
                    elif found_item and not added:
                        self.pda.log(f"{npc.display_name} found a {found_item.name} but couldn't carry it")
                    else:
                        self.pda.log(f"{npc.display_name} searched the area but found nothing")

            # Environment effects
            mechanics.process_environment(npc, self.pda)
            # Anomaly check when in high-risk areas
            mechanics.check_anomaly(npc, self.pda)
            # Check for death and handle it
            if getattr(npc, 'health', 1) <= 0:
                try:
                    self.handle_death(npc)
                except Exception:
                    pass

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
                        self.pda.log(f"{defender.display_name} shoots {target.display_name} for 50 damage (hp={target.health})")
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
                            self.pda.log(f"Skirmish: {attacker.display_name} hits {target.display_name} for {dmg} dmg (hp={target.health})")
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
                                    self.pda.log(f"{target.display_name} has died.")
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
