"""Fixes from the first human playtest: screens that were cut off, saves,
quest guidance, and fights that ended with the enemy wandering off."""
from __future__ import annotations

import io

import pytest
from rich.console import Console

from engine import save
from engine.errors import CommandError
from engine.ui.frontend import PlainFrontend, ScreenFrontend
from engine.ui.game import Game
from engine.ui.session import Session

from .conftest import load_pack


def hollow_game(seed=4, mode="standard") -> Game:
    return Game(load_pack("hollow"), seed=seed, mode=mode)


def screen_game(width, height, seed=3):
    console = Console(file=io.StringIO(), width=width, height=height, record=True,
                      color_system=None, legacy_windows=False)
    frontend = ScreenFrontend(console)
    frontend.unicode = True
    game = Game(load_pack("hollow"), seed=seed, frontend=frontend)
    frontend.game = game
    game.welcome()
    return frontend, game


def _plain_lines(console, renderable, width):
    lines = console.render_lines(renderable, console.options.update(width=width, height=None), pad=False)
    return ["".join(segment.text for segment in line).rstrip() for line in lines]


# --- long screens page instead of being cut off ---------------------------

@pytest.mark.parametrize("size", [(80, 22), (100, 30)])
@pytest.mark.parametrize("command", ["help", "inventory", "status", "jobs", "journal", "pda", "x 1", "look"])
def test_every_line_of_a_long_screen_is_reachable(size, command):
    width, height = size
    frontend, game = screen_game(width, height)
    if command == "journal":
        game.execute("jobs")
        game.execute("accept 1")
        game.execute("accept 1")
    game.execute(command)
    view, title, full = game.current_view()
    inner_w = width - 4 if full else width - max(30, min(60, int(width * 0.42))) - 4
    body_height = max(6, (max(22, height) - 1) - max(7, (max(22, height) - 1) // 4 + 2) - 2)
    inner_h = body_height - 2
    console = frontend.console
    whole = _plain_lines(console, view(inner_w, inner_h), inner_w)

    frontend._paged(view, title, inner_w, inner_h)
    pages = frontend.pages
    seen: list[str] = []
    for page in range(pages):
        game.view_page = page
        content, shown_title = frontend._paged(view, title, inner_w, inner_h)
        lines = _plain_lines(console, content, inner_w)
        if pages > 1:
            assert "Enter" in lines[-1] and len(lines) <= inner_h
            assert f"{page + 1}/{pages}" in shown_title
            lines = lines[:-1]
        seen += lines
    assert [l for l in seen if l.strip()] == [l for l in whole if l.strip()]


def test_help_lists_every_group_and_the_gear_commands_on_page_one():
    frontend, game = screen_game(80, 22)
    game.execute("help")
    frontend.draw()
    first_page = frontend.console.export_text()
    for word in ("LOOKING", "MOVING", "FIGHTING", "GEAR", "PEOPLE", "JOBS", "SYSTEM",
                 "inventory", "equip", "wear", "use"):
        assert word in first_page


def test_help_topics():
    game = hollow_game()
    game.execute("help gear")
    view, title, _ = game.current_view()
    assert title == "help: gear"
    game.execute("help wear")
    assert game.current_view()[1] == "help: wear"
    with pytest.raises(CommandError, match="help gear"):
        from engine.ui.commands import command_help
        command_help(game, "gera")


def test_a_real_command_goes_back_to_page_one():
    _frontend, game = screen_game(80, 22)
    game.execute("help")
    game.view_page = 2
    game.execute("status")
    assert game.view_page == 0


# --- saves -----------------------------------------------------------------

class _Script:
    def __init__(self, lines):
        self.lines = list(lines)

    def read(self, prompt):
        return self.lines.pop(0)


def scripted_frontend(content, lines):
    frontend = PlainFrontend(Console(file=io.StringIO(), width=100, legacy_windows=False))
    frontend.session = Session(content, None, frontend)
    frontend.reader = _Script(lines)
    frontend.quitting = False
    return frontend


def _clear_saves():
    for path in save.save_dir().glob("*.tzsave"):
        path.unlink()


def test_each_standard_run_has_its_own_autosave():
    _clear_saves()
    content = load_pack("hollow")
    session = Session(content, None, PlainFrontend(Console(file=io.StringIO())))
    first = session.new_game("standard")
    second = session.new_game("standard")
    assert first.autosave_slot != second.autosave_slot
    slots = {h.slot for h, _p in save.list_saves()}
    assert {first.autosave_slot, second.autosave_slot} <= slots


def test_deleting_needs_the_exact_name():
    _clear_saves()
    game = hollow_game()
    game.execute("save keepme")
    content = game.content
    path = next(p for h, p in save.list_saves() if h.slot == "keepme")
    # pick the save, choose Delete, type the wrong name, then Back out
    frontend = scripted_frontend(content, ["1", "2", "nope", str(len(save.list_saves()) + 1)])
    frontend._saves_menu()
    assert path.exists()
    frontend = scripted_frontend(content, ["1", "2", "keepme", str(len(save.list_saves()))])
    frontend._saves_menu()
    assert not path.exists()


def test_delete_path_refuses_anything_but_a_save(tmp_path):
    stray = tmp_path / "notes.txt"
    stray.write_text("hi")
    with pytest.raises(ValueError):
        save.delete_path(stray)
    outside = tmp_path / "x.tzsave"
    outside.write_text("hi")
    with pytest.raises(ValueError):
        save.delete_path(outside)
    assert stray.exists() and outside.exists()


def test_new_hardcore_game_asks_before_ending_the_old_run():
    _clear_saves()
    game = hollow_game(mode="hardcore")
    game.autosave()
    frontend = scripted_frontend(game.content, ["1"])  # keep my run
    assert frontend._confirm_new_hardcore() is False
    frontend = scripted_frontend(game.content, ["2"])  # delete it
    assert frontend._confirm_new_hardcore() is True


def test_old_saves_keep_the_shared_autosave_slot():
    game = hollow_game()
    assert not hasattr(game.engine, "autosave_slot")
    assert game.autosave_slot == "autosave"


# --- quest guidance --------------------------------------------------------

def test_route_crosses_borders():
    content = load_pack("hollow")
    start = content.zone("fenline").get("lowgate")
    goal = content.zone("ashwood").get("hunters_blind")
    route = content.route(start, goal)
    assert route[0] is start and route[-1] is goal
    assert {"fenline", "saltmarsh", "ashwood"} <= {loc.map_id for loc in route}


def test_accepted_job_is_marked_on_exits_map_and_journal():
    _frontend, game = screen_game(110, 32)
    game.execute("jobs")
    game.execute("accept 1")
    guidance = game.engine.jobs.guidance(game.engine)
    assert guidance is not None and guidance.goal.id == "relay_mast"
    exits = [loc for loc, _c in game.exits()]
    assert guidance.next_step in exits
    markers = game.render._map_markers(game.player, game.engine)
    assert "◆" in markers(guidance.map_target)
    game.execute("journal")
    _frontend.draw()
    assert "next:" in _frontend.console.export_text()


def test_track_switches_and_hides_guidance():
    game = hollow_game()
    game.player.location = game.content.zone("fenline").get("lowgate")
    game.execute("jobs")
    game.execute("accept 1")
    game.execute("accept 1")
    board = game.engine.jobs
    first = board.tracked_job()
    game.execute("track 2")
    assert board.tracked_job() is not first
    game.execute("track off")
    assert board.guidance(game.engine) is None
    game.execute("track")
    assert board.tracked_job() is not None


# --- fights ----------------------------------------------------------------

def _duel(game, template_id="jackal_thug"):
    """Put one hostile next to the player, alone, already fighting."""
    here = game.player.location
    for npc in list(game.engine.npcs_at(here)):
        npc.location = game.content.zone("fenline").get("relay_mast")
    npc = next(n for n in game.engine.npcs if n.template.id == template_id and n.alive)
    npc.location = here
    npc.target = game.player
    return npc


def test_hostiles_hold_their_ground_in_the_hollow():
    game = hollow_game()
    game.player.location = game.content.zone("fenline").get("potato_fields")
    npc = _duel(game)
    for _ in range(10):
        game.player.health = game.player.max_health
        npc.health = npc.template.health
        game.engine.tick()
        assert npc.location is game.player.location


def test_classic_pack_keeps_the_old_behaviour():
    content = load_pack("core")
    assert content.balance.combat.npcs_hold_ground is False
    assert all(role.holds_ground is None for role in content.roles.values())


def test_creatures_never_break_contact():
    game = hollow_game()
    hound = next(n for n in game.engine.npcs if n.template.id == "gutterhound")
    hound.health = 1
    from engine.sim.combat import should_break_contact
    assert not any(should_break_contact(hound, game.content.balance.combat, game.engine.rng) for _ in range(50))


def test_pursuers_follow_the_player():
    game = hollow_game()
    game.player.location = game.content.zone("fenline").get("potato_fields")
    hound = _duel(game, "gutterhound")
    origin = game.player.location
    destination = origin.neighbor_list()[0]
    game.engine.rng.chance = lambda p: p > 0
    game.player.location = destination
    followers = game.engine.pursue_player(origin, destination)
    assert hound in followers and hound.location is destination


def test_nobody_fights_on_neutral_ground():
    game = hollow_game()
    game.player.location = game.content.zone("fenline").get("lowgate")
    npc = _duel(game)
    assert game.engine.threats() == []
    with pytest.raises(CommandError, match="Neutral ground"):
        from engine.ui.commands import command_fire
        command_fire(game, "1")
    game.engine.tick()
    assert npc.target is None
