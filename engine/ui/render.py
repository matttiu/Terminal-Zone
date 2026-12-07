"""Every screen the game draws, as rich renderables.

The renderer reads world state and returns things to print; it never changes
anything. Both front ends use it: the full-screen layout places these pieces in
panels, the plain front end prints them one after another.
"""
from __future__ import annotations

from typing import Iterable, Sequence

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text

from ..content.registry import Content
from ..model.items import Item
from ..model.world import Location, ZoneMap
from ..sim.actors import Npc, Player
from . import art
from .mapview import ASCII, UNICODE, MapView, known_nodes
from .style import Palette, bar, join


def group_items(items: Iterable[Item]) -> list[list[Item]]:
    """Collapse identical items into one entry each, in first-seen order.

    Five looted pistols used to print five near-identical rows, which made a
    trader's board unreadable and 'buy makarov' ambiguous. Numbered trade
    commands refer to these groups.
    """
    groups: dict[str, list[Item]] = {}
    for item in items:
        groups.setdefault(item.id, []).append(item)
    return list(groups.values())


def condition(npc_health: int, max_health: int) -> tuple[str, str]:
    """A word and colour for how hurt somebody looks."""
    ratio = npc_health / max(1, max_health)
    if ratio > 0.75:
        return "healthy", "green"
    if ratio > 0.5:
        return "hurt", "yellow"
    if ratio > 0.25:
        return "wounded", "dark_orange"
    return "dying", "red"


