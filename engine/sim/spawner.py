"""Turning templates into living NPCs.

The spawner is the only place that reads a template's loadout and trade profile,
so every NPC — a map's named trader, a quota migrant, a reinforcement — is built
exactly the same way from exactly the same data.
"""
from __future__ import annotations

from ..content.registry import Content
from ..model.world import Location, ZoneMap
from ..rng import Rng
from .actors import Npc


class Spawner:
    """Creates NPCs from content templates and settles them into a map."""

    def __init__(self, content: Content, rng: Rng) -> None:
        self.content = content
        self.rng = rng

    def create(self, template_id: str, location: Location, zone: ZoneMap) -> Npc:
        """Build one NPC of ``template_id`` standing at ``location``."""
        template = self.content.template(template_id)
        role = self.content.role(template.role)
        npc = Npc(
            template=template,
            role=role,
            name=self.content.generate_name(template, self.rng),
            location=location,
            content=self.content,
        )

        for item in self.content.roll_loadout(template.loadout, self.rng):
            npc.inventory.add(item)
        npc.equip_best_weapon()

        if template.trade is not None:
            npc.stock = self.content.roll_loadout(template.trade.stock, self.rng)
            npc.money = max(npc.money, template.trade.purse)

        npc.home_id = self._pick_home(npc, location, zone)
        return npc

    def _pick_home(self, npc: Npc, location: Location, zone: ZoneMap) -> str:
        """Anchor an NPC to the nearest node its faction owns.

        Falls back to where it spawned, so an NPC of a landless faction still has
        a tether and does not wander the map forever.
        """
        if location.owner == npc.faction:
            return location.id
        owned = zone.owned_by(npc.faction)
        if not owned:
            return location.id
        nearest = zone.nearest(location.id, owned)
        return nearest.id if nearest else location.id

    def restock(self, npc: Npc, turn: int) -> bool:
        """Top a trader back up when its restock timer runs out."""
        profile = npc.template.trade
        if profile is None:
            return False
        npc.restock_timer -= 1
        if npc.restock_timer > 0:
            return False
        npc.restock_timer = profile.restock_turns
        # A convoy came in: fresh goods, and the cash to buy with again.
        npc.money = max(npc.money, profile.purse)
        for item in self.content.roll_loadout(profile.stock, self.rng):
            if len(npc.stock) >= profile.max_stock:
                break
            for existing in npc.stock:
                if existing.merge(item):
                    break
            else:
                npc.stock.append(item)
        return True
