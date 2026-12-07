"""The simulation engine: one tick, in a fixed order, every time.

The old engine let the UI and the world interleave, which is how NPCs ended up
appearing in two places at once. Here a tick is atomic — environment, decisions,
engagement, combat, deaths, upkeep — and the UI only ever reads the world once
the tick has finished.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..content.registry import Content
from ..log import get as get_log
from ..model.items import Item
from ..model.world import Location, ZoneMap
from ..rng import Rng
from . import environment, pda
from .actors import Actor, Corpse, Npc, Player
from .clock import Time, time_at
from .storms import ACTIVE, CALM, WARNING, StormSystem
from .ai import Brain, WorldView
from .comms import Comms
from .stories import PersonalStashes, Stories
from .combat import AttackResult, resolve_attack, should_break_contact
from .population import Population
from .spawner import Spawner


@dataclass
class TickReport:
    """Everything that happened in one tick that the player might care about."""

    turn: int
    player_environment: environment.EnvironmentReport | None = None
    attacks_on_player: list[AttackResult] = field(default_factory=list)
    deaths: list[str] = field(default_factory=list)
    arrivals: list[str] = field(default_factory=list)
    spotted: list[Npc] = field(default_factory=list)
    fled: list[tuple[Npc, Location]] = field(default_factory=list)  # left a fight with the player
    storm: str | None = None  # "warning", "start" or "end" when the storm changes
    belt_messages: list[str] = field(default_factory=list)
    player_died: bool = False


class SimulationEngine:
    """Owns the world state and advances it."""

    def __init__(self, content: Content, seed: int | None = None, difficulty: str | None = None) -> None:
        self.content = content
        # Which balance.difficulties preset this run uses; kept in saves.
        self.difficulty_id = difficulty
        self.rng = Rng(seed)
        self.balance = content.balance
        self.log = get_log()

        self.turn = 0
        self.npcs: list[Npc] = []
        self.player: Player | None = None

        self.pda = pda.PdaFeed(self.balance.pda.max_history)
        muted = []
        if not self.balance.pda.log_npc_movement:
            muted.append(pda.MOVEMENT)
        if not self.balance.pda.log_npc_combat:
            muted.append(pda.COMBAT)
        if not self.balance.pda.log_spawns:
            muted.append(pda.SPAWN)
        self.pda.mute(muted)

        self.spawner = Spawner(content, self.rng)
        self.restore()
        self.population = Population(content, self.rng, self.spawner, self.balance)
        self.brain = Brain(content, self.rng)
        self.storms = StormSystem(self.balance.storms, self.rng)
        from .jobs import JobBoard

        self.jobs = JobBoard()
        # Job updates for the player this tick, and the ending text once the
        # story is finished.
        self.job_news: list[str] = []
        self.ending: str | None = None
        self._install_late_state(seed)

    # --- setup ---
    def start(self) -> Player:
        """Create the player from the manifest and populate every map."""
        start = self.content.start
        zone = self.content.zone(start.map_id)
        location = zone.require(start.location_id, "manifest.json.start")

        self.player = Player(
            name=start.name,
            faction=start.faction,
            location=location,
            health=start.health,
            money=start.money,
            carry_capacity=start.carry_capacity,
        )
        self.player.max_health = self.balance.survival.max_health
        for item in self.content.roll_loadout(start.loadout, self.rng):
            self.player.inventory.add(item)
        self.player.equip_best_weapon()
        self.player.wear_best_armor()
        self.player.inventory.overload = self.balance.survival.overload_allowance
        self.comms.regions.add(self.player.map_id)

        # Nobody who would shoot the player starts within a step of them.
        start_location = self.player.location
        near_start = {start_location.id} | set(start_location.neighbors)
        factions = self.content.factions

        def keep_clear(location, template) -> bool:
            if location.map_id != start_location.map_id or location.id not in near_start:
                return False
            role = self.content.roles.get(template.role)
            hostile = role is not None and role.hostile_to_player_on_sight
            return hostile or factions.is_hostile_to_player(template.faction, self.player.faction)

        for map_zone in self.content.maps.values():
            self.npcs.extend(self.population.seed(map_zone, keep_clear))
            for location in map_zone:
                if location.artifact_table and location.artifact_cap > 0:
                    self.grow_artifacts(location, self.rng.randint(0, location.artifact_cap))
        self.storms.schedule(0)
        self.pda.set_turn(1)

        self.log.info(
            "world seeded: %d npcs across %d maps", len(self.npcs), len(self.content.maps)
        )
        return self.player

    def restore(self) -> None:
        """Re-attach what a save cannot hold: callbacks into this engine."""
        self.spawner.name_taken = self._name_taken
        if hasattr(self, "jobs"):  # a loaded save, not a fresh engine mid-__init__
            self._install_late_state(getattr(self.rng, "seed", None))

    def _install_late_state(self, seed: int | None) -> None:
        """Systems added after saves existed: give an old save a fresh, empty one.

        Each has its own random stream (seeded from the run), so chatter and
        place signs never change how the rest of a seeded world plays out.
        """
        if not hasattr(self, "comms"):
            self.comms = Comms(seed)
        if not hasattr(self, "stories"):
            self.stories = Stories(seed)
        if not hasattr(self, "stashes"):
            self.stashes = PersonalStashes()
        if not hasattr(self, "side_rng"):
            self.side_rng = Rng(None if seed is None else seed ^ 0xC0FFEE)
        if self.player is not None:
            self.player.inventory.overload = self.balance.survival.overload_allowance

    def _name_taken(self, name: str) -> bool:
        return any(npc.name == name for npc in self.npcs)

    # --- time ---
    def time(self) -> Time | None:
        return time_at(self.balance.world, self.turn)

    @property
    def is_night(self) -> bool:
        now = self.time()
        return now is not None and now.is_night

    def clock_text(self) -> str:
        now = self.time()
        return now.text() if now else f"Turn {self.turn}"

    @property
    def storm_phase(self) -> str:
        return self.storms.phase(self.turn)

    # --- artifacts ---
    def grow_artifacts(self, location: Location, count: int = 1) -> int:
        """Seed hidden artifacts in a node, up to its cap. Returns how many grew."""
        grown = 0
        for _ in range(count):
            if len(location.artifacts) >= location.artifact_cap:
                break
            item = self.content.roll_loot(location.artifact_table, self.rng)
            if item is not None:
                location.artifacts.append(item)
                grown += 1
        return grown

    # --- queries ---
    @property
    def zone(self) -> ZoneMap:
        """The map the player is standing in."""
        return self.content.zone(self.player.map_id)

    def npcs_at(self, location: Location | None) -> list[Npc]:
        """Living NPCs on exactly this node, ordered as they were spawned."""
        if location is None:
            return []
        return [
            npc for npc in self.npcs
            if npc.alive and npc.location is not None and npc.location is location
        ]

    def occupancy(self, map_id: str) -> dict[str, list[Npc]]:
        table: dict[str, list[Npc]] = {}
        for npc in self.npcs:
            if npc.alive and npc.map_id == map_id and npc.location_id:
                table.setdefault(npc.location_id, []).append(npc)
        return table

    def traders_at(self, location: Location | None) -> list[Npc]:
        return [npc for npc in self.npcs_at(location) if npc.is_trader]

    def threats(self) -> list[Npc]:
        """Living NPCs on the player's node who would shoot them right now."""
        if self.player is None:
            return []
        if getattr(self.player.location, "truce", False):
            return []  # neutral ground: hostiles here hold their fire
        return [npc for npc in self.npcs_at(self.player.location) if self.is_hostile_to_player(npc)]

    @property
    def player_in_combat(self) -> bool:
        return bool(self.threats())

    def hostiles_near(self, location: Location) -> int:
        """How many player-hostile NPCs stand on a node, for scouting exits."""
        return sum(1 for npc in self.npcs_at(location) if self.is_hostile_to_player(npc))

    def player_feed(self, lines: int) -> list[pda.Event]:
        """What the player's PDA has picked up: broadcasts, plus what was in earshot."""
        player = self.player
        radius = self.balance.pda.hearing_radius
        zone = self.zone
        near = None if radius < 0 else set(zone.distances_from(player.location_id, radius))
        heard = [
            event for event in self.pda.all()
            if (event.map_id is None or event.map_id == player.map_id)
            and (
                event.category not in pda.LOCAL
                or near is None
                or event.location_id is None
                or event.location_id in near
            )
        ]
        return heard[-lines:] if lines > 0 else heard

    def is_hostile_to_player(self, npc: Npc) -> bool:
        """Whether this NPC would shoot the player right now."""
        if npc.pacified or not npc.alive:
            return False
        if npc.role.hostile_to_player_on_sight:
            return True
        return self.content.factions.is_hostile_to_player(npc.faction, self.player.faction)

    # --- shared world actions ---
    def scavenge_node(self, actor: Actor, location: Location) -> Item | None:
        """Search a node, consuming one of its finite resources on a find.

        Used by both the player command and NPC scavenging so the Zone is
        depleted by everyone equally. A node's pool counts *finds*, not
        attempts, so fruitless searching does not strip it bare.
        """
        if not location.has_resources:
            return None
        item = self.content.roll_loot(location.loot_table, self.rng)
        if item is None:
            return None
        location.take_resource()
        if not actor.inventory.add(item):
            location.ground_items.append(item)
            return None
        return item

    def kill(self, victim: Actor, killer: Actor | None = None, log: bool = True) -> None:
        """Turn an actor into a corpse and settle the consequences."""
        location = victim.location
        extra: list[Item] = []
        bonus = self.content.roll_loot(self.balance.combat.corpse_bonus_table, self.rng)
        if bonus is not None:
            extra.append(bonus)

        cash = 0
        if isinstance(victim, Npc):
            cash = self._pocket_money(victim)
            self._wear_out_armor(victim)
        corpse = victim.make_corpse(self.turn, extra, cash)
        if location is not None:
            location.corpses.append(corpse)

        if isinstance(victim, Npc):
            if victim in self.npcs:
                self.npcs.remove(victim)
            order = self.population.request_reinforcement(victim, self.turn)
            if order is not None:
                self.pda.log(
                    pda.WORLD,
                    f"{self.content.factions.name_of(victim.faction)} are moving people "
                    f"toward {location.name if location else 'the area'}.",
                    location.map_id if location else None,
                )

        for npc in self.npcs:
            if npc.target is victim:
                npc.target = None

        place = location.name if location else "parts unknown"
        if not log:
            if isinstance(killer, Player):
                killer.kills += 1
            return
        self.pda.log(
            pda.DEATH,
            f"{victim.display_name} ({self.content.factions.name_of(victim.faction)}) "
            f"was killed at {place}.",
            location.map_id if location else None,
            {
                "name": victim.display_name,
                "faction": victim.faction or "",
                "place": place,
                "kind": getattr(victim, "type_name", ""),
                "uid": str(victim.uid),
                "plain": victim.name,
                "killer_uid": str(killer.uid) if killer is not None else "",
                "killer_faction": (killer.faction or "") if killer is not None else "",
                "by_player": "yes" if isinstance(killer, Player) else "",
            },
            location.id if location else None,
        )
        if isinstance(killer, Player):
            killer.kills += 1

    def _pocket_money(self, victim: Npc) -> int:
        """What a dead person had on them: their earnings, plus some change."""
        if not self.content.is_person(victim.faction):
            return 0
        low, high = self.balance.combat.corpse_cash
        if victim.is_trader:
            # A trader's purse is the Ledger's money and goes back to it.
            return max(0, victim.template.money) + (self.side_rng.randint(low, high) if high > 0 else 0)
        return max(0, victim.money) + (self.side_rng.randint(low, high) if high > 0 else 0)

    def _wear_out_armor(self, victim: Npc) -> None:
        """Armour that stopped the bullets that killed you is rarely worth taking."""
        survival = self.balance.combat.corpse_armor_survival
        if survival >= 1.0:
            return
        for item in victim.worn_items():
            if not self.side_rng.chance(survival):
                victim.inventory.remove(item)

    def sell_price(self, trader: Npc | None, item: Item) -> int:
        """What a trader pays the player for one of ``item``: the going rate,
        adjusted for what this trader wants. Zero means they won't buy it."""
        base = self.balance.economy.sell_price(item.definition.value)
        profile = trader.template.trade if trader is not None else None
        if profile is None:
            return base
        return int(round(base * profile.rate_for(item.id, item.definition.category)))

    def buy_price(self, value: int) -> int:
        """What a trader charges the player, after the difficulty preset."""
        return max(1, round(self.balance.economy.buy_price(value) * self.difficulty.prices)) if value > 0 else 0

    @property
    def difficulty(self):
        return self.balance.difficulty(getattr(self, "difficulty_id", None))

    def attack(self, attacker: Actor, defender: Actor) -> AttackResult:
        """The one way anybody attacks anybody: darkness, fatigue, wounds, armour."""
        rules = self.balance
        modifier = 0.0
        against_player = defender is self.player
        if against_player:
            modifier += self.difficulty.enemy_accuracy
            health_before = defender.health
        if self.is_night:
            modifier -= rules.combat.night_accuracy_penalty
        if rules.survival.fatigue_per_turn > 0 and attacker.fatigue >= rules.survival.exhausted_at:
            modifier -= rules.survival.exhausted_accuracy_penalty
        result = resolve_attack(attacker, defender, rules.combat, self.rng, modifier)
        scale = self.difficulty.damage_taken
        if against_player and result.damage and scale != 1.0:
            scaled = max(1, round(result.damage * scale))
            defender.health = health_before - scaled
            result.damage = scaled
            result.killed = not defender.alive
        if (
            result.landed and defender.alive
            and rules.survival.bleed_chance > 0
            and self.rng.chance(rules.survival.bleed_chance)
        ):
            defender.bleeding = max(defender.bleeding, rules.survival.bleed_damage)
            result.bled = True
        return result

    def parting_shots(self) -> list[AttackResult]:
        """Hostiles on the player's node fire as the player breaks away."""
        results: list[AttackResult] = []
        chance = self.balance.combat.parting_shot_chance
        for npc in self.threats():
            if npc.spotted_turn == self.turn:
                continue
            if not self.rng.chance(chance):
                continue
            result = self.attack(npc, self.player)
            results.append(result)
            if not self.player.alive:
                break
        return results

    def pursue_player(self, origin: Location, destination: Location) -> list[Npc]:
        """Hostiles who were fighting the player follow them to the next node.

        Each mobile one follows with its role's ``pursue_chance``. They arrive
        with the player and spend that tick raising their weapons, like first
        contact, so running is never punished twice in one turn.
        """
        followers: list[Npc] = []
        if destination.map_id != origin.map_id:
            return followers  # nobody chases across a border
        for npc in self.npcs_at(origin):
            role = npc.role
            if npc.target is not self.player or not role.can_move or role.pursue_chance <= 0:
                continue
            if not self.rng.chance(role.pursue_chance):
                continue
            npc.location = destination
            npc.spotted_turn = self.turn + 1
            followers.append(npc)
        return followers

    def player_throws(self, item: Item) -> list[tuple[Npc, int, bool]]:
        """Throw something explosive into the player's node.

        Returns (victim, damage dealt, killed) for everyone it caught. An
        indiscriminate blast does not care who is hostile, and neither do the
        friends of anyone it hits.
        """
        spec = item.definition.throwable
        present = self.npcs_at(self.player.location)
        if spec.indiscriminate:
            victims = self.rng.sample(present, spec.targets)
        else:
            victims = [npc for npc in present if self.is_hostile_to_player(npc)][: spec.targets]
        results: list[tuple[Npc, int, bool]] = []
        for npc in victims:
            hostile_before = self.is_hostile_to_player(npc)
            dealt = npc.take_damage(self.rng.randint(*spec.damage))
            self.content.factions.record_player_attack(npc.faction, self.player.faction)
            npc.pacified = False
            npc.target = self.player
            killed = not npc.alive
            if killed:
                if hostile_before:
                    self.player.renown += self.balance.combat.renown_per_kill
                self.kill(npc, self.player)
            results.append((npc, dealt, killed))
        return results

    def player_attacks(self, target: Npc) -> AttackResult:
        """Resolve a shot fired by the player, including the reputation fallout."""
        hostile_before = self.is_hostile_to_player(target)
        result = self.attack(self.player, target)
        turned = self.content.factions.record_player_attack(target.faction, self.player.faction)
        target.pacified = False
        target.target = self.player

        if self.balance.combat.aggro_spreads_to_faction_at_node:
            for witness in self.npcs_at(self.player.location):
                if witness is not target and witness.faction == target.faction:
                    witness.pacified = False
                    witness.target = self.player

        for faction_id in turned:
            self.pda.log(
                pda.WORLD,
                f"{self.content.factions.name_of(faction_id)} have marked you hostile.",
                self.player.map_id,
            )
        if result.killed:
            if hostile_before:
                self.player.renown += self.balance.combat.renown_per_kill
            self.kill(target, self.player)
        return result

    # --- the tick ---
    def tick(self) -> TickReport:
        """Advance the whole world by one turn."""
        self.turn += 1
        self.job_news = []
        self.pda.set_turn(self.turn)
        report = TickReport(turn=self.turn)
        rules = self.balance

        report.storm = self._phase_storm()

        if self.player is not None:
            self.player.turns_survived += 1
            report.player_environment = environment.step_environment(
                self.player, rules.survival, self.rng, needs=True, needs_scale=self.difficulty.needs
            )
            self._apply_belt(report)
            if self.storm_phase == ACTIVE and not self.player.location.storm_proof:
                damage = self.balance.storms.damage_per_turn
                self.player.health -= damage
                report.player_environment.storm_damage = damage

        self._phase_environment()
        self._phase_decisions(report)
        self._phase_engagement(report)
        report.attacks_on_player = self._phase_combat(report)
        self._phase_upkeep(report)

        if self.jobs is not None:
            self.jobs.update(self)
        self.stories.step(self)
        self.comms.step(self)

        if self.player is not None and not self.player.alive:
            report.player_died = True

        # Anything the player does before the next tick belongs to that turn,
        # not this one, so their own actions read correctly in the log.
        self.pda.set_turn(self.turn + 1)
        return report

    def _phase_storm(self) -> str | None:
        change = self.storms.step(self.turn)
        if change is None:
            return None
        self.pda.log(pda.WORLD, self.storms.text(change), None, {"storm": change})
        if change == "end" and self.balance.storms.refresh_artifacts:
            for zone in self.content.maps.values():
                for location in zone:
                    if location.artifact_table and location.artifact_cap > 0:
                        self.grow_artifacts(location, location.artifact_cap)
        return change

    def _apply_belt(self, report: TickReport) -> None:
        """Belted artifacts act every turn, for better and worse."""
        from ..model.items import EFFECT_OPS

        player = self.player
        for item in player.belt_items():
            for effect in item.definition.passive.per_turn:
                operation = EFFECT_OPS.get(effect.op)
                if operation is not None:
                    operation(player, effect.amount, self.balance.survival)
        player.refresh_capacity(player.base_capacity)

    def _phase_environment(self) -> None:
        storm = self.storm_phase == ACTIVE
        for npc in list(self.npcs):
            if not npc.alive:
                continue
            if npc.template.hazard_immune:
                environment.apply_bleeding(npc, self.balance.survival, self.rng, environment.EnvironmentReport())
                continue
            environment.step_environment(npc, self.balance.survival, self.rng)
            by_storm = False
            if storm and npc.alive and npc.location is not None and not npc.location.storm_proof:
                npc.health -= self.balance.storms.damage_per_turn
                if not npc.alive:
                    by_storm = True
                    self.pda.log(
                        pda.DEATH,
                        f"{npc.display_name} was caught in the open by the {self.balance.storms.name}.",
                        npc.map_id,
                        {"name": npc.display_name, "faction": npc.faction or "",
                         "place": npc.location.name, "kind": npc.type_name},
                        npc.location_id,
                    )
            if not npc.alive:
                self.kill(npc, log=not by_storm)

    def _world_view(self, map_id: str) -> WorldView | None:
        """What NPCs on one map can see of the world this tick."""
        zone = self.content.maps.get(map_id)
        if zone is None:
            return None
        return WorldView(
            zone=zone,
            content=self.content,
            rng=self.rng,
            occupancy=self.occupancy(map_id),
            scavenge=self.scavenge_node,
            storm_alert=self.storm_phase in (WARNING, ACTIVE),
            report=lambda category, text, npc: self.pda.log(
                category, text, npc.map_id, location_id=npc.location_id
            ),
        )

    def _phase_decisions(self, report: TickReport | None = None) -> None:
        """Let every NPC act, one map at a time so each sees a coherent world."""
        by_map: dict[str, list[Npc]] = {}
        for npc in self.npcs:
            if npc.alive and npc.map_id:
                by_map.setdefault(npc.map_id, []).append(npc)

        for map_id, residents in by_map.items():
            view = self._world_view(map_id)
            if view is None:
                continue
            for npc in residents:
                if not npc.alive:
                    continue
                previous = npc.location
                action = self.brain.decide(npc, view)
                if (
                    report is not None and npc.location is not previous and previous is not None
                    and npc.target is self.player and self.player is not None
                    and self.player.location is previous
                ):
                    report.fled.append((npc, npc.location))
                if npc.location is not previous and previous is not None:
                    if npc.map_id == map_id:
                        self.stories.footsteps(self, npc, previous, npc.location)
                    self.pda.log(
                        pda.MOVEMENT,
                        f"{npc.display_name} moved from {previous.name} to {npc.location.name}.",
                        map_id,
                        location_id=npc.location_id,
                    )
                    if npc in view.occupancy.get(previous.id, []):
                        view.occupancy[previous.id].remove(npc)
                    # A migrant that stepped across a border is no longer part of
                    # this map's picture; do not put them back into it.
                    if npc.map_id == map_id:
                        view.occupancy.setdefault(npc.location_id, []).append(npc)
                elif action.startswith("found "):
                    found = next(
                        (d for d in self.content.items.values() if d.name == action[len("found "):]), None
                    )
                    self.pda.log(
                        pda.SCAVENGE, f"{npc.display_name} {action} at {npc.location.name}.",
                        map_id,
                        {"item": found.name, "value": str(found.value),
                         "finder": str(npc.uid), "place": npc.location.name} if found else None,
                        location_id=npc.location_id,
                    )

    def _phase_engagement(self, report: TickReport) -> None:
        """Decide who is shooting at whom, node by node."""
        factions = self.content.factions
        by_node: dict[tuple[str, str], list[Npc]] = {}
        for npc in self.npcs:
            if npc.alive and npc.map_id and npc.location_id:
                by_node.setdefault((npc.map_id, npc.location_id), []).append(npc)

        engage_chance = self.balance.combat.engage_chance
        for (map_id, location_id), present in by_node.items():
            if getattr(present[0].location, "truce", False):
                for npc in present:
                    npc.target = None  # nobody starts anything on neutral ground
                continue
            for npc in present:
                if npc.target is not None and npc.target.alive and npc.target.location is npc.location:
                    continue
                npc.target = None
                enemies = [
                    other for other in present
                    if other is not npc and factions.is_hostile(npc.faction, other.faction)
                ]
                if enemies and self.rng.chance(engage_chance):
                    npc.target = self.rng.choice(enemies)

            if (
                self.player is not None
                and self.player.alive
                and self.player.location_id == location_id
                and self.player.map_id == map_id
            ):
                for npc in present:
                    if npc.target is None and self.is_hostile_to_player(npc):
                        npc.target = self.player
                        if self.balance.combat.first_contact_grace:
                            npc.spotted_turn = self.turn
                            report.spotted.append(npc)

    def _phase_combat(self, report: TickReport) -> list[AttackResult]:
        """Everyone with a target takes one shot."""
        on_player: list[AttackResult] = []
        views: dict[str, WorldView | None] = {}
        for npc in list(self.npcs):
            target = npc.target
            if not npc.alive or target is None:
                continue
            if not target.alive or target.location is not npc.location or getattr(npc.location, "truce", False):
                npc.target = None
                continue

            if target is self.player and npc.spotted_turn == self.turn:
                continue  # Just noticed you: this tick they raise the weapon.

            if should_break_contact(npc, self.balance.combat, self.rng):
                if npc.map_id not in views:
                    views[npc.map_id] = self._world_view(npc.map_id)
                view = views[npc.map_id]
                retreat = (
                    self.brain.retreat_target(npc, view) if view is not None
                    else self.rng.choice(npc.location.neighbor_list())
                )
                if retreat is not None:
                    if target is self.player:
                        report.fled.append((npc, retreat))
                    self.pda.log(
                        pda.COMBAT,
                        f"{npc.display_name} breaks contact and falls back to {retreat.name}.",
                        npc.map_id,
                        {"place": npc.location.name, "retreat": retreat.name},
                        location_id=npc.location_id,
                    )
                    npc.location = retreat
                    npc.target = None
                    continue

            result = self.attack(npc, target)
            if target is self.player:
                on_player.append(result)
            else:
                self.pda.log(
                    pda.COMBAT,
                    result.describe(npc.display_name, target.display_name)
                    + f" ({npc.location.name})",
                    npc.map_id,
                    {"place": npc.location.name, "faction": npc.faction or "",
                     "attacker": str(npc.uid), "target_faction": target.faction or "",
                     "target_kind": getattr(target, "type_name", "") if isinstance(target, Npc) else ""},
                    npc.location_id,
                )
            if result.killed:
                if target is self.player:
                    report.player_died = True
                else:
                    self.kill(target, npc)
                    npc.target = None
        return on_player

    def _phase_upkeep(self, report: TickReport) -> None:
        """Regenerate resources, restock traders, and top the population back up."""
        world = self.balance.world
        decay_after = world.corpse_decay_turns
        for zone in self.content.maps.values():
            for location in zone:
                if (
                    world.artifact_regen_chance > 0 and location.artifact_table
                    and len(location.artifacts) < location.artifact_cap
                    and self.rng.chance(world.artifact_regen_chance)
                ):
                    self.grow_artifacts(location)
                if world.resource_regen_chance > 0 and location.resources < world.resource_regen_cap:
                    if self.rng.chance(world.resource_regen_chance):
                        location.replenish(1, world.resource_regen_cap)
                if decay_after > 0 and location.corpses:
                    # Bodies rot, and whatever was on them goes with the crows.
                    # Without this the Zone silently accumulates a loot pile at
                    # every contested node.
                    location.corpses = [
                        corpse for corpse in location.corpses
                        if not corpse.is_empty and self.turn - corpse.turn < decay_after
                    ]

        for npc in self.npcs:
            if npc.is_trader and self.spawner.restock(npc, self.turn):
                self.pda.log(
                    pda.TRADE,
                    f"{npc.display_name} has fresh stock at "
                    f"{npc.location.name if npc.location else 'their post'}.",
                    npc.map_id,
                    {"restock": str(npc.uid), "place": npc.location.name if npc.location else ""},
                )

        if self.turn % self.balance.population.check_every_turns == 0:
            protect = self.player.location if self.player else None
            scale = world.night_spawn_multiplier if self.is_night else 1.0
            for zone in self.content.maps.values():
                change = self.population.maintain(zone, self.npcs, self.turn, protect, scale)
                for npc in change.spawned:
                    self.npcs.append(npc)
                    self.pda.log(
                        pda.SPAWN,
                        f"{npc.display_name} ({self.content.factions.name_of(npc.faction)}) "
                        f"arrived at {npc.location.name}.",
                        zone.id,
                    )
                    if self.player and npc.location is self.player.location:
                        report.arrivals.append(npc.display_name)
                for npc in change.despawned:
                    if npc in self.npcs:
                        self.npcs.remove(npc)

        for npc in self.population.due_reinforcements(self.turn, dict(self.content.maps), self.npcs):
            self.npcs.append(npc)
            self.pda.log(
                pda.SPAWN,
                f"Reinforcement: {npc.display_name} arrived at {npc.location.name}.",
                npc.map_id,
            )