class Renderer:
    """Draws every screen the game shows."""

    def __init__(self, content: Content, palette: Palette, unicode: bool = True) -> None:
        self.content = content
        self.palette = palette
        self.economy = content.balance.economy
        self.unicode = unicode
        self.glyphs = UNICODE if unicode else ASCII
        self.maps = MapView(self.glyphs)

    @property
    def dot(self) -> str:
        return " · " if self.unicode else " - "

    @property
    def sep(self) -> str:
        return " │ " if self.unicode else " | "

    # --- small pieces ---
    def location_tags(self, location: Location, player: Player) -> Text:
        """Who holds a node and whether it is dangerous, as coloured tags."""
        p = self.palette
        factions = self.content.factions
        parts: list = []
        if location.owner:
            faction = factions.get(location.owner)
            label = faction.territory_label or factions.name_of(location.owner).upper()
            parts.append(p.paint(label, factions.color_of(location.owner)))
            if factions.is_hostile_to_player(location.owner, player.faction):
                parts.append(p.hostile("HOSTILE"))
            elif location.restricted and not player.has_passage(location):
                parts.append(p.warning("RESTRICTED"))
        if location.shelter:
            parts.append(p.friendly("SHELTER"))
        if getattr(location, "truce", False):
            parts.append(p.friendly("NEUTRAL GROUND"))
        if getattr(location, "stash", False):
            parts.append(p.friendly("STASH"))
        if location.radiation > 0 and self._seen(location, player):
            parts.append(p.hostile("RADIATION"))
        if location.is_gateway:
            parts.append(p.info("BORDER"))
        return join(*parts, sep=self.dot)

    def _seen(self, location: Location, player: Player) -> bool:
        return player.has_visited(location)

    def npc_row(self, index: int, npc: Npc, hostile: bool) -> list:
        p = self.palette
        marker = p.hostile("!") if hostile else Text(" ")
        word, color = condition(npc.health, npc.max_health)
        kind = npc.template.display_type or ""
        name = Text(npc.name, style="bold red" if hostile else "bold")
        details = join(
            p.faction(npc.faction),
            p.faint(kind) if kind else None,
            p.info("trader") if npc.is_trader else None,
            sep=self.dot,
        )
        return [p.faint(f"{index}"), marker, name, details, Text(word, style=color)]

    # --- the location panel ---
    def location_view(
        self,
        player: Player,
        engine,
        exits: Sequence[tuple[Location, bool]],
        present: Sequence[Npc],
        width: int = 0,
        height: int = 0,
    ) -> RenderableType:
        p = self.palette
        location = player.location
        title = join(Text(location.name.upper(), style="bold"), "  ", self.location_tags(location, player))
        parts: list[RenderableType] = [title]
        # On a small screen the exits and people matter more than the prose:
        # the description moves to the end so they stay on the first page.
        tight = bool(location.description) and not self._fits(location, exits, present, width, height, extra=0)
        if location.description and not tight:
            parts.append(Text(location.description, style="italic grey70"))
        if location.art and self._art_fits(location, exits, present, width, height):
            parts.append(Text("\n".join(location.art), style="grey58"))

        parts.append(Text(""))
        parts.append(p.faint("EXITS"))
        table = Table.grid(padding=(0, 1))
        table.add_column(justify="right")
        table.add_column()
        table.add_column()
        guidance = engine.jobs.guidance(engine)
        toward = guidance.next_step if guidance is not None else None
        for index, (destination, crossing) in enumerate(exits, start=1):
            marker = None
            if toward is not None and destination is toward:
                marker = Text(f"{self.glyphs.objective} {_short(guidance.job.title, 28)}", style="bold yellow")
            if crossing:
                zone = self.content.zone(destination.map_id)
                name = Text(f"{zone.name} {self.glyphs.border}", style="bold cyan")
                tags = p.faint("across the border")
            else:
                name = Text(destination.name)
                if not player.has_visited(destination):
                    name.stylize("grey70")
                tags = self.location_tags(destination, player)
                threat = engine.hostiles_near(destination)
                if threat:
                    tags = join(tags, p.hostile(f"{self.glyphs.hostile}{threat} hostile"), sep="  ")
            extras = []
            if not crossing and engine.comms.distress_at(destination) is not None:
                extras.append(Text(f"{self.glyphs.sos} SOS", style="bold yellow"))
            if not crossing and engine.stories.stash_at(destination) is not None:
                extras.append(Text(f"{self.glyphs.cache} stash", style="yellow"))
            if marker is not None:
                extras.append(marker)
            for extra in extras:
                tags = join(tags, extra, sep="  ") if tags else extra
            table.add_row(p.faint(str(index)), name, tags)
        if exits:
            parts.append(table)
        else:
            parts.append(p.faint("  none"))

        parts.append(Text(""))
        if present:
            parts.append(p.faint("PEOPLE"))
            people = Table.grid(padding=(0, 1))
            for column in ("right", "left", "left", "left", "left"):
                people.add_column(justify=column)
            for index, npc in enumerate(present, start=1):
                people.add_row(*self.npc_row(index, npc, engine.is_hostile_to_player(npc)))
            parts.append(people)
        else:
            parts.append(p.faint("Nobody here."))

        if location.corpses:
            parts.append(Text(""))
            names = ", ".join(
                f"{i}. {corpse.name} ({len(corpse.items)}{', cash' if corpse.cash else ''})"
                for i, corpse in enumerate(location.corpses, 1)
            )
            parts.append(join(p.warning("BODIES  "), names))
        if location.ground_items:
            names = ", ".join(item.label() for item in location.ground_items)
            parts.append(join(p.faint("GROUND  "), names))

        call = engine.comms.distress_at(location)
        if call is not None:
            parts.append(Text(""))
            parts.append(Text(f"{self.glyphs.sos} {call.npc.display_name} called for help here. "
                              "Deal with whoever is after them.", style="bold yellow"))
        if engine.stories.stash_at(location) is not None:
            parts.append(Text(""))
            parts.append(Text(f"{self.glyphs.cache} A note you found marks a stash here. 'scavenge' to dig it up.",
                              style="yellow"))
        signs = engine.stories.signs(engine, location)
        if signs:
            parts.append(Text(""))
            for line in signs:
                parts.append(join(p.faint("» " if not self.unicode else "› "), Text(line, style="italic grey66")))

        hazards = []
        if location.radiation > 0:
            hazards.append(p.hostile(f"radiation {location.radiation:.1f}/turn"))
        if location.anomaly_risk > 0 and player.has_probed(location):
            hazards.append(p.warning(f"anomalies {location.anomaly_risk:.0%}"))
        if not location.has_resources:
            hazards.append(p.faint("picked clean"))
        if hazards:
            parts.append(Text(""))
            parts.append(join(*hazards, sep=f" {self.dot} "))
        if tight:
            parts += [Text(""), Text(location.description, style="italic grey70")]
        return Group(*parts)

    @staticmethod
    def _fits(location: Location, exits, present, width: int, height: int, extra: int) -> bool:
        """Roughly whether the place view, plus `extra` lines, fits on one page."""
        if not height or not width:
            return True
        import math

        description = math.ceil(len(location.description) / max(20, width)) if location.description else 0
        needed = 2 + description + 2 + len(exits) + 2 + max(1, len(present)) + 3
        if location.corpses or location.ground_items:
            needed += 2
        needed += 2  # room for a sign or two left by what happened here
        return needed + extra <= height

    def _art_fits(self, location: Location, exits, present, width: int, height: int) -> bool:
        """Art is decoration: leave it out when it would push exits and people off the page."""
        return self._fits(location, exits, present, width, height, extra=len(location.art))

    # --- bars ---
    def header(self, player: Player, engine, title: str) -> Text:
        p = self.palette
        zone = engine.zone
        mark = "☢" if self.unicode else "*"
        left = join(
            (f" {mark} {title.upper()} ", "bold black on yellow"),
            (f" {zone.name} ", "bold"),
            ("›" if self.unicode else ">", "dim"),
            (f" {player.location.name} ", "bold"),
            (self.sep, "dim"),
            (engine.clock_text() if hasattr(engine, "clock_text") else f"Turn {engine.turn}", "cyan"),
        )
        phase = engine.storm_phase
        storm_name = self.content.balance.storms.name.upper()
        if phase == "active":
            left.append("  ")
            left.append(f" {storm_name} ", style="bold white on red")
        elif phase == "warning":
            remaining = engine.storms.turns_until(engine.turn)
            left.append("  ")
            left.append(f" {storm_name} IN {remaining} ", style="bold black on yellow")
        if engine.player_in_combat:
            left.append("  ")
            left.append(" IN COMBAT ", style="bold white on red")
        guidance = engine.jobs.guidance(engine)
        if guidance is not None:
            where = "here" if guidance.moves == 0 else (
                "1 move" if guidance.moves == 1 else f"{guidance.moves} moves")
            left.append("  ")
            left.append(f"{self.glyphs.objective} {_short(guidance.goal.name, 22)} · {where}", style="yellow")
        return left

    def status_bar(self, player: Player, engine) -> Text:
        p = self.palette
        u = self.unicode
        ratio = player.health / max(1, player.max_health)
        hp_style = "green" if ratio >= 0.6 else "yellow" if ratio >= 0.3 else "bold red"
        threshold = self.content.balance.survival.rad_sickness_threshold
        rad_style = "bold red" if player.rads >= threshold else "yellow" if player.rads >= threshold / 2 else "green"

        weapon = player.ensure_weapon()
        if weapon is not None:
            spec = weapon.definition.weapon
            spare = player.inventory.count_of(spec.ammo) if spec.ammo else 0
            ammo_style = "red" if weapon.loaded == 0 else "white"
            gun = join((weapon.name, "bold"), " ", (f"{weapon.loaded}/{spec.magazine}", ammo_style), p.faint(f" +{spare}"))
        else:
            gun = p.faint("unarmed")

        load = player.inventory.load_ratio
        load_style = "bold red" if load > 1.0 else "red" if load > 0.9 else "yellow" if load > 0.7 else "white"
        survival = self.content.balance.survival
        flags = []
        if player.bleeding:
            flags.append(("BLEEDING", "bold red"))
        if survival.hunger_per_turn > 0:
            if player.hunger >= survival.starving_at:
                flags.append(("STARVING", "bold red"))
            elif player.hunger >= survival.starving_at * 0.6:
                flags.append(("hungry", "yellow"))
        if survival.fatigue_per_turn > 0:
            if player.fatigue >= survival.exhausted_at:
                flags.append(("EXHAUSTED", "bold red"))
            elif player.fatigue >= survival.exhausted_at * 0.6:
                flags.append(("tired", "yellow"))
        if player.inventory.overloaded:
            flags.append(("OVERLOADED", "bold red"))
        comms = getattr(engine, "comms", None)
        if comms is not None:
            if comms.open_distress():
                flags.append((f"{self.glyphs.sos}SOS", "bold black on yellow"))
            if comms.unread:
                flags.append((f"PDA {comms.unread}", "bold green"))
        if player.in_cover:
            flags.append(("in cover", "cyan"))
        if player.aiming:
            flags.append(("aiming", "cyan"))
        extra = join(*flags, sep=" ") if flags else None
        return join(
            (" HP ", "bold"), bar(player.health, player.max_health, 10, hp_style, u), (f" {player.health}", hp_style),
            p.faint(self.sep),
            ("RAD ", "bold"), bar(min(player.rads, threshold), threshold, 6, rad_style, u), (f" {player.rads:.1f}", rad_style),
            p.faint(self.sep),
            gun,
            p.faint(self.sep),
            (f"{player.money} {self.economy.currency_name}", "bold yellow"),
            p.faint(self.sep),
            (f"{player.inventory.total_weight:.1f}/{player.inventory.capacity:.0f} kg", load_style),
            p.faint(self.sep) if extra else None,
            extra,
        )

    # --- maps ---
    def _map_style(self, player: Player):
        factions = self.content.factions

        def style_for(location: Location) -> str:
            if not player.has_visited(location):
                return "grey50"
            if location.owner:
                return self.palette.color(factions.color_of(location.owner))
            return "white"
        return style_for

    def _map_markers(self, player: Player, engine):
        g = self.glyphs

        guidance = engine.jobs.guidance(engine)
        target = guidance.map_target if guidance is not None else None

        sos = {id(call.npc.location) for call in engine.comms.open_distress() if call.npc.location is not None}

        def markers(location: Location) -> str:
            marks = ""
            if location is target:
                marks += g.objective
            if id(location) in sos:
                marks += g.sos
            if engine.stories.stash_at(location) is not None:
                marks += g.cache
            if getattr(location, "stash", False) and player.has_visited(location):
                marks += g.stash
            close = location is player.location or location.id in player.location.neighbors
            if close and engine.hostiles_near(location):
                marks += g.hostile
            if player.has_visited(location):
                if engine.traders_at(location):
                    marks += g.trader
                if location.shelter:
                    marks += g.shelter
                if location.radiation > 0:
                    marks += g.radiation
                if location.anomaly_risk > 0 and player.has_probed(location):
                    marks += g.anomaly
            if location.is_gateway:
                marks += g.border
            return f" {marks}" if marks else ""
        return markers

    def _known(self, zone: ZoneMap, player: Player, engine) -> set[str]:
        """Places drawn on the map: fog of war, plus wherever the tracked job points."""
        known = known_nodes(zone, player.visited_in(zone.id), self.content.balance.ui.fog_of_war)
        guidance = engine.jobs.guidance(engine)
        if guidance is not None and guidance.map_target.map_id == zone.id:
            known = set(known) | {guidance.map_target.id}
        extra = {s.location_id for s in engine.stories.open_stashes() if s.map_id == zone.id}
        extra |= {c.npc.location_id for c in engine.comms.open_distress() if c.npc.map_id == zone.id}
        return set(known) | extra if extra else known

    def minimap(self, zone: ZoneMap, player: Player, engine, width: int, height: int) -> Text:
        known = self._known(zone, player, engine)
        return self.maps.render(
            zone, player.location, known, self._map_style(player),
            self._map_markers(player, engine), width, height,
            label_width=12 if width < 56 else 16, gap=2 if width < 56 else 4,
        )

    def full_map(self, zone: ZoneMap, player: Player, engine, width: int, height: int) -> RenderableType:
        p = self.palette
        g = self.glyphs
        known = self._known(zone, player, engine)
        body = self.maps.render(
            zone, player.location, known, self._map_style(player),
            self._map_markers(player, engine), width, max(3, height - 5),
        )
        legend = join(
            p.faint("legend  "),
            ("you", "reverse bold"), "  ",
            p.hostile(f"{g.hostile} hostile"), "  ",
            p.info(f"{g.trader} trader"), "  ",
            p.friendly(f"{g.shelter} shelter"), "  ",
            p.hostile(f"{g.radiation} radiation"), "  ",
            p.warning(f"{g.anomaly} anomalies"), "  ",
            p.info(f"{g.border} border"), "  ",
            (f"{g.objective} job", "bold yellow"), "  ",
            (f"{g.sos} sos", "bold yellow"), "  ",
            (f"{g.cache} hidden stash", "yellow"), "  ",
            p.friendly(f"{g.stash} your stash"), "  ",
            p.faint("grey = not yet visited"),
        )
        explored = sum(1 for loc in zone if player.has_visited(loc))
        title = join(
            (zone.name.upper(), "bold"), "  ", p.faint(zone.description),
            p.faint(f"   explored {explored}/{len(zone)}"),
        )
        return Group(title, Text(""), body, Text(""), legend)

    # --- overlays ---
    def inventory(self, player: Player) -> RenderableType:
        p = self.palette
        if not len(player.inventory):
            return p.faint("You are carrying nothing.")
        table = Table(box=None, padding=(0, 1), show_edge=False, header_style="dim")
        table.add_column("#", justify="right", style="dim")
        table.add_column("item")
        table.add_column("")
        table.add_column("stats")
        table.add_column("kg", justify="right")
        table.add_column(self.economy.currency_name, justify="right")
        worn = player.worn_items()
        belt = player.belt_items()
        for index, item in enumerate(player.inventory, start=1):
            flag = Text("")
            if item is player.equipped_weapon:
                flag = p.info("in hand")
            elif item in worn:
                flag = p.friendly(f"worn ({item.definition.armor.slot})")
            elif item in belt:
                flag = p.friendly("on belt")
            elif item.id in player.junk_ids:
                flag = Text("junk", style="dim red")
            table.add_row(
                str(index), Text(item.label(), style="bold" if flag.plain and flag.plain != "junk" else ""), flag,
                self.item_stats(item), f"{item.weight:.1f}", str(item.value),
            )
        load = f"{player.inventory.total_weight:.1f} / {player.inventory.capacity:.0f} kg"
        header = join(
            ("INVENTORY", "bold"), "   ",
            p.hostile(load + "  OVERLOADED: every move takes twice as long") if player.inventory.overloaded else p.faint(load),
        )
        hint = p.faint("use / equip / wear / drop / examine <# or name>   junk <item> marks things to sell or leave behind")
        return Group(header, Text(""), table, Text(""), hint)

    def item_stats(self, item: Item) -> Text:
        d = item.definition
        p = self.palette
        if d.weapon:
            ammo = self.content.items.get(d.weapon.ammo).name if d.weapon.ammo in self.content.items else "-"
            return p.faint(f"dmg {d.weapon.damage}{self.dot}mag {d.weapon.magazine}{self.dot}{ammo}")
        if d.armor:
            return p.faint(f"armor {d.armor.damage_reduction:.0%}{self.dot}rad {d.armor.rad_protection:.0%}")
        if d.throwable:
            low, high = d.throwable.damage
            return p.faint(f"blast {low}-{high}{self.dot}up to {d.throwable.targets} hit")
        if d.detector:
            return p.faint(f"detector{self.dot}{d.detector.chance:.0%} per scan")
        if d.passive:
            bits = []
            for effect in d.passive.per_turn:
                label = {"heal": "HP", "reduce_rads": "rads", "add_rads": "rads", "damage": "HP",
                         "feed": "hunger", "rest": "fatigue"}.get(effect.op, effect.op)
                sign = "-" if effect.op in ("reduce_rads", "damage", "feed", "rest") else "+"
                bits.append(f"{sign}{effect.amount:g} {label}/turn")
            if d.passive.damage_reduction:
                bits.append(f"armor {d.passive.damage_reduction:+.0%}")
            if d.passive.rad_protection:
                bits.append(f"rad {d.passive.rad_protection:+.0%}")
            if d.passive.carry:
                bits.append(f"carry {d.passive.carry:+g} kg")
            return p.faint("belt: " + self.dot.join(bits))
        if d.effects:
            words = []
            for effect in d.effects:
                sign = "+" if effect.op in ("heal", "add_rads") else "-"
                label = {"heal": "HP", "reduce_rads": "rads", "add_rads": "rads", "damage": "HP"}.get(effect.op, effect.op)
                words.append(f"{sign}{effect.amount:g} {label}")
            return p.faint(self.dot.join(words))
        return p.faint(d.category)

    def examine_item(self, item: Item) -> RenderableType:
        d = item.definition
        lines = [
            join((item.label(), "bold"), "  ", self.palette.faint(d.category)),
            Text(d.description or "Nothing remarkable.", style="italic"),
            self.item_stats(item),
            self.palette.faint(f"{item.weight:.2f} kg{self.dot}worth about {d.value} {self.economy.currency_name} each"),
        ]
        return Group(*lines)

    def examine_npc(self, npc: Npc, engine) -> RenderableType:
        p = self.palette
        word, color = condition(npc.health, npc.max_health)
        weapon = npc.equipped_weapon
        armor = ", ".join(item.name for item in npc.worn_items()) or "none visible"
        hostile = engine.is_hostile_to_player(npc)
        return Group(
            join((npc.display_name, "bold"), "  ", p.faction(npc.faction)),
            join(p.faint("condition  "), Text(word, style=color), p.faint(f"  ({npc.health}/{npc.max_health})")),
            join(p.faint("armed with "), weapon.name if weapon else ("claws and teeth" if npc.natural_damage else "nothing")),
            join(p.faint("wearing    "), armor),
            join(p.faint("attitude   "), p.hostile("hostile") if hostile else p.friendly("not hostile")),
        )

    def status(self, player: Player, engine) -> RenderableType:
        p = self.palette
        factions = self.content.factions
        rows = Table.grid(padding=(0, 2))
        rows.add_column(style="dim")
        rows.add_column()
        rows.add_row("faction", p.faction(player.faction))
        rows.add_row("health", Text(f"{player.health} / {player.max_health}"))
        rows.add_row("radiation", Text(f"{player.rads:.1f}  (sick at {self.content.balance.survival.rad_sickness_threshold:g})"))
        rows.add_row("protection", Text(f"armor {player.damage_reduction:.0%}{self.dot}radiation {player.rad_protection:.0%}"))
        rows.add_row("money", Text(f"{player.money} {self.economy.currency_name}"))
        rows.add_row("load", Text(f"{player.inventory.total_weight:.1f} of {player.inventory.capacity:.0f} kg"))
        survival = self.content.balance.survival
        if survival.hunger_per_turn > 0:
            rows.add_row("hunger", Text(f"{player.hunger:.0f} / 100"))
        if survival.fatigue_per_turn > 0:
            rows.add_row("fatigue", Text(f"{player.fatigue:.0f} / 100"))
        if player.bleeding:
            rows.add_row("bleeding", p.hostile(f"{player.bleeding} HP per turn"))
        rank = self.content.balance.progression.rank_for(player.renown)
        if rank is not None:
            upcoming = self.content.balance.progression.next_rank(player.renown)
            nxt = f"  (next: {upcoming.name} at {upcoming.renown})" if upcoming else ""
            rows.add_row("rank", Text(f"{rank.name}{nxt}"))
        rows.add_row("renown", Text(str(player.renown)))
        if len(self.content.balance.difficulties) > 1:
            rows.add_row("difficulty", Text(engine.difficulty.name))
        rows.add_row("kills", Text(str(player.kills)))
        rows.add_row("survived", Text(f"{player.turns_survived} turns"))
        visited = len(player.visited)
        total = sum(len(zone) for zone in self.content.maps.values())
        rows.add_row("explored", Text(f"{visited} of {total} places"))

        standing = Table.grid(padding=(0, 2))
        standing.add_column()
        standing.add_column()
        for faction in factions.all():
            stance = factions.stance_toward_player(faction.id, player.faction)
            own = faction.id == player.faction
            if stance <= factions.hostile_threshold:
                label = p.hostile("hostile" + (" (your own!)" if own else ""))
            elif own:
                label = p.friendly("your faction")
            elif stance > 0:
                label = p.friendly("friendly")
            else:
                label = p.faint("neutral")
            standing.add_row(p.faction(faction.id), label)
        return Group(
            join((player.name.upper(), "bold")), Text(""), rows, Text(""),
            p.faint("STANDING"), standing,
        )

    def pda(self, events: Iterable, player: Player) -> RenderableType:
        from ..sim import pda as pda_module

        p = self.palette
        colors = {
            pda_module.COMBAT: "red",
            pda_module.DEATH: "bold red",
            pda_module.WORLD: "yellow",
            pda_module.TRADE: "cyan",
            pda_module.SPAWN: "dim",
            pda_module.MOVEMENT: "dim",
        }
        body = Table.grid(padding=(0, 1))
        body.add_column(style="dim", justify="right")
        body.add_column()
        count = 0
        for event in events:
            body.add_row(f"T{event.turn}", Text(event.text, style=colors.get(event.category, "")))
            count += 1
        head = join(("PDA", "bold black on green"), "  ", p.faint("signals in range"))
        if not count:
            return Group(head, Text(""), p.faint("Static. Nothing on this frequency."))
        return Group(head, Text(""), body)

    # --- the PDA ---
    PDA_TABS = ("comms", "log", "contacts", "sos", "notes")

    def pda_tabs(self, engine, active: str) -> Text:
        comms = engine.comms
        calls = len(comms.open_distress())
        labels = {
            "comms": f"comms{f' ({comms.unread})' if comms.unread and active != 'comms' else ''}",
            "log": "log",
            "contacts": f"contacts ({len(comms.contacts)})",
            "sos": f"sos ({calls})" if calls else "sos",
            "notes": f"notes ({len(engine.stories.notes)})" if engine.stories.notes else "notes",
        }
        out = join(("PDA", "bold black on green"), "  ")
        for tab in self.PDA_TABS:
            style = "reverse bold" if tab == active else ("bold yellow" if tab == "sos" and calls else "dim")
            out.append(f" {labels[tab]} ", style=style)
            out.append(" ")
        return out

    def message_row(self, message) -> tuple[Text, Text, Text, Text]:
        """(time, flag, who, what) for one radio message."""
        from ..sim import comms as comms_module

        p = self.palette
        stamp = p.faint(message.clock or f"T{message.turn}")
        if message.flag == comms_module.NOTICE:
            return stamp, Text(""), Text("PDA", style="bold green"), Text(message.text, style="green")
        who = Text(_short(message.sender, 26), style=f"bold {self.palette.faction_style(message.faction)}")
        text = Text(message.text)
        flag = Text("")
        if message.flag == comms_module.SOS:
            flag = Text("SOS", style="bold black on yellow")
            text.stylize("bold yellow")
        elif message.flag == comms_module.DIRECT:
            flag = Text("to you", style="bold cyan")
            text.stylize("cyan")
        elif message.flag == comms_module.INTERCEPTED:
            flag = Text("overheard", style="dim red")
            text.stylize("dim")
        return stamp, flag, who, text

    def message_line(self, message) -> Text:
        """One message as a log line."""
        _stamp, flag, who, text = self.message_row(message)
        mark = "▸ " if self.unicode else "> "
        parts = [(mark, "green")] + ([flag, " "] if flag.plain else []) + [who, ": ", text]
        return join(*parts)

    def pda_screen(self, engine, tab: str, lines: int, width: int = 100) -> RenderableType:
        p = self.palette
        head = self.pda_tabs(engine, tab)
        if tab == "log":
            events = engine.player_feed(lines)
            body = self.pda(events, engine.player)
            return Group(head, Text(""), body)
        if tab == "contacts":
            return Group(head, Text(""), self.contacts(engine))
        if tab == "sos":
            return Group(head, Text(""), self.distress_calls(engine))
        if tab == "notes":
            return Group(head, Text(""), self.notes(engine))

        messages = engine.comms.heard(lines)
        if not messages:
            quiet = (
                "Static. Nobody on this frequency yet." if engine.content.comms.has_chatter
                else "This world's radio is silent. 'pda log' shows the signals your PDA picks up."
            )
            return Group(head, Text(""), p.faint(quiet), Text(""), p.faint(self._pda_hint()))
        table = Table.grid(padding=(0, 1))
        table.add_column(no_wrap=True)
        table.add_column(no_wrap=True)
        table.add_column(no_wrap=True, max_width=max(12, width // 3))
        table.add_column()
        for message in messages:
            table.add_row(*self.message_row(message))
        return Group(head, Text(""), table, Text(""), p.faint(self._pda_hint()))

    def _pda_hint(self) -> str:
        return f"pda log{self.dot}pda contacts{self.dot}pda sos{self.dot}pda notes{self.dot}pda 40 for more"

    def contacts(self, engine) -> RenderableType:
        p = self.palette
        contacts = list(engine.comms.contacts.values())
        if not contacts:
            return p.faint("No contacts yet. Talk to people: anyone you've spoken to can reach you anywhere, "
                           "and you'll hear if something happens to them.")
        table = Table(box=None, padding=(0, 1), header_style="dim", show_edge=False)
        table.add_column("name")
        table.add_column("faction")
        table.add_column("status")
        table.add_column("where")
        order = {"alive": 0, "gone": 1, "dead": 2}
        rows = sorted(((c, *c.status(engine)) for c in contacts), key=lambda r: (order[r[1]], r[0].name))
        for contact, state, where in rows:
            style = {"alive": "green", "gone": "grey50", "dead": "red"}[state]
            table.add_row(
                Text(contact.name, style="bold" if state == "alive" else "grey50"),
                p.faction(contact.faction), Text(state, style=style), Text(where, style="" if state == "alive" else "dim"),
            )
        return Group(table, Text(""), p.faint("People you talk to are added here."))

    def distress_calls(self, engine) -> RenderableType:
        p = self.palette
        calls = engine.comms.open_distress()
        currency = self.economy.currency_name
        if not calls:
            return p.faint("No calls for help right now. When somebody friendly on your map is losing a fight, "
                           f"they may ask: get to them and they pay. The {self.glyphs.sos} on the map shows where.")
        table = Table(box=None, padding=(0, 1), header_style="dim", show_edge=False)
        for column in ("who", "where", "moves", "against", "pays", "time left"):
            table.add_column(column)
        player = engine.player
        for call in calls:
            npc = call.npc
            route = self.content.route(player.location, npc.location) if npc.location else None
            moves = str(len(route) - 1) if route else "?"
            word, color = condition(npc.health, npc.max_health)
            table.add_row(
                join((npc.display_name, "bold yellow"), " ", Text(word, style=color)),
                Text(npc.location.name if npc.location else "?"), Text(moves),
                p.hostile(call.enemy), Text(f"{call.reward} {currency}", style="yellow"),
                Text(f"{max(0, call.expires - engine.turn)} turns"),
            )
        return Group(table, Text(""), p.faint(
            f"Get to them before they die or the call runs out. {self.glyphs.sos} marks them on the map and in the exits."))

    def notes(self, engine) -> RenderableType:
        p = self.palette
        notes = engine.stories.notes
        if not notes:
            return p.faint("Nothing read yet. The dead sometimes carry notes, and some of them say where things are hidden.")
        parts: list[RenderableType] = []
        for note in reversed(notes):
            parts.append(join((note.title, "bold"), "  ", p.faint(note.clock)))
            parts.append(Text(note.text, style="italic"))
            if note.stash is not None:
                zone = self.content.maps.get(note.stash.map_id)
                node = zone.get(note.stash.location_id) if zone else None
                where = f"{zone.name} › {node.name}" if node else "?"
                state = p.faint("dug up") if note.stash.found else p.warning(
                    f"{self.glyphs.cache} stash at {where}: 'scavenge' there to dig it up")
                parts.append(state)
            parts.append(Text(""))
        return Group(*parts)

    # --- stash and leftovers ---
    def stash(self, engine, location, width: int = 100) -> RenderableType:
        p = self.palette
        player = engine.player
        box = engine.stashes.at(location)
        cap = self.content.balance.world.stash_capacity
        weight = engine.stashes.weight(location)
        held = f"{weight:.1f}" + (f" / {cap:.0f} kg" if cap > 0 else " kg")
        head = join(("STASH", "bold"), "  ", (location.name, "bold cyan"), p.faint(f"   holds {held}"),
                    p.faint(f"   you carry {player.inventory.total_weight:.1f} / {player.inventory.capacity:.0f} kg"))
        left = Table(box=None, padding=(0, 1), header_style="dim")
        left.add_column("#", justify="right", style="dim")
        left.add_column("in the stash")
        left.add_column("kg", justify="right", style="dim")
        for index, batch in enumerate(group_items(box), start=1):
            first = batch[0]
            qty = sum(item.count for item in batch)
            label = first.name + (f" x{qty}" if qty > 1 else "")
            left.add_row(str(index), label, f"{sum(i.weight for i in batch):.1f}")
        right = self._carried_table(player, "you carry")
        if width >= 84:
            grid = Table.grid(padding=(0, 4))
            grid.add_row(left, right)
        else:
            grid = Group(left, Text(""), right)
        parts: list[RenderableType] = [head, Text(""), grid]
        others = engine.stashes.elsewhere(self.content, location)
        if others:
            parts += [Text(""), p.faint("ELSEWHERE  " + ", ".join(f"{where} ({count})" for where, count in others))]
        parts += [Text(""), p.faint(
            f"store <# or name> [n]{self.dot}store junk{self.dot}store all{self.dot}retrieve <#> [n]{self.dot}retrieve all")]
        return Group(*parts)

    def _carried_table(self, player, title: str) -> Table:
        p = self.palette
        table = Table(box=None, padding=(0, 1), header_style="dim")
        table.add_column("#", justify="right", style="dim")
        table.add_column(title)
        table.add_column("kg", justify="right", style="dim")
        junk = player.junk_ids
        for index, batch in enumerate(group_items(player.inventory), start=1):
            first = batch[0]
            qty = sum(item.count for item in batch)
            label = Text(first.name + (f" x{qty}" if qty > 1 else ""))
            if first.id in junk:
                label.append(" junk", style="dim red")
            table.add_row(str(index), label, f"{sum(i.weight for i in batch):.1f}")
        return table

    def leftovers(self, engine, entries) -> RenderableType:
        """What's still lying here after looting, numbered for 'take'."""
        p = self.palette
        player = engine.player
        currency = self.economy.currency_name
        head = join(("LEFT HERE", "bold"), p.faint(
            f"   you carry {player.inventory.total_weight:.1f} / {player.inventory.capacity:.0f} kg"))
        table = Table(box=None, padding=(0, 1), header_style="dim")
        table.add_column("#", justify="right", style="dim")
        table.add_column("item")
        table.add_column("on")
        table.add_column("kg", justify="right")
        table.add_column(currency, justify="right")
        for index, (source, item) in enumerate(entries, start=1):
            junk = item.id in player.junk_ids
            table.add_row(
                str(index), Text(item.label(), style="dim" if junk else ""), p.faint(source),
                f"{item.weight:.1f}", str(item.value),
            )
        hint = p.faint(f"take <#> [n]{self.dot}junk <item> marks what 'loot' should skip{self.dot}drop or 'sell junk' to make room")
        return Group(head, Text(""), table, Text(""), hint)

    def trade(self, trader: Npc, player: Player, width: int = 100, buy_price=None, sell_price=None) -> RenderableType:
        buy_price = buy_price or self.economy.buy_price
        p = self.palette
        currency = self.economy.currency_name
        head = join(
            (trader.display_name, "bold cyan"), "  ", p.faint("buying and selling"),
            p.faint(f"   their purse {trader.money} {currency}   yours "), (f"{player.money} {currency}", "bold yellow"),
        )
        stock = Table(box=None, padding=(0, 1), header_style="dim", title_justify="left")
        stock.add_column("#", justify="right", style="dim")
        stock.add_column("for sale")
        stock.add_column("price", justify="right")
        stock.add_column("qty", justify="right", style="dim")
        for index, batch in enumerate(group_items(trader.stock), start=1):
            first = batch[0]
            price = buy_price(first.definition.value)
            qty = sum(item.count for item in batch)
            style = "" if player.money >= price else "dim"
            stock.add_row(str(index), Text(first.name, style=style), Text(f"{price}", style=style), str(qty))

        mine = Table(box=None, padding=(0, 1), header_style="dim")
        mine.add_column("#", justify="right", style="dim")
        mine.add_column("you have")
        mine.add_column("offer", justify="right")
        mine.add_column("qty", justify="right", style="dim")
        junk = player.junk_ids
        for index, batch in enumerate(group_items(player.inventory), start=1):
            first = batch[0]
            price = sell_price(trader, first) if sell_price else self.economy.sell_price(first.definition.value)
            qty = sum(item.count for item in batch)
            style = "" if trader.money >= price and price > 0 else "dim"
            name = Text(first.name, style=style)
            if first.id in junk:
                name.append(" junk", style="dim red")
            offer = Text(f"{price}", style=style) if price > 0 else Text("won't buy", style="dim")
            mine.add_row(str(index), name, offer, str(qty))

        for table in (stock, mine):
            table.columns[1].no_wrap = True
            table.columns[1].overflow = "ellipsis"
        if width >= 84:
            grid = Table.grid(padding=(0, 4))
            grid.add_row(stock, mine)
        else:
            grid = Group(stock, Text(""), mine)
        hint = p.faint(f"buy <# or name> [qty]{self.dot}sell <# or name> [qty]{self.dot}sell junk{self.dot}leave")
        parts: list[RenderableType] = [head]
        profile = trader.template.trade
        rates = dict(profile.buys) if profile is not None else {}
        if rates:
            keen = [key for key, rate in rates.items() if rate > 1.0]
            cool = [key for key, rate in rates.items() if 0 < rate < 1.0]
            never = [key for key, rate in rates.items() if rate <= 0]
            notes = []
            if keen:
                notes.append(p.friendly("pays well for " + ", ".join(self._buy_label(k) for k in keen)))
            if cool:
                notes.append(p.faint("pays little for " + ", ".join(self._buy_label(k) for k in cool)))
            if never:
                notes.append(p.faint("won't touch " + ", ".join(self._buy_label(k) for k in never)))
            parts.append(join(*notes, sep=self.dot))
        return Group(*parts, Text(""), grid, Text(""), hint)

    def _buy_label(self, key: str) -> str:
        item = self.content.items.get(key)
        return item.name if item is not None else key

    def conversation(self, conversation) -> RenderableType:
        p = self.palette
        npc = conversation.npc
        lines: list[RenderableType] = [
            join((npc.display_name, "bold"), "  ", p.faction(npc.faction)),
            Text(""),
            Text(f"“{conversation.last_line}”" if self.unicode else f'"{conversation.last_line}"', style="italic"),
            Text(""),
        ]
        for index, option in enumerate(conversation.options, start=1):
            lines.append(join(p.info(f" {index} "), option.label()))
        if conversation.options:
            lines.append(join(p.faint(" 0 "), p.faint("Say nothing")))
        return Group(*lines)

    def job_board(self, giver: Npc, offers, active, engine) -> RenderableType:
        p = self.palette
        board = engine.jobs
        currency = self.economy.currency_name
        parts: list[RenderableType] = [join((giver.display_name, "bold"), "  ", p.faint("has work"))]
        parts.append(Text(""))
        if offers:
            table = Table.grid(padding=(0, 1))
            table.add_column(justify="right", style="cyan")
            table.add_column()
            for index, job in enumerate(offers, start=1):
                title = join(
                    (job.title, "bold yellow" if job.template.story else "bold"),
                    p.faint(f"  {job.reward} {currency}") if job.reward else None,
                    p.faint(f"  {job.template.time_limit} turns") if job.template.time_limit else None,
                )
                table.add_row(str(index), title)
                table.add_row("", Text(job.text, style="italic grey70"))
            parts.append(table)
            parts.append(Text(""))
            parts.append(p.faint("accept <#> to take a job"))
        else:
            parts.append(p.faint("Nothing on offer right now. Come back later."))
        if active:
            parts.append(Text(""))
            parts.append(p.faint("YOU OWE THEM"))
            for job in active:
                parts.append(join(" ", (job.title, "bold"), "  ", p.faint(board.objective(job, engine))))
        return Group(*parts)

    def journal(self, engine) -> RenderableType:
        p = self.palette
        board = engine.jobs
        player = engine.player
        parts: list[RenderableType] = []
        rank = self.content.balance.progression.rank_for(player.renown)
        head = join(("JOURNAL", "bold"), "   ", p.faint(f"renown {player.renown}"))
        if rank is not None:
            head = join(head, "  ", p.info(rank.name))
        parts += [head, Text("")]
        active = board.active()
        if not active:
            parts.append(p.faint("No jobs. Traders and camp leaders hand out work: try 'jobs' where they are."))
        tracked = board.tracked_job()
        guidance = board.guidance(engine)
        for index, job in enumerate(active, start=1):
            style = "bold yellow" if job.template.story else "bold"
            ready = p.friendly("  READY") if job.state == "ready" else None
            if job is tracked:
                ready = join(ready, (f"  {self.glyphs.objective} tracked", "yellow")) if ready else Text(
                    f"  {self.glyphs.objective} tracked", style="yellow")
            deadline = None
            if job.deadline:
                deadline = p.warning(f"  {max(0, job.deadline - engine.turn)} turns left")
            parts.append(join(p.info(f"{index} "), (job.title, style), ready, deadline))
            parts.append(join("   ", p.faint(board.objective(job, engine))))
            if job is tracked and guidance is not None:
                parts.append(join("   ", (board.guide_text(guidance, engine), "yellow")))
            parts.append(join("   ", p.faint(f"for {job.giver_name}")))
        done = len([job for job in board.jobs if job.state == "done"])
        if done:
            parts += [Text(""), p.faint(f"{done} job(s) completed.")]
        if active:
            parts += [Text(""), p.faint(
                f"{self.glyphs.objective} on the map and exits points the way to the tracked job. "
                "'track 2' follows another, 'track off' hides it.")]
        return Group(*parts)

    def ending(self, text: str, player: Player) -> RenderableType:
        from rich.align import Align

        emblem = [Align.center(Text(line, style="yellow")) for line in art.hazard(self.unicode)]
        return Group(
            *emblem,
            Text(""),
            Align.center(Text("THE END", style="bold yellow")),
            Text(""),
            Align.center(Text(text, style="italic")),
            Text(""),
            Align.center(Text(
                f"{player.turns_survived} turns{self.dot}{player.kills} kills{self.dot}renown {player.renown}",
                style="dim",
            )),
        )

    def help(self, commands, width: int = 100) -> RenderableType:
        p = self.palette
        groups: dict[str, list] = {}
        for command in commands:
            groups.setdefault(command.group, []).append(command)
        two_columns = width >= 90 and len(groups) > 1
        column_width = (width - 3) // 2 if two_columns else width
        blocks = []
        for name, members in groups.items():
            table = Table.grid(padding=(0, 1))
            table.add_column(style="bold cyan", no_wrap=True)
            table.add_column()
            for command in members:
                usage = Text(command.name, style="bold cyan")
                if len(command.names) > 1:
                    usage.append(" " + " ".join(n for n in command.names[1:]), style="cyan dim")
                if command.argument:
                    usage.append(" " + command.argument, style="cyan")
                table.add_row(usage, command.help)
            blocks.append((len(members) + 2, Group(p.faint(name.upper()), table, Text(""))))
        if two_columns:
            # Split in order where the taller column is shortest.
            sizes = [rows for rows, _ in blocks]
            cut = min(range(1, len(blocks)), key=lambda i: max(sum(sizes[:i]), sum(sizes[i:])))
            left = [block for _, block in blocks[:cut]]
            right = [block for _, block in blocks[cut:]]
            grid = Table.grid(padding=(0, 3))
            grid.add_column(width=column_width)
            grid.add_column(width=column_width)
            grid.add_row(Group(*left), Group(*right))
            body: RenderableType = grid
        else:
            body = Group(*(block for _, block in blocks))
        tips = p.faint(
            "Start with: 'i' inventory, 'equip' / 'wear' gear, 'use' items, 'jobs' and "
            "'journal' for work, 'map'. Numbers work everywhere: 'go 2', 'fire 1', 'buy 3 10'. "
            "Tab completes. Long screens: press Enter for the next page. "
            "'help gear' shows one group, 'help wear' explains a command."
        )
        if len(groups) == 1:
            return Group(body, tips)
        index = Table.grid(padding=(0, 2))
        index.add_column(style="grey62", no_wrap=True)
        index.add_column()
        for name, members in groups.items():
            names = Text()
            for i, command in enumerate(members):
                if i:
                    names.append(" · ", style="grey50")
                names.append(command.name, style="bold cyan")
                short = [n for n in command.names[1:] if len(n) <= 2]
                if short:
                    names.append(f" ({short[0]})", style="cyan dim")
            index.add_row(name.upper(), names)
        return Group(p.faint("ALL COMMANDS"), index, Text(""), tips, Text(""), body)

    def help_command(self, command) -> RenderableType:
        p = self.palette
        title = Text(command.usage, style="bold cyan")
        parts: list[RenderableType] = [title, Text(command.help)]
        if len(command.names) > 1:
            parts.append(p.faint("also: " + ", ".join(command.names[1:])))
        if command.details:
            parts += [Text(""), Text(command.details)]
        parts += [Text(""), p.faint(f"group: {command.group}  ·  'help {command.group}' for the rest")]
        return Group(*parts)

    # --- full screens ---
    def title(self, title: str, subtitle: str, width: int) -> RenderableType:
        from rich.align import Align

        rows = [Text(line, style="bold yellow") for line in art.fit_banner(title, width - 4, self.unicode)]
        emblem = [Text(line, style="yellow") for line in art.hazard(self.unicode)]
        return Group(
            *[Align.center(line) for line in emblem],
            Text(""),
            *[Align.center(line) for line in rows],
            Text(""),
            Align.center(Text(subtitle, style="italic grey70")),
        )

    def death(self, player: Player, engine, cause: str) -> RenderableType:
        from rich.align import Align

        skull = [Align.center(Text(line, style="red")) for line in art.skull(self.unicode)]
        return Group(
            *skull,
            Text(""),
            Align.center(Text("YOU DIED", style="bold red")),
            Align.center(Text(cause, style="italic grey70")),
            Text(""),
            Align.center(Text(
                f"Survived {player.turns_survived} turns{self.dot}{player.kills} kills{self.dot}"
                f"{len(player.visited)} places seen{self.dot}{player.money} {self.economy.currency_name}",
                style="dim",
            )),
        )


def _short(text: str, limit: int) -> str:
    """Cut a name to fit, with an ellipsis."""
    return text if len(text) <= limit else text[: limit - 1] + "…"
