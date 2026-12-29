"""Facts from the repo's rules folder: cap figures by season, and the rules an answer cites."""

import json
from datetime import date
from functools import cache
from pathlib import Path

RULES = Path(__file__).resolve().parents[2] / "rules"


@cache
def _figures() -> dict:
    return json.loads((RULES / "figures.json").read_text(encoding="utf-8"))


@cache
def _rules() -> dict:
    return {rule["id"]: rule for rule in json.loads((RULES / "rules.json").read_text(encoding="utf-8"))["rules"]}


def figures(season: str) -> dict | None:
    """The season's dollar lines, or None if they aren't set or we don't have them."""
    return _figures().get(season)


def is_rule(rule_id: str) -> bool:
    return rule_id in _rules()


def cite(rule_id: str) -> dict:
    rule = _rules()[rule_id]
    return {"id": rule_id, "name": rule["name"], "kind": rule["kind"], "link": rule["sources"][0]["url"]}


def season_of(day: date) -> str:
    """The league year a day falls in. It runs from July 1 to June 30."""
    start = day.year if day.month >= 7 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def last_day(season: str) -> date:
    return date(int(season[:4]) + 1, 6, 30)
