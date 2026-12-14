"""Offline, data-only weapon catalogue. No network calls or save-file writes."""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
from typing import Iterable


_DEFAULT_PATH = Path(__file__).with_name("catalog.json")


@lru_cache(maxsize=4)
def _read_catalog(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    for section in ("weapons", "inscriptions", "prefixes"):
        if not isinstance(data.get(section), list):
            raise ValueError("Invalid catalogue section: " + section)
    return data


def load_catalog(path: str | Path | None = None) -> dict:
    """Return an independent JSON-compatible catalogue with stable integer IDs."""
    return deepcopy(_read_catalog(str(Path(path or _DEFAULT_PATH).resolve())))


def _rows(section: str) -> list[dict]:
    return _read_catalog(str(_DEFAULT_PATH.resolve()))[section]


def _matches(row: dict, query: str) -> bool:
    needle = str(query).strip().casefold()
    text = " ".join(str(row.get(k, "")) for k in
                    ("id", "name", "description", "quality", "type"))
    return not needle or needle in text.casefold()


def list_weapons(query: str = "", weapon_type: str | None = None) -> list[dict]:
    return [deepcopy(row) for row in _rows("weapons")
            if _matches(row, query) and (weapon_type is None or row.get("type") == weapon_type)]


def get_weapon(weapon_id: int) -> dict:
    return get_entry("weapons", weapon_id)


def get_entry(section: str, entry_id: int) -> dict:
    """Unknown IDs are deliberately preserved, never silently replaced or removed."""
    aliases = {"weapon": "weapons", "inscription": "inscriptions", "prefix": "prefixes"}
    section = aliases.get(section, section)
    if section not in ("weapons", "inscriptions", "prefixes"):
        raise ValueError("Unknown catalogue section: " + section)
    number = int(entry_id)
    for row in _rows(section):
        if row["id"] == number:
            return deepcopy(row)
    label = {"weapons": "武器", "inscriptions": "词条", "prefixes": "前缀"}[section]
    return {"id": number, "name": f"未收录{label} {number}", "description": "保留存档原值",
            "known": False, "weapon_ids": None, "exclude_ids": []}


def inscription_compatibility(inscription_id: int, weapon_id: int | None = None,
                              selected_ids: Iterable[int] = ()) -> dict:
    row = get_entry("inscriptions", inscription_id)
    reasons: list[str] = []
    unknown = not row.get("known", True)
    if unknown:
        return {"compatible": None, "reasons": ["当前数据库未收录此词条；保留原值"]}
    if not row.get("available", True):
        reasons.append("游戏数据标记为不投放")
    allowed = row.get("weapon_ids")
    if weapon_id is not None:
        if not get_weapon(weapon_id).get("known", True):
            unknown = True
        elif allowed is not None and int(weapon_id) not in allowed:
            reasons.append("不适用于此武器")
    selected = {int(value) for value in selected_ids}
    if int(inscription_id) in selected:
        reasons.append("已存在同一词条")
    conflicts = selected.intersection(row.get("exclude_ids", []))
    for other_id in selected:
        if int(inscription_id) in get_entry("inscriptions", other_id).get("exclude_ids", []):
            conflicts.add(other_id)
    if conflicts:
        reasons.append("与已有词条互斥：" + "、".join(str(i) for i in sorted(conflicts)))
    return {"compatible": False if reasons else (None if unknown else True), "reasons": reasons}


def search_inscriptions(query: str = "", weapon_id: int | None = None,
                        quality: str | int | None = None, selected_ids: Iterable[int] = (),
                        include_incompatible: bool = False,
                        include_unavailable: bool = False) -> list[dict]:
    """Filter by text/ID, Chinese quality or integer type, and compatibility."""
    selected = tuple(selected_ids)
    results = []
    for source in _rows("inscriptions"):
        if not _matches(source, query):
            continue
        if quality is not None and quality not in (source["quality"], source["type"]):
            continue
        if not include_unavailable and not source.get("available", True):
            continue
        state = inscription_compatibility(source["id"], weapon_id, selected)
        if state["compatible"] is False and not include_incompatible:
            continue
        row = deepcopy(source)
        row.update(state)
        results.append(row)
    return results


def list_prefixes(weapon_id: int | None = None, query: str = "",
                  include_incompatible: bool = False) -> list[dict]:
    result = []
    for source in _rows("prefixes"):
        if not _matches(source, query):
            continue
        allowed = source.get("weapon_ids")
        known_weapon = weapon_id is None or get_weapon(weapon_id).get("known", True)
        compatible = None if not known_weapon else (
            weapon_id is None or allowed is None or int(weapon_id) in allowed)
        if compatible is False and not include_incompatible:
            continue
        row = deepcopy(source)
        row["compatible"] = compatible
        result.append(row)
    return result


def search_catalog(query: str = "") -> dict:
    return {"weapons": list_weapons(query),
            "inscriptions": search_inscriptions(query, include_incompatible=True,
                                                 include_unavailable=True),
            "prefixes": list_prefixes(query=query, include_incompatible=True)}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Search the offline weapon catalogue")
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--weapon", type=int)
    args = parser.parse_args()
    result = search_inscriptions(args.query, weapon_id=args.weapon) if args.weapon else search_catalog(args.query)
    print(json.dumps(result, ensure_ascii=False, indent=2))
