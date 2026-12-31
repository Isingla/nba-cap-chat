"""Moves with a fact that is still being checked, and what happens when a later run looks at one again.

The whole move is worked out again from the day before it, with what the sources say now. The new version replaces the
old one only if it's at least as good: everything that was confirmed is still there, and no number has a weaker source.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

from .data import League
from .day import Done, rows
from .judge import SOURCES
from .records import build

CHECKING = "being checked"
# A fact's row, and the column that says it isn't sure. Only these files can say so.
ROWS = {
    "salaries.csv": (("player_id", "season", "cap_hit"), "checking"),
    "exceptions.csv": (("team", "season", "exception"), "unclear"),
    "picks.csv": (("team", "year", "round"), "unclear"),
}
ABOUT_THE_CHECK = ("state", "sources", "checked", "rule", "note")  # the rest of a fact is what it changes


@dataclass(frozen=True)
class Open:
    """One recorded move that isn't settled. number is its place in that day's record."""

    day: str
    number: int
    move: dict
    facts: list[dict]

    @property
    def log(self) -> list[str]:
        return self.move.get("log", [])


def still_open(files: dict[str, str], records: dict[str, str]) -> list[Open]:
    """The moves with a fact that is still being checked, and that no later move has replaced."""
    found = []
    for day, text in sorted(records.items()):
        for number, move in enumerate(json.loads(text)["moves"]):
            if facts := [fact for fact in move["facts"] if fact["state"] == CHECKING and _row(fact, files)]:
                found.append(Open(day, number, move, facts))
    return found


def _written(fact: dict) -> dict[str, str]:
    cells = fact.get("add") or fact.get("change", {}) | fact.get("to", {})
    return {column: str(value) for column, value in cells.items()}


def _row(fact: dict, files: dict[str, str]) -> dict[str, str] | None:
    """The row that still says what this fact wrote, or None. A record by hand can name a row by only some columns."""
    if fact["file"] == "hard_caps.csv" and "remove" in fact:  # the team stopped showing as having none
        gone = {column: str(value) for column, value in fact["remove"].items() if column in ("team", "season")}
        return gone if "team" in gone and not rows(files, "hard_caps.csv", **gone) else None
    if fact["file"] not in ROWS or "remove" in fact:
        return None
    columns, flag = ROWS[fact["file"]]
    cells = _written(fact)
    fits = rows(files, fact["file"], **{column: cells[column] for column in columns if column in cells})
    return next((row for row in fits if row[flag] and cells.get(flag, "") in row[flag]), None)


def in_words(one: Open, files: dict[str, str], league: League) -> tuple[list[str], int]:
    """What is still being checked in a move, and how many picks. There can be dozens of those."""
    found, picks = [], 0
    for fact in one.facts:
        row = _row(fact, files) or {}
        if fact["file"] == "picks.csv":
            picks += 1
            continue
        team = league.teams[row["team"]].name
        if fact["file"] == "salaries.csv":
            amount = f"${int(row['cap_hit']):,} from {row['checking']}" if row["cap_hit"] else "no amount yet"
            name = league.players[row["player_id"]].name
            said = f"{name}'s {row['season']} pay from the {team}, {amount}"
        elif fact["file"] == "exceptions.csv":
            said = f"The {row['exception']} exception of the {team}"
        else:
            said = f"If the {team} are locked under an apron"
        found.append(". ".join(filter(None, [said, fact.get("note")])))
    return found, picks


def look_again(
    one: Open, start: dict[str, str], records: dict[str, str], redo: Callable[[dict[str, str]], Done | None]
) -> tuple[dict[str, str], Done] | None:
    """The records with a better version of this move, or None if there isn't one. redo works the move out from the
    records before it. Raises BadData if the better version is there and a later move rests on the old one."""
    moves = json.loads(records[one.day])["moves"]
    before = {day: text for day, text in records.items() if day < one.day}
    if one.number:
        before[one.day] = _text(moves[: one.number])
    done = redo(before)
    if done is None or not _better(one.move, done.move):
        return None
    done.move["log"] = one.log
    moves[one.number] = done.move
    after = records | {one.day: _text(moves)}
    build(start, after)
    return after, done


def _text(moves: list[dict]) -> str:
    return json.dumps({"moves": moves}, indent=2, ensure_ascii=False) + "\n"


def _better(old: dict, new: dict) -> bool:
    ours, theirs = ([_changes(fact) for fact in move["facts"]] for move in (old, new))
    states = [fact["state"] for fact in new["facts"]]
    if theirs == ours and states == [fact["state"] for fact in old["facts"]]:
        return False
    sure = [facts for facts, state in zip(theirs, states, strict=True) if state != CHECKING]
    for fact in old["facts"]:
        if fact["state"] != CHECKING:
            if _changes(fact) not in sure:
                return False
        elif fact["file"] == "salaries.csv" and not any(_as_good(fact, other) for other in new["facts"]):
            return False
    return True


def _changes(fact: dict) -> dict:
    """What a fact does to the data, with every value as text."""
    return json.loads(json.dumps({k: v for k, v in fact.items() if k not in ABOUT_THE_CHECK}), parse_int=str)


def _as_good(old: dict, new: dict) -> bool:
    """Is it the same season of his pay, with nothing left out and no weaker source?"""
    if new["file"] != old["file"]:
        return False
    was, now = _written(old), _written(new)
    if any(was.get(column) != now.get(column) for column in ("player_id", "season", "team")):
        return False
    if any(value and not now.get(column) for column, value in was.items() if column != "checking"):
        return False
    source = {"": -1} | {name: place for place, name in enumerate(SOURCES)}
    return source[now.get("checking", "")] <= source[was.get("checking", "")]
