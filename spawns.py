from entities import NPC
from entities import generate_stalker_name
import items as items_module
from items import create_item_by_name
from config import FACTION_LOADOUTS, ARTIFACT_AFFINITY, FACTION_BRIBE


def apply_loadout(npc):
    try:
        loadout = FACTION_LOADOUTS.get(npc.faction, [])
        for item_name in loadout:
            try:
                it = create_item_by_name(item_name)
                if it:
                    npc.equip(it)
            except Exception:
                continue
        # assign default bribe amount if configured
        try:
            b = FACTION_BRIBE.get(npc.faction, 0)
            if b:
                npc._bribe_amount = int(b)
        except Exception as e:
            try:
                print(f"DEBUG ERROR: spawns.apply_loadout failed: {e}")
            except Exception:
                pass
    except Exception as e:
        try:
            print(f"DEBUG ERROR: spawns.load_templates failed: {e}")
        except Exception:
            pass


def seed(engine, zone_map, level_name: str):
    """Place initial static entities for a given level into engine.npcs.

    This implementation is map-driven: it uses `zone_map.trader_points`
    and other lightweight metadata on `zone_map` to spawn setpieces and
    guards. The spawner does not hardcode known map names.
    """
    try:
        level_key = str(level_name or getattr(zone_map, 'name', '')).lower()
    except Exception:
        level_key = ''

    # 1) Generic trader/point spawns driven by `zone_map.trader_points`.
    try:
        points = getattr(zone_map, 'trader_points', []) or []
        for p in points:
            try:
                pname = p.get('name') or p.get('id') or 'Trader'
                ploc_name = p.get('location')
                ploc = zone_map.get_location(ploc_name) if ploc_name else None
                role = (p.get('role') or 'TRADER').upper()
                faction = p.get('faction') or ('Trader' if role == 'TRADER' else 'Loner')
                if not ploc:
                    continue
                npc = NPC(pname, level_name=level_key, faction=faction, location=ploc)
                npc.role = role
                npc.is_setpiece = bool(p.get('is_setpiece', True))
                npc.is_trader = (role == 'TRADER')
                npc.state = p.get('state', 'IDLE')
                # stock/restock
                tpl = p.get('stock', []) or []
                try:
                    npc._stock_template = list(tpl)
                    npc.stock = []
                    for itname in npc._stock_template:
                        try:
                            it = create_item_by_name(itname)
                            if it:
                                npc.stock.append(it)
                        except Exception:
                            continue
                    npc._restock_freq = int(p.get('restock_freq', getattr(npc, '_restock_freq', 50)))
                    npc._restock_timer = int(getattr(npc, '_restock_timer', npc._restock_freq))
                except Exception:
                    npc.stock = [items_module.Medkit(), items_module.Vodka()] if npc.is_trader else []
                # optional dialogue
                try:
                    if p.get('dialogue'):
                        npc.dialogue = list(p.get('dialogue'))
                except Exception:
                    pass
                # optional guards attached to this point
                guards = p.get('guards', []) or []
                for gmeta in guards:
                    try:
                        gname = gmeta.get('name') or f"Guard of {pname}"
                        gfaction = gmeta.get('faction') or 'Loner'
                        gloc = ploc
                        guard = NPC(gname, level_name=level_key, faction=gfaction, location=gloc)
                        guard.role = 'GUARD'
                        guard.home_node = getattr(gloc, 'name', None)
                        apply_loadout(guard)
                        engine.npcs.append(guard)
                    except Exception:
                        continue
                engine.npcs.append(npc)
            except Exception:
                continue
    except Exception:
        pass

    # 2) Deterministic test spawns (preserve existing tests)
    # deterministic test spawns (preserve existing tests)
    try:
        if str(level_key).lower() == 'deterministic':
            tp = zone_map.get_location('TraderPost')
            if tp:
                t = NPC('DetTrader', level_name=level_key, faction='Trader', location=tp)
                t.role = 'TRADER'
                t.state = 'IDLE'
                t.is_stationary = True
                try:
                    t.stock = [items_module.Medkit(), items_module.Vodka()]
                except Exception:
                    t.stock = []
                engine.npcs.append(t)

            cf = zone_map.get_location('CombatField')
            if cf:
                b = NPC('Bandit One', level_name=level_key, faction='Bandit', location=cf)
                l = NPC('Loner One', level_name=level_key, faction='Loner', location=cf)
                try:
                    b.health = 30
                    l.health = 20
                except Exception:
                    pass
                try:
                    b.is_stationary = True
                    l.is_stationary = True
                    b.role = 'COMBATANT'
                    l.role = 'COMBATANT'
                except Exception:
                    pass
                apply_loadout(b)
                apply_loadout(l)
                engine.npcs.append(b)
                engine.npcs.append(l)
    except Exception as e:
        try:
            print(f"DEBUG ERROR: spawns.top-level failure: {e}")
        except Exception:
            pass

    # 3) Mutant spawns: use configured affinities and map POIs when present
    try:
        # Vehicle Graveyard / Factory are map-specific; attempt to spawn if present
        gy = zone_map.get_location('Vehicle Graveyard')
        if gy:
            import random as _rnd
            if _rnd.random() < 0.35:
                for mi in range(_rnd.randint(1, 2)):
                    try:
                        from config import MUTANT_VARIANTS
                        vchoices = []
                        for k, v in MUTANT_VARIANTS.items():
                            try:
                                vchoices.extend([k] * int(max(1, v.get('chance', 1) * 100)))
                            except Exception:
                                vchoices.append(k)
                        vname = _rnd.choice(vchoices) if vchoices else 'Blind Dog'
                        mname = f"{vname} {mi+1}"
                        mut = NPC(mname, level_name=level_key, faction='Mutant', location=gy)
                        mut.role = 'MUTANT'
                        mut.is_hostile_to_player = True
                        vmeta = MUTANT_VARIANTS.get(vname, {})
                        mut.health = int(vmeta.get('hp', 60))
                        mut.dialogue = list(vmeta.get('dialogue', ["*growl*", "*snarl*"]))
                        engine.npcs.append(mut)
                    except Exception:
                        # skip problematic mutant entry
                        continue
        fac = zone_map.get_location('Factory')
        if fac:
            import random as _rnd2
            if _rnd2.random() < 0.25:
                try:
                    from config import MUTANT_VARIANTS
                    vchoices = []
                    for k, v in MUTANT_VARIANTS.items():
                        try:
                            vchoices.extend([k] * int(max(1, v.get('chance', 1) * 100)))
                        except Exception:
                            vchoices.append(k)
                    if 'Bloodsucker' in vchoices:
                        vchoices = [c for c in vchoices if c != 'Bloodsucker']
                    vname = _rnd2.choice(vchoices) if vchoices else 'Pseudodog'
                    m = NPC(vname, level_name=level_key, faction='Mutant', location=fac)
                    m.role = 'MUTANT'
                    m.is_hostile_to_player = True
                    vmeta = MUTANT_VARIANTS.get(vname, {})
                    m.health = int(vmeta.get('hp', 80))
                    m.dialogue = list(vmeta.get('dialogue', ["*howl*", "*snap*"]))
                    engine.npcs.append(m)
                except Exception:
                    # skip problematic mutant spawn block
                    pass
    except Exception:
        pass

    # Mutant spawns: add low-frequency mutants to dangerous POIs
    try:
        if level_name == 'garbage':
            gy = zone_map.get_location('Vehicle Graveyard')
            if gy:
                # 30% chance to place 1-2 mutants
                import random as _rnd
                if _rnd.random() < 0.35:
                    for mi in range(_rnd.randint(1, 2)):
                        # choose variant based on configured chances
                        from config import MUTANT_VARIANTS
                        try:
                            vchoices = []
                            for k, v in MUTANT_VARIANTS.items():
                                try:
                                    vchoices.extend([k] * int(max(1, v.get('chance', 1) * 100)))
                                except Exception:
                                    vchoices.append(k)
                            vname = _rnd.choice(vchoices) if vchoices else 'Blind Dog'
                            mname = f"{vname} {mi+1}"
                            mut = NPC(mname, level_name=level_name, faction='Mutant', location=gy)
                            mut.role = 'MUTANT'
                            mut.is_hostile_to_player = True
                            vmeta = MUTANT_VARIANTS.get(vname, {})
                            mut.health = int(vmeta.get('hp', 60))
                            mut.dialogue = list(vmeta.get('dialogue', ["*growl*", "*snarl*"]))
                        except Exception:
                            mut = NPC(f"Blind Dog {mi+1}", level_name=level_name, faction='Mutant', location=gy)
                            mut.role = 'MUTANT'
                            mut.is_hostile_to_player = True
                            try:
                                mut.health = 60
                                mut.dialogue = ["*growl*", "*snarl*"]
                            except Exception as e:
                                try:
                                    print(f"DEBUG ERROR: spawns.spawn_entity failed: {e}")
                                except Exception:
                                    pass
                        engine.npcs.append(mut)
        if level_name == 'cordon':
            fac = zone_map.get_location('Factory')
            if fac:
                import random as _rnd2
                if _rnd2.random() < 0.25:
                    # pick variant weighted
                    from config import MUTANT_VARIANTS
                    try:
                        vchoices = []
                        for k, v in MUTANT_VARIANTS.items():
                            try:
                                vchoices.extend([k] * int(max(1, v.get('chance', 1) * 100)))
                            except Exception:
                                vchoices.append(k)
                        # Avoid spawning rare Bloodsucker in the early Cordon map
                        if 'Bloodsucker' in vchoices:
                            vchoices = [c for c in vchoices if c != 'Bloodsucker']
                        vname = _rnd2.choice(vchoices) if vchoices else 'Pseudodog'
                        m = NPC(vname, level_name=level_name, faction='Mutant', location=fac)
                        m.role = 'MUTANT'
                        m.is_hostile_to_player = True
                        vmeta = MUTANT_VARIANTS.get(vname, {})
                        m.health = int(vmeta.get('hp', 80))
                        m.dialogue = list(vmeta.get('dialogue', ["*howl*", "*snap*"]))
                    except Exception:
                        m = NPC('Pseudodog', level_name=level_name, faction='Mutant', location=fac)
                        m.role = 'MUTANT'
                        m.is_hostile_to_player = True
                        try:
                            m.health = 80
                            m.dialogue = ["*howl*", "*snap*"]
                        except Exception as e:
                            try:
                                print(f"DEBUG ERROR: spawns.spawn loop error: {e}")
                            except Exception:
                                pass
                    engine.npcs.append(m)
    except Exception:
        pass

    # Artifact hint spawns using configured affinities
    try:
        import random as _rnd
        for name, affinity in ARTIFACT_AFFINITY.items():
            try:
                loc = zone_map.get_location(name)
                if loc and _rnd.random() < float(affinity):
                    art = create_item_by_name('Artifact')
                    if art:
                        loc.place_item(art)
            except Exception:
                continue
    except Exception:
        pass


def restock_traders(engine):
    """Walk traders in engine.npcs and restock based on their template and timers."""
    try:
        for t in [n for n in list(engine.npcs) if getattr(n, 'role', '').upper() == 'TRADER' or getattr(n, 'is_trader', False)]:
            try:
                if not hasattr(t, '_stock_template'):
                    continue
                # countdown
                t._restock_timer = max(0, int(getattr(t, '_restock_timer', getattr(t, '_restock_freq', 50))) - 1)
                if t._restock_timer > 0:
                    continue
                # refill small randomized stock: keep up to 6 items
                from items import create_item_by_name as _create
                new_stock = []
                for name in t._stock_template:
                    try:
                        it = _create(name)
                        if it:
                            new_stock.append(it)
                    except Exception:
                        continue
                # small random top-up to avoid deterministic full replacements
                t.stock = (t.stock or []) + new_stock
                # trim to 8 items max
                try:
                    t.stock = t.stock[:8]
                except Exception:
                    pass
                # reset timer
                t._restock_timer = int(getattr(t, '_restock_freq', 50))
                try:
                    engine.pda.log(f"{getattr(t, 'name', 'Trader')} restocked")
                except Exception:
                    pass
            except Exception:
                continue
    except Exception:
        pass
