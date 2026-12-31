"""The players the league has barred a team from getting, from rules/bans.json (rule L18).

It is public, so it's in the repo and not in the league's folder. It is checked each time a league is loaded.
"""

import json
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import facts

FIELDS = {"player_id", "name", "team", "announced", "last_day", "words", "url"}
REAL_TEAMS = frozenset(json.loads(Path(__file__).with_name("team_ids.json").read_text(encoding="utf-8")))
LINK = re.compile(r"https://[\w.-]+\.\w+/\S+")


@dataclass(frozen=True)
class LeagueBan:
    """last_day is the last day it holds, or None if the league gave none. words are the league's own."""

    player: str
    team: str
    announced: date
    last_day: date | None
    words: str
    link: str

    def holds_on(self, day: date) -> bool:
        return self.announced <= day and (self.last_day is None or day <= self.last_day)


def _day(value: object) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _wrong(entry: dict, teams: Collection[str], names: Mapping[str, str]) -> list[str]:
    """What is wrong with one entry. names are the league's players, to catch the id of somebody else."""
    if entry.keys() != FIELDS:
        return [f"it needs exactly these: {', '.join(sorted(FIELDS))}"]
    found = [f"{field} is missing" for field in ("name", "words") if not str(entry[field] or "").strip()]
    player, team, start, end = (entry[field] for field in ("player_id", "team", "announced", "last_day"))
    known_team = isinstance(team, str) and team in {*REAL_TEAMS, *teams}
    if not isinstance(player, str) or not re.fullmatch(r"[1-9]\d*", player):
        found.append(f"player_id {player!r} isn't an NBA id")
    elif known_team and team in teams and player not in names:  # in another league he may well be missing
        found.append(f"player_id {player} isn't in players.csv, and {team} is in this league")
    elif names.get(player, entry["name"]) != entry["name"]:
        found.append(f"player_id {player} is {names[player]}, not {entry['name']}")
    if not known_team:
        found.append(f"there is no team {team!r}")
    if not _day(start):
        found.append("announced has to be a day, such as 2026-12-19")
    if end is not None and not _day(end):
        found.append("last_day has to be a day, or null if the league gave none")
    elif _day(start) and end and _day(end) < _day(start):
        found.append("last_day is before the day it was announced")
    if not LINK.fullmatch(str(entry["url"] or "")):
        found.append("url has to be the link to the league's announcement")
    return found


def read(teams: Collection[str], names: Mapping[str, str], problems: list[str]) -> tuple[LeagueBan, ...]:
    """Every ban on the list. What is wrong with it goes in problems, which stops the league from loading."""
    try:
        listed = json.loads((facts.RULES / "bans.json").read_text(encoding="utf-8"))["bans"]
        wrong = [_wrong(entry, teams, names) for entry in listed]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problems.append(f"rules/bans.json can't be read: {error!r}")
        return ()
    found = [f"rules/bans.json, ban {i}: {what}" for i, said in enumerate(wrong, 1) for what in said]
    if found:
        problems += found
        return ()
    bans = tuple(
        LeagueBan(e["player_id"], e["team"], _day(e["announced"]), _day(e["last_day"]), e["words"], e["url"])
        for e in listed
    )
    if len({(ban.player, ban.team) for ban in bans}) < len(bans):
        problems.append("rules/bans.json has the same player and team twice")
    return bans
