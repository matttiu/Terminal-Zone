"""NPC decision making.

This module contains no thresholds, no faction names and no location names. It
reads the :class:`Role` attached to an NPC and acts on what that role's content
says. Changing how bandits behave is an edit to ``entities.json``; changing how
*any* role can behave is an edit here.

The decision order is fixed and deliberate: stay alive, obey your leash, honour
your commitment, then pick something new to do.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping

from ..content.registry import Content
from ..model.items import Item, ItemDef
from ..model.world import Location, ZoneMap
from ..rng import Rng
from .actors import Npc


@dataclass
class WorldView:
    """Everything the AI is allowed to know about the world this tick."""

    zone: ZoneMap
    content: Content
    rng: Rng
    occupancy: Mapping[str, list[Npc]]
    scavenge: Callable[[Npc, Location], Item | None]
    report: Callable[[str, str, Npc], None] | None = None
    # A storm is coming or here: everyone who can move heads for shelter.
    storm_alert: bool = False

    def occupants(self, location: Location) -> list[Npc]:
        return self.occupancy.get(location.id, [])

    def note(self, category: str, text: str, npc: Npc) -> None:
        """Log something the player might later hear about."""
        if self.report is not None:
            self.report(category, text, npc)

    def hostile_count(self, location: Location, faction: str) -> int:
        factions = self.content.factions
        return sum(
            1 for other in self.occupants(location)
            if other.alive and factions.is_hostile(other.faction, faction)
        )


class Brain:
    """Applies a role's behaviour data to one NPC per tick."""

    def __init__(self, content: Content, rng: Rng) -> None:
        self.content = content
        self.rng = rng

    # --- entry point ---
    def decide(self, npc: Npc, view: WorldView) -> str:
        """Advance one NPC by one tick. Returns a short label for logging."""
        if not npc.alive or npc.location is None:
            return "down"

        role = npc.role
        survival = role.survival

        if role.can_use_items:
            used = self._self_care(npc)
            if used:
                return used

        if (
            survival.retreat_below_health > 0
            and npc.health < survival.retreat_below_health
            and npc.retreat_ticks <= 0
        ):
            npc.retreat_ticks = survival.retreat_ticks
            npc.clear_goal()

        if (
            view.storm_alert and role.can_move and not npc.location.storm_proof
            and not npc.template.hazard_immune
        ):
            if self._step_to_shelter(npc, view):
                return "running from the storm"

        if npc.retreat_ticks <= 0 and self._holding_ground(npc):
            return "fighting"

        if npc.retreat_ticks > 0:
            npc.retreat_ticks -= 1
            if role.can_move and self._step_to_shelter(npc, view):
                return "retreating"
            return "holed up"

        if role.loots_corpses:
            looted = self._loot_here(npc, view)
            if looted:
                return looted

        if not role.can_move:
            return "idle"

        if self._wants_shelter(npc) and view.rng.chance(survival.seek_shelter_chance):
            if self._step_to_shelter(npc, view):
                return "seeking shelter"

        if self._wants_to_offload(npc):
            sold = self._trade_here(npc, view)
            if sold:
                return sold
            if self._step_toward_tags(npc, view, role.trade.target_tags):
                return "hauling to market"

        crossed = self._migrate(npc, view)
        if crossed:
            return crossed

        leashed = self._enforce_tether(npc, view)
        if leashed:
            return leashed

        if npc.goal and npc.goal_ticks > 0:
            return self._pursue(npc, view)

        return self._choose_goal(npc, view)

    def _holding_ground(self, npc: Npc) -> bool:
        """In a fight and not leaving it: the target is still in the room."""
        target = npc.target
        if target is None or not target.alive or target.location is not npc.location:
            return False
        holds = npc.role.holds_ground
        if holds is None:
            holds = self.content.balance.combat.npcs_hold_ground
        return holds

    # --- self preservation ---
    def _self_care(self, npc: Npc) -> str | None:
        """Use a carried item when the role's thresholds say to.

        Which item qualifies is inferred from its effects, not its id, so a mod's
        new bandage works without the engine being told about it.
        """
        survival = npc.role.survival
        if npc.bleeding > 0:
            item = self._find_by_effect(npc, "stop_bleeding")
            if item is not None:
                return f"used {self._consume(npc, item)}"
        if survival.use_healing_below_health > 0 and npc.health < survival.use_healing_below_health:
            item = self._find_by_effect(npc, "heal")
            if item is not None:
                return f"used {self._consume(npc, item)}"
        if npc.rads > survival.use_rad_cure_above_rads:
            item = self._find_by_effect(npc, "reduce_rads")
            if item is not None:
                return f"used {self._consume(npc, item)}"
        return None

    def _find_by_effect(self, npc: Npc, op: str) -> Item | None:
        for item in npc.inventory:
            definition: ItemDef = item.definition
            if definition.consume_on_use and any(effect.op == op for effect in definition.effects):
                return item
        return None

    def _consume(self, npc: Npc, item: Item) -> str:
        from ..model.items import apply_effects

        apply_effects(item, npc, _ActorRules(npc.max_health))
        if item.definition.stackable and item.count > 1:
            item.count -= 1
        else:
            npc.inventory.remove(item)
        return item.name

    def _wants_shelter(self, npc: Npc) -> bool:
        survival = npc.role.survival
        if survival.seek_shelter_chance <= 0:
            return False
        return (
            (survival.seek_shelter_below_health > 0 and npc.health < survival.seek_shelter_below_health)
            or npc.rads > survival.seek_shelter_above_rads
        )

    def _wants_to_offload(self, npc: Npc) -> bool:
        """Whether it is worth the walk to a trader.

        Weight alone is a poor trigger: looted kit is mostly ammunition, so an
        NPC could strip a dozen bodies and still be light. What actually sends a
        stalker to market is having something worth money on them.
        """
        role = npc.role
        if not (role.can_trade and role.trade.enabled):
            return False
        if npc.inventory.load_ratio > role.trade.offload_above_weight_ratio:
            return True
        threshold = role.trade.offload_above_value
        return threshold > 0 and self._sellable_value(npc) >= threshold

    def _sellable_value(self, npc: Npc) -> int:
        return sum(
            item.value for item in npc.inventory if not self._is_kept(npc, item)
        )

    # --- scavenging the dead ---
    def _loot_here(self, npc: Npc, view: WorldView) -> str | None:
        """Strip a body at this node.

        This is what keeps gear circulating instead of piling up: a firefight
        leaves kit on the ground, and whoever walks past next is carrying it an
        hour later.
        """
        location = npc.location
        corpses = [corpse for corpse in location.corpses if not corpse.is_empty]
        if not corpses:
            return None

        corpse = corpses[0]
        taken: list[str] = []
        if corpse.cash:
            npc.money += corpse.cash
            corpse.money = 0
            taken.append("cash")
        for item in list(corpse.items):
            if npc.inventory.add(item):
                corpse.items.remove(item)
                taken.append(item.name)
            else:
                break
        if corpse.is_empty:
            location.corpses.remove(corpse)
        if not taken:
            return None

        npc.equip_best_weapon()
        npc.wear_best_armor()
        view.note(
            "scavenge",
            f"{npc.display_name} strips {corpse.name} at {location.name}.",
            npc,
        )
        return f"looted {taken[0]}"

    # --- doing business ---
    def _trade_here(self, npc: Npc, view: WorldView) -> str | None:
        """Sell surplus to a trader standing at this node.

        The NPC keeps its weapon, its ammunition and its medicine, and sells the
        rest. Money changes hands both ways, so a trader's shelf is stocked by
        what the Zone actually killed rather than by a respawn table alone.
        """
        role = npc.role
        if not role.trade.sells_at_market:
            return None

        factions = view.content.factions
        traders = [
            other for other in view.occupants(npc.location)
            if other.is_trader and other.alive and other is not npc
            and not factions.is_hostile(other.faction, npc.faction)
        ]
        if not traders:
            return None
        trader = traders[0]
        economy = view.content.balance.economy

        sold: list[str] = []
        earned = 0
        profile = trader.template.trade
        # Locals leave part of the purse alone, so the player can still sell.
        reserve = int((profile.purse if profile else 0) * economy.trader_reserve)
        for item in list(npc.inventory):
            if self._is_kept(npc, item):
                continue
            rate = profile.rate_for(item.id, item.definition.category) if profile else 1.0
            price = int(round(economy.sell_price(item.definition.value) * rate)) * item.count
            if price <= 0 or trader.money - price < reserve:
                continue
            npc.inventory.remove(item)
            trader.money -= price
            npc.money += price
            earned += price
            sold.append(item.name)
            for existing in trader.stock:
                if existing.merge(item):
                    break
            else:
                trader.stock.append(item)

        if role.trade.restock_ammo:
            self._buy_ammo(npc, trader, view)

        if not sold:
            return None
        view.note(
            "trade",
            f"{npc.display_name} sold {len(sold)} item(s) to {trader.display_name} "
            f"for {earned} {economy.currency_name}.",
            npc,
        )
        return f"sold {sold[0]}"

    def _is_kept(self, npc: Npc, item: Item) -> bool:
        """Whether an NPC refuses to sell something it is relying on."""
        definition = item.definition
        if item is npc.equipped_weapon:
            return True
        if definition.category == "ammo":
            weapon = npc.equipped_weapon
            return weapon is None or weapon.definition.weapon.ammo == definition.id
        if definition.is_armor:
            return item in npc.worn_items()
        return definition.consume_on_use and any(
            effect.op in ("heal", "reduce_rads") for effect in definition.effects
        )

    def _buy_ammo(self, npc: Npc, trader: Npc, view: WorldView) -> None:
        """Spend some earnings on rounds for the weapon actually carried."""
        weapon = npc.equipped_weapon
        if weapon is None or weapon.definition.weapon.ammo is None:
            return
        ammo_id = weapon.definition.weapon.ammo
        economy = view.content.balance.economy
        for item in list(trader.stock):
            if item.id != ammo_id:
                continue
            unit = economy.buy_price(item.definition.value)
            if unit <= 0:
                return
            wanted = min(item.count, npc.money // unit, weapon.definition.weapon.magazine)
            if wanted <= 0:
                return
            purchase = item.split(wanted)
            if not npc.inventory.add(purchase):
                item.merge(purchase)
                return
            npc.money -= unit * wanted
            trader.money += unit * wanted
            if item.count <= 0:
                trader.stock.remove(item)
            return

    # --- leaving the level ---
    def _migrate(self, npc: Npc, view: WorldView) -> str | None:
        """Occasionally walk off the edge of the map and into the next one.

        Migration is what stops each level being a sealed terrarium. An NPC that
        reaches a border crossing steps through, re-anchors on the far side, and
        from then on belongs to that map's population.
        """
        migration = npc.role.migration
        if not migration.enabled or npc.health < migration.min_health:
            return None

        # Already standing on a border: take it.
        if npc.location.is_gateway and npc.goal == "migrate":
            far_side = view.content.resolve_transition(npc.location)
            if far_side is not None:
                origin = npc.location.name
                npc.location = far_side
                npc.home_id = None
                npc.clear_goal()
                view.note(
                    "world",
                    f"{npc.display_name} left {origin} for "
                    f"{view.content.zone(far_side.map_id).name}.",
                    npc,
                )
                return "crossed the border"

        if npc.goal == "migrate" and npc.goal_target:
            if self._step_toward(npc, view, npc.goal_target):
                return "heading for the border"
            npc.clear_goal()
            return None

        if not view.rng.chance(migration.chance):
            return None
        gateways = [gate for gate in view.zone.gateways() if self._is_acceptable(npc, view, gate)]
        if not gateways:
            return None
        target = view.rng.choice(gateways)
        npc.set_goal("migrate", target.id, 0)
        if npc.location_id == target.id:
            return None
        return "heading for the border" if self._step_toward(npc, view, target.id) else None

    # --- tether ---
    def _enforce_tether(self, npc: Npc, view: WorldView) -> str | None:
        """Pull an NPC back toward the node it calls home.

        A strict tether (guards) always walks home. A loose one only starts
        pulling once the NPC is at or beyond its allowed distance.
        """
        tether = npc.role.tether
        if npc.home_id is None:
            # A migrant that just crossed a border has no home on this side yet.
            npc.home_id = self._find_home(npc, view)
        if not npc.home_id or npc.home_id == npc.location_id:
            return None
        distance = view.zone.distance(npc.location_id, npc.home_id)
        if distance is None:
            return None

        if tether.strict or distance > tether.max_distance:
            if self._step_toward(npc, view, npc.home_id):
                npc.clear_goal()
                return "returning home"
            return None

        if distance == tether.max_distance and view.rng.chance(tether.return_chance_at_edge):
            if self._step_toward(npc, view, npc.home_id):
                npc.clear_goal()
                return "drifting home"
        return None

    def _find_home(self, npc: Npc, view: WorldView) -> str | None:
        """Anchor an NPC to the nearest node its faction holds on this map."""
        owned = view.zone.owned_by(npc.faction)
        if not owned:
            return npc.location_id
        nearest = view.zone.nearest(npc.location_id, owned)
        return nearest.id if nearest else npc.location_id

    # --- goals ---
    def _choose_goal(self, npc: Npc, view: WorldView) -> str:
        """Roll a new goal from the role's weights for the current situation."""
        at_home = npc.home_id is not None and npc.location_id == npc.home_id
        weights = npc.role.weights_for(at_home=at_home, in_shelter=npc.location.shelter)
        goal_id = view.rng.weighted(list(weights.items()))
        if goal_id is None:
            return "idle"

        goal = npc.role.goal(goal_id)
        if goal is None:
            return "idle"

        target = self._pick_target(npc, view, goal)
        npc.set_goal(goal_id, target, goal.commit_ticks)
        return self._pursue(npc, view)

    def _pick_target(self, npc: Npc, view: WorldView, goal) -> str | None:
        """Choose where a goal happens, from its tags rather than a node name."""
        companion_target = self._squad_target(npc, view, goal)
        if companion_target is not None:
            return companion_target

        if not goal.target_tags:
            return npc.location_id if goal.allow_current_node else None

        candidates = view.zone.with_any_tag(goal.target_tags)
        if goal.allow_current_node and npc.location.has_any_tag(goal.target_tags):
            return npc.location_id
        candidates = [loc for loc in candidates if self._is_acceptable(npc, view, loc)]
        if not candidates:
            return npc.location_id if goal.allow_current_node else None
        nearest = view.zone.nearest(npc.location_id, candidates)
        return nearest.id if nearest else npc.location_id

    def _squad_target(self, npc: Npc, view: WorldView, goal) -> str | None:
        """Fall in with faction-mates here who are already going somewhere.

        This is deliberately loose — shared destination, not formation — but it
        is enough to make a group read as a group: four stalkers who happened to
        meet at a camp leave it together and arrive together.
        """
        squad = npc.role.squad
        if not squad.enabled or not view.rng.chance(squad.chance):
            return None

        company = [
            other for other in view.occupants(npc.location)
            if other is not npc
            and other.alive
            and other.faction == npc.faction
            and other.goal == goal.id
            and other.goal_target
            and other.goal_target != npc.location_id
        ]
        if not company or len(company) + 1 > squad.max_size:
            return None
        leader = company[0]
        destination = view.zone.get(leader.goal_target)
        if destination is None or not self._is_acceptable(npc, view, destination):
            return None
        return destination.id

    def _pursue(self, npc: Npc, view: WorldView) -> str:
        """Act on the committed goal, moving toward it or performing it in place."""
        goal_id = npc.goal or ""
        goal = npc.role.goal(goal_id)
        if goal is None:
            npc.clear_goal()
            return "idle"

        npc.goal_ticks = max(0, npc.goal_ticks - 1)

        if goal_id == "patrol" or (npc.role.patrol.enabled and goal_id == "patrol"):
            return self._patrol(npc, view)

        if goal_id == "idle":
            if npc.goal_ticks <= 0:
                npc.clear_goal()
            return "idle"

        if goal_id == "wander":
            npc.clear_goal()
            return "wandering" if self._step_random(npc, view) else "idle"

        target = npc.goal_target
        if target and npc.location_id != target:
            if self._step_toward(npc, view, target):
                return f"moving to {goal_id}"
            npc.clear_goal()
            return "idle"

        # At the goal node: perform it.
        if goal_id == "scavenge":
            found = view.scavenge(npc, npc.location)
            if npc.goal_ticks <= 0 or not npc.location.has_resources:
                npc.clear_goal()
            return "scavenging" if found is None else f"found {found.name}"

        if npc.goal_ticks <= 0:
            npc.clear_goal()
        return goal_id

    def _patrol(self, npc: Npc, view: WorldView) -> str:
        """Walk the next stop on a route derived from the role's patrol tags."""
        route = self._patrol_route(npc, view)
        if not route:
            return "idle" if not self._step_random(npc, view) else "wandering"

        target = route[npc.patrol_index % len(route)]
        if npc.location_id == target:
            npc.patrol_index = (npc.patrol_index + 1) % len(route)
            npc.clear_goal()
            return "at post"
        if self._step_toward(npc, view, target):
            return "patrolling"
        npc.patrol_index = (npc.patrol_index + 1) % len(route)
        return "idle"

    def _patrol_route(self, npc: Npc, view: WorldView) -> list[str]:
        """Stable ordered route of tagged nodes, nearest to home first."""
        patrol = npc.role.patrol
        if not patrol.enabled:
            return []
        anchor = npc.home_id or npc.location_id
        stops = view.zone.with_any_tag(patrol.target_tags)
        ranked = sorted(
            stops,
            key=lambda loc: (view.zone.distance(anchor, loc.id) or 99, loc.id),
        )
        return [loc.id for loc in ranked[: max(1, patrol.max_stops)]]

    # --- combat ---
    def retreat_target(self, npc: Npc, view: WorldView) -> Location | None:
        """Where a wounded NPC falls back to when it breaks contact.

        Uses the same acceptability rule as ordinary movement, so breaking
        contact never bolts a guard into a hostile faction's turf it would
        otherwise refuse to set foot in.
        """
        return view.rng.choice(self._safe_neighbors(npc, view))

    # --- movement ---
    def _is_acceptable(self, npc: Npc, view: WorldView, location: Location) -> bool:
        """Whether a role is willing to walk into this node."""
        role = npc.role
        factions = view.content.factions
        if role.avoid_hostile_owned_nodes and location.owner:
            if factions.is_hostile(location.owner, npc.faction):
                return False
        if role.avoid_hostile_crowd_size > 0:
            if view.hostile_count(location, npc.faction) >= role.avoid_hostile_crowd_size:
                return False
        return True

    def _safe_neighbors(self, npc: Npc, view: WorldView) -> list[Location]:
        """Neighbours the role tolerates, falling back to all of them if boxed in."""
        neighbors = npc.location.neighbor_list()
        acceptable = [loc for loc in neighbors if self._is_acceptable(npc, view, loc)]
        return acceptable or neighbors

    def _move(self, npc: Npc, destination: Location | None) -> bool:
        if destination is None or destination is npc.location:
            return False
        npc.location = destination
        return True

    def _step_random(self, npc: Npc, view: WorldView) -> bool:
        return self._move(npc, view.rng.choice(self._safe_neighbors(npc, view)))

    def _step_toward(self, npc: Npc, view: WorldView, target_id: str) -> bool:
        """One step along the shortest path, detouring around nodes the role avoids."""
        if npc.location_id == target_id:
            return False
        step = view.zone.next_step(npc.location_id, target_id)
        if step is None:
            return self._step_random(npc, view)
        if self._is_acceptable(npc, view, step):
            return self._move(npc, step)

        # The direct route is unwelcoming; take any tolerable neighbour that does
        # not lose ground, rather than marching into a hostile camp.
        current_distance = view.zone.distance(npc.location_id, target_id) or 0
        detours = [
            loc for loc in self._safe_neighbors(npc, view)
            if (view.zone.distance(loc.id, target_id) or 99) < current_distance
        ]
        if detours:
            return self._move(npc, view.rng.choice(detours))
        return self._move(npc, step)

    @staticmethod
    def _welcome(npc: Npc, location: Location, view: WorldView) -> bool:
        """Whether this node is held by people who would not shoot the NPC."""
        owner = location.owner
        return not (owner and view.content.factions.is_hostile(owner, npc.faction))

    def _step_toward_tags(self, npc: Npc, view: WorldView, tags: Iterable[str]) -> bool:
        # Nobody hauls their loot into the house of their enemies.
        candidates = [loc for loc in view.zone.with_any_tag(tags) if self._welcome(npc, loc, view)]
        if not candidates:
            return False
        nearest = view.zone.nearest(npc.location_id, candidates)
        if nearest is None or nearest.id == npc.location_id:
            return False
        return self._step_toward(npc, view, nearest.id)

    def _step_to_shelter(self, npc: Npc, view: WorldView) -> bool:
        """Head for the closest shelter, preferring an adjacent one."""
        if npc.location.shelter:
            return False
        for neighbor in npc.location.neighbor_list():
            if neighbor.shelter and self._welcome(npc, neighbor, view):
                return self._move(npc, neighbor)
        shelters = [loc for loc in view.zone.shelters() if self._welcome(npc, loc, view)]
        nearest = view.zone.nearest(npc.location_id, shelters)
        if nearest is None or nearest.id == npc.location_id:
            return False
        return self._step_toward(npc, view, nearest.id)


@dataclass(frozen=True)
class _ActorRules:
    """Minimal stand-in for survival rules when applying an item to an NPC."""

    max_health: int
