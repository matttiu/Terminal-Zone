"""Combat resolution.

One function resolves every attack in the game — NPC on NPC, NPC on player,
player on NPC — so weapons, ammo, armor and variance behave identically no
matter who pulls the trigger.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..model.balance import CombatRules
from ..model.items import Item
from ..rng import Rng
from .actors import Actor, Npc


@dataclass
class AttackResult:
    """What one attack did, for the log and the UI to describe."""

    attacker: Actor
    defender: Actor
    damage: int = 0
    weapon_name: str = ""
    killed: bool = False
    dry: bool = False  # Attacker had a weapon but nothing to feed it.
    armed: bool = True  # False for claws and bare hands.
    missed: bool = False
    chance: float = 1.0  # The hit chance that was rolled against.
    bled: bool = False  # The hit opened a bleeding wound.

    @property
    def landed(self) -> bool:
        return self.damage > 0

    def describe(self, attacker: str, defender: str, second_person: bool = False) -> str:
        """One line of combat narration, phrased for the weapon actually used.

        ``second_person`` switches the verb to agree with "You" as the subject.
        """
        if self.missed:
            if not self.armed:
                verb = "lunge at" if second_person else "lunges at"
                return f"{attacker} {verb} {defender} and misses."
            verb = "fire at" if second_person else "fires at"
            return f"{attacker} {verb} {defender} with {self.weapon_name} and misses."
        if not self.armed:
            if self.weapon_name == "claws":
                verb = "tear into" if second_person else "tears into"
            else:
                verb = "swing at" if second_person else "swings at"
            return f"{attacker} {verb} {defender} for {self.damage}."
        verb = "fire on" if second_person else "fires on"
        return f"{attacker} {verb} {defender} with {self.weapon_name} for {self.damage}."


def reload_weapon(actor: Actor, weapon: Item) -> bool:
    """Refill a weapon from the actor's ammo. False if there is none to load."""
    spec = weapon.definition.weapon
    if spec is None or spec.ammo is None:
        return False
    needed = spec.magazine - weapon.loaded
    if needed <= 0:
        return True
    loaded = actor.inventory.consume(spec.ammo, needed)
    weapon.loaded += loaded
    return loaded > 0


def _base_damage(attacker: Actor, rules: CombatRules) -> tuple[int, str, bool, bool, float]:
    """Damage, weapon name, whether left dry, whether armed, and accuracy."""
    weapon = attacker.ensure_weapon()
    natural = getattr(attacker, "natural_damage", 0)

    if weapon is not None:
        if weapon.loaded > 0 or reload_weapon(attacker, weapon):
            weapon.loaded -= 1
            spec = weapon.definition.weapon
            return spec.damage, weapon.name, False, True, spec.accuracy
        if natural > 0:
            return natural, "claws", False, False, 1.0
        return rules.unarmed_damage, "fists", True, False, 1.0

    if natural > 0:
        return natural, "claws", False, False, 1.0
    return rules.unarmed_damage, "fists", False, False, 1.0


def hit_chance(
    attacker: Actor, defender: Actor, rules: CombatRules, accuracy: float, modifier: float = 0.0
) -> float:
    """The chance this attack lands, from the rules and both actors' state."""
    chance = rules.base_hit_chance * accuracy + modifier
    if attacker.aiming:
        chance += rules.aim_bonus
    if rules.wounded_accuracy_penalty > 0 and attacker.max_health > 0:
        wounds = 1.0 - max(0, attacker.health) / attacker.max_health
        chance *= 1.0 - rules.wounded_accuracy_penalty * wounds
    if defender.in_cover:
        location = defender.location
        cover = location.cover if location is not None and location.cover > 0 else rules.cover_bonus
        chance -= cover
    return max(rules.min_hit_chance, min(rules.max_hit_chance, chance))


def resolve_attack(
    attacker: Actor, defender: Actor, rules: CombatRules, rng: Rng, modifier: float = 0.0
) -> AttackResult:
    """Run one attack: pick a weapon, spend ammo, roll to hit, apply variance and armor.

    ``modifier`` is added to the hit chance by the caller for conditions the
    combat rules do not see, such as darkness or exhaustion.
    """
    damage, weapon_name, dry, armed, accuracy = _base_damage(attacker, rules)
    chance = hit_chance(attacker, defender, rules, accuracy, modifier)
    attacker.aiming = False
    if not rng.chance(chance):
        return AttackResult(
            attacker=attacker, defender=defender, damage=0, weapon_name=weapon_name,
            killed=False, dry=dry, armed=armed, missed=True, chance=chance,
        )

    if rules.hit_variance > 0:
        spread = damage * rules.hit_variance
        damage = int(round(rng.uniform(damage - spread, damage + spread)))
    damage = max(0, damage)

    dealt = defender.take_damage(damage)
    return AttackResult(
        attacker=attacker,
        defender=defender,
        damage=dealt,
        weapon_name=weapon_name,
        killed=not defender.alive,
        dry=dry,
        armed=armed,
        chance=chance,
    )


def should_break_contact(npc: Npc, rules: CombatRules, rng: Rng) -> bool:
    """Whether a wounded NPC bolts instead of trading another shot.

    Actors whose role cannot move — a trader behind a counter — hold their
    ground no matter how badly it is going. Letting them flee once abandoned
    their post for good and left the map without a trader.
    """
    if not npc.role.can_move or not npc.role.breaks_contact:
        return False
    if rules.break_contact_below_health <= 0:
        return False
    if npc.health >= rules.break_contact_below_health:
        return False
    return rng.chance(rules.break_contact_chance)
