"""Terminal rendering.

Colours are named in content (``"green"``, ``"red"``) and resolved here, so a
pack can recolour a faction without knowing colorama exists — and the game still
runs, uncoloured, if colorama is not installed.
"""
from __future__ import annotations

from typing import Iterable

from ..content.registry import Content
from ..model.world import Location, ZoneMap
from ..sim.actors import Npc, Player

try:
    from colorama import Fore, Style, init as _colorama_init

    _colorama_init(autoreset=True)
    COLOR_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the user's environment
    COLOR_AVAILABLE = False

    class _Blank:
        def __getattr__(self, _name: str) -> str:
            return ""

    Fore = _Blank()
    Style = _Blank()


class Palette:
    """Resolves content colour names to terminal codes."""

    def __init__(self, content: Content) -> None:
        self._colors = {
            "black": Fore.BLACK,
            "red": Fore.RED,
            "green": Fore.GREEN,
            "yellow": Fore.YELLOW,
            "blue": Fore.BLUE,
            "magenta": Fore.MAGENTA,
            "cyan": Fore.CYAN,
            "white": Fore.WHITE,
        }
        self._ui = content.balance.ui
        self.reset = Style.RESET_ALL
        self.dim = Style.DIM
        self.bright = Style.BRIGHT

    def code(self, name: str | None) -> str:
        return self._colors.get((name or "white").lower(), Fore.WHITE)

    def paint(self, text: str, color: str | None) -> str:
        return f"{self.code(color)}{text}{self.reset}"

    def role(self, role: str, text: str) -> str:
        """Paint using one of the semantic UI colours from ``balance.json``."""
        return self.paint(text, self._ui.color(role))

    def hostile(self, text: str) -> str:
        return self.role("hostile", text)

    def friendly(self, text: str) -> str:
        return self.role("friendly", text)

    def warning(self, text: str) -> str:
        return self.role("warning", text)

    def info(self, text: str) -> str:
        return self.role("info", text)

    def faint(self, text: str) -> str:
        return f"{self.dim}{text}{self.reset}"


