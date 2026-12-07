"""Play the pack being edited, inside the editor's browser tab.

A live run is an ordinary :class:`~engine.ui.game.Game` driven by the normal
full-screen front end, except its console writes into a buffer instead of a
terminal. After each command the screen is drawn there and exported as HTML,
so the browser shows exactly what the terminal would.

Test runs never touch the player's saves: autosave is switched off and the
save, load and quit commands are answered by the editor instead.

Beside the screen the editor shows the simulation underneath: ``world()`` is a
JSON snapshot of the whole world (clock, storm, every NPC, the player's region,
standings, the event feed) and ``debug()`` offers the test controls: skip
turns, teleport, spawn, give, heal.
"""
from __future__ import annotations

import dataclasses
import io
import threading
from pathlib import Path

from rich.console import Console
from rich.text import Text

from ..content import loader
from ..errors import ContentError, ZoneError

WIDTH, HEIGHT = 120, 40
_BLOCKED = {"save", "load", "quit", "exit", "q"}
MAX_SKIP = 500      # turns one "skip" may advance
FEED = 160          # events sent with each snapshot
RADIO = 40          # radio lines sent with it, when the engine has a radio


class LiveRun:
    def __init__(self, pack_dir: Path, root: Path, seed: int | None = None,
                 start: tuple[str, str] | None = None) -> None:
        from ..ui.frontend import ScreenFrontend
        from ..ui.game import Game

        content = loader.load(pack_dir, root=root)
        if start is not None:
            map_id, location_id = start
            zone = content.maps.get(map_id)
            if zone is None or location_id not in zone.locations:
                raise ContentError(f"there is no location '{map_id}:{location_id}' to start from")
            content.start = dataclasses.replace(content.start, map_id=map_id, location_id=location_id)

        self.console = Console(
            file=io.StringIO(), width=WIDTH, height=HEIGHT, record=True,
            force_terminal=True, color_system="truecolor", highlight=False, legacy_windows=False,
        )
        self.frontend = ScreenFrontend(self.console)
        self.game = Game(content, seed=seed, frontend=self.frontend)
        self.game.autosave = lambda reason="": None  # keep test runs out of the save list
        self.frontend.game = self.game
        self.game.welcome()
        self.pack = pack_dir.name
        self.lock = threading.Lock()

    def command(self, raw: str) -> None:
        game = self.game
        verb = raw.strip().split(" ", 1)[0].lower()
        with self.lock:
            if not game.running:
                return
            if verb in _BLOCKED:
                game.batch += 1
                game.echo(raw.strip())
                game.say(Text("This is a test run from the editor: it can't be saved or loaded. "
                              "Use Restart to begin again.", style="yellow"))
            elif not raw.strip():
                game.view_page += 1  # Enter alone turns the page, as in the terminal
            else:
                game.execute(raw)

    # --- the world underneath ---------------------------------------------------

    def world(self, region: str | None = None) -> dict:
        """Everything the Play view draws: a snapshot taken between turns."""
        from ..ui.mapview import positions

        game, engine = self.game, self.game.engine
        player = game.player
        content = engine.content
        with self.lock:
            map_id = (region or player.map_id or "").lower()
            zone = content.maps.get(map_id) or content.maps[player.map_id]
            alive = [n for n in engine.npcs if n.alive and n.location is not None]
            here = [n for n in alive if n.location.map_id == zone.id]
            pos = positions(zone)
            storms = engine.storms
            events = engine.pda.all()[-FEED:]
            by_map: dict[str, int] = {}
            by_faction: dict[str, int] = {}
            for npc in alive:
                by_map[npc.location.map_id] = by_map.get(npc.location.map_id, 0) + 1
                by_faction[npc.faction] = by_faction.get(npc.faction, 0) + 1
            factions = content.factions
            return {
                "turn": engine.turn,
                "clock": engine.clock_text(),
                "night": engine.is_night,
                "storm": {
                    "enabled": storms.enabled,
                    "phase": engine.storm_phase,
                    "in": storms.turns_until(engine.turn),
                },
                "running": game.running, "dead": game.dead, "won": game.won,
                "player": {
                    "name": player.name, "faction": player.faction,
                    "map": player.map_id, "place": player.location_id,
                    "health": player.health, "max_health": player.max_health,
                    "rads": round(player.rads, 2), "money": player.money,
                    "hunger": round(player.hunger), "fatigue": round(player.fatigue),
                    "bleeding": player.bleeding,
                },
                "region": {
                    "id": zone.id, "name": zone.name, "underground": zone.underground,
                    "places": [{
                        "id": loc.id, "name": loc.map_label or loc.name,
                        "pos": list(pos.get(loc.id, (0, 0))),
                        "owner": loc.owner or "", "shelter": loc.shelter,
                        "stash": bool(getattr(loc, "stash", False)),
                        "radiation": loc.radiation, "anomaly": loc.anomaly_risk,
                        "resources": loc.resources, "max_resources": loc.max_resources,
                        "artifacts": len(loc.artifacts), "corpses": len(loc.corpses),
                        "links": sorted(loc.neighbors),
                        "border": loc.transition.map_id if loc.transition else "",
                    } for loc in zone],
                },
                "regions": [{"id": z.id, "name": z.name, "npcs": by_map.get(z.id, 0)} for z in content.maps.values()],
                "npcs": [self._npc_brief(n) for n in here],
                "population": {"total": len(alive), "factions": by_faction},
                "factions": [{
                    "id": f.id, "name": f.name, "color": f.color,
                    "stance": factions.stance_toward_player(f.id, player.faction),
                } for f in factions.all()],
                "events": self._feed(events),
            }

    def _feed(self, events) -> list[dict]:
        """PDA events, plus what the player hears on the radio when the engine has one."""
        out = [{
            "turn": e.turn, "category": e.category, "text": e.text,
            "map": e.map_id or "", "place": e.location_id or "",
        } for e in events]
        inbox = getattr(getattr(self.game.engine, "comms", None), "inbox", None) or []
        for m in inbox[-RADIO:]:  # the radio is sparse: keep its last lines even when events are busy
            text = getattr(m, "text", "")
            sender = getattr(m, "sender", "")
            out.append({
                "turn": getattr(m, "turn", 0), "category": "radio",
                "text": f"{sender}: {text}" if sender else text,
                "map": getattr(m, "map_id", None) or "", "place": "",
            })
        out.sort(key=lambda e: e["turn"])  # stable: within a turn, events keep their order
        return out

    def _npc_brief(self, npc) -> dict:
        engine = self.game.engine
        return {
            "uid": npc.uid, "name": npc.name, "type": npc.type_name, "faction": npc.faction,
            "template": npc.template.id, "role": npc.role.id,
            "place": npc.location.id, "goal": npc.goal or "", "target": npc.goal_target or "",
            "health": npc.health, "max_health": npc.max_health,
            "trader": npc.is_trader, "fighting": npc.target is not None,
            "hostile": engine.is_hostile_to_player(npc),
        }

    def npc(self, uid: int) -> dict:
        """One NPC in full, for the inspector."""
        engine = self.game.engine
        with self.lock:
            npc = next((n for n in engine.npcs if n.uid == uid), None)
            if npc is None or npc.location is None:
                return {"error": "They are gone."}
            out = self._npc_brief(npc)
            out.update({
                "alive": npc.alive, "map": npc.location.map_id, "home": npc.home_id or "",
                "goal_ticks": npc.goal_ticks, "retreating": npc.retreat_ticks,
                "money": npc.money, "rads": round(npc.rads, 2),
                "hunger": round(npc.hunger), "fatigue": round(npc.fatigue),
                "weapon": npc.equipped_weapon.name if npc.equipped_weapon else "",
                "armour": [item.name for item in npc.worn.values()],
                "inventory": [{"id": i.id, "name": i.name, "count": i.count} for i in npc.inventory],
                "stock": [{"id": i.id, "name": i.name, "count": i.count} for i in npc.stock],
                "dialogue": npc.dialogue_id or "",
                "standing": engine.content.factions.stance_toward_player(npc.faction, self.game.player.faction),
            })
            return out

    def debug(self, action: str, args: dict) -> str:
        """Test controls. Returns a line for the editor to show."""
        game, engine = self.game, self.game.engine
        content = engine.content
        with self.lock:
            if not game.running:
                return "The run is over. Restart to play again."
            if action == "skip":
                turns = max(1, min(MAX_SKIP, int(args.get("turns", 1))))
                done = 0
                for _ in range(turns):
                    if not game.running:
                        break
                    game.advance()
                    done += 1
                return f"{done} turn{'s' if done != 1 else ''} passed."
            if action == "teleport":
                location = self._location(args)
                game.conversation = None
                game.trading_with = None
                game.player.location = location
                game.player.in_cover = game.player.aiming = False
                game.batch += 1
                game.say(Text(f"[editor] You are now at {location.name}.", style="yellow"))
                return f"Moved to {location.name}."
            if action == "spawn":
                location = self._location(args)
                template = str(args.get("template", "")).lower()
                if template not in content.templates:
                    raise ContentError(f"there is no character '{template}'")
                count = max(1, min(20, int(args.get("count", 1))))
                zone = content.maps[location.map_id]
                for _ in range(count):
                    npc = engine.spawner.create(template, location, zone)
                    engine.npcs.append(npc)
                    engine.pda.log("spawn", f"{npc.display_name} appears at {location.name} (editor).",
                                   location.map_id, {"name": npc.name}, location.id)
                return f"Spawned {count} × {npc.type_name} at {location.name}."
            if action == "give":
                item_id = str(args.get("item", "")).lower()
                if item_id not in content.items:
                    raise ContentError(f"there is no item '{item_id}'")
                count = max(1, min(999, int(args.get("count", 1))))
                item = content.make_item(item_id, count)
                if not game.player.inventory.add(item):
                    return f"{item.name} doesn't fit in your pack."
                return f"Gave you {count} × {item.name}."
            if action == "heal":
                p = game.player
                p.health, p.rads, p.hunger, p.fatigue, p.bleeding = p.max_health, 0.0, 0.0, 0.0, 0
                return "Healed: full health, no rads, fed and rested."
            if action == "money":
                game.player.money += int(args.get("amount", 500))
                return f"You now have {game.player.money}."
        raise ContentError(f"unknown test action '{action}'")

    def _location(self, args: dict):
        content = self.game.engine.content
        zone = content.maps.get(str(args.get("map", "")).lower())
        location = zone.get(str(args.get("place", "")).lower()) if zone else None
        if location is None:
            raise ContentError(f"there is no place '{args.get('map')}:{args.get('place')}'")
        return location

    def screen(self) -> dict:
        game = self.game
        with self.lock:
            self.console.export_html(clear=True)  # drop whatever was recorded before
            if game.running:
                self.frontend.draw()
            elif game.won:
                self.console.print(game.render.ending(game.engine.ending, game.player))
            else:
                self.console.print(game.render.death(game.player, game.engine, game.death_cause))
            html = self.console.export_html(inline_styles=True, code_format="{code}", clear=True)
        return {
            "html": html,
            "running": game.running,
            "dead": game.dead,
            "won": game.won,
            "pack": self.pack,
            "location": f"{game.player.location.map_id}:{game.player.location.id}" if game.player.location else "",
        }


class LiveManager:
    """One live run at a time; the editor only has one play tab."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.run: LiveRun | None = None

    def start(self, pack_dir: Path, seed: int | None = None, start: tuple[str, str] | None = None) -> dict:
        try:
            self.run = LiveRun(pack_dir, self.root, seed, start)
        except (ContentError, ZoneError) as error:
            self.run = None
            return {"error": str(error)}
        return self.run.screen()

    def command(self, raw: str) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        self.run.command(raw)
        return self.run.screen()

    def screen(self) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        return self.run.screen()

    def world(self, region: str | None = None) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        return self.run.world(region)

    def npc(self, uid: int) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        return self.run.npc(uid)

    def debug(self, action: str, args: dict) -> dict:
        if self.run is None:
            return {"error": "No game is running. Press Start."}
        try:
            message = self.run.debug(action, args)
        except (ContentError, ZoneError, ValueError) as error:
            return {"error": str(error)}
        out = self.run.screen()
        out["message"] = message
        return out
