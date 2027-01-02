"""Facts from the repo's rules folder: cap figures by season, and the rules an answer cites."""

import json
import re
from collections.abc import Iterable
from datetime import date
from functools import cache
from pathlib import Path

DAYS_ON_WAIVERS = 2  # by-laws 5.04: other teams have 48 hours to claim him
LATE_DAYS = 3  # if he was waived after 5 PM ET (rule S17)
# How `cleared` in free_agents.csv ends while that isn't known. Then a claim on the third day can be in time.
HOUR_NOT_KNOWN = ", and nobody says if he was waived by 5 PM ET"
FIRST, SECOND = "first_apron", "second_apron"
MOST_UNLIKELY = 15  # percent of his salary (rule S11, CBA Article VII 5(b))
# The line each rule can lock a team under, from rule M4. Two lines means it depends on the move: M4 itself stands for
# sending cash, T3 depends on how the trade exception was made, and S16 on which exception paid for the claim.
LOCKS = {
    **dict.fromkeys(["L4", "S4", "S7", "S13", "T1", "T8"], (FIRST,)),
    **dict.fromkeys(["P6", "S5", "T4"], (SECOND,)),
    **dict.fromkeys(["M4", "S16", "T3"], (FIRST, SECOND)),
}
LOCKS_NEXT_SEASON = ("M4", "S16", "T1", "T3", "T4")  # rule L1, once the regular season is over
RULES = Path(__file__).resolve().parents[2] / "rules"


def day_in_words(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


@cache
def _figures() -> dict:
    return json.loads((RULES / "figures.json").read_text(encoding="utf-8"))


@cache
def _rules() -> dict:
    return {rule["id"]: rule for rule in json.loads((RULES / "rules.json").read_text(encoding="utf-8"))["rules"]}


def figures(season: str) -> dict | None:
    """The season's dollar lines, or None if they aren't set or we don't have them."""
    return _figures().get(season)


@cache
def questions() -> dict:
    """The unclear rules we have a lean on, by the name the code uses. leans.py says which are switched on."""
    return {q["id"]: q | {"rule": id_} for id_, rule in _rules().items() for q in rule.get("leans", [])}


def both_sides(question: str) -> dict:
    """What is for and against an unclear reading of a rule that we call likely, and what would settle it."""
    found = next(q for rule in _rules().values() for q in rule.get("likely", []) if q["id"] == question)
    return {key: found[key] for key in ("question", "for", "against", "would_settle", "sure_way", "second_check")}


@cache
def _outright() -> dict:
    return {one["id"]: one | {"rule": id_} for id_, rule in _rules().items() for one in rule.get("outright", [])}


def by_the_cba(point: str) -> dict:
    """What the official CBA says outright, which is enough for a firm answer by itself, and the article it's in."""
    found = _outright()[point]
    return {key: found[key] for key in ("id", "rule", "says", "article", "url")}


def cited(points: Iterable[str]) -> list[dict]:
    """What the CBA says outright on each of these points, once each."""
    return [by_the_cba(point) for point in dict.fromkeys(points)]


def all_cited(checks: Iterable[dict], others: Iterable[dict] = ()) -> list[dict]:
    """The same for a whole move: what its checks cite, and the others, once each."""
    found = [*others, *(point for check in checks for point in check.get("by_the_cba", ()))]
    return list({point["id"]: point for point in found}.values())


def is_rule(rule_id: object) -> bool:
    return isinstance(rule_id, str) and rule_id in _rules()


def cite(rule_id: str) -> dict:
    rule = _rules()[rule_id]
    return {"id": rule_id, "name": rule["name"], "kind": rule["kind"], "link": rule["sources"][0]["url"]} | {
        "not_confirmed": rule.get("not_confirmed", [])
    }


def screen_name(rule_id: str) -> str:
    """The rule's name in the words the site uses. Some names say "exception" or "hard cap", which it never does."""
    rule = _rules()[rule_id]
    return rule.get("screen_name") or rule["name"]


def explain(rule_id: str, season: str) -> str | None:
    """The rule in plain words, with this season's amounts. None if we have none, or one of its figures isn't out."""
    said = _rules()[rule_id].get("explanation")
    return fill(said["text"], figures(season)) if said else None


def fill(text: str, amounts: dict | None) -> str | None:
    """Put a season's figures where the text names them: {cap}, or {maximum_by_years.7} for one of several.

    None if one of them isn't there, or can't be written in a sentence.
    """
    missing = False

    def figure(found: re.Match) -> str:
        nonlocal missing
        value = amounts or {}
        for part in found[1].split("."):
            if isinstance(value, list):
                value = dict(enumerate(value)).get(int(part)) if part.isdigit() else None
            else:
                value = value.get(part) if isinstance(value, dict) else None
        said = _written(value)
        missing = missing or said is None
        return said or ""

    said = re.sub(r"\{([\w.]+)\}", figure, text)
    return None if missing else said


def _written(value: object) -> str | None:
    """Dollars, a day, or a list of years such as the drafts a rule covers. None for anything else."""
    if isinstance(value, int):
        return f"${value:,}"
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        day = date.fromisoformat(value)
        return f"{day:%B} {day.day}"
    if isinstance(value, list) and value and all(isinstance(one, int) and 2000 <= one < 2100 for one in value):
        *most, last = map(str, value)
        return f"{', '.join(most)} and {last}" if most else last
    return None


def season_of(day: date) -> str:
    """The league year a day falls in. The CBA (Article I, "Salary Cap Year") runs it from July 1 to June 30."""
    start = day.year if day.month >= 7 else day.year - 1
    return season_from(start)


def season_start(season: str) -> date:
    return date(int(season[:4]), 7, 1)  # see season_of


def draft_year(season: str) -> int:
    """The next draft, which is held in June at the end of the season."""
    return int(season[:4]) + 1


def season_from(year: int) -> str:
    """The season that starts in this year, the way the data writes it."""
    return f"{year}-{(year + 1) % 100:02d}"


def season_after(season: str) -> str:
    return season_of(season_start(f"{int(season[:4]) + 1}"))


def seasons_before(season: str, how_many: int) -> list[str]:
    start = int(season[:4])
    return [season_from(year) for year in range(start - 1, start - 1 - how_many, -1)]


def last_day(season: str) -> date:
    return date(int(season[:4]) + 1, 6, 30)
