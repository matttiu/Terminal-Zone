"""Tunable rules.

Every number the simulation leans on is here, read once from ``balance.json``
and passed around as typed objects. If a magic number appears anywhere else in
the engine, it is a bug.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..content import schema as s


@dataclass(frozen=True)
class WorldRules:
    max_global_npcs: int = 60
    resource_regen_chance: float = 0.05
    resource_regen_cap: int = 3
    default_loot_table: str | None = None
    corpse_decay_turns: int = 0
    player_scavenge_attempts_per_visit: int = 3
    player_scavenge_pity_step: float = 0.05
    player_scavenge_pity_cap: float = 0.5


@dataclass(frozen=True)
class SurvivalRules:
    max_health: int = 100
    rad_damage_per_point: float = 1.0
    rad_sickness_threshold: float = 10.0
    rad_sickness_damage: int = 2
    rad_decay_per_turn: float = 0.05
    shelter_blocks_radiation: bool = True
    anomaly_damage: tuple[int, int] = (4, 14)
    anomaly_avoid_chance: float = 0.5
    bolt_reveals_anomaly: bool = True


@dataclass(frozen=True)
class ReinforcementRules:
    enabled: bool = False
    on_death_of_factions: tuple[str, ...] = ()
    delay_turns: tuple[int, int] = (3, 6)
    count: tuple[int, int] = (1, 2)


@dataclass(frozen=True)
class CombatRules:
    unarmed_damage: int = 2
    hit_variance: float = 0.0
    engage_chance: float = 0.35
    break_contact_below_health: int = 0
    break_contact_chance: float = 0.0
    aggro_spreads_to_faction_at_node: bool = True
    corpse_bonus_table: str | None = None
    # Hostiles that only just noticed the player hold fire for that tick, so
    # walking into a room is never a free hit for whoever is standing in it.
    first_contact_grace: bool = True
    # Whether equipping, reloading and wearing gear are free while hostiles are
    # present. False makes them cost a turn, and blocks trading entirely.
    free_actions_in_combat: bool = False
    # Chance each hostile on the node gets a shot at the player's back as they
    # leave. Without it, walking away from any fight was free.
    parting_shot_chance: float = 0.5
    reinforcement: ReinforcementRules = field(default_factory=ReinforcementRules)


@dataclass(frozen=True)
class EconomyRules:
    buy_multiplier: float = 1.0
    sell_multiplier: float = 1.0
    currency_name: str = "RU"

    def buy_price(self, value: int) -> int:
        return max(1, int(round(value * self.buy_multiplier)))

    def sell_price(self, value: int) -> int:
        return max(0, int(round(value * self.sell_multiplier)))


@dataclass(frozen=True)
class PopulationRules:
    enabled: bool = True
    check_every_turns: int = 1
    max_spawns_per_check: int = 2
    despawn_over_quota: bool = True
    # How many migrants of a template a map will host before culling any. Zero
    # means arrivals are moved on immediately; a couple lets migration show.
    migrant_tolerance: int = 2


@dataclass(frozen=True)
class PdaRules:
    max_history: int = 200
    default_lines: int = 15
    log_npc_movement: bool = False
    log_npc_combat: bool = True
    log_spawns: bool = False
    # How many moves away the player can hear a firefight. Deaths and world news
    # reach the PDA map-wide; gunfire does not. -1 hears the whole map.
    hearing_radius: int = 2


@dataclass(frozen=True)
class UiRules:
    map_radius: int = 2
    colors: Mapping[str, str] = field(default_factory=dict)
    # Hide nodes the player has not been next to yet on the drawn map.
    fog_of_war: bool = True
    # Title shown on the banner and header; defaults to the engine's name.
    title: str = "Terminal Zone"

    def color(self, role: str, fallback: str = "white") -> str:
        return self.colors.get(role, fallback)


@dataclass(frozen=True)
class Balance:
    """The complete rule set, grouped the way ``balance.json`` is."""

    world: WorldRules = field(default_factory=WorldRules)
    survival: SurvivalRules = field(default_factory=SurvivalRules)
    combat: CombatRules = field(default_factory=CombatRules)
    economy: EconomyRules = field(default_factory=EconomyRules)
    population: PopulationRules = field(default_factory=PopulationRules)
    pda: PdaRules = field(default_factory=PdaRules)
    ui: UiRules = field(default_factory=UiRules)


def parse_balance(raw: Mapping, path: str) -> Balance:
    """Build :class:`Balance` from ``balance.json``; every field has a default."""
    world_block = s.get_dict(raw, "world", path)
    world_path = s.sub(path, "world")
    world = WorldRules(
        max_global_npcs=s.get_int(world_block, "max_global_npcs", world_path, 60),
        resource_regen_chance=s.get_number(world_block, "resource_regen_chance", world_path, 0.05),
        resource_regen_cap=s.get_int(world_block, "resource_regen_cap", world_path, 3),
        default_loot_table=s.get_id(world_block, "default_loot_table", world_path, None),
        corpse_decay_turns=s.get_int(world_block, "corpse_decay_turns", world_path, 0),
        player_scavenge_attempts_per_visit=s.get_int(
            world_block, "player_scavenge_attempts_per_visit", world_path, 3
        ),
        player_scavenge_pity_step=s.get_number(world_block, "player_scavenge_pity_step", world_path, 0.05),
        player_scavenge_pity_cap=s.get_number(world_block, "player_scavenge_pity_cap", world_path, 0.5),
    )

    survival_block = s.get_dict(raw, "survival", path)
    survival_path = s.sub(path, "survival")
    survival = SurvivalRules(
        max_health=s.get_int(survival_block, "max_health", survival_path, 100),
        rad_damage_per_point=s.get_number(survival_block, "rad_damage_per_point", survival_path, 1.0),
        rad_sickness_threshold=s.get_number(survival_block, "rad_sickness_threshold", survival_path, 10.0),
        rad_sickness_damage=s.get_int(survival_block, "rad_sickness_damage", survival_path, 2),
        rad_decay_per_turn=s.get_number(survival_block, "rad_decay_per_turn", survival_path, 0.05),
        shelter_blocks_radiation=s.get_bool(survival_block, "shelter_blocks_radiation", survival_path, True),
        anomaly_damage=s.get_range(survival_block, "anomaly_damage", survival_path, (4, 14)),
        anomaly_avoid_chance=s.get_number(survival_block, "anomaly_avoid_chance", survival_path, 0.5),
        bolt_reveals_anomaly=s.get_bool(survival_block, "bolt_reveals_anomaly", survival_path, True),
    )

    combat_block = s.get_dict(raw, "combat", path)
    combat_path = s.sub(path, "combat")
    reinforcement_block = s.get_dict(combat_block, "reinforcement", combat_path)
    reinforcement_path = s.sub(combat_path, "reinforcement")
    combat = CombatRules(
        unarmed_damage=s.get_int(combat_block, "unarmed_damage", combat_path, 2),
        hit_variance=s.get_number(combat_block, "hit_variance", combat_path, 0.0),
        engage_chance=s.get_number(combat_block, "engage_chance", combat_path, 0.35),
        break_contact_below_health=s.get_int(combat_block, "break_contact_below_health", combat_path, 0),
        break_contact_chance=s.get_number(combat_block, "break_contact_chance", combat_path, 0.0),
        aggro_spreads_to_faction_at_node=s.get_bool(
            combat_block, "aggro_spreads_to_faction_at_node", combat_path, True
        ),
        corpse_bonus_table=s.get_id(combat_block, "corpse_bonus_table", combat_path, None),
        first_contact_grace=s.get_bool(combat_block, "first_contact_grace", combat_path, True),
        free_actions_in_combat=s.get_bool(combat_block, "free_actions_in_combat", combat_path, False),
        parting_shot_chance=s.get_number(combat_block, "parting_shot_chance", combat_path, 0.5),
        reinforcement=ReinforcementRules(
            enabled=s.get_bool(reinforcement_block, "enabled", reinforcement_path, False),
            on_death_of_factions=tuple(
                s.get_id_list(reinforcement_block, "on_death_of_factions", reinforcement_path)
            ),
            delay_turns=s.get_range(reinforcement_block, "delay_turns", reinforcement_path, (3, 6)),
            count=s.get_range(reinforcement_block, "count", reinforcement_path, (1, 2)),
        ),
    )

    economy_block = s.get_dict(raw, "economy", path)
    economy_path = s.sub(path, "economy")
    economy = EconomyRules(
        buy_multiplier=s.get_number(economy_block, "buy_multiplier", economy_path, 1.0),
        sell_multiplier=s.get_number(economy_block, "sell_multiplier", economy_path, 1.0),
        currency_name=s.get_str(economy_block, "currency_name", economy_path, "RU"),
    )

    population_block = s.get_dict(raw, "population", path)
    population_path = s.sub(path, "population")
    population = PopulationRules(
        enabled=s.get_bool(population_block, "enabled", population_path, True),
        check_every_turns=max(1, s.get_int(population_block, "check_every_turns", population_path, 1)),
        max_spawns_per_check=s.get_int(population_block, "max_spawns_per_check", population_path, 2),
        despawn_over_quota=s.get_bool(population_block, "despawn_over_quota", population_path, True),
        migrant_tolerance=s.get_int(population_block, "migrant_tolerance", population_path, 2),
    )

    pda_block = s.get_dict(raw, "pda", path)
    pda_path = s.sub(path, "pda")
    pda = PdaRules(
        max_history=s.get_int(pda_block, "max_history", pda_path, 200),
        default_lines=s.get_int(pda_block, "default_lines", pda_path, 15),
        log_npc_movement=s.get_bool(pda_block, "log_npc_movement", pda_path, False),
        log_npc_combat=s.get_bool(pda_block, "log_npc_combat", pda_path, True),
        log_spawns=s.get_bool(pda_block, "log_spawns", pda_path, False),
        hearing_radius=s.get_int(pda_block, "hearing_radius", pda_path, 2),
    )

    ui_block = s.get_dict(raw, "ui", path)
    ui_path = s.sub(path, "ui")
    colors_block = s.get_dict(ui_block, "colors", ui_path)
    ui = UiRules(
        map_radius=s.get_int(ui_block, "map_radius", ui_path, 2),
        colors={str(key): str(value) for key, value in colors_block.items()},
        fog_of_war=s.get_bool(ui_block, "fog_of_war", ui_path, True),
        title=s.get_str(ui_block, "title", ui_path, "Terminal Zone"),
    )

    return Balance(
        world=world,
        survival=survival,
        combat=combat,
        economy=economy,
        population=population,
        pda=pda,
        ui=ui,
    )
