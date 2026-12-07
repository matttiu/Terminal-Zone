"""The living Zone: radio chatter, calls for help, signs and notes, stashes,
junk, smarter looting, overload and traders with tastes of their own."""
from __future__ import annotations

import dataclasses
import pickle

import pytest

from engine.content.loader import ContentError
from engine.model.comms import parse_comms
from engine.sim.comms import Distress, fill, short_name
from engine.ui.game import Game

from .conftest import load_pack


def new_game(seed=4, pack="hollow") -> Game:
    return Game.headless(load_pack(pack), seed=seed)


def tune(game, section, **values):
    """Change balance numbers for one test (the content is loaded per test)."""
    balance = game.content.balance
    object.__setattr__(balance, section, dataclasses.replace(getattr(balance, section), **values))


def stand_at(game, map_id, location_id):
    game.player.location = game.content.zone(map_id).get(location_id)
    game.player.visit(game.player.location)


def clear_area(game):
    """Nobody else at the player's place, so nothing interrupts a test."""
    for npc in list(game.engine.npcs_at(game.player.location)):
        game.engine.npcs.remove(npc)


def item(game, item_id, count=1):
    made = game.content.make_item(item_id)
    if made.definition.stackable:
        made.count = count
    return made


def log_text(game) -> str:
    return "\n".join(text.plain for _kind, text in game.log)


def person(game, *, friendly=True, map_id=None):
    engine = game.engine
    for npc in engine.npcs:
        if not npc.alive or not game.content.is_person(npc.faction) or npc.template.trade is not None:
            continue
        if friendly == engine.is_hostile_to_player(npc):
            continue
        if map_id is not None and npc.map_id != map_id:
            continue
        return npc
    raise AssertionError("no such person in the world")


# --- comms.json -------------------------------------------------------------

def test_comms_file_is_checked_strictly():
    with pytest.raises(ContentError):
        parse_comms({"chatter": {"gossip": {"lines": ["hi"]}}}, "comms.json")
    with pytest.raises(ContentError):
        parse_comms({"chatter": {"ambient": {"lines": ["hi"], "tone": "warm"}}}, "comms.json")
    with pytest.raises(ContentError):
        parse_comms({"traces": {"footprints": ["x"]}}, "comms.json")
    parsed = parse_comms({"chatter": {"ambient": {"lines": [{"text": "hi", "factions": ["a"]}, "all"]}}}, "c")
    assert [line.text for line in parsed.lines("ambient", "a")] == ["hi", "all"]
    assert [line.text for line in parsed.lines("ambient", "b")] == ["all"]


@pytest.mark.parametrize("pack", ["core", "dark_valley"])
def test_packs_without_comms_stay_quiet(pack):
    game = new_game(pack=pack)
    assert not game.content.comms.has_chatter
    for _ in range(80):
        game.engine.tick()
    assert all(message.sender == "PDA" for message in game.engine.comms.inbox)


def test_filling_a_line():
    assert fill("{player}, you there?", {"player": "the new runner"}) == "The new runner, you there?"
    assert fill("Hear that? {player} again.", {"player": "the new runner"}) == "Hear that? The new runner again."
    assert fill("Nobody at {place}.", {}) == "Nobody at {place}.", "an unknown field shows, so a typo is easy to spot"
    assert fill("Broken {brace", {}) == "Broken {brace"
    assert short_name("Mira 'Slate'") == "Slate"
    assert short_name("Pvt. Lindqvist") == "Lindqvist"


# --- the radio ----------------------------------------------------------------

def test_the_radio_talks_and_fills_every_line():
    game = new_game(seed=2)
    for _ in range(300):
        game.engine.tick()
        if game.engine.player.health <= 0:
            break
    inbox = game.engine.comms.inbox
    assert len([m for m in inbox if m.sender != "PDA"]) >= 5
    assert not [m.text for m in inbox if "{" in m.text or "}" in m.text]
    assert len(inbox) <= game.content.balance.comms.max_history


def test_strangers_on_other_maps_are_out_of_range_until_they_are_contacts():
    game = new_game()
    comms = game.engine.comms
    far = next(n for n in game.engine.npcs if n.alive and n.map_id != game.player.map_id
               and game.content.is_person(n.faction) and not game.engine.is_hostile_to_player(n))
    assert comms._hearing(game.engine, far) == (False, False)
    assert comms.add_contact(game.engine, far)
    assert comms._hearing(game.engine, far)[0]
    assert not comms.add_contact(game.engine, far), "adding twice is a no-op"


