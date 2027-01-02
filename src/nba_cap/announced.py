"""Moves the NBA's log missed. A person adds one once the team has announced it, and it then goes through
the job like a line of the log. docs/DATA-FORMAT.md, "announced.csv", says what is in the file.
"""

import csv
import io
import json
import re
from collections.abc import Collection, Iterable
from datetime import date
from urllib.parse import urlsplit

from .data import BadData
from .judge import site
from .names import slug

FILE = "announced.csv"
COLUMNS = ("day", "kind", "team", "player_id", "name", "text", "link")
KINDS = ("waive", "claim", "signing", "conversion")
OFFICIAL = "nba.com"  # the league's site has every team's announcements too
# In a link or a title: the league's site also writes about deals that are only reported.
REPORTED = re.compile(
    r"\b(?:report(?:s|ed|edly)?|agree[sd]?|agreement|plans?|expected|intends?|sources?|rumou?rs?)\b", re.I
)
SAME_MOVE = 3  # days between the announcement and the log's day for one move
ID = re.compile(rf"Announced ({'|'.join(KINDS)}) (\S+) (\S+) (\d+)(.*)")


def is_reported(words: str) -> bool:
    """Does a title or a link say that it's a report or a plan? An injury report isn't one."""
    return bool(REPORTED.search(re.sub(r"(?i)\b(?:injury|status)[ -]reports?\b", "", words)))


def _deal(text: str) -> str:
    """The kind of deal, from the log's words. A player can sign two with one team within days."""
    found = re.search(r" to an? (.+?)\.?$", text)
    return f" {found[1]}" if found else ""


def lines(text: str, teams: Collection[str], today: str) -> list[dict[str, str]]:
    """The file as lines like the log's. Raises BadData."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise BadData([f"{FILE}: the columns are {', '.join(COLUMNS)}"])
    found, problems = [], []
    for number, row in enumerate(reader, 2):
        try:
            if None in row or not all(row.values()) or not row["player_id"].isdigit():
                raise ValueError(f"fill in {', '.join(COLUMNS)}. player_id is the NBA's number for him")
            if row["kind"] not in KINDS:
                raise ValueError(f"kind is {row['kind']!r}. It has to be one of: {', '.join(KINDS)}")
            if date.fromisoformat(row["day"]).isoformat() != row["day"]:
                raise ValueError("write days like 2026-12-26")
            if row["day"] > today:
                raise ValueError(f"{row['day']} hasn't come yet")
            if row["team"] not in teams:
                raise ValueError(f"team {row['team']} isn't in teams.csv")
            if not row["link"].startswith("https://") or site(row["link"]) != OFFICIAL:
                raise ValueError(f"link has to be the team's own announcement on {OFFICIAL}")
            if _is_only_reported(row["link"]):
                raise ValueError(
                    "link goes to the league's news, which has reported deals too. Use the team's own page"
                )
        except ValueError as why:
            problems.append(f"{FILE} line {number}: {why}")
            continue
        id_ = f"Announced {row['kind']} {row['day']} {row['team']} {row['player_id']}{_deal(row['text'])}"
        found.append({"id": id_, "slug": slug(row.pop("name"))} | row)
    if problems:
        raise BadData(problems)
    return found


def _is_only_reported(link: str) -> bool:
    """The league's own news pages, and any story whose link says that it's a report or a plan."""
    path = urlsplit(link).path.lower()
    return path.startswith("/news") or is_reported(path)


def is_same(id_: str, line: dict[str, str], log: list[dict[str, str]]) -> bool:
    """Is this line of the log the announced move? Not if he did something else in between."""
    kind, day, team, player, deal = ID.fullmatch(id_).groups()
    if (kind, team, player, deal) != (line["kind"], line["team"], line["player_id"], _deal(line["text"])):
        return False
    first, last = sorted((day, line["day"]))
    near = (date.fromisoformat(last) - date.fromisoformat(first)).days <= SAME_MOVE
    others = (one for one in log if one["player_id"] == player and one["id"] != line["id"])
    return near and not any(first < one["day"] < last for one in others)


def not_in_log(announced: Iterable[dict[str, str]], log: list[dict[str, str]]) -> list[dict[str, str]]:
    """The announced moves that the log still doesn't have. Where it has one, only the log's line counts."""
    return [one for one in announced if not any(is_same(one["id"], line, log) for line in log)]


def caught_up(records: dict[str, str], log: list[dict[str, str]]) -> dict[str, str]:
    """The records, with the log's own name added to an announced move once the log has it, so it isn't done twice."""
    known = {id_ for text in records.values() for move in json.loads(text)["moves"] for id_ in move.get("log", [])}
    changed = {}
    for day, text in records.items():
        record, added = json.loads(text), False
        for move in record["moves"]:
            for id_ in filter(ID.fullmatch, list(move.get("log", []))):
                late = [line["id"] for line in log if line["id"] not in known and is_same(id_, line, log)]
                move["log"] += late[:1]
                known.update(late[:1])
                added = added or bool(late)
        if added:
            changed[day] = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    return records | changed
