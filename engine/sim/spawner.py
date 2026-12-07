"""Turning templates into living NPCs.

The spawner is the only place that reads a template's loadout and trade profile,
so every NPC — a map's named trader, a quota migrant, a reinforcement — is built
exactly the same way from exactly the same data.
"""
from __future__ import annotations

from typing import Callable

from ..content.registry import Content
from ..model.world import Location, ZoneMap
from ..rng import Rng
from .actors import Npc


class Spawner:
    """Creates NPCs from content templates and settles them into a map."""

    # How many times to re-roll a generated name that is already walking around.
    NAME_RETRIES = 12

    def __init__(self, content: Content, rng: Rng) -> None:
        self.content = content
        self.rng = rng
        # Set by the engine: whether a living NPC already answers to a name.
        # Two "Viktor 'Rook'"s on one node made 'fire rook' a coin toss.
        self.name_taken: Callable[[str], bool] | None = None

    def __getstate__(self) -> dict:
        state = dict(self.__dict__)
        state["name_taken"] = None  # A closure over the engine; rebuilt on load.
        return state

    def _fresh_name(self, template) -> str:
        name = self.content.generate_name(template, self.rng)
        if template.name or self.name_taken is None:
            return name
        for _ in range(self.NAME_RETRIES):
            if not self.name_taken(name):
                return name
            name = self.content.generate_name(template, self.rng)
        return name

    def create(self, template_id: str, location: Location, zone: ZoneMap) -> Npc:
        """Build one NPC of ``template_id`` standing at ``location``."""
        template = self.content.template(template_id)
        role = self.content.role(template.role)
        npc = Npc(
            template=template,
            role=role,
            name=self._fresh_name(template),
            location=location,
            content=self.content,
        )

        for item in self.content.roll_loadout(template.loadout, self.rng):
            npc.inventory.add(item)
        npc.equip_best_weapon()
        npc.wear_best_armor()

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

    def ship_out_surplus(self, npc: Npc) -> None:
        """Send bought-in goods away until the shelf has room for a delivery.

        What the trader sells by trade goes last; among the rest, the oldest
        purchases go first.
        """
        profile = npc.template.trade
        if profile is None:
            return
        own = {entry.item for entry in profile.stock}
        room = max(0, profile.max_stock - len(own))
        bought = [item for item in npc.stock if item.id not in own]
        for item in bought[: max(0, len(bought) - room)]:
            npc.stock.remove(item)

    def restock(self, npc: Npc, turn: int) -> bool:
        """Top a trader back up when its restock timer runs out."""
        profile = npc.template.trade
        if profile is None:
            return False
        npc.restock_timer -= 1
        if npc.restock_timer > 0:
            return False
        npc.restock_timer = profile.restock_turns
        # A convoy came in: fresh goods, and the cash to buy with again. It
        # also takes away what the trader bought and couldn't move, so the
        # shelves never silt up with salvage and there is always room to buy.
        npc.money = max(npc.money, profile.purse)
        self.ship_out_surplus(npc)
        for item in self.content.roll_loadout(profile.stock, self.rng):
            if len(npc.stock) >= profile.max_stock:
                break
            for existing in npc.stock:
                if existing.merge(item):
                    break
            else:
                npc.stock.append(item)
        return True