def test_a_contacts_death_is_reported():
    game = new_game()
    engine = game.engine
    friend = person(game)
    engine.comms.add_contact(engine, friend, announce=False)
    engine.kill(friend)
    engine.tick()
    assert any(m.sender == "PDA" and friend.name in m.text for m in engine.comms.inbox)
    assert engine.comms.contacts[friend.uid].status(engine)[0] == "dead"


def test_answering_a_call_for_help_pays():
    game = new_game()
    engine = game.engine
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    caller = person(game)
    caller.location = game.player.location
    caller.target = None
    money = game.player.money
    call = Distress(caller, engine.turn, engine.turn + 20, 77, "Jackal")
    engine.comms.distress.append(call)
    engine.comms.player_arrived(engine)
    assert call.state == "saved"
    assert game.player.money == money + 77
    assert caller.uid in engine.comms.contacts


def test_an_unanswered_call_runs_out():
    game = new_game()
    engine = game.engine
    caller = person(game)
    call = Distress(caller, engine.turn, engine.turn, 50, "Jackal")
    engine.comms.distress.append(call)
    engine.turn += 1
    engine.comms._update_distress(engine)
    assert call.state in ("expired", "lost")


# --- signs and notes ------------------------------------------------------------

def test_a_death_leaves_a_sign_that_fades():
    game = new_game()
    engine = game.engine
    location = game.player.location
    engine.stories.record(location.map_id, location.id, "blood", engine.turn, name="someone", place=location.name)
    assert engine.stories.signs(engine, location)
    engine.turn += 500
    assert not engine.stories.signs(engine, location)


def test_firefights_refresh_instead_of_stacking():
    game = new_game()
    engine = game.engine
    here = game.player.location
    for turn in range(5):
        engine.stories.record(here.map_id, here.id, "firefight", engine.turn + turn, sides=("a",))
    marks = engine.stories.marks[(here.map_id, here.id)]
    assert len([m for m in marks if m.kind == "firefight"]) == 1


def test_a_note_can_point_to_a_real_stash():
    game = new_game()
    engine = game.engine
    tune(game, "comms", note_chance=1.0)
    with_loot = {note.id for note in game.content.comms.notes.values() if note.loot}
    for note_id in set(game.content.comms.notes) - with_loot:
        engine.stories.used_notes.add(note_id)
    found = engine.stories.find_note(engine, "corpse", "Mira 'Slate'")
    assert found is not None and found.stash is not None
    spot = game.content.zone(found.stash.map_id).get(found.stash.location_id)
    assert spot is not game.player.location
    stand_at(game, found.stash.map_id, found.stash.location_id)
    clear_area(game)
    game.player.scavenge_attempts.clear()
    game.execute("scavenge")
    assert found.stash.found
    assert engine.stories.stash_at(spot) is None


def test_a_body_gives_up_one_note_at_most():
    game = new_game()
    engine = game.engine
    tune(game, "comms", note_chance=1.0)
    victim = person(game)
    stand_at(game, victim.map_id, victim.location_id)
    clear_area(game)
    engine.kill(victim)
    corpse = game.player.location.corpses[-1]
    assert engine.stories.first_search(corpse)
    assert not engine.stories.first_search(corpse)


# --- stashes --------------------------------------------------------------------

def test_storing_and_retrieving_at_a_camp():
    game = new_game()
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    game.player.inventory.add(item(game, "scrap_electronics", 5))
    turn = game.engine.turn
    game.execute("store scrap electronics 3")
    box = game.engine.stashes.at(game.player.location)
    assert sum(i.count for i in box if i.id == "scrap_electronics") == 3
    assert game.player.inventory.find("scrap_electronics").count == 2
    game.execute("retrieve all")
    assert not game.engine.stashes.at(game.player.location)
    assert game.player.inventory.find("scrap_electronics").count == 5
    assert game.engine.turn == turn, "stash work takes no time"


def test_no_stash_out_in_the_open():
    game = new_game()
    open_ground = next(loc for loc in game.content.zone("fenline") if not loc.stash)
    stand_at(game, "fenline", open_ground.id)
    clear_area(game)
    game.player.inventory.add(item(game, "hardtack"))
    game.execute("store hardtack")
    assert "nowhere safe" in log_text(game)
    assert game.player.inventory.find("hardtack") is not None


def test_a_stash_has_a_limit():
    game = new_game()
    tune(game, "world", stash_capacity=1.0)
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    game.player.inventory.add(item(game, "scrap_electronics", 3))  # 2.4 kg
    game.execute("store scrap electronics 3")
    assert game.engine.stashes.weight(game.player.location) <= 1.0
    assert "full" in log_text(game)


# --- junk, looting and load ---------------------------------------------------------

