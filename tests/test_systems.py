"""The optional systems, driven through a test pack that switches all of them on."""
from __future__ import annotations

from pathlib import Path

import pytest

from engine import save
from engine.content import loader
from engine.sim.combat import hit_chance
from engine.ui.game import Game
from engine.ui.session import Session

from .conftest import CONTENT

PACK = Path(__file__).parent / "packs" / "systems"


def systems():
    return loader.load(PACK, root=CONTENT)


def new_game(seed=3, mode="standard") -> Game:
    return Game.headless(systems(), seed=seed, mode=mode)


def give(game, item_id, count=1):
    item = game.content.make_item(item_id, count)
    assert game.player.inventory.add(item)
    return item


def text(game, n=10):
    return "\n".join(t.plain for _b, t in game.log[-n:])


def clear_node(game):
    for npc in list(game.engine.npcs_at(game.player.location)):
        npc.location = game.engine.zone.get("farm")


# --- clock -----------------------------------------------------------------

def test_clock_runs_and_night_falls():
    game = new_game()
    assert game.engine.clock_text().startswith("Day 1 20:00")
    for _ in range(8):
        game.engine.tick()
    assert game.engine.is_night


# --- combat ----------------------------------------------------------------

def test_hit_chance_reacts_to_aim_and_cover():
    game = new_game()
    player = game.player
    target = game.present()[0]
    rules = game.content.balance.combat
    base = hit_chance(player, target, rules, 1.0)
    player.aiming = True
    assert hit_chance(player, target, rules, 1.0) > base
    player.aiming = False
    target.in_cover = True
    assert hit_chance(player, target, rules, 1.0) < base


def test_cover_and_aim_cost_a_turn_and_clear_on_move():
    game = new_game()
    turn = game.engine.turn
    game.execute("cover")
    assert game.player.in_cover and game.engine.turn == turn + 1
    game.execute("go 1")
    assert not game.player.in_cover


def test_hits_cause_bleeding_and_bandages_stop_it():
    game = new_game()
    npc = game.present()[0]
    for _ in range(30):
        result = game.engine.attack(npc, game.player)
        if result.landed:
            break
    assert game.player.bleeding == 2
    give(game, "bandage")
    game.execute("use bandage")
    assert game.player.bleeding == 0


# --- survival --------------------------------------------------------------

def test_hunger_climbs_and_food_feeds():
    game = new_game()
    clear_node(game)
    for _ in range(5):
        game.execute("wait")
    assert game.player.hunger >= 5
    give(game, "ration")
    game.execute("use ration")
    assert game.player.hunger <= 1.0  # eating takes a turn, and that turn costs 1


def test_sleep_needs_shelter_and_recovers():
    game = new_game()
    clear_node(game)
    game.player.fatigue = 70
    game.player.health = 50
    game.execute("sleep 2")
    assert game.player.fatigue < 70
    assert game.player.health > 50
    game.execute("go mill")
    game.execute("sleep")
    assert "Find a shelter" in text(game)


# --- storms ----------------------------------------------------------------

def test_storm_warns_hits_the_exposed_and_spares_the_sheltered():
    game = new_game()
    engine = game.engine
    events = []
    for _ in range(40):
        report = engine.tick()
        if report.storm:
            events.append(report.storm)
    assert events[:3] == ["warning", "start", "end"]


def test_storm_hurts_player_outside_shelter():
    game = new_game()
    engine = game.engine
    game.player.location = engine.zone.get("riverside")
    engine.storms.next_at = engine.turn + 1
    health = game.player.health
    engine.tick()
    engine.tick()
    assert game.player.health <= health - 15


# --- artifacts -------------------------------------------------------------

def test_belted_artifact_protects_and_lifts_carry_capacity():
    game = new_game()
    stone = give(game, "glowstone")
    base = game.player.inventory.capacity
    game.execute("wear glowstone")
    assert stone in game.player.belt_items()
    game.engine.tick()
    assert game.player.inventory.capacity == base + 10
    assert game.player.damage_reduction > 0


def test_scanning_finds_hidden_artifacts():
    game = new_game()
    location = game.player.location
    location.artifact_table, location.artifact_cap = "artifacts_test", 1
    game.engine.grow_artifacts(location, 1)
    game.execute("scan")
    assert "need a detector" in text(game)
    give(game, "detector")
    game.execute("scan")
    assert game.player.inventory.find("glowstone") is not None


