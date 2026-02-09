import time
import os
from colorama import Fore, Style, init

init(autoreset=True)

from world import ZoneMap, Location
from entities import Player, NPC
from systems import SimulationEngine, EntityManager
from items import Medkit, Vodka, Artifact, Makarov, Gasmask, Bullet, Weapon
import mechanics
import random


class Game:
    def __init__(self):
        print(Fore.GREEN + "--- INITIALIZING SYSTEM: TERMINAL ZONE ---")
        print(Fore.YELLOW + "A-Life Heartbeat: ACTIVE\n")

        # build a simple demo map
        self.map = ZoneMap()
        base = Location('Base', 'Safe shelter', radiation=0.0, anomaly_risk=0.0, is_shelter=True)
        ruins = Location('Ruins', 'Crumbling buildings', radiation=2.0, anomaly_risk=0.2)
        field = Location('Field', 'Open field', radiation=0.5, anomaly_risk=0.05)
        self.map.add_location(base); self.map.add_location(ruins); self.map.add_location(field)
        self.map.connect('Base', 'Ruins'); self.map.connect('Ruins', 'Field')

        # player and NPCs
        self.player = Player('You', location=base)

        # initialize the simulation engine (start with empty NPC list)
        self.engine = SimulationEngine([], self.map)

        # spawn a bandit group in the Ruins using the EntityManager
        mgr = EntityManager(self.engine, self.map)
        mgr.spawn_group(5, faction="Bandit", location_name="Ruins")

        # spawn Sidorovich at Base as the trader
        sidor = NPC('Sidorovich', location=base)
        sidor.is_trader = True
        sidor.faction = 'Trader'
        # seed his stock: medkits, vodka, bullets
        sidor.stock = [Medkit(), Vodka(), Bullet(10)]
        self.engine.npcs.append(sidor)

        # give the player a starting loadout: 1x Makarov and 1x Gasmask
        self.player.inventory.add(Makarov())
        self.player.inventory.add(Gasmask())

        # starting money and scavenge luck/state
        self.player.money = 100
        self.player.scavenge_luck = 0.10
        self.scavenge_attempts = {}

        # show HUD at game start
        self.display_hud()

    def look(self):
        loc = self.player.location
        print(f"{Fore.CYAN}{loc.name}{Style.RESET_ALL}: {loc.description}")
        print('Neighbors:', ', '.join(loc.neighbors.keys()))
        # List NPCs present at the exact same Location object (include loot counts)
        present = [n for n in self.engine.npcs if n.location == loc]
        if present:
            formatted = []
            for n in present:
                loot_count = len(getattr(n, 'inventory').items) if getattr(n, 'inventory', None) else 0
                loot_label = f" (Loot: {loot_count} items)" if loot_count > 0 else ""
                formatted.append(f"{n.name} [{getattr(n,'faction','unknown')}]" + loot_label)
            print('NPCs here: ' + ', '.join(formatted))
        else:
            print('NPCs here: None')

    def move(self, target: str) -> bool:
        moved = self.player.move_to(target, self.map)
        if moved:
            print(Fore.GREEN + f"You move to {self.player.location.name}")
            # tick the simulation whenever player performs a successful action
            self.engine.tick()
            mechanics.process_environment(self.player, self.engine.pda)
            mechanics.check_anomaly(self.player, self.engine.pda)
            # moving resets per-location scavenge attempt counters
            self.scavenge_attempts = {}
            # After moving, show HUD automatically
            self.display_hud()
            return True
        else:
            print(Fore.RED + "Cannot move there.")
            return False

    def display_hud(self):
        # Divider
        print('-' * 40)
        loc = self.player.location
        print(f"{Fore.CYAN}{loc.name}{Style.RESET_ALL}: {loc.description}")
        # Vitals: HP, Rads, Ammo (sum of weapon ammo)
        ammo = 0
        for it in self.player.inventory.items:
            try:
                if isinstance(it, Weapon):
                    ammo += getattr(it, 'ammo_count', 0)
            except Exception:
                pass
        print(f"Vitals: HP: {self.player.health} | RADS: {self.player.rads:.1f} | AMMO: {ammo} | RU: {self.player.money}")
        # Presence: list NPCs in same location
        present = [n for n in self.engine.npcs if n.location == loc]
        if present:
            out = []
            for n in present:
                loot_count = len(getattr(n, 'inventory').items) if getattr(n, 'inventory', None) else 0
                loot_label = f" (Loot: {loot_count} items)" if loot_count > 0 else ""
                out.append(f"{n.name} ({getattr(n,'faction','unknown')}){loot_label}")
            print('Presence: ' + ', '.join(out))
        else:
            print('Presence: None')

    def scavenge(self) -> None:
        loc = self.player.location
        if not hasattr(loc, 'scavenge'):
            print('Nothing to scavenge here.')
            return
        # per-location attempt limit: max 3 attempts per location per player-turn
        loc_key = loc.name
        attempts = self.scavenge_attempts.get(loc_key, 0)
        if attempts >= 3:
            print(Fore.YELLOW + 'You have searched here too many times. Try somewhere else or move first.')
            return

        # increment attempt counter
        self.scavenge_attempts[loc_key] = attempts + 1

        item = loc.scavenge()
        if not item:
            # failure -> increase pity (scavenge_luck)
            self.player.scavenge_luck = min(0.5, self.player.scavenge_luck + 0.05)
            # small chance to grant a consolation artifact according to pity
            if random.random() < self.player.scavenge_luck:
                cons = Artifact(artifact_value=50)
                added = self.player.inventory.add(cons)
                if added:
                    print(Fore.GREEN + f'You found: {cons.name} (pity)')
                    # reset luck after a success
                    self.player.scavenge_luck = 0.10
                else:
                    print(Fore.YELLOW + f'You found {cons.name} but cannot carry it (too heavy)')
            else:
                print('You search but find nothing.')
        else:
            # success -> reset pity and give item
            self.player.scavenge_luck = 0.10
            added = self.player.inventory.add(item)
            if added:
                print(Fore.GREEN + f'You found: {item.name}')
            else:
                print(Fore.YELLOW + f'You found {item.name} but cannot carry it (too heavy)')

        # consider scavenge a player action; advance world
        self.engine.tick()
        mechanics.process_environment(self.player, self.engine.pda)
        mechanics.check_anomaly(self.player, self.engine.pda)

    def use(self, item_name: str) -> None:
        item = self.player.inventory.get_item_by_name(item_name)
        if not item:
            print(Fore.YELLOW + "You don't have that item.")
            return
        msg = None
        try:
            msg = item.use(self.player)
        except Exception as e:
            print(Fore.RED + f"Cannot use item: {e}")
            return
        # remove item only if consumable
        try:
            consumable = getattr(item, 'is_consumable', True)
        except Exception:
            consumable = True
        if consumable:
            self.player.inventory.remove(item)

        # Color feedback by item type
        if isinstance(item, Medkit):
            print(Fore.GREEN + (msg or f'Used {item.name}'))
        elif isinstance(item, Vodka):
            print(Fore.CYAN + (msg or f'Used {item.name}'))
        elif isinstance(item, Artifact):
            print(Fore.YELLOW + (msg or f'Examined {item.name}'))
        else:
            print(Fore.WHITE + (msg or f'Used {item.name}'))

    def talk(self, npc_name: str) -> None:
        # Find NPCs that are at the same LOCATION NAME as the player.
        # Use location name string compare because object identity can be brittle
        # if locations are recreated or referenced differently elsewhere.
        candidates = [n for n in self.engine.npcs if n.location and n.location.name == self.player.location.name]

        # Try exact (case-insensitive) match first, then fuzzy match using Entity.matches_name
        target = None
        lname = npc_name.lower()
        for n in candidates:
            if n.name.lower() == lname:
                target = n
                break
        if not target:
            for n in candidates:
                if n.matches_name(npc_name):
                    target = n
                    break

        if not target:
            # Do NOT advance the world on failed talk attempts; just inform the player.
            print(Fore.YELLOW + "No one by that name here.")
            return

        # Talk does NOT advance the world
        print(Fore.CYAN + f"{target.name} says: '{target.talk()}'")


    def status(self) -> None:
        p = self.player
        print(f"HP: {p.health} | Rads: {p.rads:.1f} | RU: {p.money} | Inventory: {p.inventory.list_names()} | Location: {p.location.name}")

    def pda(self, lines: int = 15) -> None:
        feed = self.engine.pda.dump()
        # Print the last `lines` entries (most recent)
        for l in feed[-lines:]:
            print(l)

    def buy(self, item_name: str) -> None:
        # find a trader in the same location
        traders = [n for n in self.engine.npcs if getattr(n, 'is_trader', False) and n.location and n.location.name == self.player.location.name]
        if not traders:
            print(Fore.YELLOW + 'No trader here.')
            return
        trader = traders[0]
        # find item in trader stock
        stock = getattr(trader, 'stock', [])
        target = None
        for it in stock:
            if it.name.lower() == item_name.lower():
                target = it
                break
        if not target:
            print(Fore.YELLOW + 'Trader does not have that item.')
            return
        # numeric currency: check player's money (RU)
        price = getattr(target, 'value', 0)
        if self.player.money < price:
            print(Fore.YELLOW + f'You need {price} RU to buy {target.name}. You have {self.player.money} RU.')
            return
        # attempt to add to inventory
        added = self.player.inventory.add(target)
        if not added:
            print(Fore.YELLOW + 'Could not carry item (too heavy).')
            return
        # pay and transfer
        self.player.money -= price
        stock.remove(target)
        print(Fore.GREEN + f'Bought {target.name} for {price} RU')

    def sell(self, item_name: str) -> None:
        # find a trader in the same location
        traders = [n for n in self.engine.npcs if getattr(n, 'is_trader', False) and n.location and n.location.name == self.player.location.name]
        if not traders:
            print(Fore.YELLOW + 'No trader here.')
            return
        trader = traders[0]
        item = self.player.inventory.get_item_by_name(item_name)
        if not item:
            print(Fore.YELLOW + 'You do not have that item.')
            return
        price = getattr(item, 'value', 0)
        # remove item from player and pay RU
        removed = self.player.inventory.remove(item)
        if not removed:
            print(Fore.YELLOW + 'Could not sell item.')
            return
        self.player.money += price
        # add sold item to trader stock
        stock = getattr(trader, 'stock', None)
        if stock is None:
            trader.stock = [item]
        else:
            stock.append(item)
        print(Fore.GREEN + f'Sold {item.name} for {price} RU')

    def repl(self):
        running = True
        while running:
            cmd = input(f"\n{Fore.WHITE}>> ").strip().split()
            if not cmd:
                continue
            verb = cmd[0].lower()
            if verb in ('q', 'quit', 'exit'):
                running = False
            elif verb == 'look':
                self.look()
            elif verb == 'move' and len(cmd) > 1:
                self.move(cmd[1])
            elif verb == 'scavenge':
                self.scavenge()
            elif verb == 'status':
                self.status()
            elif verb == 'use' and len(cmd) > 1:
                self.use(' '.join(cmd[1:]))
            elif verb == 'talk' and len(cmd) > 1:
                self.talk(' '.join(cmd[1:]))
            elif verb == 'inventory' or verb == 'inv':
                print(self.player.inventory.list_names() or 'Empty')
            elif verb == 'buy' and len(cmd) > 1:
                self.buy(' '.join(cmd[1:]))
            elif verb == 'sell' and len(cmd) > 1:
                self.sell(' '.join(cmd[1:]))
            elif verb == 'bolt':
                # pre-move anomaly check (informational only, does not advance turn)
                triggered = mechanics.check_anomaly(self.player, self.engine.pda)
                if triggered:
                    print(Fore.RED + 'Anomaly triggered nearby!')
                else:
                    print(Fore.GREEN + 'Area looks stable for now.')
            elif verb == 'pda':
                self.pda()
            elif verb == 'help':
                print('Commands: look, move <Name>, scavenge, status, pda, buy <item>, sell <item>, inv, quit')
            else:
                print('Unknown command. Type help.')


if __name__ == '__main__':
    game = Game()
    game.repl()