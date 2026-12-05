"""Player-facing behaviour, driven through the same execute() the terminal uses."""
from __future__ import annotations

import json
import shutil

import pytest

from engine.content import loader
from engine.sim import pda
from engine.ui.game import Game
from tools.screenshot import screenshot

from .conftest import CONTENT, load_pack


def new_game(pack="core", seed=3) -> Game:
    return Game.headless(load_pack(pack), seed=seed)


def last_lines(game: Game, n: int = 6) -> str:
    return "\n".join(text.plain for _batch, text in game.log[-n:])


def test_move_by_number_and_name():
    game = new_game()
    first, _ = game.exits()[0]
    game.execute("go 1")
    assert game.player.location is first
    game.execute("go rookie village")
    assert game.player.location.id == "rookie_village"


def test_bad_exit_lists_numbered_exits():
    game = new_game()
    game.execute("go 9")
    assert "Exits: 1." in last_lines(game)


def test_unknown_verb_suggests_a_correction():
    game = new_game()
    game.execute("inventroy")
    assert "Did you mean 'inventory'" in last_lines(game)


def test_target_people_by_number():
    game = new_game()
    present = game.present()
    assert game.npc_here("1") is present[0]
    assert game.npc_here(str(len(present))) is present[-1]


def test_shooting_a_neutral_needs_confirmation():
    game = new_game()
    friendly = next(n for n in game.present() if not game.engine.is_hostile_to_player(n))
    index = game.present().index(friendly) + 1
    health = friendly.health
    game.execute(f"fire {index}")
    assert friendly.health == health, "fired without confirmation"
    assert "Repeat the command" in last_lines(game)
    game.execute(f"fire {index}")
    assert friendly.health < health or not friendly.alive


def test_first_contact_gives_the_player_a_turn():
    game = new_game()
    engine = game.engine
    # Plant a hostile NPC on the player's node who has not seen them yet.
    hostile = next(n for n in engine.npcs if engine.is_hostile_to_player(n) and n.role.can_move)
    hostile.location = game.player.location
    hostile.target = None
    report = engine.tick()
    assert hostile in report.spotted or hostile.target is not game.player
    assert not any(a.attacker is hostile for a in report.attacks_on_player)


def test_armour_layers_by_slot():
    game = new_game()
    player = game.player
    player.inventory.add(game.content.make_item("leather_jacket"))
    player.wear_best_armor()
    slots = {item.definition.armor.slot for item in player.worn_items()}
    assert slots == {"head", "body"}
    # 50% mask over a 10% jacket: 45% gets through.
    assert player.rad_protection == pytest.approx(0.55)


def test_selling_worn_armour_takes_it_off():
    game = new_game()
    mask = game.player.inventory.find("gasmask")
    game.player.inventory.remove(mask)
    assert game.player.worn_items() == []
    assert game.player.rad_protection == 0


def test_pda_only_hears_nearby_gunfire():
    game = new_game()
    engine = game.engine
    far = max(engine.zone, key=lambda loc: engine.zone.distance(game.player.location_id, loc.id) or 0)
    engine.pda.log(pda.COMBAT, "far shots", far.map_id, location_id=far.id)
    engine.pda.log(pda.COMBAT, "near shots", far.map_id, location_id=game.player.location_id)
    engine.pda.log(pda.DEATH, "a death far away", far.map_id, location_id=far.id)
    texts = [event.text for event in engine.player_feed(50)]
    assert "near shots" in texts
    assert "a death far away" in texts
    assert "far shots" not in texts


def test_trading_is_numbered_and_blocked_in_combat():
    game = new_game()
    game.execute("trade")
    money = game.player.money
    game.execute("buy 2")  # second line on the board
    assert game.player.money < money
    hostile = next(n for n in game.engine.npcs if game.engine.is_hostile_to_player(n))
    hostile.location = game.player.location
    game.execute("buy 1")
    assert "bullets are flying" in last_lines(game)


def test_quit_needs_confirmation():
    game = new_game()
    game.execute("quit")
    assert game.running
    game.execute("quit")
    assert not game.running


