"""The editor's field catalog matches what the engine reads, so it can't drift."""

from __future__ import annotations

import dataclasses

import pytest

from engine.editor import catalog
from engine.model import balance
from engine.model.templates import TradeProfile

RULES = {
    "world_rules": balance.WorldRules, "survival_rules": balance.SurvivalRules,
    "combat_rules": balance.CombatRules, "reinforcement": balance.ReinforcementRules,
    "economy_rules": balance.EconomyRules, "population_rules": balance.PopulationRules,
    "pda_rules": balance.PdaRules, "ui_rules": balance.UiRules, "storm_rules": balance.StormRules,
    "progression_rules": balance.ProgressionRules, "difficulty": balance.Difficulty,
    "comms_rules": getattr(balance, "CommsRules", None),
    "trade_profile": TradeProfile,
}


def _keys(kind: str) -> set[str]:
    return {spec["key"] for spec in catalog.KINDS[kind]["fields"]}


@pytest.mark.parametrize("kind", sorted(catalog.ENGINE_KEYS))
def test_catalog_lists_exactly_the_fields_the_loader_accepts(kind):
    assert _keys(kind) == set(catalog.ENGINE_KEYS[kind])


@pytest.mark.parametrize("kind", sorted(k for k, cls in RULES.items() if cls is not None and k in catalog.KINDS))
def test_every_rule_the_engine_has_is_in_the_catalog(kind):
    engine = {f.name for f in dataclasses.fields(RULES[kind])}
    engine -= {"colors"} if kind != "ui_rules" else set()
    missing = engine - _keys(kind)
    extra = _keys(kind) - engine
    # a few catalog fields are spelt as the JSON has them, not as the dataclass does
    extra -= {"ranks", "colors", "stock"}
    assert not missing, f"{kind}: add {sorted(missing)} to engine/editor/catalog.py"
    assert not extra, f"{kind}: the engine doesn't read {sorted(extra)}"


def test_every_section_the_loader_reads_can_be_listed_in_a_manifest():
    from engine.content.loader import SECTIONS

    assert set(SECTIONS) == _keys("files")


def test_the_radio_is_offered_exactly_when_the_engine_has_one():
    has_radio = catalog._comms is not None
    assert ("comms_file" in catalog.KINDS) == has_radio
    assert ("notes" in catalog.COLLECTIONS) == has_radio
    assert (catalog.bundle()["comms"] is not None) == has_radio
    if has_radio:
        assert set(catalog.bundle()["comms"]["chatter"]) == set(catalog._comms.CHATTER_KINDS)
        assert all(catalog.CHATTER_HELP.get(k) for k in catalog._comms.CHATTER_KINDS)
        assert all(catalog.TRACE_HELP.get(k) for k in catalog._comms.TRACE_KINDS)
