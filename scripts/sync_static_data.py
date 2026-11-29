"""Sincroniza os dados estaticos e assets da GeniusLib com um checkout da ClashKingAssets.

Uso::

    python scripts/sync_static_data.py --source ../ClashKingAssets
    python scripts/sync_static_data.py --source ../ClashKingAssets --check

O modo ``--check`` nao escreve nada: valida que o checkout de origem contem os
dados esperados e que o bundle atual da GeniusLib ja os cobre (Town Hall 19,
troops/equipment/spells novos, agregado consistente com os arquivos por secao).

A mesclagem e feita por ``_id`` (ou ``name`` quando nao ha ``_id``): itens novos
vencem, itens antigos que sumiram da origem sao preservados para nao quebrar
contratos existentes (ex.: obstaculos de terreno e skins antigas).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "geniuslib" / "static" / "assets"
STATIC_DATA_DIR = ASSETS_DIR / "static_data"
AGGREGATE_PATH = ROOT / "geniuslib" / "static" / "static_data.json"
TRANSLATIONS_PATH = ROOT / "geniuslib" / "static" / "translations.json"

# Diretorios de assets espelhados da ClashKingAssets. ``clashking`` e ``logos``
# ficam de fora: sao branding do projeto de origem, nao assets do jogo.
ASSET_DIRS = (
    "achievements",
    "bot",
    "buildings",
    "capital-base",
    "capital_house_parts",
    "chests",
    "clan_labels",
    "country-flags",
    "decorations",
    "emotes",
    "equipment",
    "fonts",
    "guardians",
    "helpers",
    "heroes",
    "icons",
    "landscape",
    "leagues",
    "magic_items",
    "magic_snacks",
    "obstacles",
    "pets",
    "player_labels",
    "resources",
    "sceneries",
    "sfx",
    "skins",
    "spells",
    "static_data",
    "traps",
    "troops",
)

# Secoes que o cliente carrega em ``StaticData`` e/ou que precisam existir no
# agregado. ``abilities`` e ``sfx`` ficam apenas em assets/static_data.
AGGREGATE_SECTIONS = (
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
)


def _load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8-sig") as fp:
        return json.load(fp)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
        fp.write("\n")


def _items(data: Any) -> list[dict]:
    if isinstance(data, dict):
        return list(data.get("items") or [])
    if isinstance(data, list):
        return list(data)
    raise ValueError(f"formato de static data inesperado: {type(data)!r}")


def _item_key(item: dict) -> Any:
    return item.get("_id", item.get("name"))


def _merge_items(old: Iterable[dict], new: Iterable[dict]) -> list[dict]:
    """Mantem a ordem da origem e reanexa itens antigos que nao existem mais."""
    new_items = list(new)
    seen = {_item_key(item) for item in new_items}
    merged = list(new_items)
    for item in old:
        key = _item_key(item)
        if key not in seen:
            merged.append(item)
            seen.add(key)
    return merged


def _section_payload(template: Any, items: list[dict]) -> Any:
    if isinstance(template, dict):
        payload = dict(template)
        payload["items"] = items
        return payload
    return items


def _find_town_hall_max(items: Iterable[dict]) -> int:
    for item in items:
        if item.get("name") == "Town Hall":
            levels = item.get("levels") or []
            return max((int(lv.get("level", 0)) for lv in levels), default=0)
    return 0


def _validate_bundle(static_data: dict, sections: dict[str, list[dict]]) -> list[str]:
    errors: list[str] = []
    th_max = _find_town_hall_max(sections.get("buildings", []))
    if th_max < 19:
        errors.append(f"Town Hall max level {th_max} < 19 (dados antigos?)")

    for section in ("troops", "equipment", "spells", "heroes", "pets"):
        if not sections.get(section):
            errors.append(f"secao ausente/vazia: {section}")

    troop_names = {item.get("name") for item in sections.get("troops", [])}
    for required in ("Totem Thrower", "Barch Squad"):
        if required not in troop_names:
            errors.append(f"troop nova ausente: {required}")

    if "Portal Pendant" not in {item.get("name") for item in sections.get("equipment", [])}:
        errors.append("equipment novo ausente: Portal Pendant")
    if "Heroic Spell" not in {item.get("name") for item in sections.get("spells", [])}:
        errors.append("spell nova ausente: Heroic Spell")

    for section in AGGREGATE_SECTIONS:
        if section not in static_data:
            errors.append(f"agregado sem secao: {section}")
            continue
        if section in sections:
            agg_keys = {_item_key(item) for item in _items({"items": static_data[section]})}
            sec_keys = {_item_key(item) for item in sections[section]}
            missing = sec_keys - agg_keys
            if missing:
                errors.append(f"agregado desatualizado em {section}: {len(missing)} itens ausentes")
    return errors


def sync_static_data(source: Path) -> dict[str, list[dict]]:
    source_static = source / "assets" / "static_data"
    if not source_static.is_dir():
        raise SystemExit(f"static_data nao encontrado em {source_static}")

    sections: dict[str, list[dict]] = {}
    source_files = sorted(source_static.glob("*.json"))
    if not source_files:
        raise SystemExit(f"nenhum JSON em {source_static}")

    for src in source_files:
        name = src.stem
        new_data = _load_json(src)
        new_items = _items(new_data)
        dst = STATIC_DATA_DIR / src.name
        old_items = _items(_load_json(dst)) if dst.exists() else []
        merged = _merge_items(old_items, new_items)
        _write_json(dst, _section_payload(new_data, merged))
        if name in AGGREGATE_SECTIONS:
            sections[name] = merged

    # Secoes que existem no agregado antigo mas nao tem arquivo proprio na origem
    # continuam disponiveis (compatibilidade).
    old_aggregate = _load_json(AGGREGATE_PATH) if AGGREGATE_PATH.exists() else {}
    for name in AGGREGATE_SECTIONS:
        if name in sections:
            continue
        if name in old_aggregate:
            sections[name] = _items({"items": old_aggregate[name]})

    aggregate = {name: sections.get(name, []) for name in AGGREGATE_SECTIONS}
    _write_json(AGGREGATE_PATH, aggregate)

    translations = source / "assets" / "translations.json"
    if translations.is_file():
        _write_json(TRANSLATIONS_PATH, _load_json(translations))

    return sections


def sync_assets(source: Path) -> None:
    source_assets = source / "assets"
    for name in ASSET_DIRS:
        src = source_assets / name
        if not src.is_dir():
            print(f"aviso: diretorio ausente na origem: {src}")
            continue
        shutil.copytree(src, ASSETS_DIR / name, dirs_exist_ok=True)

    for filename in ("manifest.json", "translations.json"):
        src = source_assets / filename
        if src.is_file():
            shutil.copy2(src, ASSETS_DIR / filename)


def check(source: Path) -> int:
    source_static = source / "assets" / "static_data"
    if not source_static.is_dir():
        raise SystemExit(f"static_data nao encontrado em {source_static}")

    source_sections = {
        path.stem: _items(_load_json(path)) for path in sorted(source_static.glob("*.json"))
    }
    current_sections = {
        path.stem: _items(_load_json(path)) for path in sorted(STATIC_DATA_DIR.glob("*.json"))
    }
    aggregate = _load_json(AGGREGATE_PATH) if AGGREGATE_PATH.exists() else {}

    errors = _validate_bundle(aggregate, current_sections)
    for name, new_items in source_sections.items():
        current_keys = {_item_key(item) for item in current_sections.get(name, [])}
        missing = {_item_key(item) for item in new_items} - current_keys
        if missing:
            errors.append(f"bundle sem {len(missing)} itens novos em {name}")

    if errors:
        print("FALHOU:")
        for error in errors:
            print(f" - {error}")
        return 1

    print(
        "OK: bundle sincronizado "
        f"(TH{_find_town_hall_max(current_sections.get('buildings', []))}, "
        f"{len(current_sections.get('troops', []))} troops, "
        f"{len(current_sections.get('equipment', []))} equipment)"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="raiz do checkout ClashKingAssets")
    parser.add_argument("--check", action="store_true", help="apenas valida, sem escrever")
    parser.add_argument("--skip-assets", action="store_true", help="nao copia imagens/sons")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f"origem invalida: {source}")

    if args.check:
        return check(source)

    sections = sync_static_data(source)
    if not args.skip_assets:
        sync_assets(source)

    errors = _validate_bundle(_load_json(AGGREGATE_PATH), sections)
    if errors:
        print("FALHOU apos sincronizar:")
        for error in errors:
            print(f" - {error}")
        return 1

    print(
        "Sincronizado: "
        f"TH{_find_town_hall_max(sections.get('buildings', []))}, "
        f"{len(sections.get('troops', []))} troops, "
        f"{len(sections.get('equipment', []))} equipment, "
        f"{len(sections.get('spells', []))} spells"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
