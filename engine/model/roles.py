"""Roles: the AI's entire personality, expressed as data.

Every behavioural constant the old engine hardcoded — retreat thresholds, how
often a guard leaves its post, whether a stalker prefers scavenging to idling —
lives in a role definition. The AI in :mod:`engine.sim.ai` reads these; it holds
no thresholds of its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..content import schema as s
from ..errors import ContentError

# Context keys are tried most-specific first when picking action weights.
WEIGHT_CONTEXTS = ("at_home_shelter", "at_home", "in_shelter", "default")

ROLE_KEYS = (
    "mobile", "stationary", "hostile_to_player_on_sight", "avoid_hostile_owned_nodes",
    "avoid_hostile_crowd_size", "can_trade", "can_use_items", "loots_corpses",
    "holds_ground", "breaks_contact", "pursue_chance",
    "tether", "survival", "trade", "patrol", "migration", "squad", "goals", "weights",
)


@dataclass(frozen=True)
class Tether:
    """How far an NPC strays from the node it calls home."""

    max_distance: int = 2
    return_chance_at_edge: float = 0.4
    strict: bool = False


@dataclass(frozen=True)
class Survival:
    """Self-preservation thresholds, all read straight from content."""

    retreat_below_health: int = 0
    retreat_ticks: int = 0
    seek_shelter_below_health: int = 0
    seek_shelter_above_rads: float = 999.0
    seek_shelter_chance: float = 0.0
    use_healing_below_health: int = 0
    use_rad_cure_above_rads: float = 999.0


@dataclass(frozen=True)
class TradeHabits:
    """When an NPC decides its pack is full and heads for a market.

    ``sells_at_market`` is what closes the economic loop: an NPC that hauls loot
    to a trader actually hands it over and takes the money, so gear the Zone
    produced ends up on a trader's shelf where the player can buy it back.
    """

    offload_above_weight_ratio: float = 1.0
    offload_above_value: int = 0
    target_tags: tuple[str, ...] = ()
    sells_at_market: bool = True
    restock_ammo: bool = True

    @property
    def enabled(self) -> bool:
        if not self.target_tags:
            return False
        return self.offload_above_weight_ratio < 1.0 or self.offload_above_value > 0


@dataclass(frozen=True)
class Migration:
    """Whether this role ever leaves the map it was spawned on.

    Cross-map movement is what makes the Zone one place rather than several
    sealed dioramas: stalkers walk north through the checkpoints and the
    population of every level shifts because of it.
    """

    chance: float = 0.0
    min_health: int = 0

    @property
    def enabled(self) -> bool:
        return self.chance > 0.0


@dataclass(frozen=True)
class Squad:
    """Whether this role travels in company.

    Loose grouping, not formation: NPCs of a faction standing together adopt a
    shared destination and walk it as a body, which is what makes a patrol read
    as a patrol instead of four people who happen to be adjacent.
    """

    chance: float = 0.0
    max_size: int = 4

    @property
    def enabled(self) -> bool:
        return self.chance > 0.0 and self.max_size > 1


@dataclass(frozen=True)
class Patrol:
    """Which nodes a patrolling role walks between."""

    target_tags: tuple[str, ...] = ()
    max_stops: int = 4

    @property
    def enabled(self) -> bool:
        return bool(self.target_tags)


@dataclass(frozen=True)
class Goal:
    """One action a role can commit to, and for how long."""

    id: str
    commit_ticks: int = 0
    target_tags: tuple[str, ...] = ()
    allow_current_node: bool = True


@dataclass(frozen=True)
class Role:
    """A complete behaviour profile referenced by entity templates."""

    id: str
    mobile: bool = True
    stationary: bool = False
    hostile_to_player_on_sight: bool = False
    avoid_hostile_owned_nodes: bool = True
    avoid_hostile_crowd_size: int = 2
    can_trade: bool = True
    can_use_items: bool = True
    loots_corpses: bool = False
    # Fighting: stay put while the target is in the room (None follows
    # balance.combat.npcs_hold_ground), whether wounds can make them bolt, and
    # the chance they follow the player who runs from them.
    holds_ground: bool | None = None
    breaks_contact: bool = True
    pursue_chance: float = 0.0
    tether: Tether = field(default_factory=Tether)
    survival: Survival = field(default_factory=Survival)
    trade: TradeHabits = field(default_factory=TradeHabits)
    patrol: Patrol = field(default_factory=Patrol)
    migration: Migration = field(default_factory=Migration)
    squad: Squad = field(default_factory=Squad)
    goals: Mapping[str, Goal] = field(default_factory=dict)
    weights: Mapping[str, Mapping[str, float]] = field(default_factory=dict)

    @property
    def can_move(self) -> bool:
        return self.mobile and not self.stationary

    def weights_for(self, *, at_home: bool, in_shelter: bool) -> Mapping[str, float]:
        """Pick the most specific weight table matching the NPC's situation."""
        available = {
            "at_home_shelter": at_home and in_shelter,
            "at_home": at_home,
            "in_shelter": in_shelter,
            "default": True,
        }
        for context in WEIGHT_CONTEXTS:
            if available[context] and context in self.weights:
                return self.weights[context]
        return {}

    def goal(self, goal_id: str) -> Goal | None:
        return self.goals.get(goal_id)


