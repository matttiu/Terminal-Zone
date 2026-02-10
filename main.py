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

        # build the Strategic Proto-Cordon map
        self.map = ZoneMap()
        depot = Location('Depot', 'Supply depot and makeshift shelter', radiation=0.0, anomaly_risk=0.0, is_shelter=True)
        mil_base = Location('Military Base', 'Abandoned military outpost', radiation=0.0, anomaly_risk=0.0, is_shelter=True, owner='Military')
        checkpoint = Location('Checkpoint', 'Military checkpoint between base and crossroads', radiation=0.0, anomaly_risk=0.0, is_shelter=False, owner='Military')
        crossroads = Location('Crossroads', 'Central junction', radiation=0.0, anomaly_risk=0.3)
        factory = Location('Factory', 'Derelict factory complex', radiation=0.0, anomaly_risk=0.1)
        field = Location('Field', 'Open contaminated field', radiation=0.5, anomaly_risk=0.0)
        camp = Location('The Camp', 'A fenced encampment', radiation=0.0, anomaly_risk=0.0, is_shelter=True)

        # register locations
        for L in (depot, mil_base, checkpoint, crossroads, factory, field, camp):
            self.map.add_location(L)

        # connect according to strategic proto-cordon
        self.map.connect('Depot', 'Crossroads')
        self.map.connect('Depot', 'Field')
        # Military access via a checkpoint between Base and Crossroads
        self.map.connect('Military Base', 'Checkpoint')
        self.map.connect('Checkpoint', 'Crossroads')
        self.map.connect('Crossroads', 'Factory')
        self.map.connect('Factory', 'Field')
        self.map.connect('Factory', 'The Camp')
        self.map.connect('Field', 'The Camp')

        # player and NPCs (player starts at Depot)
        self.player = Player('You', location=depot)
        self.player.faction = 'Player'

        # initialize the simulation engine (start with empty NPC list)
        self.engine = SimulationEngine([], self.map)
        # let engine know about the player for skirmishes
        self.engine.player = self.player
        # track active dialogue state for number-key dialog choices
        self.active_dialogue = None

        # spawn three factions using the EntityManager; each gets starter gear
        mgr = EntityManager(self.engine, self.map)
        mgr.spawn_group(3, faction="Loner", location_name="Depot")
        mgr.spawn_group(3, faction="Bandit", location_name="The Camp")
        mgr.spawn_group(3, faction="Military", location_name="Military Base")

        # give the player a starting loadout: 1x Makarov and 1x Gasmask
        self.player.inventory.add(Makarov())
        self.player.inventory.add(Gasmask())

        # starting money and scavenge luck/state
        self.player.money = 100
        self.player.scavenge_luck = 0.10
        self.scavenge_attempts = {}

        # show HUD at game start
        self.display_hud()
        # track a lightweight conversation pointer (used to avoid location-lock issues)
        self.current_convo = None

    def look(self):
        loc = self.player.location
        print(f"DEBUG: Engine has {len(self.engine.npcs)} NPCs total")
        print(f"{Fore.CYAN}{loc.name}{Style.RESET_ALL}: {loc.description}")
        print('Neighbors:', ', '.join(loc.neighbors.keys()))
        # Existing NPC display logic (match engine by location name)
        present = [n for n in self.engine.npcs if n.location and getattr(n.location, 'name', None) == loc.name]
        formatted = [f"{n.name} [{getattr(n,'faction','unknown')}]" for n in present]
        print(Fore.WHITE + "NPCs here: " + (", ".join(formatted) if formatted else "None"))
        # Dedicated corpses display (bright and impossible to miss)
        if loc.corpses and len(loc.corpses) > 0:
            corpse_names = [c.name for c in loc.corpses]
            print(Fore.YELLOW + "CORPSES: " + ", ".join(corpse_names))
        else:
            print(Fore.WHITE + "CORPSES: None")

    def move(self, dest_name: str) -> bool:
        # Auto-reset any conversation pointer to avoid location-lock
        self.current_convo = None
        # ensure any active dialogue is cancelled when moving away
        self.active_dialogue = False

        # 1. Normalize the input
        target_name = dest_name.strip().capitalize()

        # 2. Get the neighbors from the player's current location
        # Since neighbors is a Dict[str, Location], check keys
        available_moves = self.player.location.neighbors

        if target_name in available_moves:
            new_loc = available_moves[target_name]
            self.player.location = new_loc
            print(Fore.GREEN + f"You move to {new_loc.name}")
            # Call tick to advance the world
            self.engine.tick()
            mechanics.process_environment(self.player, self.engine.pda)
            mechanics.check_anomaly(self.player, self.engine.pda)
            # moving resets per-location scavenge attempt counters
            self.scavenge_attempts = {}
            # After moving, show HUD automatically
            self.display_hud()
            return True
        else:
            print(Fore.RED + f"Cannot move to '{dest_name}'. Available: {list(available_moves.keys())}")
            return False

    def display_hud(self):
        # Divider
        print('-' * 40)
        loc = self.player.location
        print(f"DEBUG: Engine has {len(self.engine.npcs)} NPCs total")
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
        present = [n for n in self.engine.npcs if n.location and n.location.name == loc.name]
        if present:
            out = []
            for n in present:
                hp_label = f" (HP: {getattr(n,'health',0)})"
                loot_count = len(getattr(n, 'inventory').items) if getattr(n, 'inventory', None) else 0
                loot_label = f" (Loot: {loot_count} items)" if loot_count > 0 else ""
                out.append(f"{n.name} ({getattr(n,'faction','unknown')}){hp_label}{loot_label}")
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
        # Find NPCs that are at the exact same Location object as the player
        candidates = [n for n in self.engine.npcs if n.location and n.location.name == self.player.location.name]

        # Try exact (case-insensitive) match first, then fuzzy match using Entity.matches_name
        target = None
        # Clean matching: strip single quotes for robust partial/name matching
        target_clean = npc_name.lower().replace("'", "").strip()
        for n in candidates:
            npc_clean = n.name.lower().replace("'", "")
            if target_clean == npc_clean or target_clean in npc_clean or n.matches_name(npc_name):
                target = n
                break

        if not target:
            # Do NOT advance the world on failed talk attempts; just inform the player.
            print(Fore.YELLOW + "No one by that name here.")
            return

        # Custom dialogue per role/faction
        # Informational NPCs: no special legendary trader handling

        # Guards
        if target.name.startswith('Guard') or (getattr(target, 'faction', None) == 'Loner' and 'Guard' in target.name):
            print(Fore.CYAN + "{0} says: 'Move along, Stalker.'".format(target.name))
            self.current_convo = None
            return

        # Faction-based handling (clearer, and supports partial matching)
        faction = getattr(target, 'faction', None)
        if faction == 'Bandit':
            print(Fore.RED + "{0} says: 'Your money or your life, Loner!'".format(target.name))
            print(Fore.YELLOW + "Choose [1] Pay 50 RU or [2] Fight (type 1 or 2).")
            # set both pointers so the REPL can accept numeric choices, and so move() can clear location locks
            self.active_dialogue = target
            self.current_convo = target
            return

        if faction in ('Loner', 'Trader'):
            # Friendly or informational NPCs: give flavor and do not set current_convo
            if faction == 'Loner':
                print(Fore.CYAN + f"{target.name} says: 'Watch out for the anomalies nearby.'")
            else:
                print(Fore.CYAN + f"{target.name} says: '{target.talk()}'")
            self.active_dialogue = None
            self.current_convo = None
            return

        # Hostility handling using FACTION_HOSTILE (fallback for other factions)
        try:
            from systems import FACTION_HOSTILE
            hostile_to_player = 'Player' in FACTION_HOSTILE.get(faction or '', [])
        except Exception:
            hostile_to_player = False

        if hostile_to_player:
            print(Fore.RED + f"{target.name} snarls: 'Give me 50 RU or else.'")
            print(Fore.YELLOW + "Choose [1] Pay 50 RU or [2] Fight (type 1 or 2).")
            self.active_dialogue = target
            self.current_convo = target
            return

        # Fallback: default NPC dialogue
        print(Fore.CYAN + f"{target.name} says: '{target.talk()}'")
        self.active_dialogue = None
        self.current_convo = None


    def status(self) -> None:
        p = self.player
        print(f"HP: {p.health} | Rads: {p.rads:.1f} | RU: {p.money} | Inventory: {p.inventory.list_names()} | Location: {p.location.name}")

    def pda(self, lines: int = 15) -> None:
        feed = self.engine.pda.dump()
        # Print the last `lines` entries (most recent)
        for l in feed[-lines:]:
            # Color-code: anomalies (cyan), combat (red), loot (green)
            try:
                if 'ANOMALY:' in l:
                    print(Fore.CYAN + l)
                elif 'Skirmish:' in l or 'shoots ' in l or "fires at" in l or 'hits ' in l:
                    print(Fore.RED + l)
                elif 'found' in l or 'Looted' in l or 'found a' in l:
                    print(Fore.GREEN + l)
                else:
                    print(l)
            except Exception:
                print(l)

    # NOTE: death handling consolidated into SimulationEngine.handle_death

    def fire(self, target_name: str) -> None:
        # Find target at player's location
        candidates = [n for n in self.engine.npcs if n.location and n.location.name == self.player.location.name]
        target = None
        # Clean matching: strip single quotes for robust partial/name matching
        target_clean = target_name.lower().replace("'", "").strip()
        for n in candidates:
            npc_clean = n.name.lower().replace("'", "")
            if target_clean == npc_clean or target_clean in npc_clean or n.matches_name(target_name):
                target = n
                break
        if not target:
            print(Fore.YELLOW + 'No such target here.')
            return

        # Check for Makarov in player's inventory
        makarov = None
        for it in self.player.inventory.items:
            try:
                if it.name == 'Makarov':
                    makarov = it
                    break
            except Exception:
                pass
        if not makarov or getattr(makarov, 'ammo_count', 0) <= 0:
            print(Fore.YELLOW + 'No usable Makarov or out of ammo.')
            return

        # Fire: consume one ammo and deal fixed damage
        makarov.ammo_count -= 1
        damage = 35
        target.health -= damage
        print(Fore.RED + f'You fire at {target.name} for {damage} damage (hp={target.health})')
        self.engine.pda.log(f'Player fires at {target.name} for {damage} dmg (hp={target.health})')

        # Faction shift: if you fire on a Loner, make Loners hostile to Player
        if getattr(target, 'faction', None) == 'Loner':
            try:
                from systems import FACTION_HOSTILE
                if 'Player' not in FACTION_HOSTILE.get('Loner', []):
                    FACTION_HOSTILE['Loner'].append('Player')
            except Exception:
                pass

        # Immediate death sync: if target died, use engine's canonical death handler
        if getattr(target, 'health', 1) <= 0:
            try:
                self.engine.handle_death(target)
            except Exception:
                pass
        else:
            # Aggro: mark the hit target and their faction-mates in this location hostile to player
            try:
                target.is_hostile_to_player = True
            except Exception:
                pass
            # propagate to same-faction nearby NPCs
            for n in list(self.engine.npcs):
                if n.location and n.location.name == self.player.location.name and getattr(n, 'faction', None) == getattr(target, 'faction', None):
                    try:
                        n.is_hostile_to_player = True
                    except Exception:
                        pass

        # Advance world after firing
        self.engine.tick()
        mechanics.process_environment(self.player, self.engine.pda)
        mechanics.check_anomaly(self.player, self.engine.pda)

    def buy(self, item_name: str) -> None:
        # find a trader in the same location
        traders = [n for n in self.engine.npcs if (getattr(n, 'is_trader', False) or getattr(n, 'faction', None) == 'Trader') and n.location and n.location.name == self.player.location.name]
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
        traders = [n for n in self.engine.npcs if (getattr(n, 'is_trader', False) or getattr(n, 'faction', None) == 'Trader') and n.location and n.location.name == self.player.location.name]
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

    def loot(self):
        loc = self.player.location
        corpses = loc.corpses  # ONLY show corpses at the player's current spot
        if not corpses:
            print("No corpses here to loot.")
            return
        print("Available corpses:")
        for i, corpse in enumerate(corpses, 1):
            print(f"{i}. {corpse.name}")
        try:
            choice = int(input("Choose a corpse number: "))
            if 1 <= choice <= len(corpses):
                corpse = corpses[choice - 1]
                # If there are no items, inform the player
                if not corpse.items:
                    print(Fore.YELLOW + "The corpse is empty.")
                    return
                # move items to player inventory and report each item looted
                for item in list(corpse.items):
                    if self.player.inventory.add(item):
                        print(Fore.GREEN + f"Looted: {item.name}")
                        corpse.items.remove(item)
                    else:
                        print(Fore.YELLOW + f"Couldn't carry {item.name} (too heavy).")
                        break
                if not corpse.items:
                    corpses.pop(choice - 1)
                else:
                    print("Partially looted the corpse.")
            else:
                print("Invalid choice.")
        except ValueError:
            print("Invalid input.")

    def handle_dialogue_input(self, user_input: str) -> None:
        # Deprecated: keep for backwards-compat but forward to new handler
        if not getattr(self, 'active_dialogue', None):
            return
        self.handle_dialogue(self.active_dialogue, user_input)

    def handle_dialogue(self, npc, choice: str) -> None:
        # Simple dialogue resolution helper
        if not npc:
            return
        choice = choice.strip()
        if choice == '1':
            # Attempt to pay 50 RU (used by hostile NPC demand)
            if self.player.money >= 50:
                self.player.money -= 50
                print(Fore.GREEN + f'You paid 50 RU to {npc.name}.')
            else:
                print(Fore.YELLOW + "You don't have enough RU.")
        elif choice == '2':
            # mark NPC hostile then immediately resolve into combat
            try:
                npc.is_hostile_to_player = True
            except Exception:
                pass
            # Faction revenge: mark same-faction NPCs in the same location hostile as well
            try:
                for other in list(self.engine.npcs):
                    if other is npc:
                        continue
                    if other.location and npc.location and other.location.name == npc.location.name and getattr(other, 'faction', None) == getattr(npc, 'faction', None):
                        try:
                            other.is_hostile_to_player = True
                        except Exception:
                            pass
            except Exception:
                pass
            print(Fore.YELLOW + 'You choose to fight!')
            self.fire(npc.name)
        else:
            print(Fore.CYAN + f'Unhandled dialogue choice: {choice}')
        # Close active dialogue after handling
        self.active_dialogue = None

    def repl(self):
        running = True
        while running:
            user_input = input(f"\n{Fore.WHITE}>> ").strip().lower()
            # Dialogue hard-lock: if active, only accept dialog responses and do NOT run world actions
            if getattr(self, 'active_dialogue', None):
                if user_input in ['1', '2']:
                    self.handle_dialogue(self.active_dialogue, user_input)
                elif user_input == 'exit':
                    self.active_dialogue = None
                    print('Ending conversation.')
                else:
                    print("You are in conversation! Type 1 (Pay), 2 (Fight), or 'exit'.")
                continue
            raw = user_input
            cmd = raw.split()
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
            elif verb == 'fire' and len(cmd) > 1:
                self.fire(' '.join(cmd[1:]))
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
            elif verb == 'loot':
                self.loot()
            elif verb == 'help':
                print('Commands: look, move <Name>, scavenge, status, pda, buy <item>, sell <item>, loot, inv, quit')
            else:
                print('Unknown command. Type help.')


if __name__ == '__main__':
    game = Game()
    game.repl()