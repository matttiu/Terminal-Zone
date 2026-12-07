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
    # The clock. Zero minutes per turn means no clock: the header shows turns.
    minutes_per_turn: int = 0
    start_hour: float = 8.0
    night_start_hour: float = 21.0
    night_end_hour: float = 5.0
    # Ambient (wildlife) spawn chance is multiplied by this at night.
    night_spawn_multiplier: float = 1.0
    # Chance per turn an artifact regrows in a node below its artifact_cap.
    artifact_regen_chance: float = 0.0
    # Kilograms one personal stash (a location with "stash": true) holds; 0 = no limit.
    stash_capacity: float = 0.0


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
    # Hunger and fatigue climb toward 100. Zero per turn switches each off.
    hunger_per_turn: float = 0.0
    starving_at: float = 80.0
    starvation_damage: int = 1
    fatigue_per_turn: float = 0.0
    exhausted_at: float = 80.0
    exhausted_accuracy_penalty: float = 0.15
    # Sleeping (the 'sleep' command) per turn slept.
    sleep_fatigue_recovery: float = 10.0
    sleep_heal: int = 2
    sleep_requires_shelter: bool = True
    # Bleeding: chance a landed hit opens a wound, its damage per turn, and the
    # chance each turn it clots by itself.
    bleed_chance: float = 0.0
    bleed_damage: int = 1
    bleed_clot_chance: float = 0.1
    # Artifact belt: how many artifacts with passive effects can be worn.
    belt_slots: int = 0
    # How far past their carry capacity the player may load up, as a fraction
    # (0.25 = 25% more). Over capacity, every move takes an extra turn.
    overload_allowance: float = 0.0
    overload_fatigue: float = 0.0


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
    # Whether NPCs stay and fight while their target is in the room, instead of
    # carrying on with their errands mid-firefight. Roles can override it.
    npcs_hold_ground: bool = False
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
    # Hit chance = base x weapon accuracy, adjusted below, clamped to [min, max].
    # The defaults reproduce the old always-hits behaviour.
    base_hit_chance: float = 1.0
    min_hit_chance: float = 0.05
    max_hit_chance: float = 1.0
    aim_bonus: float = 0.25
    # Taken cover: incoming hit chance is reduced by the node's 'cover' value,
    # or by this when the node does not set one.
    cover_bonus: float = 0.3
    # At 0 HP accuracy would drop by this fraction; scales linearly with wounds.
    wounded_accuracy_penalty: float = 0.0
    night_accuracy_penalty: float = 0.0
    # Renown the player earns per hostile killed (see progression ranks).
    renown_per_kill: int = 1
    # Cash in a dead person's pockets on top of what they had earned, and the
    # chance each piece of armour they wore is still worth taking off them.
    corpse_cash: tuple[int, int] = (0, 0)
    corpse_armor_survival: float = 1.0
    reinforcement: ReinforcementRules = field(default_factory=ReinforcementRules)


@dataclass(frozen=True)
class EconomyRules:
    buy_multiplier: float = 1.0
    sell_multiplier: float = 1.0
    currency_name: str = "RU"
    # The share of a trader's purse NPCs leave alone when they sell, so a
    # trader still has cash for the player after the locals have been in.
    trader_reserve: float = 0.0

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
class CommsRules:
    """How chatty the radio is. Silent unless the pack has comms.json lines."""

    # Chance per turn somebody on the player's map says something idle.
    ambient_chance: float = 0.05
    # Chance somebody comments on a death, a storm, a fight or a find.
    react_chance: float = 0.6
    # Chance somebody answers a message, a turn or two later.
    reply_chance: float = 0.4
    # The same kind of message from the same map waits this long to repeat.
    cooldown_turns: int = 6
    # At most this many messages a turn (notices to the player always get through).
    max_per_turn: int = 2
    # How many new messages are shown in the log each turn; the rest wait in the PDA.
    notify_lines: int = 2
    max_history: int = 150
    # Hostile factions talk on their own channel; you overhear it this close.
    intercept_radius: int = 2
    # A friendly person losing a fight on your map may call for help.
    distress_chance: float = 0.35
    distress_turns: int = 24
    distress_reward: tuple[int, int] = (60, 180)
    distress_goodwill: int = 2
    max_distress: int = 2
    # A dead person sometimes carries a note or PDA (comms.json notes).
    note_chance: float = 0.15
    scavenge_note_chance: float = 0.04
    # Chance a place says something about itself when you walk in (ambience).
    ambience_chance: float = 0.3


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
class StormRules:
    """A recurring, map-wide hazard that only shelter survives."""

    enabled: bool = False
    name: str = "Storm"
    interval: tuple[int, int] = (150, 250)
    warning_turns: int = 10
    duration: int = 4
    damage_per_turn: int = 20
    refresh_artifacts: bool = True
    warning_text: str = "{name} incoming. Find shelter."
    start_text: str = "The {name} hits."
    end_text: str = "The {name} passes."