def test_junk_is_left_and_sold_as_a_lot():
    game = new_game()
    trader = next(n for n in game.engine.npcs if n.template.id == "meeker" or n.template.id == "old_meeker")
    stand_at(game, trader.map_id, trader.location_id)
    bag = game.player.inventory
    bag.add(item(game, "hound_pelt"))
    game.execute("junk hound pelt")
    assert "hound_pelt" in game.player.junk_ids
    here = game.player.location
    here.ground_items.append(item(game, "hound_pelt"))
    here.ground_items.append(item(game, "field_dressing"))
    game.execute("loot")
    assert [i.id for i in here.ground_items] == ["hound_pelt"]
    assert bag.find("field_dressing") is not None

    money = game.player.money
    game.execute("sell junk")
    assert bag.find("hound_pelt") is None
    assert game.player.money > money


def test_loot_takes_what_matters_first_and_never_overloads():
    game = new_game()
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    bag = game.player.inventory
    filler = item(game, "scrap_electronics", 1)
    filler.count = int((bag.capacity - bag.total_weight - 0.5) / filler.definition.weight)
    bag.add(filler)
    here = game.player.location
    here.ground_items.extend([item(game, "relic_knot"), item(game, "field_dressing", 3)])
    game.execute("loot")
    assert bag.find("field_dressing") is not None, "medicine before a heavy rock"
    assert not bag.overloaded
    assert any(i.id == "relic_knot" for i in here.ground_items)

    game.execute("take relic_knot")
    assert bag.overloaded, "a deliberate take can go over"


def test_moving_overloaded_costs_time():
    game = new_game()
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    bag = game.player.inventory
    heavy = item(game, "scrap_electronics")
    heavy.count = int((bag.capacity * 1.1 - bag.total_weight) / heavy.definition.weight)
    assert bag.add(heavy) and bag.overloaded
    turn = game.engine.turn
    game.execute("go 1")
    assert game.engine.turn - turn >= 2


# --- traders --------------------------------------------------------------------------

def test_traders_have_tastes():
    game = new_game()
    engine = game.engine
    traders = {n.template.id: n for n in engine.npcs if n.template.trade is not None}
    relic = item(game, "relic_ember")
    base = game.content.balance.economy.sell_price(relic.definition.value)
    assert engine.sell_price(traders["dunn"], relic) == 0
    assert engine.sell_price(traders["brandt"], relic) > base


def test_a_trader_who_wont_buy_says_so():
    game = new_game()
    dunn = next(n for n in game.engine.npcs if n.template.id == "dunn")
    stand_at(game, dunn.map_id, dunn.location_id)
    game.player.inventory.add(item(game, "relic_ember"))
    game.execute("sell relic_ember")
    assert "won't buy" in log_text(game)
    assert game.player.inventory.find("relic_ember") is not None


def test_a_full_shelf_still_buys_and_makes_room_at_restock():
    game = new_game()
    engine = game.engine
    trader = next(n for n in engine.npcs if n.template.id == "pell")
    profile = trader.template.trade
    trader.stock.extend(item(game, "revolver") for _ in range(profile.max_stock + 5))
    stand_at(game, trader.map_id, trader.location_id)
    trader.money = 10_000
    game.player.inventory.add(item(game, "canned_stew"))
    game.execute("sell canned stew")
    assert game.player.inventory.find("canned_stew") is None
    engine.spawner.ship_out_surplus(trader)
    own = {entry.item for entry in profile.stock}
    assert len([i for i in trader.stock if i.id not in own]) <= max(0, profile.max_stock - len(own))


def test_bodies_carry_cash():
    game = new_game()
    stand_at(game, "fenline", "lowgate")
    clear_area(game)
    victim = person(game)
    victim.location = game.player.location
    game.engine.kill(victim)
    corpse = game.player.location.corpses[-1]
    corpse.money = 30
    money = game.player.money
    game.execute("loot")
    assert game.player.money >= money + 30


# --- old saves and screens --------------------------------------------------------------

def test_a_save_from_before_still_loads():
    game = new_game()
    engine = game.engine
    for name in ("comms", "stories", "stashes", "side_rng"):
        delattr(engine, name)
    game.player.__dict__.pop("junk", None)
    old = pickle.loads(pickle.dumps(engine))
    old.restore()
    assert old.comms.inbox == [] and old.stashes.boxes == {}
    assert old.player.junk_ids == set()
    for _ in range(20):
        old.tick()


@pytest.mark.parametrize("tab", ["", "log", "contacts", "sos", "notes"])
def test_pda_tabs_render(tab):
    from tools.screenshot import screenshot

    text = screenshot("hollow", ["wait 5", f"pda {tab}".strip()], 80, 22)
    assert "Traceback" not in text
    assert "PDA" in text or "pda" in text.lower()
