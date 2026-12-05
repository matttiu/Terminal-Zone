"""The Hollow, the default world: its story and the systems it switches on."""
from __future__ import annotations

import pytest

from engine.ui.game import Game

from .conftest import load_pack


def new_game(seed=4) -> Game:
    return Game.headless(load_pack("hollow"), seed=seed)


def npc(game, template_id):
    return next(n for n in game.engine.npcs if n.template.id == template_id and n.alive)


def stand_at(game, map_id, location_id):
    game.player.location = game.content.zone(map_id).get(location_id)
    game.player.visit(game.player.location)


def offer(game, giver, template_id):
    """Take the named job from this giver's board, regenerating it if needed."""
    board = game.engine.jobs
    for _ in range(30):
        jobs = [j for j in board.offers(giver, game.engine) if j.template.id == template_id]
        if jobs:
            board.accept(jobs[0], game.engine)
            return jobs[0]
        board._offers.clear()
    raise AssertionError(f"{giver.name} never offered {template_id}")


def offered(game, giver, template_id) -> bool:
    game.engine.jobs._offers.clear()
    return any(j.template.id == template_id for j in game.engine.jobs.offers(giver, game.engine))


def finish(game, job):
    """Complete any story job the quick way: be where it wants, have what it wants."""
    engine = game.engine
    board = engine.jobs
    if job.kind == "kill":
        target = next(n for n in engine.npcs if n.uid == job.target_uid)
        engine.kill(target)
        engine.tick()
    elif job.kind == "fetch":
        for _ in range(job.count):
            game.player.inventory.add(game.content.make_item(job.item_id))
    elif job.kind == "stash":
        stand_at(game, *job.destination)
        board.search_stash(engine)
        return
    else:
        stand_at(game, *job.destination)
        engine.tick()
    if job.state != "done":
        giver = npc(game, job.giver_template)
        stand_at(game, giver.map_id, giver.location_id)
        board.turn_in(giver, engine)
    assert job.state == "done", (job.template.id, job.state)


def play_intro(game):
    hask = npc(game, "mother_hask")
    for job_id in ("s1_relay", "s2_teodor", "s3_hollowtown"):
        finish(game, offer(game, hask, job_id))
    assert game.player.inventory.find("teodor_journal") is not None


def test_the_start_is_quiet():
    for seed in range(8):
        game = new_game(seed)
        start = game.player.location
        for location in [start, *start.neighbor_list()]:
            assert not any(game.engine.is_hostile_to_player(n) for n in game.engine.npcs_at(location))


def test_story_opens_one_step_at_a_time():
    game = new_game()
    hask = npc(game, "mother_hask")
    assert offered(game, hask, "s1_relay")
    assert not offered(game, hask, "s2_teodor")
    varga = npc(game, "varga")
    assert not offered(game, varga, "corps1_dispatch")
    play_intro(game)
    assert offered(game, varga, "corps1_dispatch")
    assert offered(game, npc(game, "brandt"), "mer1_sensor")
    assert offered(game, npc(game, "cantor"), "choir1_offering")


PATHS = {
    "corps": ("varga", ["corps1_dispatch", "corps2_purge", "corps3_charge", "corps_end_seal"]),
    "meridian": ("brandt", ["mer1_sensor", "mer2_samples", "mer3_vault", "mer_end_extract"]),
    "choir": ("cantor", ["choir1_offering", "choir2_silence", "choir3_pilgrim", "choir_end_join"]),
}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_each_path_reaches_its_own_ending(path):
    game = new_game()
    play_intro(game)
    giver_id, chain = PATHS[path]
    for job_id in chain:
        job = offer(game, npc(game, giver_id), job_id)
        finish(game, job)
        game.advance()
    assert game.won
    assert game.engine.ending == game.content.jobs[chain[-1]].ending


def test_committing_to_one_side_closes_the_others():
    game = new_game()
    play_intro(game)
    varga, brandt, cantor = npc(game, "varga"), npc(game, "brandt"), npc(game, "cantor")
    for giver, first in ((varga, "corps1_dispatch"), (brandt, "mer1_sensor"), (cantor, "choir1_offering")):
        finish(game, offer(game, giver, first))
    assert offered(game, brandt, "mer2_samples")
    offer(game, varga, "corps2_purge")
    assert not offered(game, brandt, "mer2_samples")
    assert not offered(game, cantor, "choir2_silence")


def test_the_deep_is_beyond_the_storm():
    game = new_game()
    engine = game.engine
    stand_at(game, "underworks", "tunnel_a")
    assert game.player.location.storm_proof and not game.player.location.shelter
    engine.storms.next_at = engine.turn + 1
    health = game.player.health
    for _ in range(3):
        engine.tick()
    assert game.player.health >= health - 5  # no storm damage, at most the odd anomaly


def test_creatures_of_the_field_shrug_off_radiation():
    game = new_game()
    warden = npc(game, "the_warden")
    for _ in range(100):
        game.engine.tick()
    assert warden.alive and warden.rads == 0


@pytest.mark.parametrize("size", [(80, 22), (120, 36)])
@pytest.mark.parametrize("commands", [[], ["map"], ["jobs"], ["status"], ["journal"], ["talk 1"]])
def test_screens_render(size, commands):
    from tools.screenshot import screenshot

    text = screenshot("hollow", commands, *size)
    assert "Traceback" not in text
