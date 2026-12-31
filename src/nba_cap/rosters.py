"""Compare where a site has every player with where we have him, because the NBA's log misses some signings.

A difference never changes a roster. Only an announcement does (announced.py).
"""

from collections.abc import Collection, Iterable
from datetime import date, timedelta
from typing import NamedTuple

from .data import League

EVERY = 7  # days between two comparisons
CATCHING_UP = 3  # days a site can take to show a move that the log has


class Comparison(NamedTuple):
    """One time that every roster was compared."""

    day: str
    different: set[str]
    before: set[str]  # what already was different the time before


def is_due(today: str, last: Comparison | None) -> bool:
    """A new difference is looked at again the next day, because the log can be a day behind the site."""
    if not last or last.day <= _days_before(today, EVERY):
        return True
    return last.day < today and bool(last.different - last.before)


def _days_before(day: str, days: int) -> str:
    return (date.fromisoformat(day) - timedelta(days=days)).isoformat()


def just_moved(lines: Iterable[tuple[str, ...]], today: str) -> set[str]:
    """Who moved in the last days. Each line starts with a move's player and day. The end of a 10-day deal needs a line
    of its own, because the log has none. The private repo's replay_rosters.py also gives each move's text."""
    since = _days_before(today, CATCHING_UP)
    return {player for player, day, *_ in lines if day >= since}


def different(league: League, source: str, rows: Iterable[dict[str, str]], moved: Collection[str]) -> dict[str, str]:
    """What to say about each player who isn't where we have him, by his id, or by his name if he fits nobody."""
    ours = {s.player: s.team for s in league.salaries if s.season == league.season and s.status != "waived"}
    found, seen = {}, set()
    for row in rows:
        player, there, here = row["player_id"], row["team"], ours.get(row["player_id"])
        seen.add(player)
        if here == there or player in moved:
            continue
        what = f"{source} has {row['name']} on the {league.teams[there].name}, and "
        if not player:
            found[row["name"]] = what + "his name fits no player we have, or more than one"
        elif here:
            found[player] = what + f"we have him on the {league.teams[here].name}"
        else:
            found[player] = what + "we have him on no team"
    for player in sorted(ours.keys() - seen - set(moved), key=int):
        team = league.teams[ours[player]].name
        found[player] = f"We have {league.players[player].name} on the {team}, and {source} has him on no team"
    return found
