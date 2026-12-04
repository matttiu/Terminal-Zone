"""Keeping each map inhabited.

Every map declares its own population in its own JSON: how many of which
templates belong there, which nodes migrants arrive at, and what wildlife
recurs. This module reconciles that declaration with reality each turn, and it
never learns a map or faction name to do it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..content.registry import Content
from ..model.balance import Balance
from ..model.world import Location, ZoneMap
from ..rng import Rng
from .actors import Npc
from .spawner import Spawner


@dataclass
class ReinforcementOrder:
    """A spawn queued to happen a few turns after something provoked it."""

    turn: int
    template_id: str
    map_id: str
    location_id: str
    count: int


@dataclass
class PopulationChange:
    """What one maintenance pass did, for the caller to log."""

    spawned: list[Npc] = field(default_factory=list)
    despawned: list[Npc] = field(default_factory=list)

    @property
    def happened(self) -> bool:
        return bool(self.spawned or self.despawned)


class Population:
    """Quota enforcement, ambient wildlife, and reinforcement scheduling."""

    def __init__(self, content: Content, rng: Rng, spawner: Spawner, balance: Balance) -> None:
        self.content = content
        self.rng = rng
        self.spawner = spawner
        self.balance = balance
        self.orders: list[ReinforcementOrder] = []
        # When each missing setpiece becomes eligible to return, keyed by
        # (map id, location id, template id).
        self._setpiece_due: dict[tuple[str, str, str], int] = {}

    # --- initial placement ---
    def seed(self, zone: ZoneMap, keep_clear=None) -> list[Npc]:
        """Place a map's named residents, fill its quotas, and add its wildlife.

        ``keep_clear`` is a predicate ``(location, template) -> bool``: where it
        holds, that template is not seeded. The engine uses it to give the
        player a quiet first step.
        """
        created: list[Npc] = []
        self._keep_clear = keep_clear
        for location in zone:
            for directive in location.spawns:
                for _ in range(self.rng.randint(*directive.count)):
                    created.append(self.spawner.create(directive.template, location, zone))

        for template_id, quota in zone.quotas.items():
            for _ in range(quota):
                spawn_point = self._seed_point(zone, template_id)
                if spawn_point is None:
                    break
                created.append(self.spawner.create(template_id, spawn_point, zone))

        created.extend(self._ambient(zone, created, force=True))
        self._keep_clear = None
        return created

    # --- per-turn upkeep ---
    def maintain(
        self, zone: ZoneMap, npcs: list[Npc], turn: int, protect: Location | None = None,
        ambient_scale: float = 1.0,
    ) -> PopulationChange:
        """Bring one map back to its declared population."""
        change = PopulationChange()
        if not self.balance.population.enabled:
            return change

        here = [npc for npc in npcs if npc.alive and npc.map_id == zone.id]
        counts = self._counts(here)
        allowance = self._allowance(zone)
        budget = self.balance.population.max_spawns_per_check
        room = self.balance.world.max_global_npcs - len([n for n in npcs if n.alive])

        for template_id, quota in zone.quotas.items():
            deficit = quota - counts.get(template_id, 0)
            while deficit > 0 and budget > 0 and room > 0:
                spawn_point = self._spawn_point(zone, template_id, here + change.spawned, protect)
                if spawn_point is None:
                    break
                npc = self.spawner.create(template_id, spawn_point, zone)
                change.spawned.append(npc)
                deficit -= 1
                budget -= 1
                room -= 1

        # Cull against every template actually present, not just the ones this
        # map has a quota for. Migrants arrive from other maps under templates
        # this one never lists, and without this they accumulate forever.
        if self.balance.population.despawn_over_quota:
            tolerance = self.balance.population.migrant_tolerance
            for template_id, count in counts.items():
                permitted = allowance.get(template_id, 0)
                if permitted == 0:
                    permitted = tolerance
                excess = count - permitted
                if excess > 0:
                    change.despawned.extend(
                        self._pick_despawns(here, template_id, excess, protect)
                    )

        # Named residents always come back; wildlife only fills what room the
        # global cap leaves.
        change.spawned.extend(self._respawn_setpieces(zone, here, turn))
        change.spawned.extend(
            self._ambient(zone, here + change.spawned, protect=protect, scale=ambient_scale, room=room)
        )
        return change

    def _respawn_setpieces(self, zone: ZoneMap, here: list[Npc], turn: int) -> list[Npc]:
        """Re-establish a map's named residents once their cooldown has passed.

        A trader or garrison the Zone wiped out comes back on the schedule the
        map author set, so losing one is a setback rather than a dead end.
        """
        created: list[Npc] = []
        for location in zone:
            for directive in location.spawns:
                if directive.respawn_turns <= 0:
                    continue
                key = (zone.id, location.id, directive.template)
                # Counted across the whole map, not just this node: a garrison
                # that stepped next door is still on station, and counting by
                # node would quietly clone it.
                present = sum(1 for npc in here if npc.template.id == directive.template)
                if present >= directive.minimum:
                    self._setpiece_due.pop(key, None)
                    continue
                due = self._setpiece_due.get(key)
                if due is None:
                    self._setpiece_due[key] = turn + directive.respawn_turns
                    continue
                if turn < due:
                    continue
                del self._setpiece_due[key]
                for _ in range(directive.minimum - present):
                    created.append(self.spawner.create(directive.template, location, zone))
        return created

    def _ambient(
        self,
        zone: ZoneMap,
        existing: list[Npc],
        force: bool = False,
        protect: Location | None = None,
        scale: float = 1.0,
        room: int | None = None,
    ) -> list[Npc]:
        """Roll each map's ambient spawn rules over the nodes they apply to.

        The player's own node is skipped so wildlife walks in from next door
        rather than appearing in the middle of the room.
        """
        created: list[Npc] = []
        for rule in zone.ambient_spawns:
            keep_clear = getattr(self, "_keep_clear", None) if force else None
            for location in zone.with_any_tag(rule.tags):
                if protect is not None and location.id == protect.id:
                    continue
                if keep_clear is not None and any(
                    keep_clear(location, self.content.template(t)) for t, _w in rule.templates
                ):
                    continue
                present = sum(
                    1 for npc in existing
                    if npc.alive and npc.location_id == location.id
                    and npc.template.id in {template for template, _ in rule.templates}
                )
                if present >= rule.max_per_node:
                    continue
                if not force and not self.rng.chance(rule.chance * scale):
                    continue
                wanted = self.rng.randint(*rule.count)
                for _ in range(min(wanted, rule.max_per_node - present)):
                    if room is not None and len(created) >= room:
                        return created
                    template_id = self.rng.weighted(list(rule.templates))
                    if template_id is None:
                        continue
                    created.append(self.spawner.create(template_id, location, zone))
        return created

    # --- reinforcements ---
    def request_reinforcement(self, victim: Npc, turn: int) -> ReinforcementOrder | None:
        """Queue backup when a faction the content watches loses someone."""
        rules = self.balance.combat.reinforcement
        if not rules.enabled or victim.faction not in rules.on_death_of_factions:
            return None
        if victim.location is None:
            return None
        order = ReinforcementOrder(
            turn=turn + self.rng.randint(*rules.delay_turns),
            template_id=victim.template.id,
            map_id=victim.location.map_id,
            location_id=victim.location.id,
            count=self.rng.randint(*rules.count),
        )
        self.orders.append(order)
        return order

    def due_reinforcements(self, turn: int, zones: dict[str, ZoneMap], npcs: list[Npc]) -> list[Npc]:
        """Spawn any queued reinforcements whose turn has come."""
        created: list[Npc] = []
        room = self.balance.world.max_global_npcs - len([n for n in npcs if n.alive])
        for order in [o for o in self.orders if o.turn <= turn]:
            self.orders.remove(order)
            zone = zones.get(order.map_id)
            if zone is None:
                continue
            location = zone.get(order.location_id)
            if location is None:
                continue
            for _ in range(min(order.count, max(0, room))):
                created.append(self.spawner.create(order.template_id, location, zone))
                room -= 1
        return created

    # --- helpers ---
    def _counts(self, npcs: list[Npc]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for npc in npcs:
            counts[npc.template.id] = counts.get(npc.template.id, 0) + 1
        return counts

    def _allowance(self, zone: ZoneMap) -> dict[str, int]:
        """How many of each template this map is supposed to hold.

        Quotas plus the setpieces its locations place, so a market's garrison is
        not mistaken for surplus and culled.
        """
        allowance = dict(zone.quotas)
        for location in zone:
            for directive in location.spawns:
                allowance[directive.template] = (
                    allowance.get(directive.template, 0) + directive.minimum
                )
        return allowance

    def _seed_point(self, zone: ZoneMap, template_id: str) -> Location | None:
        """Where a template starts when the world is first built.

        A cold start should look lived-in rather than stacking a faction's whole
        quota on the one node it owns, so seeding scatters people across every
        node their faction would not be shot on sight in. Their tether walks them
        home from there over the first few turns.
        """
        template = self.content.template(template_id)
        factions = self.content.factions
        keep_clear = getattr(self, "_keep_clear", None)
        candidates = [loc for loc in zone if not (keep_clear and keep_clear(loc, template))] or list(zone)
        welcome = [loc for loc in candidates if self._welcome(loc, template.faction)]
        tolerable = [
            location for location in candidates
            if not location.owner or not factions.is_hostile(location.owner, template.faction)
        ]
        return self.rng.choice(welcome or tolerable or candidates)

    def _welcome(self, location: Location, faction: str) -> bool:
        """Unclaimed ground, or ground held by this faction or its allies.

        Merely not-hostile is not enough: a neutral army patrol has no business
        appearing in the middle of somebody else's camp.
        """
        if not location.owner or location.owner == faction:
            return True
        return self.content.factions.is_allied(location.owner, faction)

    def _spawn_point(
        self,
        zone: ZoneMap,
        template_id: str,
        existing: list[Npc],
        protect: Location | None = None,
    ) -> Location | None:
        """Where a migrant of this template walks in.

        Preference order: a node its faction owns, then a node the map tagged as
        a spawn point, then anywhere. The player's own node is skipped so people
        never materialise in front of them.
        """
        template = self.content.template(template_id)
        owned = zone.owned_by(template.faction)
        tagged = [
            loc for loc in zone.with_any_tag(zone.spawn_tags)
            if self._welcome(loc, template.faction)
        ]
        welcome = [loc for loc in zone if self._welcome(loc, template.faction)]
        for pool in (owned, tagged, welcome, list(zone)):
            candidates = [
                loc for loc in pool
                if protect is None or loc.id != protect.id
            ]
            if candidates:
                return self.rng.choice(candidates)
        return None

    def _pick_despawns(
        self, npcs: list[Npc], template_id: str, excess: int, protect: Location | None
    ) -> list[Npc]:
        """Quietly retire surplus NPCs the player cannot currently see.

        Unique NPCs and anyone standing with the player are never removed, so
        traders stay put and nobody vanishes mid-conversation.
        """
        candidates = [
            npc for npc in npcs
            if npc.template.id == template_id
            and not npc.template.unique
            and not npc.role.stationary
            and (protect is None or npc.location_id != protect.id)
        ]
        return candidates[:excess]