@pytest.mark.parametrize("size", [(80, 22), (100, 30), (160, 50)])
@pytest.mark.parametrize("commands", [[], ["map"], ["inv"], ["talk 1"], ["trade"], ["help"], ["status"], ["pda"]])
def test_screen_renders_at_common_sizes(size, commands):
    text = screenshot("core", commands, *size)
    lines = text.splitlines()
    assert len(lines) <= size[1]
    assert all(len(line) <= size[0] for line in lines)
    assert "HP" in lines[-1]


def test_pack_without_map_positions_still_draws(tmp_path):
    pack = tmp_path / "core"
    shutil.copytree(CONTENT / "core", pack)
    for path in (pack / "maps").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for location in data["locations"]:
            location.pop("pos", None)
            location.pop("map_label", None)
        path.write_text(json.dumps(data), encoding="utf-8")
    game = Game.headless(loader.load(pack), seed=1)
    game.execute("map")
    view, _title, _full = game.current_view()
    from rich.console import Console
    import io

    console = Console(file=io.StringIO(), width=120, color_system=None)
    console.print(view(116, 30))
    assert "Rookie Village" in console.file.getvalue()


def test_drawing_on_a_checkpoint_guard_steps_up_and_fires():
    """Regression: 'Draw on him' at a restricted node used to crash."""
    game = new_game()
    engine = game.engine
    zone = engine.zone
    mill, bridge = zone.get("mill"), zone.get("bridge")
    game.player.location = mill
    guard = next(n for n in engine.npcs if n.faction == bridge.owner)
    guard.location = bridge
    for npc in engine.npcs_at(bridge):
        if npc is not guard:
            npc.location = zone.get("farm")
    game.execute("go bridge")
    assert game.conversation is not None
    attack_index = next(
        i for i, option in enumerate(game.conversation.options, 1) if option.action == "attack"
    )
    health = guard.health
    game.execute(str(attack_index))
    assert game.player.location is bridge
    assert guard.health < health or not guard.alive


def test_paying_a_border_toll_clears_both_checkpoints():
    """One bribe buys the whole crossing, not just the near-side gate."""
    game = new_game()
    engine = game.engine
    zone = engine.zone
    checkpoint = zone.get("checkpoint")
    approach = checkpoint.neighbor_list()[0]
    game.player.location = approach
    game.player.money = 500
    guard = next(n for n in engine.npcs if n.faction == checkpoint.owner)
    guard.location = checkpoint
    for npc in engine.npcs_at(approach):
        npc.location = zone.get("farm")  # Clear the way so nobody shoots the player's back.
    game.execute("go checkpoint")
    assert game.conversation is not None
    pay_index = next(
        i for i, option in enumerate(game.conversation.options, 1) if option.action == "pay"
    )
    game.execute(str(pay_index))
    far_side = game.content.resolve_transition(checkpoint)
    assert game.player.has_passage(checkpoint)
    assert game.player.has_passage(far_side)


def test_retreating_npc_avoids_hostile_turf():
    """Breaking contact uses the same 'would I walk in there' rule as movement."""
    game = new_game()
    engine = game.engine
    zone = engine.zone
    guard = next(n for n in engine.npcs if n.role.avoid_hostile_owned_nodes)
    hostile_owner = next(
        (loc for loc in zone.locations.values()
         if loc.owner and engine.content.factions.is_hostile(loc.owner, guard.faction)),
        None,
    )
    if hostile_owner is None:
        pytest.skip("pack has no turf hostile to this NPC")
    safe = next(
        loc for loc in hostile_owner.neighbor_list()
        if not (loc.owner and engine.content.factions.is_hostile(loc.owner, guard.faction))
    )
    origin = next(
        loc for loc in zone.locations.values()
        if hostile_owner in loc.neighbor_list() and safe in loc.neighbor_list()
    ) if any(
        hostile_owner in loc.neighbor_list() and safe in loc.neighbor_list()
        for loc in zone.locations.values()
    ) else None
    if origin is None:
        pytest.skip("no node borders both hostile and safe ground")
    guard.location = origin
    view = engine._world_view(guard.map_id)
    for _ in range(50):
        assert engine.brain.retreat_target(guard, view) is not hostile_owner
