"""Testes do upgrade tracker com dados estaticos (TH19 e custos reais)."""

import json
from pathlib import Path

from geniuslib.upgrade_tracker import (
    _static_upgrade_costs,
    get_max_level_for_townhall,
    get_th_upgrade_summary,
)

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "geniuslib" / "static" / "assets" / "static_data"


def _load(section: str) -> list[dict]:
    with open(ASSETS / f"{section}.json", encoding="utf-8") as fp:
        data = json.load(fp)
    return data["items"]


def _item(section: str, name: str) -> dict:
    return next(item for item in _load(section) if item["name"] == name)


class FakeUnit:
    def __init__(self, name: str, static_data: dict, level: int):
        self.name = name
        self._static_data = static_data
        self.level = level
        self.max_level = len(static_data.get("levels") or [])


class FakePlayer:
    def __init__(self, town_hall: int, **kwargs):
        self.tag = "#TEST"
        self.town_hall = town_hall
        self.buildings = kwargs.get("buildings", [])
        self.troops = kwargs.get("troops", [])
        self.heroes = kwargs.get("heroes", [])
        self.spells = kwargs.get("spells", [])
        self.pets = kwargs.get("pets", [])


def test_town_hall_19_uses_static_max_levels():
    barbarian = FakeUnit("Barbarian", _item("troops", "Barbarian"), level=13)
    assert get_max_level_for_townhall(barbarian, 18) == 13
    assert get_max_level_for_townhall(barbarian, 19) == 14


def test_building_cost_comes_from_static_data():
    cannon_data = _item("buildings", "Cannon")
    cannon = FakeUnit("Cannon", cannon_data, level=20)
    cost = _static_upgrade_costs(cannon, "building", 20, 21)
    assert cost is not None
    assert cost.gold == 3_000_000
    assert cost.time_seconds == 129_600


def test_dark_elixir_bucket():
    minion_data = _item("troops", "Minion")
    minion = FakeUnit("Minion", minion_data, level=1)
    cost = _static_upgrade_costs(minion, "troop", 1, 2)
    assert cost is not None
    assert cost.dark_elixir > 0
    assert cost.elixir == 0


def test_summary_targets_th19_from_static_data():
    barbarian = FakeUnit("Barbarian", _item("troops", "Barbarian"), level=13)
    cannon = FakeUnit("Cannon", _item("buildings", "Cannon"), level=20)
    player = FakePlayer(18, troops=[barbarian], buildings=[cannon])

    summary = get_th_upgrade_summary(player, target_th=19)

    by_name = {upgrade.name: upgrade for upgrade in summary.upgrades}
    assert by_name["Cannon"].to_level == 21
    assert by_name["Cannon"].gold == 3_000_000
    assert by_name["Barbarian"].to_level == 14
    assert summary.total_time_seconds > 0
