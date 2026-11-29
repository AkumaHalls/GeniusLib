"""Valida o bundle de dados estaticos sincronizado com a ClashKingAssets.

Os testes nao dependem de rede: leem os JSONs versionados no pacote e garantem
que o agregado (usado pelo client) esta coerente com os arquivos por secao.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "geniuslib" / "static" / "assets" / "static_data"
AGGREGATE = ROOT / "geniuslib" / "static" / "static_data.json"
TRANSLATIONS = ROOT / "geniuslib" / "static" / "translations.json"


def _load(path: Path):
    with open(path, encoding="utf-8-sig") as fp:
        return json.load(fp)


def _items(section: str) -> list[dict]:
    data = _load(ASSETS / f"{section}.json")
    return data["items"] if isinstance(data, dict) else data


def test_static_data_files_have_no_bom():
    for path in (AGGREGATE, TRANSLATIONS):
        assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), f"BOM em {path.name}"


def test_town_hall_19_is_present():
    town_hall = next(item for item in _items("buildings") if item["name"] == "Town Hall")
    levels = [level["level"] for level in town_hall["levels"]]
    assert 19 in levels
    assert max(levels) >= 19


def test_new_game_content_is_present():
    troops = {item["name"] for item in _items("troops")}
    equipment = {item["name"] for item in _items("equipment")}
    spells = {item["name"] for item in _items("spells")}

    assert {"Totem Thrower", "Barch Squad", "P.E.K.K.A Titan Squad"} <= troops
    assert "Portal Pendant" in equipment
    assert "Heroic Spell" in spells


def test_aggregate_matches_section_files():
    aggregate = _load(AGGREGATE)
    for section in (
        "buildings",
        "troops",
        "heroes",
        "pets",
        "equipment",
        "spells",
        "traps",
        "guardians",
        "emotes",
        "star_bonus",
    ):
        section_keys = {item.get("_id", item.get("name")) for item in _items(section)}
        aggregate_keys = {item.get("_id", item.get("name")) for item in aggregate[section]}
        assert section_keys <= aggregate_keys, f"agregado sem itens de {section}"


def test_required_aggregate_sections_exist():
    aggregate = _load(AGGREGATE)
    required = {
        "buildings",
        "traps",
        "troops",
        "guardians",
        "spells",
        "heroes",
        "pets",
        "equipment",
        "emotes",
        "decorations",
        "obstacles",
        "sceneries",
        "skins",
        "capital_house_parts",
        "helpers",
        "battle_modifiers",
        "war_leagues",
        "league_tiers",
        "star_bonus",
        "builder_leagues",
        "capital_leagues",
        "magic_items",
        "magic_snacks",
        "player_labels",
        "clan_labels",
        "locales",
        "chests",
        "resources",
        "achievements",
    }
    assert required <= set(aggregate)


def test_cwl_backgrounds_are_bundled():
    backgrounds = ROOT / "geniuslib" / "static" / "assets" / "leagues" / "cwl-backgrounds"
    expected = {"bronze", "silver", "gold", "crystal", "master", "champion", "titan", "legend"}
    assert {path.stem for path in backgrounds.glob("*.webp")} == expected