@dataclass(frozen=True)
class Rank:
    name: str
    renown: int


@dataclass(frozen=True)
class Difficulty:
    """A preset the player picks at new game. Everything is relative to 1.0."""

    id: str = "normal"
    name: str = "Normal"
    description: str = ""
    damage_taken: float = 1.0     # multiplies damage the player takes from attacks
    enemy_accuracy: float = 0.0   # added to the chance of hitting the player
    needs: float = 1.0            # multiplies hunger and fatigue gain
    prices: float = 1.0           # multiplies what traders charge
    rewards: float = 1.0          # multiplies job rewards


NORMAL = Difficulty()


@dataclass(frozen=True)
class ProgressionRules:
    ranks: tuple[Rank, ...] = ()

    def rank_for(self, renown: int) -> Rank | None:
        current = None
        for rank in self.ranks:
            if renown >= rank.renown:
                current = rank
        return current

    def next_rank(self, renown: int) -> Rank | None:
        for rank in self.ranks:
            if rank.renown > renown:
                return rank
        return None


@dataclass(frozen=True)
class Balance:
    """The complete rule set, grouped the way ``balance.json`` is."""

    world: WorldRules = field(default_factory=WorldRules)
    survival: SurvivalRules = field(default_factory=SurvivalRules)
    combat: CombatRules = field(default_factory=CombatRules)
    economy: EconomyRules = field(default_factory=EconomyRules)
    population: PopulationRules = field(default_factory=PopulationRules)
    pda: PdaRules = field(default_factory=PdaRules)
    comms: CommsRules = CommsRules()
    ui: UiRules = field(default_factory=UiRules)
    storms: StormRules = field(default_factory=StormRules)
    progression: ProgressionRules = field(default_factory=ProgressionRules)
    difficulties: tuple[Difficulty, ...] = (NORMAL,)

    def difficulty(self, difficulty_id: str | None) -> Difficulty:
        for preset in self.difficulties:
            if preset.id == difficulty_id:
                return preset
        return self.default_difficulty

    @property
    def default_difficulty(self) -> Difficulty:
        return next((d for d in self.difficulties if d.id == "normal"), self.difficulties[0])

    @property
    def has_clock(self) -> bool:
        return self.world.minutes_per_turn > 0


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
        minutes_per_turn=s.get_int(world_block, "minutes_per_turn", world_path, 0),
        start_hour=s.get_number(world_block, "start_hour", world_path, 8.0),
        night_start_hour=s.get_number(world_block, "night_start_hour", world_path, 21.0),
        night_end_hour=s.get_number(world_block, "night_end_hour", world_path, 5.0),
        night_spawn_multiplier=s.get_number(world_block, "night_spawn_multiplier", world_path, 1.0),
        artifact_regen_chance=s.get_number(world_block, "artifact_regen_chance", world_path, 0.0),
        stash_capacity=s.get_number(world_block, "stash_capacity", world_path, 0.0),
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
        hunger_per_turn=s.get_number(survival_block, "hunger_per_turn", survival_path, 0.0),
        starving_at=s.get_number(survival_block, "starving_at", survival_path, 80.0),
        starvation_damage=s.get_int(survival_block, "starvation_damage", survival_path, 1),
        fatigue_per_turn=s.get_number(survival_block, "fatigue_per_turn", survival_path, 0.0),
        exhausted_at=s.get_number(survival_block, "exhausted_at", survival_path, 80.0),
        exhausted_accuracy_penalty=s.get_number(survival_block, "exhausted_accuracy_penalty", survival_path, 0.15),
        sleep_fatigue_recovery=s.get_number(survival_block, "sleep_fatigue_recovery", survival_path, 10.0),
        sleep_heal=s.get_int(survival_block, "sleep_heal", survival_path, 2),
        sleep_requires_shelter=s.get_bool(survival_block, "sleep_requires_shelter", survival_path, True),
        bleed_chance=s.get_number(survival_block, "bleed_chance", survival_path, 0.0),
        bleed_damage=s.get_int(survival_block, "bleed_damage", survival_path, 1),
        bleed_clot_chance=s.get_number(survival_block, "bleed_clot_chance", survival_path, 0.1),
        belt_slots=s.get_int(survival_block, "belt_slots", survival_path, 0),
        overload_allowance=max(0.0, s.get_number(survival_block, "overload_allowance", survival_path, 0.0)),
        overload_fatigue=s.get_number(survival_block, "overload_fatigue", survival_path, 0.0),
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
        npcs_hold_ground=s.get_bool(combat_block, "npcs_hold_ground", combat_path, False),
        aggro_spreads_to_faction_at_node=s.get_bool(
            combat_block, "aggro_spreads_to_faction_at_node", combat_path, True
        ),
        corpse_bonus_table=s.get_id(combat_block, "corpse_bonus_table", combat_path, None),
        first_contact_grace=s.get_bool(combat_block, "first_contact_grace", combat_path, True),
        free_actions_in_combat=s.get_bool(combat_block, "free_actions_in_combat", combat_path, False),
        parting_shot_chance=s.get_number(combat_block, "parting_shot_chance", combat_path, 0.5),
        base_hit_chance=s.get_number(combat_block, "base_hit_chance", combat_path, 1.0),
        min_hit_chance=s.get_number(combat_block, "min_hit_chance", combat_path, 0.05),
        max_hit_chance=s.get_number(combat_block, "max_hit_chance", combat_path, 1.0),
        aim_bonus=s.get_number(combat_block, "aim_bonus", combat_path, 0.25),
        cover_bonus=s.get_number(combat_block, "cover_bonus", combat_path, 0.3),
        wounded_accuracy_penalty=s.get_number(combat_block, "wounded_accuracy_penalty", combat_path, 0.0),
        night_accuracy_penalty=s.get_number(combat_block, "night_accuracy_penalty", combat_path, 0.0),
        renown_per_kill=s.get_int(combat_block, "renown_per_kill", combat_path, 1),
        corpse_cash=s.get_range(combat_block, "corpse_cash", combat_path, (0, 0)),
        corpse_armor_survival=s.get_number(combat_block, "corpse_armor_survival", combat_path, 1.0),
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
        trader_reserve=s.get_number(economy_block, "trader_reserve", economy_path, 0.0),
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

    comms_block = s.get_dict(raw, "comms", path)
    comms_path = s.sub(path, "comms")
    defaults = CommsRules()
    comms = CommsRules(**{
        name: (
            s.get_range(comms_block, name, comms_path, value) if isinstance(value, tuple)
            else s.get_int(comms_block, name, comms_path, value) if isinstance(value, int)
            else s.get_number(comms_block, name, comms_path, value)
        )
        for name, value in vars(defaults).items()
    })
    unknown = s.unknown_keys(comms_block, list(vars(defaults)), comms_path)
    if unknown:
        from ..errors import ContentError

        raise ContentError(
            "unrecognised field(s): " + ", ".join(unknown)
            + "; supported fields are: " + ", ".join(vars(defaults)),
            comms_path,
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

    storm_block = s.get_dict(raw, "storms", path)
    storm_path = s.sub(path, "storms")
    storms = StormRules(
        enabled=s.get_bool(storm_block, "enabled", storm_path, False),
        name=s.get_str(storm_block, "name", storm_path, "Storm"),
        interval=s.get_range(storm_block, "interval", storm_path, (150, 250)),
        warning_turns=s.get_int(storm_block, "warning_turns", storm_path, 10),
        duration=max(1, s.get_int(storm_block, "duration", storm_path, 4)),
        damage_per_turn=s.get_int(storm_block, "damage_per_turn", storm_path, 20),
        refresh_artifacts=s.get_bool(storm_block, "refresh_artifacts", storm_path, True),
        warning_text=s.get_str(storm_block, "warning_text", storm_path, StormRules.warning_text),
        start_text=s.get_str(storm_block, "start_text", storm_path, StormRules.start_text),
        end_text=s.get_str(storm_block, "end_text", storm_path, StormRules.end_text),
    )

    progression_block = s.get_dict(raw, "progression", path)
    progression_path = s.sub(path, "progression")
    ranks = []
    for index, entry in enumerate(s.get_list(progression_block, "ranks", progression_path)):
        rank_path = s.sub(s.sub(progression_path, "ranks"), index)
        entry = s.obj(entry, rank_path)
        ranks.append(Rank(
            name=s.get_str(entry, "name", rank_path),
            renown=s.get_int(entry, "renown", rank_path, 0),
        ))
    progression = ProgressionRules(ranks=tuple(sorted(ranks, key=lambda r: r.renown)))

    difficulties = []
    for index, entry in enumerate(s.get_list(raw, "difficulties", path)):
        preset_path = s.sub(s.sub(path, "difficulties"), index)
        entry = s.obj(entry, preset_path)
        preset_id = s.get_id(entry, "id", preset_path)
        difficulties.append(Difficulty(
            id=preset_id,
            name=s.get_str(entry, "name", preset_path, preset_id.title()),
            description=s.get_str(entry, "description", preset_path, ""),
            damage_taken=s.get_number(entry, "damage_taken", preset_path, 1.0),
            enemy_accuracy=s.get_number(entry, "enemy_accuracy", preset_path, 0.0),
            needs=s.get_number(entry, "needs", preset_path, 1.0),
            prices=s.get_number(entry, "prices", preset_path, 1.0),
            rewards=s.get_number(entry, "rewards", preset_path, 1.0),
        ))

    return Balance(
        storms=storms,
        progression=progression,
        world=world,
        survival=survival,
        combat=combat,
        economy=economy,
        population=population,
        pda=pda,
        comms=comms,
        ui=ui,
        difficulties=tuple(difficulties) or (NORMAL,),
    )