class Renderer:
    """Draws every screen the game shows."""

    def __init__(self, content: Content, palette: Palette) -> None:
        self.content = content
        self.palette = palette
        self.economy = content.balance.economy

    # --- small pieces ---
    def location_label(self, location: Location, player: Player) -> str:
        """A node's name, tagged with who holds it and whether it is dangerous."""
        palette = self.palette
        factions = self.content.factions
        parts = [location.name]

        if location.radiation > 0:
            parts.append(palette.hostile("[RADS]"))
        if location.owner:
            faction = factions.get(location.owner)
            label = faction.territory_label or factions.name_of(location.owner).upper()
            parts.append(palette.paint(f"[{label}]", factions.color_of(location.owner)))
            if factions.is_hostile_to_player(location.owner, player.faction):
                parts.append(palette.hostile("[HOSTILE]"))
            elif location.restricted and not player.has_passage(location):
                parts.append(palette.warning("[RESTRICTED]"))
        elif location.shelter:
            parts.append(palette.friendly("[SHELTER]"))

        if location.is_gateway:
            parts.append(palette.info("[BORDER]"))
        return " ".join(parts)

    def npc_line(self, npc: Npc, player: Player, hostile: bool) -> str:
        factions = self.content.factions
        marker = self.palette.hostile("!") if hostile else " "
        faction_name = factions.name_of(npc.faction)
        tag = self.palette.paint(f"[{faction_name}]", factions.color_of(npc.faction))
        # Bare name here: display_name already folds in the type, and printing
        # both gave "Pavel (camp guard) [Loner] (camp guard, HP 110)".
        detail = f"{npc.template.display_type}, " if npc.template.display_type else ""
        trade = self.palette.info(" (trader)") if npc.is_trader else ""
        return f" {marker} {npc.name} {tag} {self.palette.faint(f'({detail}HP {npc.health})')}{trade}"

    # --- screens ---
    def hud(self, player: Player, engine) -> list[str]:
        """The status bar shown after every world-advancing action."""
        palette = self.palette
        location = player.location
        health = self._health_text(player)
        weapon = player.ensure_weapon()
        if weapon is not None:
            ammo_id = weapon.definition.weapon.ammo
            spare = player.inventory.count_of(ammo_id) if ammo_id else 0
            gun = f"{weapon.name} {weapon.loaded}/{weapon.definition.weapon.magazine} (+{spare})"
        else:
            gun = "unarmed"

        lines = [
            palette.faint("-" * 60),
            f"{palette.info(location.name)}  {palette.faint(f'turn {engine.turn}')}",
            f"  {location.description}",
            f"  HP {health}  |  Rads {self._rads_text(player)}  |  {gun}  "
            f"|  {player.money} {self.economy.currency_name}  "
            f"|  Load {player.inventory.total_weight:.1f}/{player.inventory.capacity:.0f}",
        ]

        hazards = []
        if location.radiation > 0:
            hazards.append(palette.hostile(f"radiation {location.radiation:.1f}"))
        if location.anomaly_risk > 0:
            hazards.append(palette.warning(f"anomaly risk {location.anomaly_risk:.0%}"))
        if not location.has_resources:
            hazards.append(palette.faint("picked clean"))
        if hazards:
            lines.append("  " + "  ".join(hazards))
        return lines

    def look(self, player: Player, engine) -> list[str]:
        """The full description of where the player is standing."""
        palette = self.palette
        location = player.location
        lines = [self.location_label(location, player), f"  {location.description}"]

        exits = []
        for neighbor in location.neighbor_list():
            exits.append(self.location_label(neighbor, player))
        if location.is_gateway:
            destination = self.content.resolve_transition(location)
            if destination is not None:
                exits.append(
                    palette.info(f"{self.content.zone(destination.map_id).name} (across the border)")
                )
        lines.append("  Exits: " + (", ".join(exits) if exits else palette.faint("none")))

        present = engine.npcs_at(location)
        if present:
            lines.append("  Present:")
            for npc in present:
                lines.append("  " + self.npc_line(npc, player, engine.is_hostile_to_player(npc)))
        else:
            lines.append("  " + palette.faint("Nobody here."))

        if location.corpses:
            names = ", ".join(corpse.label for corpse in location.corpses)
            lines.append("  " + palette.warning(f"Corpses: {names}"))
        if location.ground_items:
            names = ", ".join(item.label() for item in location.ground_items)
            lines.append("  " + palette.faint(f"On the ground: {names}"))
        return lines

    def local_map(self, zone: ZoneMap, player: Player) -> list[str]:
        """Nearby nodes grouped by how many moves away they are."""
        palette = self.palette
        radius = max(1, self.content.balance.ui.map_radius)
        depths = zone.distances_from(player.location_id, radius)

        lines = [palette.info(f"{zone.name} - {zone.description}")]
        headings = {0: "HERE", 1: "ADJACENT"}
        for depth in range(radius + 1):
            names = [
                self.location_label(zone.locations[node_id], player)
                for node_id, distance in sorted(depths.items())
                if distance == depth
            ]
            if not names:
                continue
            heading = headings.get(depth, f"{depth} MOVES")
            lines.append(f"  {palette.faint(heading + ':')} " + ", ".join(names))

        unreached = [
            location.name for location in zone
            if location.id not in depths
        ]
        if unreached:
            lines.append(f"  {palette.faint('FURTHER OUT:')} " + ", ".join(sorted(unreached)))
        return lines

    def status(self, player: Player, engine) -> list[str]:
        palette = self.palette
        factions = self.content.factions
        lines = [
            f"{player.name} - {factions.name_of(player.faction)}",
            f"  HP {self._health_text(player)} / {player.max_health}"
            f"   Rads {self._rads_text(player)}"
            f"   {player.money} {self.economy.currency_name}",
            f"  Carrying {player.inventory.total_weight:.1f} of "
            f"{player.inventory.capacity:.0f} kg"
            f"   Kills {player.kills}   Turns survived {player.turns_survived}",
        ]

        # Your own faction is listed only once you have given them a reason to
        # notice you — shooting your own people is exactly what a player needs
        # told, and skipping it entirely hid the most important standing there is.
        standings = []
        for faction in factions.all():
            stance = factions.stance_toward_player(faction.id, player.faction)
            own = faction.id == player.faction
            if stance <= factions.hostile_threshold:
                label = f"{faction.name}: hostile" + (" (your own)" if own else "")
                standings.append(palette.hostile(label))
            elif own:
                continue
            elif stance > 0:
                standings.append(palette.friendly(f"{faction.name}: friendly"))
        if standings:
            lines.append("  Standing: " + ", ".join(standings))
        return lines

    def inventory(self, player: Player) -> list[str]:
        palette = self.palette
        if not len(player.inventory):
            return [palette.faint("You are carrying nothing.")]
        held = player.equipped_weapon
        lines = [
            f"Carrying {player.inventory.total_weight:.1f} / "
            f"{player.inventory.capacity:.0f} kg"
        ]
        for item in player.inventory:
            marker = palette.info(" (held)") if item is held else ""
            note = palette.faint(f"  {item.definition.description}") if item.definition.description else ""
            lines.append(f"  {item.label()}{marker}{note}")
        return lines

    def pda(self, events: Iterable, player: Player) -> list[str]:
        from ..sim import pda as pda_module

        palette = self.palette
        colors = {
            pda_module.COMBAT: palette.hostile,
            pda_module.DEATH: palette.hostile,
            pda_module.WORLD: palette.warning,
            pda_module.TRADE: palette.info,
            pda_module.SPAWN: palette.faint,
            pda_module.MOVEMENT: palette.faint,
        }
        rendered = [colors.get(event.category, str)(event.render()) for event in events]
        return rendered or [palette.faint("PDA: static. No signals on this frequency.")]

    def trade_stock(self, trader: Npc, player: Player) -> list[str]:
        palette = self.palette
        currency = self.economy.currency_name
        lines = [
            f"{trader.display_name} - {palette.faint('buying and selling')}"
            f"   {palette.faint(f'purse: {trader.money} {currency}')}"
        ]
        if trader.stock:
            lines.append("  For sale:")
            for text, price in self._offer_lines(trader.stock, self.economy.buy_price):
                affordable = str if player.money >= price else palette.faint
                lines.append(affordable(f"    {text}"))
        else:
            lines.append(palette.faint("  Nothing in stock right now."))

        if len(player.inventory):
            lines.append("  They will buy:")
            for text, price in self._offer_lines(list(player.inventory), self.economy.sell_price):
                affordable = str if trader.money >= price else palette.faint
                lines.append(affordable(f"    {text}"))
        return lines

    def _offer_lines(self, items, price_of) -> list[tuple[str, int]]:
        """Collapse identical items into one priced line.

        Five looted pistols used to print five near-identical rows, which made a
        trader's board unreadable and 'buy makarov' ambiguous.
        """
        currency = self.economy.currency_name
        groups: dict[str, list] = {}
        order: list[str] = []
        for item in items:
            if item.id not in groups:
                order.append(item.id)
                groups[item.id] = []
            groups[item.id].append(item)

        out: list[tuple[str, int]] = []
        for item_id in order:
            batch = groups[item_id]
            first = batch[0]
            price = price_of(first.definition.value)
            if first.definition.stackable:
                total = sum(item.count for item in batch)
                out.append((f"{first.name} - {price} {currency} each ({total} available)", price))
            elif len(batch) == 1:
                out.append((f"{first.label()} - {price} {currency}", price))
            else:
                out.append((f"{first.name} x{len(batch)} - {price} {currency} each", price))
        return out

    # --- helpers ---
    def _health_text(self, player: Player) -> str:
        ratio = player.health / max(1, player.max_health)
        text = str(player.health)
        if ratio < 0.3:
            return self.palette.hostile(text)
        if ratio < 0.6:
            return self.palette.warning(text)
        return self.palette.friendly(text)

    def _rads_text(self, player: Player) -> str:
        threshold = self.content.balance.survival.rad_sickness_threshold
        text = f"{player.rads:.1f}"
        if player.rads >= threshold:
            return self.palette.hostile(text + " SICK")
        if player.rads >= threshold * 0.5:
            return self.palette.warning(text)
        return text
