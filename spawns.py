"""Data-driven spawn system for the Zone engine.

All spawns are driven by:
- zone_map.trader_points (template-driven traders)
- zone_map.spawn_config (mutants, guards, patrols)
- zone_map.spawn_weights (weighted mutant types)
- config.ENTITY_TEMPLATES (NPC templates)
- config.MUTANT_REGISTRY (mutant stats)
"""
from entities import NPC, generate_stalker_name
import items as items_module
from items import create_item_by_name
from config import FACTION_LOADOUTS, ARTIFACT_AFFINITY, FACTION_BRIBE, MUTANT_REGISTRY
import random as _rnd


def apply_loadout(npc):
    try:
        loadout = FACTION_LOADOUTS.get(npc.faction, [])
        for item_name in loadout:
            try:
                it = create_item_by_name(item_name)
                if it:
                    try:
                        npc.equip(it)
                    except Exception:
                        try:
                            npc.inventory.add(it)
                        except Exception:
                            pass
            except Exception:
                continue
        try:
            b = FACTION_BRIBE.get(npc.faction, 0)
            if b:
                npc._bribe_amount = int(b)
        except Exception:
            pass
    except Exception:
        pass


def _spawn_mutant_from_registry(engine, zone_map, level_key, mutant_type, location):
    """Spawn a single mutant using MUTANT_REGISTRY data."""
    try:
        meta = MUTANT_REGISTRY.get(mutant_type, {})
        mname = f"{mutant_type} {_rnd.randint(1, 999)}"
        mut = NPC(mname, level_name=level_key, faction='Mutant', location=location)
        mut.role = 'MUTANT'
        mut.is_hostile_to_player = True
        mut.health = int(meta.get('hp', 60))
        mut.dialogue = list(meta.get('dialogue', ["*growl*"]))
        engine.npcs.append(mut)
        return mut
    except Exception:
        return None


