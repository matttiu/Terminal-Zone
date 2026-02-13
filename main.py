import time
import sys
from colorama import Fore, Style, init

init(autoreset=True)

from world import ZoneMap, Location
from entities import Player, NPC
from systems import SimulationEngine, EntityManager
import spawns
import config
import items as items_module
import mechanics
import random


# Persistent session logging removed to optimize runtime I/O.


# Map transition mirror table removed: maps and Location objects
# should declare their own `transition_to`/`transition_from` attributes.


class Game:
    def __init__(self, seed: int = None):
        print(Fore.GREEN + "--- INITIALIZING SYSTEM: TERMINAL ZONE ---")
        print(Fore.YELLOW + "A-Life Heartbeat: ACTIVE\n")

        # Create the engine and seed maps/plugins listed in config.MAP_MODULES
        self.map = None
        self.engine = SimulationEngine([], None, seed=seed)
        try:
            import importlib
            for mod in getattr(config, 'MAP_MODULES', []):
                try:
                    m = importlib.import_module(mod)
                    if hasattr(m, 'get_map'):
                        zm = m.get_map()
                        # allow maps to register themselves via config.register_map
                        try:
                            spawns.seed(self.engine, zm, getattr(zm, 'name', None) or mod.split('.')[-1])
                        except Exception:
                            pass
                except Exception as e:
                    print(f"DEBUG ERROR: [seed-map-{mod}] {e}")
        except Exception:
            pass

        # Now load the player's starting map (engine.zone_map will be set by load_map)
        self.load_map('cordon')

        # track last PDA feed length so we can append only new lines to session log
        self._pda_last_len = 0

        # create player and place at a sensible start (rookie village if present)
        start_loc = None
        try:
            start_loc = self.map.get_location('Rookie Village')
        except Exception as e:
            print(f"DEBUG ERROR: [start-loc-get] {e}")
            start_loc = None
        if not start_loc:
            try:
                start_loc = next(iter(self.map.locations.values()))
            except Exception as e:
                print(f"DEBUG ERROR: [start-loc-fallback] {e}")
                start_loc = None

        self.player = Player('You', location=start_loc)
        self.player.faction = 'Loner'
        self.player.level_name = 'cordon'
        # let engine know about the player for skirmishes
        self.engine.player = self.player
        # track active dialogue state for number-key dialog choices
        self.active_dialogue = None

        # give the player a starting loadout: 1x Makarov and 1x Gasmask
        try:
            self.player.inventory.add(items_module.Makarov())
            self.player.inventory.add(items_module.Gasmask())
        except Exception as e:
            print(f"DEBUG ERROR: [player-start-loadout] {e}")

        # starting money and scavenge luck/state
        self.player.money = 100
        self.player.scavenge_luck = 0.10
        self.scavenge_attempts = {}

        # show HUD at game start
        self.display_hud()
        # track a lightweight conversation pointer (used to avoid location-lock issues)
        self.current_convo = None

    def look(self):
        # Directly reference the player's live location object
        loc = self.player.location
        print(f"DEBUG: Player currently at {loc.name} in {self.player.level_name}")
        print(f"{loc.name}: {loc.description}")
        print('Neighbors:', ', '.join(loc.neighbors.keys()))
        # Force full vision: strictly use dynamic engine list as the single source-of-truth.
        # Normalize level_name to avoid case-mismatch between map names (e.g. 'Cordon' vs 'cordon').
        player_level = getattr(self.player, 'level_name', None)
        player_loc_name = getattr(getattr(self.player, 'location', None), 'name', None)
        npcs_here = [
            n for n in getattr(self.engine, 'npcs', [])
            if getattr(n, 'level_name', None) and getattr(n, 'location', None)
            and (str(getattr(n, 'level_name', '')).lower() == str(player_level or '').lower())
            and getattr(n.location, 'name', None) == player_loc_name
        ]

        # Explicit display: prefer faction (more meaningful than role) and show role secondary
        if npcs_here:
            out = []
            for n in npcs_here:
                faction = getattr(n, 'faction', 'Unknown')
                role = getattr(n, 'role', None)
                if role and role.upper() != faction.upper():
                    out.append(f"{n.name} [{faction} / {role}]")
                else:
                    out.append(f"{n.name} [{faction}]")
            print(Fore.WHITE + "NPCs here: " + ", ".join(out))
        else:
            print(Fore.WHITE + "NPCs here: None")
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

        # 1. Normalize the input (support multi-word titles and case-insensitive)
        target_key = dest_name.strip().lower()

        # 2. Build a mapping of lowercase neighbor name -> Location for case-insensitive lookup
        neighbors = {name: loc for name, loc in self.player.location.neighbors.items()}
        available_moves = {name.lower(): loc for name, loc in neighbors.items()}

        # Exact case-insensitive match first
        new_loc = None
        if target_key in available_moves:
            new_loc = available_moves[target_key]
        else:
            # Fallback: allow partial or contained matches (e.g., user types 'atp' -> 'ATP')
            for name, loc in neighbors.items():
                try:
                    lname = name.lower()
                    if lname == target_key or lname.startswith(target_key) or target_key in lname:
                        new_loc = loc
                        break
                except Exception:
                    continue

        if new_loc is not None:
            # assign the canonical Location object from the active map
            self.player.location = new_loc
            # ensure player's level tag reflects the current map
            try:
                self.player.level_name = getattr(self.map, 'name', getattr(self.player, 'level_name', None))
            except Exception:
                pass
            # ensure engine references the live player object
            try:
                self.engine.player = self.player
            except Exception:
                pass
            print(Fore.GREEN + f"You move to {new_loc.name}")
            # If entering a restricted Military-owned node, offer bribe dialog instead of instant hostility
            try:
                if getattr(new_loc, 'is_restricted', False) and getattr(new_loc, 'owner', None) == 'Military' and getattr(self.player, 'faction', None) != 'Military':
                    # find a Military NPC at this location to negotiate with
                    guards = [n for n in getattr(self.engine, 'npcs', []) if getattr(n, 'faction', None) == 'Military' and getattr(n, 'location', None) == new_loc]
                    if guards:
                        guard = guards[0]
                        try:
                            from config import FACTION_BRIBE
                            br = int(FACTION_BRIBE.get('Military', 100))
                        except Exception:
                            br = 100
                        try:
                            setattr(guard, '_bribe_amount', br)
                        except Exception:
                            pass
                        print(Fore.CYAN + f"{guard.name} says: 'Clearance required. Move along or pay up.'")
                        print(Fore.YELLOW + f"Choose [1] Bribe {br} RU or [2] Fight (type 1 or 2).")
                        self.active_dialogue = guard
                        self.current_convo = guard
                        # do NOT advance the world automatically; await player's input
                        return True
            except Exception:
                pass
            # Call tick to advance the world (engine-level)
            try:
                self.engine.tick(self.player)
            except Exception as e:
                print(f"DEBUG ERROR: [move-engine-tick] {e}")
                try:
                    self.tick()
                except Exception as e2:
                    print(f"DEBUG ERROR: [move-fallback-tick] {e2}")
            try:
                print(f"DEBUG: Turn {self.engine.turn} complete. Pop: {len(self.engine.npcs)}")
            except Exception as e:
                print(f"DEBUG ERROR: [move-debug-print] {e}")
            mechanics.process_environment(self.player, self.engine.pda)
            mechanics.check_anomaly(self.player, self.engine.pda)
            # moving resets per-location scavenge attempt counters
            self.scavenge_attempts = {}
            # After moving, show HUD automatically
            # If this location is a transition, load the target map
            try:
                if getattr(new_loc, 'transition_to', None):
                    prev = getattr(self.player, 'level_name', None)
                    self.load_map(new_loc.transition_to, came_from=prev)
            except Exception as e:
                print(f"DEBUG ERROR: [move-load-transition] {e}")
            self.display_hud()
            return True
        else:
            print(Fore.RED + f"Cannot move to '{dest_name}'. Available: {list(neighbors.keys())}")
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
                if isinstance(it, items_module.Weapon):
                    ammo += getattr(it, 'ammo_count', 0)
            except Exception as e:
                print(f"DEBUG ERROR: [display-hud-ammo] {e}")
        print(f"Vitals: HP: {self.player.health} | RADS: {self.player.rads:.1f} | AMMO: {ammo} | RU: {self.player.money}")
        # Presence: list NPCs in same location
        present = [n for n in self.engine.npcs if n.location and n.location.name == loc.name]
        if present:
            out = []
            for n in present:
                hp_label = f" (HP: {getattr(n,'health',0)})"
                loot_count = len(getattr(n, 'inventory').items) if getattr(n, 'inventory', None) else 0
                loot_label = f" (Loot: {loot_count} items)" if loot_count > 0 else ""
                role = getattr(n, 'role', None)
                squad = ' (Squad)' if getattr(n, 'squad_id', None) else ''
                faction = getattr(n, 'faction', 'unknown')
                tag = f" [{faction}]" if faction else f" [{role}]"
                # include role in parentheses when present and different from faction
                if role and role.upper() != faction.upper():
                    tag = f" [{faction} ({role})]"
                out.append(f"{n.name}{tag}{squad}" + hp_label + loot_label)
            print('Presence: ' + ', '.join(out))
        else:
            print('Presence: None')

    def tick(self) -> None:
        """Advance the engine and persist any new PDA lines to the session log."""
        try:
            self.engine.tick(self.player)
        except Exception as e:
            print(f"DEBUG ERROR: [tick-fallback] {e}")
            try:
                # fallback: ensure engine still advances
                if hasattr(self.engine, 'turn'):
                    self.engine.turn += 1
            except Exception as e2:
                print(f"DEBUG ERROR: [tick-fallback-increment] {e2}")
        # Advance PDA pointer without writing to disk (persistent logging removed)
        try:
            feed = getattr(self.engine.pda, 'feed', []) or []
            self._pda_last_len = len(feed)
        except Exception as e:
            print(f"DEBUG ERROR: [pda-pointer] {e}")
        try:
            sys.stdout.flush()
        except Exception as e:
            print(f"DEBUG ERROR: [stdout-flush] {e}")

    def load_map(self, map_name: str, came_from: str = None) -> None:
        """Load a map by name from the maps package and attach it to the engine.
        Minimal loader to ensure initialization and transitions work for tests.
        """
        try:
            # User feedback: Show transition message when moving between zones
            if came_from:
                try:
                    print(f"Transitioning from {came_from} to {map_name}...")
                except Exception:
                    pass
            # Use registry as source-of-truth to avoid creating duplicate map objects
            zm = config.MAP_REGISTRY.get(map_name)
            if zm is None:
                raise KeyError(f"Map '{map_name}' not found in MAP_REGISTRY")
            self.map = zm
            # ensure engine knows the active zone map
            try:
                self.engine.zone_map = zm
                # ensure a PopulationManager exists for the newly attached zone
                try:
                    if getattr(self.engine, 'pop_manager', None) is None:
                        from systems import PopulationManager
                        self.engine.pop_manager = PopulationManager(self.engine, self.engine.zone_map)
                except Exception as e:
                    print(f"DEBUG ERROR: [load_map-pop_manager] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [load_map-engine-zone_attach] {e}")
            # if player exists but has no location, place them sensibly
            try:
                if getattr(self, 'player', None) and getattr(self.player, 'location', None) is None:
                    loc = None
                    try:
                        loc = zm.get_location('Rookie Village')
                    except Exception as e:
                        print(f"DEBUG ERROR: [load_map-get-rookie] {e}")
                    if not loc:
                        try:
                            loc = next(iter(zm.locations.values()))
                        except Exception as e:
                            print(f"DEBUG ERROR: [load_map-get-any-location] {e}")
                            loc = None
                    if loc:
                        self.player.location = loc
            except Exception as e:
                print(f"DEBUG ERROR: [load_map-place-player] {e}")
            # set player's level tag
            try:
                if getattr(self, 'player', None):
                    self.player.level_name = map_name
                    try:
                        self.engine.player = self.player
                    except Exception:
                        pass
            except Exception as e:
                print(f"DEBUG ERROR: [load_map-set-player-level] {e}")
        except Exception as e:
            print(Fore.RED + f'Failed to load map {map_name}: {e}')

    def change_level(self, new_level: str) -> None:
        """Change the active level to `new_level` and re-sync player/engine references."""
        try:
            prev_node = getattr(self.player, 'location', None)
            prev_name = getattr(prev_node, 'name', None)
        except Exception:
            prev_name = None
        try:
            zm = config.MAP_REGISTRY.get(new_level)
            if zm is None:
                raise KeyError(f"Map '{new_level}' not found in MAP_REGISTRY")
            self.map = zm
            # attach to engine
            try:
                if hasattr(self.engine, 'update_world_map'):
                    try:
                        self.engine.update_world_map(self.map)
                    except Exception:
                        self.engine.world_map = self.map
                else:
                    self.engine.world_map = self.map
                self.engine.zone_map = self.map
            except Exception:
                pass
            # determine entry node using map-driven metadata. Prefer explicit
            # `transition_from` or `entry_aliases` on locations, then exact name
            # match (case-insensitive), otherwise fall back to 'Checkpoint' or
            # the first available node.
            new_loc = None
            try:
                # Determine source name from the previous location (avoid undefined vars)
                previous_level = None
                try:
                    prev_node = getattr(self.player, 'location', None)
                    previous_level = getattr(getattr(prev_node, 'zone_map', None), 'name', None) if prev_node is not None else None
                except Exception:
                    previous_level = getattr(self.player, 'level_name', None)
                src_name = prev_name or previous_level or getattr(self.player, 'level_name', None)
                # 1) Look for location that explicitly declares it is an entry
                # from `src_name` (map authors may add `transition_from` attr)
                if src_name:
                    for ln, loc in self.map.locations.items():
                        try:
                            if getattr(loc, 'transition_from', None) and str(getattr(loc, 'transition_from')).lower() == str(src_name).lower():
                                new_loc = loc
                                break
                        except Exception:
                            continue
                # 2) Try exact name match (case-insensitive)
                if new_loc is None and src_name:
                    try:
                        new_loc = self.map.get_location(src_name)
                    except Exception:
                        new_loc = None
                # 3) Try to find a location that lists `entry_aliases` containing src_name
                if new_loc is None and src_name:
                    for ln, loc in self.map.locations.items():
                        try:
                            aliases = getattr(loc, 'entry_aliases', []) or []
                            if any(str(a).lower() == str(src_name).lower() for a in aliases):
                                new_loc = loc
                                break
                        except Exception:
                            continue
                # 4) Fallbacks
                if new_loc is None:
                    try:
                        new_loc = self.map.get_location('Checkpoint')
                    except Exception:
                        new_loc = None
                if new_loc is None:
                    try:
                        new_loc = next(iter(self.map.locations.values()))
                    except Exception:
                        new_loc = None
            except Exception:
                new_loc = None
            if new_loc:
                self.player.location = new_loc
            # update player level tag and engine sync
            try:
                self.player.level_name = new_level
            except Exception:
                pass
            try:
                self.engine.player = self.player
            except Exception:
                pass
            print(Fore.GREEN + f"Arrived in {new_level.upper()}. PDA signal re-established.")
        except Exception as e:
            print(Fore.RED + f"CRITICAL: Sector transition failed: {e}")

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
        if item:
            # success -> reset pity and give item
            self.player.scavenge_luck = 0.10
            added = self.player.inventory.add(item)
            if added:
                print(Fore.GREEN + f'You found: {item.name}')
            else:
                print(Fore.YELLOW + f'You found {item.name} but cannot carry it (too heavy)')
        else:
            # failure -> increase pity (scavenge_luck)
            self.player.scavenge_luck = min(0.5, self.player.scavenge_luck + 0.05)
            if random.random() < self.player.scavenge_luck:
                cons = items_module.Artifact(artifact_value=50)
                added = self.player.inventory.add(cons)
                if added:
                    print(Fore.GREEN + f'You found: {cons.name} (pity)')
                    self.player.scavenge_luck = 0.10
                else:
                    print(Fore.YELLOW + f'You found {cons.name} but cannot carry it (too heavy)')
            else:
                print('You search but find nothing.')

        # Advance the world after scavenge action (always)
        try:
            self.engine.tick(self.player)
        except Exception as e:
            print(f"DEBUG ERROR: [scavenge-engine-tick] {e}")
            try:
                self.tick()
            except Exception as e2:
                print(f"DEBUG ERROR: [scavenge-fallback-tick] {e2}")

        try:
            print(f"DEBUG: Turn {getattr(self.engine, 'turn', 'unknown')} complete. Pop: {len(getattr(self.engine, 'npcs', []))}")
        except Exception as e:
            print(f"DEBUG ERROR: [scavenge-debug-print] {e}")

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
        except Exception as e:
            print(f"DEBUG ERROR: [use-get-consumable] {e}")
            consumable = True
        if consumable:
            self.player.inventory.remove(item)

        # Color feedback by item type
        if isinstance(item, items_module.Medkit):
            print(Fore.GREEN + (msg or f'Used {item.name}'))
        elif isinstance(item, items_module.Vodka):
            print(Fore.CYAN + (msg or f'Used {item.name}'))
        elif isinstance(item, items_module.Artifact):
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
            # Bandits shoot on sight for a Loner player; no pay option
            print(Fore.RED + "{0} opens fire on you!".format(target.name))
            try:
                target.is_hostile_to_player = True
            except Exception as e:
                print(f"DEBUG ERROR: [bandit-mark-hostile] {e}")
            # propagate hostility to same-faction NPCs in the same location
            try:
                for n in list(self.engine.npcs):
                    if n is target:
                        continue
                    if n.location and target.location and n.location.name == target.location.name and getattr(n, 'faction', None) == getattr(target, 'faction', None):
                        try:
                            n.is_hostile_to_player = True
                        except Exception:
                            pass
            except Exception:
                pass
            try:
                self.engine.pda.log(f"{getattr(target, 'display_name', target.name)} opens fire on Player")
            except Exception:
                pass
            # Advance world one tick to let combat resolve naturally
            try:
                self.tick()
            except Exception:
                pass
            return

        if faction in ('Loner', 'Trader'):
            # Friendly or informational NPCs: give flavor and do not set current_convo
            if faction == 'Loner':
                print(Fore.CYAN + f"{target.name} says: 'Watch out for the anomalies nearby.'")
                try:
                    self.engine.pda.log(f"[{getattr(self.player,'level_name','UNKNOWN').upper()}] {target.name} says: 'Watch out for the anomalies nearby.'")
                except Exception:
                    pass
            else:
                line = target.talk()
                print(Fore.CYAN + f"{target.name} says: '{line}'")
                try:
                    self.engine.pda.log(f"[{getattr(self.player,'level_name','UNKNOWN').upper()}] {target.name} says: '{line}'")
                except Exception:
                    pass
            self.active_dialogue = None
            self.current_convo = None
            return

        # Military officers can be bribed. Offer a bribe dialog rather than a generic pay-or-fight.
        if faction == 'Military':
            bribe_amount = 100
            print(Fore.CYAN + f"{target.name} says: 'Clearance required. Move along or pay up.'")
            print(Fore.YELLOW + f"Choose [1] Bribe {bribe_amount} RU or [2] Fight (type 1 or 2).")
            self.active_dialogue = target
            self.current_convo = target
            try:
                setattr(target, '_bribe_amount', bribe_amount)
            except Exception:
                pass
            return

        # Hostility handling using FACTION_HOSTILE (fallback for other factions)
        try:
            from config import FACTION_HOSTILE
            hostile_to_player = 'Player' in FACTION_HOSTILE.get(faction or '', [])
        except Exception as e:
            print(f"DEBUG ERROR: [hostility-check] {e}")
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
        # Color-coded health
        hp = p.health
        if hp < 30:
            hp_str = Fore.RED + str(hp) + Style.RESET_ALL
        elif hp < 60:
            hp_str = Fore.YELLOW + str(hp) + Style.RESET_ALL
        else:
            hp_str = Fore.GREEN + str(hp) + Style.RESET_ALL

        loc = getattr(p, 'location', None)
        rad_val = getattr(p, 'rads', 0.0)
        print(f"Health: {hp_str} | Radiation: {rad_val:.1f} | RU: {p.money}")
        print(f"Name: {p.name} [{p.faction}] | Inventory: {p.inventory.list_names()} | Location: {getattr(loc, 'name', 'Unknown')}")
        # Environmental sensors based on current location
        try:
            if loc and getattr(loc, 'radiation', 0.0) > 0:
                print(Fore.RED + "ENVIRONMENTAL SENSORS: High Radiation Warning!" + Style.RESET_ALL)
            if loc and getattr(loc, 'anomaly_risk', 0.0) > 0:
                print(Fore.RED + "ENVIRONMENTAL SENSORS: Anomaly Activity Detected!" + Style.RESET_ALL)
        except Exception as e:
            print(f"DEBUG ERROR: [status-environment-sensors] {e}")

    def pda(self, lines: int = 15) -> None:
        # Radio-like PDA: show only [PDA], [GLOBAL], or the player's current [LEVEL]
        try:
            lvl = getattr(self.player, 'level_name', None)
        except Exception:
            lvl = None
        feed = getattr(self.engine.pda, 'feed', []) or []
        if not feed:
            print('PDA: Static noise... No local signals detected.')
            return
        level_tag = f"[{lvl.upper()}]" if lvl else None
        filtered = []
        for e in feed:
            try:
                if e.startswith('[PDA]') or e.startswith('[GLOBAL]'):
                    filtered.append(e)
                    continue
                if level_tag and e.startswith(level_tag):
                    filtered.append(e)
            except Exception:
                continue
        if not filtered:
            print('PDA: Static noise... No local signals detected.')
            return
        for l in filtered[-lines:]:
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
            except Exception as e:
                print(f"DEBUG ERROR: [fire-find-makarov] {e}")
        if not makarov or getattr(makarov, 'ammo_count', 0) <= 0:
            print(Fore.YELLOW + 'No usable Makarov or out of ammo.')
            return

        # Fire: consume one ammo and deal fixed damage
        makarov.ammo_count -= 1
        damage = 35
        target.health -= damage
        print(Fore.RED + f'You fire at {target.name} for {damage} damage (hp={target.health})')
        try:
            player_label = getattr(self.player, 'display_name', getattr(self.player, 'name', 'Player'))
        except Exception as e:
            print(f"DEBUG ERROR: [fire-player-label] {e}")
            player_label = 'Player'
        try:
            target_label = getattr(target, 'display_name', getattr(target, 'name', target))
        except Exception as e:
            print(f"DEBUG ERROR: [fire-target-label] {e}")
            target_label = getattr(target, 'name', str(target))
        self.engine.pda.log(f'{player_label} fires at {target_label} for {damage} dmg (hp={target.health})')

        # Faction shift: if you fire on a Loner, make Loners hostile to Player
        if getattr(target, 'faction', None) == 'Loner':
            try:
                from config import FACTION_HOSTILE
                if 'Player' not in FACTION_HOSTILE.get('Loner', []):
                    FACTION_HOSTILE['Loner'].append('Player')
            except Exception as e:
                print(f"DEBUG ERROR: [mark-loner-hostile] {e}")

        # If you fire on Military, mark you as having attacked military (affects military AI)
        if getattr(target, 'faction', None) == 'Military':
            try:
                self.player.has_attacked_military = True
            except Exception as e:
                print(f"DEBUG ERROR: [fire-mark-attacked-military] {e}")

        # Immediate death sync: if target died, use engine's canonical death handler
        if getattr(target, 'health', 1) <= 0:
            try:
                self.engine.handle_death(target)
            except Exception as e:
                print(f"DEBUG ERROR: [fire-handle-death] {e}")
        else:
            # Aggro: mark the hit target and their faction-mates in this location hostile to player
            try:
                target.is_hostile_to_player = True
            except Exception as e:
                print(f"DEBUG ERROR: [fire-mark-target-hostile] {e}")
            # propagate to same-faction nearby NPCs
            for n in list(self.engine.npcs):
                if n.location and n.location.name == self.player.location.name and getattr(n, 'faction', None) == getattr(target, 'faction', None):
                    try:
                        n.is_hostile_to_player = True
                    except Exception as e:
                        print(f"DEBUG ERROR: [fire-propagate-hostile] {e}")

        # Advance world after firing
        self.tick()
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
        try:
            from config import TRADER_ECONOMICS
            price = int(getattr(target, 'value', 0) * float(TRADER_ECONOMICS.get('buy_multiplier', 1.0)))
        except Exception:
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
        try:
            from config import TRADER_ECONOMICS
            price = int(getattr(item, 'value', 0) * float(TRADER_ECONOMICS.get('sell_multiplier', 1.0)))
        except Exception:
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

    def loot(self, index: int = None, auto_loot_all: bool = False) -> None:
        """Loot corpses at the player's location.

        - `index` (1-based): programmatic choice of corpse to loot.
        - `auto_loot_all`: when True, loot everything from all corpses.
        Interactive mode will always enumerate corpses before asking.
        """
        try:
            loc = self.player.location
            corpses = getattr(loc, 'corpses', [])  # ONLY show corpses at the player's current spot
            if not corpses:
                print("No corpses here to loot.")
                return

            # If auto-loot-all requested, attempt to loot every corpse
            if auto_loot_all or (len(corpses) == 1 and getattr(self, '_auto_loot_all', False)):
                for c in list(corpses):
                    if not getattr(c, 'items', None):
                        continue
                    for item in list(c.items):
                        if self.player.inventory.add(item):
                            print(Fore.GREEN + f"Looted: {item.name} from {c.name}")
                            try:
                                c.items.remove(item)
                            except Exception:
                                pass
                        else:
                            print(Fore.YELLOW + f"Couldn't carry {item.name} (too heavy).")
                            break
                    if not getattr(c, 'items', None):
                        try:
                            corpses.remove(c)
                        except Exception:
                            pass
                return

            # If an explicit index was provided programmatically, use it
            if isinstance(index, int):
                choice = index
            else:
                # Interactive: enumerate corpses clearly and accept 'all' or a number
                print('Corpses here:')
                for i, c in enumerate(corpses, start=1):
                    cnt = len(getattr(c, 'items', [])) if getattr(c, 'items', None) is not None else 0
                    print(f"  {i}. {c.name} - {cnt} item(s)")
                try:
                    raw = input("Choose a corpse number (or 'all'): ").strip().lower()
                except Exception:
                    print("Invalid input.")
                    return
                if raw == 'all':
                    self.loot(auto_loot_all=True)
                    return
                try:
                    choice = int(raw)
                except Exception:
                    print("Invalid choice.")
                    return

            if 1 <= choice <= len(corpses):
                corpse = corpses[choice - 1]
                # If there are no items, inform the player
                if not getattr(corpse, 'items', None):
                    print(Fore.YELLOW + "The corpse is empty.")
                    return
                # move items to player inventory and report each item looted
                for item in list(corpse.items):
                    if self.player.inventory.add(item):
                        print(Fore.GREEN + f"Looted: {item.name}")
                        try:
                            corpse.items.remove(item)
                        except Exception:
                            pass
                    else:
                        print(Fore.YELLOW + f"Couldn't carry {item.name} (too heavy).")
                        break
                if not getattr(corpse, 'items', None):
                    try:
                        corpses.pop(choice - 1)
                    except Exception:
                        pass
                else:
                    print("Partially looted the corpse.")
            else:
                print("Invalid choice.")
        finally:
            try:
                try:
                    self.engine.tick(self.player)
                except Exception as e:
                    print(f"DEBUG ERROR: [loot-engine-tick] {e}")
                    try:
                        self.tick()
                    except Exception as e2:
                        print(f"DEBUG ERROR: [loot-fallback-tick] {e2}")
            except Exception as e:
                print(f"DEBUG ERROR: [loot-tick-outer] {e}")
            try:
                print(f"DEBUG: Turn {getattr(self.engine, 'turn', 'unknown')} complete. Pop: {len(getattr(self.engine, 'npcs', []))}")
            except Exception as e:
                print(f"DEBUG ERROR: [loot-debug-print] {e}")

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
            # Attempt to pay/bribe. Default 50 RU unless NPC specifies a different bribe amount.
            bribe_amount = getattr(npc, '_bribe_amount', 50)
            try:
                bribe_amount = int(bribe_amount)
            except Exception:
                bribe_amount = 50
            if self.player.money >= bribe_amount:
                self.player.money -= bribe_amount
                print(Fore.GREEN + f'You paid {bribe_amount} RU to {npc.name}.')
                # If bribing Military, remove immediate hostility and log acceptance
                try:
                    if getattr(npc, 'faction', None) == 'Military':
                        npc.is_hostile_to_player = False
                        try:
                            self.engine.pda.log(f"{getattr(npc, 'display_name', npc.name)} accepted bribe from Player")
                        except Exception:
                            pass
                except Exception:
                    pass
            else:
                print(Fore.YELLOW + "You don't have enough RU.")
        elif choice == '2':
            # mark NPC hostile then immediately resolve into combat
            try:
                npc.is_hostile_to_player = True
            except Exception as e:
                print(f"DEBUG ERROR: [dialogue-mark-hostile] {e}")
            # Faction revenge: mark same-faction NPCs in the same location hostile as well
            try:
                for other in list(self.engine.npcs):
                    if other is npc:
                        continue
                    if other.location and npc.location and other.location.name == npc.location.name and getattr(other, 'faction', None) == getattr(npc, 'faction', None):
                        try:
                            other.is_hostile_to_player = True
                        except Exception as e:
                            print(f"DEBUG ERROR: [dialogue-propagate-hostile] {e}")
            except Exception as e:
                print(f"DEBUG ERROR: [dialogue-propagate-outer] {e}")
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
                # Normalize input but do not title/capitalize — enforce case-insensitive neighbor matching
                raw_dest = ' '.join(cmd[1:]).strip()
                target = raw_dest.lower()
                # Search neighbor names using a case-insensitive comparison
                neighbors = self.player.location.neighbors.keys()
                dest_name = None
                for n in neighbors:
                    try:
                        if n.lower() == target:
                            dest_name = n
                            break
                    except Exception:
                        continue
                # Fallback: allow startswith/contains match if exact lowercase match not found
                if dest_name is None:
                    for n in neighbors:
                        try:
                            nl = n.lower()
                            if nl.startswith(target) or target in nl:
                                dest_name = n
                                break
                        except Exception:
                            continue

                if dest_name:
                    dest_loc = self.map.get_location(dest_name)
                    if dest_loc:
                        self.player.location = dest_loc # Update the object
                        self.engine.player = self.player # Sync to engine
                        print(f"Moving to {dest_name}...")
                        # If this node causes a transition, change level and re-sync
                        if getattr(dest_loc, 'transition_to', None):
                            try:
                                self.change_level(dest_loc.transition_to)
                            except Exception:
                                pass
                            try:
                                self.engine.player = self.player
                            except Exception:
                                pass
                        # Advance the world and then show current view so player sees NPC movement.
                        prev_turn = getattr(self.engine, 'turn', -1)
                        try:
                            self.engine.tick(self.player)
                        except Exception:
                            try:
                                self.tick()
                            except Exception:
                                pass
                        try:
                            import time as _time
                            deadline = _time.time() + 0.5
                            while getattr(self.engine, 'turn', prev_turn) == prev_turn and _time.time() < deadline:
                                _time.sleep(0.01)
                        except Exception:
                            pass
                        try:
                            self.look()
                        except Exception:
                            pass
                    else:
                        print(f"Location '{dest_name}' not found.")
                else:
                    print(f"Location '{raw_dest}' not found.")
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
            elif verb == 'map':
                try:
                    # pass the player object so the map can inspect provoked flags
                    self.map.display_map(self.player.location.name, self.player)
                except Exception:
                    print(Fore.YELLOW + 'Could not display map.')
                # free action: do not advance the world
                continue
            elif verb == 'loot':
                self.loot()
            elif verb == 'help':
                print('Commands: look, move <Name>, scavenge, status, pda, buy <item>, sell <item>, loot, inv, use <item>, talk <npc>, fire <npc>, map, help, quit')
            else:
                print('Unknown command. Type help.')


if __name__ == '__main__':
    game = Game()
    game.repl()