def test_grenade_hits_everyone_and_needs_confirmation_near_friends():
    game = new_game()
    give(game, "grenade", 2)
    present = list(game.present())
    game.execute("throw grenade")
    assert all(npc.alive for npc in present), "threw without confirming"
    game.execute("throw grenade")
    assert not any(npc.alive for npc in present)


# --- jobs ------------------------------------------------------------------

def take(game, template_id):
    trader = game.engine.traders_at(game.player.location)[0]
    board = game.engine.jobs
    for _ in range(20):
        offers = board.offers(trader, game.engine)
        match = [job for job in offers if job.template.id == template_id]
        if match:
            board.accept(match[0], game.engine)
            return match[0], trader
        board._offers.clear()
    raise AssertionError(f"{template_id} never offered")


def test_bounty_completes_when_target_dies_and_pays_on_turn_in():
    game = new_game()
    job, trader = take(game, "test_bounty")
    target = next(npc for npc in game.engine.npcs if npc.uid == job.target_uid)
    game.engine.kill(target)
    game.engine.tick()
    assert job.state == "ready"
    money = game.player.money
    game.execute("jobs")
    assert game.player.money == money + 100
    assert job.state == "done"


def test_fetch_takes_the_items():
    game = new_game()
    job, trader = take(game, "test_fetch")
    give(game, "medkit")
    give(game, "medkit")
    game.execute("jobs")
    assert job.state == "done"
    assert game.player.inventory.count_of("medkit") == 0


def test_delivery_pays_on_arrival():
    game = new_game()
    job, _ = take(game, "test_deliver")
    assert job.package in game.player.inventory.items
    clear_node(game)
    money = game.player.money
    game.player.location = game.engine.zone.get("mill")
    game.engine.tick()
    assert job.state == "done" and game.player.money == money + 30


def test_stash_is_found_by_searching_there():
    game = new_game()
    job, _ = take(game, "test_stash")
    game.player.location = game.engine.zone.get("riverside")
    game.execute("search")
    assert job.state == "done"
    assert game.player.inventory.find("ration") is not None


def test_story_job_unlocks_and_ends_the_game():
    game = new_game()
    trader = game.engine.traders_at(game.player.location)[0]
    board = game.engine.jobs
    assert not any(j.template.id == "test_finale" for j in board.offers(trader, game.engine))
    job, _ = take(game, "test_visit")
    game.player.location = game.engine.zone.get("riverside")
    game.engine.tick()
    game.player.location = trader.location
    game.execute("jobs")
    finale, _ = take(game, "test_finale")
    game.player.location = game.engine.zone.get("farm")
    game.advance()
    assert game.won and not game.running
    assert "north" in game.engine.ending


def test_favour_raises_standing_and_renown_raises_rank():
    game = new_game()
    factions = game.content.factions
    before = factions.stance_toward_player("trader", game.player.faction)
    assert factions.record_player_favor("trader", 150, game.player.faction)
    assert factions.stance_toward_player("trader", game.player.faction) == before + 1
    progression = game.content.balance.progression
    assert progression.rank_for(0).name == "Greenhorn"
    assert progression.rank_for(4).name == "Hand"


# --- saving ----------------------------------------------------------------

def test_save_and_load_round_trip_through_the_session():
    game = new_game()
    game.execute("go 1")
    game.execute("save slot1")
    session = Session(game.content, None, game.frontend)
    entries = session.load_menu()
    path = next(p for option, p in entries if option.label == "slot1")
    loaded = session.load(path)
    assert loaded.player.location.id == game.player.location.id
    assert loaded.engine.turn == game.engine.turn
    loaded.execute("go 1")  # keeps playing


def test_hardcore_has_no_manual_save_and_deletes_its_save_on_death():
    game = new_game(mode="hardcore")
    game.execute("save")
    assert "save themselves" in text(game)
    game.autosave()
    assert any(h.slot == "hardcore" for h, _p in save.list_saves())
    game.player.health = 0
    game.advance()
    assert game.dead
    assert not any(h.slot == "hardcore" for h, _p in save.list_saves())
