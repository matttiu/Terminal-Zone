from __future__ import annotations
import random
from typing import List
from entities import Entity, NPC, Action, generate_stalker_name
from world import ZoneMap
import mechanics
import uuid

from items import Item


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


class SimulationEngine:
    """Runs A-Life: moves NPCs, handles scavenging, and logs events."""

    def __init__(self, npcs: List[Entity], zone_map: ZoneMap) -> None:
        self.npcs = npcs
        self.turn = 0
        self.pda = GlobalPDAFeed()
        self.zone_map = zone_map # store map reference for NPC desicions

    def tick(self) -> None:
        self.turn += 1
        self.pda.set_turn(self.turn)
        # Iterate through every NPC currently tracked by the engine
        for npc in list(self.npcs):
            # ensure uid exists for bookkeeping (but don't de-duplicate)
            if not getattr(npc, 'uid', None):
                npc.uid = str(uuid.uuid4())
            if not npc.location:
                continue

            # If this actor is an NPC and has a smarter decision method, use it.
            if isinstance(npc, NPC):
                # capture previous location for change detection
                prev_loc = npc.location
                decision = npc.decide_action(self.zone_map)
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
                        self.pda.log(f"{npc.name} found nothing")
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
                    # Scavenge attempt
                    found = self.scavenge(npc)
                    if found:
                        self.pda.log(f"{npc.name} scavenged and found: {found}")
                    else:
                        self.pda.log(f"{npc.name} scavenged but found nothing")

            # Environment effects
            mechanics.process_environment(npc, self.pda)
            # Anomaly check when in high-risk areas
            mechanics.check_anomaly(npc, self.pda)
            # Check for death
            if getattr(npc, 'health', 1) <= 0:
                self.pda.log(f"{npc.name} has died.")
                try:
                    self.npcs.remove(npc)
                except ValueError:
                    pass

    def scavenge(self, npc: Entity):
        # Use location's scavenge method if available
        if not npc.location:
            return (None, False)
        if hasattr(npc.location, "scavenge"):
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
