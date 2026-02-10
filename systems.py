from __future__ import annotations
import random
from typing import List
from entities import Entity, NPC, Action, generate_stalker_name, Inventory, Corpse
from world import ZoneMap
import mechanics
import uuid

from items import Item, AK74

# Faction relations: which factions are hostile to which
FACTION_HOSTILE = {
    'Bandit': ['Loner', 'Player'],
    'Loner': ['Bandit'],
    'Player': []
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

    def dump(self) -> List[str]:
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
            self.engine.npcs.append(npc)
        # Ensure Base has two stationary guards (once)
        base = self.zone_map.get_location('Base')
        if base:
            existing_names = {n.name for n in self.engine.npcs}
            guards = [("Guard Petrenko",), ("Guard Kuzma",)]
            for gname_tuple in guards:
                gname = gname_tuple[0]
                if gname not in existing_names:
                    guard = NPC(gname, location=base)
                    guard.faction = 'Loner'
                    # mark stationary so decision policy keeps them idle
                    guard.is_stationary = True
                    # equip a powerful weapon
                    try:
                        guard.inventory.add(AK74())
                    except Exception:
                        pass
                    self.engine.npcs.append(guard)


class SimulationEngine:
    """Runs A-Life: moves NPCs, handles scavenging, and logs events."""

    def __init__(self, npcs: List[Entity], zone_map: ZoneMap) -> None:
        self.npcs = npcs
        self.turn = 0
        self.pda = GlobalPDAFeed()
        self.zone_map = zone_map # store map reference for NPC desicions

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
                        self.pda.log(f"DEBUG: Dropped corpse {npc.name} at {actual_loc.name}. Total corpses there: {len(actual_loc.corpses)}")
                    except Exception:
                        pass
                except Exception:
                    pass
            else:
                try:
                    self.pda.log(f"{npc.name} has died (location unknown).")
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

    def tick(self) -> None:
        self.turn += 1
        # ensure PDA knows current turn immediately
        self.pda.set_turn(self.turn)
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

            # If this actor is an NPC and has a smarter decision method, use it.
            if isinstance(npc, NPC):
                # capture previous location for change detection
                prev_loc = npc.location
                decision = npc.decide_action(self.zone_map)
                # If this NPC is hostile to the player and shares the same location, fire at player
                if getattr(self, 'player', None) and getattr(npc, 'is_hostile_to_player', False) and npc.location and self.player.location and npc.location.name == self.player.location.name:
                    try:
                        dmg = npc.fire_at_player(self.player)
                        # apply damage to player and log
                        self.player.health -= dmg
                        self.pda.log(f"{npc.name} fires at Player for {dmg} dmg (hp={self.player.health})")
                        # if player died, log it (engine-level cleanup elsewhere)
                        if getattr(self.player, 'health', 1) <= 0:
                            self.pda.log("Player has died.")
                    except Exception:
                        pass
                    # NPC used its action to fire; continue to next NPC
                    continue
                # Movement handling: only log if location actually changed
                if decision in (Action.MOVE_SHELTER, Action.MOVE_TOWARDS_SHELTER, Action.MOVE_RANDOM):
                    if npc.location is not prev_loc:
                        if decision == Action.MOVE_SHELTER:
                            self.pda.log(f"{npc.name} moved to {npc.location.name} (shelter)")
                        elif decision == Action.MOVE_TOWARDS_SHELTER:
                            self.pda.log(f"{npc.name} moved toward shelter to {npc.location.name}")
                        else:
                            self.pda.log(f"{npc.name} moved to {npc.location.name}")
                    else:
                        self.pda.log(f"{npc.name} tried to move but stayed at {npc.location.name}")
                elif decision == Action.SCAVENGE:
                    # Log search intent and attempt to scavenge; scavenge returns (item, added)
                    self.pda.log(f"{npc.name} is searching the area...")
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(f"{npc.name} found a {found_item.name}!")
                    elif found_item and not added:
                        self.pda.log(f"{npc.name} found a {found_item.name} but couldn't carry it")
                    else:
                        self.pda.log(f"{npc.name} searched but found nothing")
                else:
                    self.pda.log(f"{npc.name} idles at {npc.location.name}")
            else:
                # fallback for generic Entity: keep previous random behavior
                action_roll = random.random()
                if action_roll < 0.6:
                    moved = npc.move()
                    if moved:
                        self.pda.log(f"{npc.name} moved to {npc.location.name}")
                    else:
                        self.pda.log(f"{npc.name} tried to move but is stuck at {npc.location.name}")
                else:
                    # Scavenge attempt for generic Entity
                    found_item, added = self.scavenge(npc)
                    if found_item and added:
                        self.pda.log(f"{npc.name} found a {found_item.name}!")
                    elif found_item and not added:
                        self.pda.log(f"{npc.name} found a {found_item.name} but couldn't carry it")
                    else:
                        self.pda.log(f"{npc.name} searched the area but found nothing")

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

        # Safe zone enforcement: Guards at Base will damage Bandits at Base
        base = self.zone_map.get_location('Base')
        if base:
            guards = [g for g in self.npcs if g.location and g.location.name == base.name and getattr(g, 'faction', None) == 'Loner' and g.name.startswith('Guard')]
            bandits = [b for b in list(self.npcs) if b.location and b.location.name == base.name and getattr(b, 'faction', None) is not None]
            if guards and bandits:
                for guard in guards:
                    for bandit in list(bandits):
                        # strict faction equality check: skip same-faction targets
                        if getattr(guard, 'faction', None) == getattr(bandit, 'faction', None):
                            continue
                        # don't engage if attacker or target dead
                        if getattr(guard, 'health', 0) <= 0 or getattr(bandit, 'health', 0) <= 0:
                            continue
                        # If guard is in a shelter, only skip firing when attacker and target share faction
                        if getattr(guard.location, 'is_shelter', False) and getattr(guard, 'faction', None) == getattr(bandit, 'faction', None):
                            continue
                        # only shoot factions that are hostile to the guard's faction
                        hostile = FACTION_HOSTILE.get(getattr(guard, 'faction', ''), [])
                        if getattr(bandit, 'faction', None) not in hostile:
                            continue
                        # apply damage
                        bandit.health -= 50
                        self.pda.log(f"{guard.name} shoots {bandit.name} for 50 damage (hp={bandit.health})")
                        if bandit.health <= 0:
                            try:
                                self.handle_death(bandit)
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
            if bandits and (loners or player_present):
                # 30% chance for skirmish at this location
                if random.random() < 0.3:
                        # attacker is a random bandit
                        attacker = random.choice(bandits)
                        # choose target: prefer loner, else player
                        possible_targets = loners.copy()
                        if player_present:
                            possible_targets.append(self.player)
                        if not possible_targets:
                            continue
                        target = random.choice(possible_targets)
                        # If target already died earlier in this tick, skip
                        if getattr(target, 'health', 1) <= 0:
                            continue
                        # damage based on attacker's weapon or default 5
                        dmg = 5
                        for it in getattr(attacker, 'inventory', Inventory()).items if hasattr(attacker, 'inventory') else []:
                            try:
                                from items import Weapon
                                if isinstance(it, Weapon):
                                    dmg = getattr(it, 'damage', dmg)
                                    break
                            except Exception:
                                pass
                        # apply only if both attacker and target alive and different factions
                        if getattr(attacker, 'health', 0) > 0 and getattr(target, 'health', 0) > 0 and getattr(attacker, 'faction', None) != getattr(target, 'faction', None):
                            # do not auto-attack the Player unless the attacker is already hostile
                            if getattr(target, 'faction', None) == 'Player' and not getattr(attacker, 'is_hostile_to_player', False):
                                continue
                            # skip skirmishes inside shelters
                            if getattr(loc, 'is_shelter', False):
                                continue
                            target.health -= dmg
                            self.pda.log(f"Skirmish: {attacker.name} hits {target.name} for {dmg} dmg (hp={target.health})")
                            if getattr(target, 'health', 1) <= 0:
                                # centralize death handling
                                if isinstance(target, NPC):
                                    try:
                                        self.handle_death(target)
                                    except Exception:
                                        pass
                                else:
                                    self.pda.log(f"{target.name} has died.")

        # Dead NPCs are pruned at the start of the next tick via health-based pruning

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
