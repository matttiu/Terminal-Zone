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
            if marker is not None:
                tags = join(tags, marker, sep="  ") if tags else marker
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
                f"{i}. {corpse.name} ({len(corpse.items)})" for i, corpse in enumerate(location.corpses, 1)
            )
            parts.append(join(p.warning("BODIES  "), names))
        if location.ground_items:
            names = ", ".join(item.label() for item in location.ground_items)
            parts.append(join(p.faint("GROUND  "), names))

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
        load_style = "red" if load > 0.9 else "yellow" if load > 0.7 else "white"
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

        def markers(location: Location) -> str:
            marks = ""
            if location is target:
                marks += g.objective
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
        return known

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
            table.add_row(
                str(index), Text(item.label(), style="bold" if flag.plain else ""), flag,
                self.item_stats(item), f"{item.weight:.1f}", str(item.value),
            )
        header = join(
            ("INVENTORY", "bold"), "   ",
            p.faint(f"{player.inventory.total_weight:.1f} / {player.inventory.capacity:.0f} kg"),
        )
        hint = p.faint("use / equip / wear / drop / examine <# or name>")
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

    def trade(self, trader: Npc, player: Player, width: int = 100, buy_price=None) -> RenderableType:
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
        for index, batch in enumerate(group_items(player.inventory), start=1):
            first = batch[0]
            price = self.economy.sell_price(first.definition.value)
            qty = sum(item.count for item in batch)
            style = "" if trader.money >= price else "dim"
            mine.add_row(str(index), Text(first.name, style=style), Text(f"{price}", style=style), str(qty))

        for table in (stock, mine):
            table.columns[1].no_wrap = True
            table.columns[1].overflow = "ellipsis"
        if width >= 84:
            grid = Table.grid(padding=(0, 4))
            grid.add_row(stock, mine)
        else:
            grid = Group(stock, Text(""), mine)
        hint = p.faint(f"buy <# or name> [qty]{self.dot}sell <# or name> [qty]{self.dot}leave")
        return Group(head, Text(""), grid, Text(""), hint)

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
