"""A sensible bot, for balancing: how long does a careful player last?

The monkey hunts crashes with nonsense. This one plays like a cautious human:
fights from cover, patches wounds, eats and sleeps, runs for a roof when the
storm warning sounds, sells its salvage, and explores. Its deaths are the
balance report: if the careful player keeps dying to the same thing, that
thing is overtuned.

    python -m tools.survivor --games 20 --turns 2000
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile
from collections import Counter
from pathlib import Path

os.environ.setdefault("TZ_HOME", tempfile.mkdtemp(prefix="tz-survivor-"))

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.content import loader  # noqa: E402
from engine.ui.game import Game  # noqa: E402


def _has_effect(item, op: str) -> bool:
    return any(effect.op == op for effect in item.definition.effects)


def _best(game, op: str):
    items = [item for item in game.player.inventory if _has_effect(item, op)]
    return items[0] if items else None


class Survivor:
    def __init__(self, game: Game, rng: random.Random) -> None:
        self.game = game
        self.rng = rng
        self.fights = 0
        self.enemies: set = set()       # everyone who has fought the bot in the current fight
        self.outcomes: Counter = Counter()  # how each enemy's fight ended
        self.flee_to: int | None = None     # the exit chosen when running for it

    @property
    def player(self):
        return self.game.player

    def act(self) -> str:
        """Pick the next command, most urgent first."""
        game, player = self.game, self.player
        survival = game.content.balance.survival
        threats = game.engine.threats()
        self._track_fight(threats)

        if player.bleeding and _best(game, "stop_bleeding"):
            return f"use {_best(game, 'stop_bleeding').name}"
        if player.health < 45 and _best(game, "heal"):
            return f"use {_best(game, 'heal').name}"

        if not threats:
            self.flee_to = None
        if threats:
            self.fights += 1
            weapon = player.ensure_weapon()
            usable = weapon is not None and (weapon.loaded > 0 or player.inventory.count_of(weapon.definition.weapon.ammo) > 0)
            if not usable or (player.health < 30 and not _best(game, "heal")):
                self._end_fight(player_fled=True)
                return self._flee()
            if weapon.loaded == 0:
                return "reload"
            if not player.in_cover:
                return "cover"
            throwable = next((i for i in player.inventory if i.definition.throwable), None)
            if throwable and len(threats) >= 2 and all(game.engine.is_hostile_to_player(n) for n in game.present()):
                return f"throw {throwable.name}"
            target = min(threats, key=lambda npc: npc.health)
            return f"fire {game.present().index(target) + 1}"

        if game.engine.storm_phase != "calm" and not player.location.storm_proof:
            return self._toward_shelter()
        if player.rads > survival.rad_sickness_threshold * 0.6 and _best(game, "reduce_rads"):
            return f"use {_best(game, 'reduce_rads').name}"
        if survival.hunger_per_turn and player.hunger > 55 and _best(game, "feed"):
            return f"use {_best(game, 'feed').name}"
        if survival.fatigue_per_turn and player.fatigue > 65:
            if player.location.shelter:
                return "sleep 6"
            return self._toward_shelter()
        if player.health < 70 and player.location.shelter and survival.fatigue_per_turn:
            return "sleep 3"

        if player.location.corpses:
            return "loot all"
        if game.engine.traders_at(player.location) and self._has_salvage():
            return self._sell()
        if game.engine.traders_at(player.location) and self._needs_supplies():
            return self._buy()
        if self._low_on_supplies() and not game.engine.traders_at(player.location):
            step = self._toward_market()
            if step:
                return step
        searched = player.scavenge_attempts.get(player.location.id, 0)
        if (player.location.has_resources and searched < game.content.balance.world.player_scavenge_attempts_per_visit
                and self.rng.random() < 0.6):
            return "scavenge"
        if player.location.artifacts and any(i.definition.detector for i in player.inventory):
            return "scan"
        return self._explore()

    # --- measuring fights ---
    def _track_fight(self, threats) -> None:
        if threats:
            self.enemies.update(threats)
        elif self.enemies:
            self._end_fight()

    def _end_fight(self, player_fled: bool = False) -> None:
        here = self.player.location
        for npc in self.enemies:
            if not npc.alive:
                self.outcomes["enemy killed"] += 1
            elif player_fled:
                self.outcomes["bot fled"] += 1
            elif npc.location is not here:
                self.outcomes["enemy left"] += 1
            else:
                self.outcomes["stopped fighting"] += 1
        self.enemies = set()

    # --- movement ---
    def _flee(self) -> str:
        exits = self.game.exits()
        safe = [i for i, (loc, _c) in enumerate(exits, 1)
                if not any(self.game.engine.is_hostile_to_player(n) for n in self.game.engine.npcs_at(loc))]
        # Running past enemies needs the same 'go' twice, so stick to one exit.
        options = safe or list(range(1, len(exits) + 1))
        if self.flee_to not in options:
            self.flee_to = self.rng.choice(options)
        return f"go {self.flee_to}"

    def _toward_shelter(self) -> str:
        zone = self.game.engine.zone
        here = self.player.location
        shelters = [loc for loc in zone if loc.storm_proof]
        target = zone.nearest(here.id, shelters) if shelters else None
        if target is None or target.id == here.id:
            return "wait"
        path = zone.path(here.id, target.id)
        if not path or len(path) < 2:
            return "wait"
        return f"go {zone.get(path[1]).name}"

    def _low_on_supplies(self) -> bool:
        weapon = self.player.ensure_weapon()
        if self.player.money < 60:
            return False
        if weapon is not None:
            spec = weapon.definition.weapon
            if weapon.loaded + self.player.inventory.count_of(spec.ammo) < spec.magazine:
                return True
        return not _best(self.game, "stop_bleeding") and not _best(self.game, "heal")

    def _toward_market(self) -> str | None:
        zone = self.game.engine.zone
        here = self.player.location
        markets = [loc for loc in zone if self.game.engine.traders_at(loc)
                   and not any(self.game.engine.is_hostile_to_player(n) for n in self.game.engine.traders_at(loc))]
        target = zone.nearest(here.id, markets) if markets else None
        if target is None or target.id == here.id:
            return None
        path = zone.path(here.id, target.id)
        return f"go {zone.get(path[1]).name}" if path and len(path) > 1 else None

    def _explore(self) -> str:
        exits = self.game.exits()
        if not exits:
            return "wait"
        fresh = [i for i, (loc, _c) in enumerate(exits, 1) if not self.player.has_visited(loc)]
        quiet = [i for i, (loc, _c) in enumerate(exits, 1)
                 if not any(self.game.engine.is_hostile_to_player(n) for n in self.game.engine.npcs_at(loc))]
        pool = [i for i in fresh if i in quiet] or quiet or list(range(1, len(exits) + 1))
        return f"go {self.rng.choice(pool)}"

    # --- trade ---
    def _has_salvage(self) -> bool:
        return any(self._sellable(item) and self._wanted(item) for item in self.player.inventory)

    def _wanted(self, item) -> bool:
        """Whether the trader here will pay anything for the item."""
        trader = self.game.engine.traders_at(self.player.location)[0]
        return self.game.engine.sell_price(trader, item) > 0

    def _sellable(self, item) -> bool:
        d = item.definition
        player = self.player
        if item is player.equipped_weapon or item in player.worn_items() or item in player.belt_items():
            return False
        if d.effects or d.detector or d.category in ("ammo", "quest"):
            return False
        return d.value > 0

    def _sell(self) -> str:
        item = next(i for i in self.player.inventory if self._sellable(i) and self._wanted(i))
        return f"sell {item.name}"

    def _ammo_wanted(self, trader):
        """The ammunition for the weapon in hand, if the bot is short and the trader has it."""
        weapon = self.player.ensure_weapon()
        if weapon is None:
            return None
        spec = weapon.definition.weapon
        if self.player.inventory.count_of(spec.ammo) >= spec.magazine * 2:
            return None
        return next((i for i in trader.stock if i.definition.id == spec.ammo), None)

    def _needs_supplies(self) -> bool:
        if self.player.money < 60:
            return False
        trader = self.game.engine.traders_at(self.player.location)[0]
        if self._ammo_wanted(trader) is not None:
            return True
        wanted = {"heal": 2, "stop_bleeding": 2, "feed": 2}
        for op, count in wanted.items():
            have = sum(i.count if i.definition.stackable else 1 for i in self.player.inventory if _has_effect(i, op))
            if have < count and any(_has_effect(i, op) for i in trader.stock):
                return True
        return False

    def _buy(self) -> str:
        trader = self.game.engine.traders_at(self.player.location)[0]
        ammo = self._ammo_wanted(trader)
        if ammo is not None:
            return f"buy {ammo.name} {min(ammo.count if ammo.definition.stackable else 1, 20)}"
        for op in ("stop_bleeding", "heal", "feed"):
            item = next((i for i in trader.stock if _has_effect(i, op)), None)
            if item is not None:
                return f"buy {item.name}"
        return "wait"


def run(pack: str, seed: int, turns: int, verbose: bool = False) -> dict:
    game = Game.headless(loader.load(ROOT / "content" / pack), seed=seed)
    bot = Survivor(game, random.Random(seed))
    steps = 0
    last = None
    stuck = 0
    stuck_waits = 0
    while game.running and game.engine.turn < turns and steps < turns * 4:
        command = bot.act()
        game.execute(command)
        if game.trading_with is not None:
            game.execute("leave")
        if game.conversation is not None:
            game.execute("0")
        steps += 1
        # Free actions (selling, buying) take no turn, so only a command that
        # changed nothing at all counts as stuck.
        inv = game.player.inventory
        state = (game.engine.turn, game.player.money, len(inv.items), round(inv.total_weight, 2))
        if state == last:
            stuck += 1
            if stuck > 3:
                game.execute("wait")
                stuck_waits += 1
                stuck = 0
        else:
            stuck = 0
        last = state
        if verbose:
            print(game.engine.turn, command, game.player.health)
    player = game.player
    return {
        "seed": seed,
        "turns": game.engine.turn,
        "dead": game.dead,
        "cause": _cause(game.death_cause) if game.dead else None,
        "kills": player.kills,
        "money": player.money,
        "explored": len(player.visited),
        "fights": bot.fights,
        "outcomes": bot.outcomes,
        "stuck": stuck_waits,
    }


def _cause(text: str | None) -> str:
    if not text:
        return "unknown"
    lowered = text.lower()
    for key in ("tide", "storm", "bled", "starv", "anomaly", "radiation"):
        if key in lowered:
            return key
    if lowered.startswith("killed by"):
        name = text[len("Killed by "):].split(" at ")[0]
        return "killed by " + (name.split("(")[1].rstrip(")") if "(" in name else name)
    return text[:40]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pack", default="hollow")
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--turns", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    results = [run(args.pack, args.seed + i, args.turns) for i in range(args.games)]
    dead = [r for r in results if r["dead"]]
    print(f"{len(results) - len(dead)}/{len(results)} survived {args.turns} turns")
    print("median turns lived:", sorted(r["turns"] for r in results)[len(results) // 2])
    print("causes of death:", Counter(r["cause"] for r in dead).most_common())
    outcomes = sum((r["outcomes"] for r in results), Counter())
    total = sum(outcomes.values()) or 1
    print("how enemies' fights ended:", ", ".join(
        f"{name} {count} ({count / total:.0%})" for name, count in outcomes.most_common()))
    print("avg kills %.1f  avg explored %.1f  avg money %d  avg fights %.0f" % (
        sum(r["kills"] for r in results) / len(results),
        sum(r["explored"] for r in results) / len(results),
        sum(r["money"] for r in results) / len(results),
        sum(r["fights"] for r in results) / len(results),
    ))
    stuck = sum(r["stuck"] for r in results)
    if stuck:
        # A bot that cannot act waits in place; that inflates survival, so say so.
        print(f"warning: the bot was stuck and waited {stuck} times; survival above is inflated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
