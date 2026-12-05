"""Product features around the game: difficulty, hints, settings, the mod scaffold."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from engine import save, settings
from engine.content import loader
from engine.scaffold import create_pack
from engine.ui.game import Game

from .conftest import CONTENT, load_pack


def hollow_game(difficulty=None, seed=4) -> Game:
    return Game(load_pack("hollow"), seed=seed, difficulty=difficulty)


def test_difficulty_scales_damage_prices_needs_and_rewards():
    easy, hard = hollow_game("easy"), hollow_game("hard")
    assert easy.engine.difficulty.name == "Wanderer"
    assert easy.engine.buy_price(100) < hard.engine.buy_price(100)
    for game in (easy, hard):
        game.player.location = game.content.zone("fenline").get("the_wire")
        for npc in list(game.engine.npcs_at(game.player.location)):
            npc.location = game.content.zone("fenline").get("relay_mast")
        for _ in range(20):
            game.engine.tick()
    assert easy.player.hunger < hard.player.hunger


def test_harder_difficulty_hurts_more():
    def damage(difficulty):
        game = hollow_game(difficulty)
        npc = next(n for n in game.engine.npcs if n.template.id == "corps_trooper")
        total = 0
        for _ in range(40):
            game.player.health = game.player.max_health
            result = game.engine.attack(npc, game.player)
            total += result.damage
        return total
    assert damage("easy") < damage("hard")


def test_unknown_difficulty_falls_back_to_normal():
    assert hollow_game("nonsense").engine.difficulty.id == "normal"


def test_packs_without_presets_get_one_normal_preset():
    content = load_pack("core")
    assert [d.id for d in content.balance.difficulties] == ["normal"]


def test_difficulty_survives_a_save():
    game = hollow_game("hard")
    path = save.save_game(game.engine, "standard", "diff")
    assert save.load_game(path).difficulty.id == "hard"


def test_hints_appear_once_and_can_be_switched_off():
    settings.put("hints", True)
    game = Game.headless(load_pack("hollow"), seed=4)
    game.welcome()
    tips = [t.plain for _b, t in game.log if t.plain.startswith("Tip:")]
    assert len(tips) == 1 and "jobs" in tips[0]
    game.execute("look")
    game.execute("look")
    later = [t.plain for _b, t in game.log if t.plain.startswith("Tip:")]
    assert len(later) == len(set(later)), "a tip repeated"
    game.execute("hints off")
    assert settings.get("hints") is False
    count = len(later)
    game.engine.hints_seen.clear()
    game.execute("look")
    assert len([t for _b, t in game.log if t.plain.startswith("Tip:")]) == count
    settings.put("hints", True)


def test_settings_tolerate_a_broken_file():
    path = save.home() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    assert settings.load() == settings.DEFAULTS
    path.write_text('{"hints": "yes please", "ascii": true, "mystery": 1}', encoding="utf-8")
    loaded = settings.load()
    assert loaded["hints"] is True and loaded["ascii"] is True and "mystery" not in loaded
    path.unlink()


@pytest.mark.parametrize("base", ["hollow", "core"])
def test_new_pack_scaffold_validates_and_is_reachable(base):
    target = Path(tempfile.mkdtemp()) / "my_mod"
    create_pack(target, CONTENT / base)
    content = loader.load(target, root=CONTENT)
    assert content.packs[-1] == "my_mod"
    assert not content.warnings
    game = Game.headless(content, seed=1)
    assert any(crossing for _loc, crossing in game.exits()), "no border into the new map"


def test_new_pack_refuses_a_folder_with_files():
    from engine.errors import ContentError

    target = Path(tempfile.mkdtemp())
    (target / "precious.txt").write_text("keep me")
    with pytest.raises(ContentError):
        create_pack(target, CONTENT / "hollow")


def test_exe_build_reads_content_beside_the_exe(monkeypatch, tmp_path):
    """In the PyInstaller build, content/ sits next to TerminalZone.exe so it stays moddable."""
    import sys

    from engine import paths

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "TerminalZone.exe"))
    assert paths.is_frozen()
    assert paths.install_root() == tmp_path.resolve()


def test_source_checkout_reads_repo_content():
    from engine import paths

    assert (paths.CONTENT_ROOT / "hollow" / "manifest.json").is_file()