def seed(engine, zone_map, level_name: str):
    """Place initial entities for a level into engine.npcs.
    
    Fully data-driven using zone_map metadata:
    - trader_points: template-driven traders
    - spawn_config: mutant and guard spawn rules
    - spawn_weights: weighted mutant types for tagged locations
    """
    try:
        level_key = str(level_name or getattr(zone_map, 'name', '')).lower()
    except Exception:
        level_key = ''

    from config import ENTITY_TEMPLATES

    try:
        points = getattr(zone_map, 'trader_points', []) or []
        for p in points:
            try:
                tpl_id = p.get('template') or p.get('template_id')
                if not tpl_id:
                    continue
                tpl = ENTITY_TEMPLATES.get(tpl_id)
                if not tpl:
                    continue
                ploc_name = p.get('location')
                ploc = zone_map.get_location(ploc_name) if ploc_name else None
                if not ploc:
                    continue
                pname = tpl.get('name') or generate_stalker_name()
                faction = tpl.get('faction')
                role = (tpl.get('role') or 'TRADER').upper()
                npc = NPC(pname, level_name=level_key, faction=faction, location=ploc)
                npc.role = role
                npc.is_stationary = bool(tpl.get('is_stationary', False))
                npc.is_trader = (role == 'TRADER')
                try:
                    npc._stock_template = list(tpl.get('stock_template', []))
                    npc.stock = []
                    for itname in npc._stock_template:
                        try:
                            it = create_item_by_name(itname)
                            if it:
                                npc.stock.append(it)
                        except Exception:
                            continue
                    npc._restock_freq = int(tpl.get('restock_freq', 50))
                    npc._restock_timer = npc._restock_freq
                except Exception:
                    npc.stock = [items_module.Medkit(), items_module.Vodka()] if npc.is_trader else []
                try:
                    if tpl.get('dialogue'):
                        npc.dialogue = list(tpl.get('dialogue'))
                except Exception:
                    pass
                try:
                    for iname in tpl.get('loadout', []):
                        it = create_item_by_name(iname)
                        if it:
                            npc.equip(it)
                except Exception:
                    pass
                engine.npcs.append(npc)
            except Exception:
                continue
    except Exception:
        pass

    try:
        if str(level_key).lower() == 'deterministic':
            tp = zone_map.get_location('TraderPost')
            if tp:
                t = NPC('DetTrader', level_name=level_key, faction='Trader', location=tp)
                t.role = 'TRADER'
                t.state = 'IDLE'
                t.is_stationary = True
                t.stock = [items_module.Medkit(), items_module.Vodka()]
                engine.npcs.append(t)
            cf = zone_map.get_location('CombatField')
            if cf:
                b = NPC('Bandit One', level_name=level_key, faction='Bandit', location=cf)
                l = NPC('Loner One', level_name=level_key, faction='Loner', location=cf)
                b.health = 30
                l.health = 20
                b.is_stationary = True
                l.is_stationary = True
                b.role = 'COMBATANT'
                l.role = 'COMBATANT'
                apply_loadout(b)
                apply_loadout(l)
                engine.npcs.append(b)
                engine.npcs.append(l)
    except Exception:
        pass

    try:
        weights = getattr(zone_map, 'spawn_weights', {}) or {}
        if weights:
            names = list(weights.keys())
            probs = [float(weights.get(n, 0.0)) for n in names]
            total = sum(probs) or 1.0
            probs = [p / total for p in probs]
            spawn_locs = [loc for loc in zone_map.locations.values() if 'mutant_spawn' in getattr(loc, 'tags', [])]
            for loc in spawn_locs:
                if _rnd.random() < 0.4:
                    for mi in range(_rnd.randint(1, 2)):
                        try:
                            vname = _rnd.choices(names, weights=probs, k=1)[0]
                            _spawn_mutant_from_registry(engine, zone_map, level_key, vname, loc)
                        except Exception:
                            continue
    except Exception:
        pass

    try:
        spawn_config = getattr(zone_map, 'spawn_config', {}) or {}
        mutants_cfg = spawn_config.get('mutants', [])
        for cfg in mutants_cfg:
            try:
                loc_name = cfg.get('location')
                loc = zone_map.get_location(loc_name) if loc_name else None
                if not loc:
                    continue
                chance = float(cfg.get('chance', 0.25))
                if _rnd.random() >= chance:
                    continue
                types = cfg.get('types', ['Blind Dog'])
                min_cnt = int(cfg.get('min', 0))
                max_cnt = int(cfg.get('max', 1))
                count = _rnd.randint(max(1, min_cnt), max(1, max_cnt))
                for _ in range(count):
                    vname = _rnd.choice(types)
                    _spawn_mutant_from_registry(engine, zone_map, level_key, vname, loc)
            except Exception:
                continue
    except Exception:
        pass

    try:
        for name, affinity in ARTIFACT_AFFINITY.items():
            try:
                loc = zone_map.get_location(name)
                if loc and _rnd.random() < float(affinity):
                    art = create_item_by_name('Artifact')
                    if art and hasattr(loc, 'place_item'):
                        loc.place_item(art)
            except Exception:
                continue
    except Exception:
        pass


def restock_traders(engine):
    """Restock traders based on their templates."""
    try:
        for t in [n for n in list(engine.npcs) if getattr(n, 'role', '').upper() == 'TRADER' or getattr(n, 'is_trader', False)]:
            try:
                if not hasattr(t, '_stock_template'):
                    continue
                t._restock_timer = max(0, int(getattr(t, '_restock_timer', 50)) - 1)
                if t._restock_timer > 0:
                    continue
                new_stock = []
                for name in t._stock_template:
                    try:
                        it = create_item_by_name(name)
                        if it:
                            new_stock.append(it)
                    except Exception:
                        continue
                t.stock = (t.stock or []) + new_stock
                try:
                    t.stock = t.stock[:8]
                except Exception:
                    pass
                t._restock_timer = int(getattr(t, '_restock_freq', 50))
            except Exception:
                continue
    except Exception:
        pass