def parse_roles(raw: Mapping, path: str) -> dict[str, Role]:
    """Build the role table from the ``roles`` block of ``entities.json``."""
    roles: dict[str, Role] = {}
    block = s.get_dict(raw, "roles", path)
    if not block:
        raise ContentError("at least one role must be defined", s.sub(path, "roles"))

    for role_id, body in block.items():
        role_id = str(role_id).lower()
        role_path = s.sub(s.sub(path, "roles"), role_id)
        body = s.obj(body, role_path)

        unexpected = s.unknown_keys(body, ROLE_KEYS, role_path)
        if unexpected:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unexpected)
                + f"; supported fields are: {', '.join(ROLE_KEYS)}",
                role_path,
            )

        tether_block = s.get_dict(body, "tether", role_path)
        tether_path = s.sub(role_path, "tether")
        tether = Tether(
            max_distance=s.get_int(tether_block, "max_distance", tether_path, 2),
            return_chance_at_edge=s.get_number(tether_block, "return_chance_at_edge", tether_path, 0.4),
            strict=s.get_bool(tether_block, "strict", tether_path, False),
        )

        survival_block = s.get_dict(body, "survival", role_path)
        survival_path = s.sub(role_path, "survival")
        survival = Survival(
            retreat_below_health=s.get_int(survival_block, "retreat_below_health", survival_path, 0),
            retreat_ticks=s.get_int(survival_block, "retreat_ticks", survival_path, 0),
            seek_shelter_below_health=s.get_int(survival_block, "seek_shelter_below_health", survival_path, 0),
            seek_shelter_above_rads=s.get_number(survival_block, "seek_shelter_above_rads", survival_path, 999.0),
            seek_shelter_chance=s.get_number(survival_block, "seek_shelter_chance", survival_path, 0.0),
            use_healing_below_health=s.get_int(survival_block, "use_healing_below_health", survival_path, 0),
            use_rad_cure_above_rads=s.get_number(survival_block, "use_rad_cure_above_rads", survival_path, 999.0),
        )

        trade_block = s.get_dict(body, "trade", role_path)
        trade_path = s.sub(role_path, "trade")
        trade = TradeHabits(
            offload_above_weight_ratio=s.get_number(trade_block, "offload_above_weight_ratio", trade_path, 1.0),
            offload_above_value=s.get_int(trade_block, "offload_above_value", trade_path, 0),
            target_tags=tuple(s.get_id_list(trade_block, "target_tags", trade_path)),
            sells_at_market=s.get_bool(trade_block, "sells_at_market", trade_path, True),
            restock_ammo=s.get_bool(trade_block, "restock_ammo", trade_path, True),
        )

        migration_block = s.get_dict(body, "migration", role_path)
        migration_path = s.sub(role_path, "migration")
        migration = Migration(
            chance=s.get_number(migration_block, "chance", migration_path, 0.0),
            min_health=s.get_int(migration_block, "min_health", migration_path, 0),
        )

        squad_block = s.get_dict(body, "squad", role_path)
        squad_path = s.sub(role_path, "squad")
        squad = Squad(
            chance=s.get_number(squad_block, "chance", squad_path, 0.0),
            max_size=s.get_int(squad_block, "max_size", squad_path, 4),
        )

        patrol_block = s.get_dict(body, "patrol", role_path)
        patrol_path = s.sub(role_path, "patrol")
        patrol = Patrol(
            target_tags=tuple(s.get_id_list(patrol_block, "target_tags", patrol_path)),
            max_stops=s.get_int(patrol_block, "max_stops", patrol_path, 4),
        )

        goals: dict[str, Goal] = {}
        for goal_id, goal_body in s.get_dict(body, "goals", role_path).items():
            goal_id = str(goal_id).lower()
            goal_path = s.sub(s.sub(role_path, "goals"), goal_id)
            goal_body = s.obj(goal_body, goal_path)
            goals[goal_id] = Goal(
                id=goal_id,
                commit_ticks=s.get_int(goal_body, "commit_ticks", goal_path, 0),
                target_tags=tuple(s.get_id_list(goal_body, "target_tags", goal_path)),
                allow_current_node=s.get_bool(goal_body, "allow_current_node", goal_path, True),
            )
        if not goals:
            raise ContentError("a role needs at least one goal", s.sub(role_path, "goals"))

        weights: dict[str, dict[str, float]] = {}
        weight_block = s.get_dict(body, "weights", role_path)
        for context, table in weight_block.items():
            context = str(context).lower()
            context_path = s.sub(s.sub(role_path, "weights"), context)
            if context not in WEIGHT_CONTEXTS:
                raise ContentError(
                    f"unknown weight context '{context}'; valid contexts are: "
                    + ", ".join(WEIGHT_CONTEXTS),
                    context_path,
                )
            parsed = s.get_weights({"table": table}, "table", context_path)
            for goal_id in parsed:
                if goal_id not in goals:
                    raise ContentError(
                        f"weight refers to goal '{goal_id}' which this role does not define",
                        s.sub(context_path, goal_id),
                    )
            weights[context] = parsed
        if "default" not in weights:
            raise ContentError(
                "a role must define a 'default' weight table",
                s.sub(role_path, "weights"),
            )

        roles[role_id] = Role(
            id=role_id,
            mobile=s.get_bool(body, "mobile", role_path, True),
            stationary=s.get_bool(body, "stationary", role_path, False),
            hostile_to_player_on_sight=s.get_bool(body, "hostile_to_player_on_sight", role_path, False),
            avoid_hostile_owned_nodes=s.get_bool(body, "avoid_hostile_owned_nodes", role_path, True),
            avoid_hostile_crowd_size=s.get_int(body, "avoid_hostile_crowd_size", role_path, 2),
            can_trade=s.get_bool(body, "can_trade", role_path, True),
            can_use_items=s.get_bool(body, "can_use_items", role_path, True),
            loots_corpses=s.get_bool(body, "loots_corpses", role_path, False),
            holds_ground=s.get_bool(body, "holds_ground", role_path, None) if "holds_ground" in body else None,
            breaks_contact=s.get_bool(body, "breaks_contact", role_path, True),
            pursue_chance=s.get_number(body, "pursue_chance", role_path, 0.0),
            tether=tether,
            survival=survival,
            trade=trade,
            patrol=patrol,
            migration=migration,
            squad=squad,
            goals=goals,
            weights=weights,
        )
    return roles
