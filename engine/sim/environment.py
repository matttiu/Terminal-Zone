"""Radiation, anomalies, and the slow attrition of standing in the wrong place.

These are the rules that apply to every actor equally, player included. All
magnitudes come from ``balance.json``'s ``survival`` block.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..model.balance import SurvivalRules
from ..rng import Rng
from .actors import Actor


@dataclass
class EnvironmentReport:
    """What the environment did to one actor this turn."""

    rads_gained: float = 0.0
    radiation_damage: int = 0
    sickness_damage: int = 0
    anomaly_damage: int = 0
    anomaly_triggered: bool = False
    anomaly_avoided: bool = False
    sheltered: bool = False
    starvation_damage: int = 0
    bleed_damage: int = 0
    bleed_stopped: bool = False
    storm_damage: int = 0
    hungry: bool = False
    exhausted: bool = False

    @property
    def total_damage(self) -> int:
        return (
            self.radiation_damage + self.sickness_damage + self.anomaly_damage
            + self.starvation_damage + self.bleed_damage + self.storm_damage
        )

    @property
    def is_quiet(self) -> bool:
        return not (self.total_damage or self.rads_gained or self.anomaly_triggered)


def apply_radiation(actor: Actor, rules: SurvivalRules) -> EnvironmentReport:
    """Accrue rads from the node, then apply direct and sickness damage."""
    report = EnvironmentReport()
    location = actor.location
    if location is None or not actor.alive:
        return report

    ambient = location.radiation
    if ambient > 0:
        if location.shelter and rules.shelter_blocks_radiation:
            report.sheltered = True
        else:
            effective = ambient * (1.0 - actor.rad_protection)
            if effective > 0:
                actor.rads += effective
                report.rads_gained = effective
                damage = int(effective * rules.rad_damage_per_point)
                if damage > 0:
                    actor.health -= damage
                    report.radiation_damage = damage

    if actor.rads >= rules.rad_sickness_threshold and rules.rad_sickness_damage > 0:
        actor.health -= rules.rad_sickness_damage
        report.sickness_damage = rules.rad_sickness_damage

    if rules.rad_decay_per_turn > 0:
        actor.rads = max(0.0, actor.rads - rules.rad_decay_per_turn)

    return report


def check_anomaly(actor: Actor, rules: SurvivalRules, rng: Rng) -> EnvironmentReport:
    """Roll the node's anomaly risk. A perception check can spare the actor."""
    report = EnvironmentReport()
    location = actor.location
    if location is None or not actor.alive or location.anomaly_risk <= 0:
        return report

    if not rng.chance(location.anomaly_risk):
        return report

    report.anomaly_triggered = True
    if rng.chance(rules.anomaly_avoid_chance):
        report.anomaly_avoided = True
        return report

    # The node's risk is the chance of walking into one; how badly it hurts is a
    # property of anomalies, not of how thick the field is. Deriving damage from
    # risk meant a 0.18 field could only ever deal exactly 1.
    damage = rng.randint(*rules.anomaly_damage)
    actor.health -= damage
    report.anomaly_damage = damage
    return report


def probe_anomaly(location, rules: SurvivalRules, rng: Rng) -> bool:
    """A thrown bolt: reports whether the node is dangerous, without stepping in.

    When content disables ``bolt_reveals_anomaly`` this degrades to a plain
    risk roll, so the bolt becomes a gamble rather than a detector.
    """
    if location is None or location.anomaly_risk <= 0:
        return False
    if rules.bolt_reveals_anomaly:
        return True
    return rng.chance(location.anomaly_risk)


def apply_bleeding(actor: Actor, rules: SurvivalRules, rng: Rng, report: EnvironmentReport) -> None:
    if actor.bleeding <= 0 or not actor.alive:
        return
    actor.health -= actor.bleeding
    report.bleed_damage = actor.bleeding
    if rng.chance(rules.bleed_clot_chance):
        actor.bleeding = 0
        report.bleed_stopped = True


def apply_needs(actor: Actor, rules: SurvivalRules, report: EnvironmentReport, scale: float = 1.0) -> None:
    """Hunger and fatigue. Only applied to the player; NPCs are not simulated eating."""
    if rules.hunger_per_turn > 0:
        actor.hunger = min(100.0, actor.hunger + rules.hunger_per_turn * scale)
        if actor.hunger >= rules.starving_at:
            report.hungry = True
            actor.health -= rules.starvation_damage
            report.starvation_damage = rules.starvation_damage
    if rules.fatigue_per_turn > 0:
        actor.fatigue = min(100.0, actor.fatigue + rules.fatigue_per_turn * scale)
        report.exhausted = actor.fatigue >= rules.exhausted_at


def step_environment(
    actor: Actor, rules: SurvivalRules, rng: Rng, needs: bool = False, needs_scale: float = 1.0
) -> EnvironmentReport:
    """Full per-turn environmental pass for one actor."""
    report = apply_radiation(actor, rules)
    anomaly = check_anomaly(actor, rules, rng)
    report.anomaly_damage = anomaly.anomaly_damage
    report.anomaly_triggered = anomaly.anomaly_triggered
    report.anomaly_avoided = anomaly.anomaly_avoided
    apply_bleeding(actor, rules, rng, report)
    if needs:
        apply_needs(actor, rules, report, needs_scale)
    return report
