"""Which team gets a player that several teams claim: the one with the worst record when he was waived (rule S16,
by-laws 5.05). The records are added up from the season's games, because they have to be the ones from that day.
"""

from collections import Counter
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from itertools import combinations
from typing import TYPE_CHECKING

from .facts import figures, season_of, seasons_before
from .rows import Row

if TYPE_CHECKING:
    from .data import League

FILE = "games.csv"
COLUMNS = ["day", "home", "away", "winner", "source"]
NOBODY = "none"  # in place of the teams, in the row that says through which day the results are complete
LAST_SEASON_COUNTS_UNTIL = 11, 30  # by-laws 5.05
AHEAD, BEHIND, TOSS, OPEN = "ahead", "behind", "coin toss", "open"
PLACE = {AHEAD: "worse", BEHIND: "after", TOSS: "same", OPEN: "depends"}  # where a tied team goes in the order


@dataclass(frozen=True)
class Game:
    """A regular-season game that is over. day is the day in the United States."""

    day: date
    home: str
    away: str
    winner: str


@dataclass(frozen=True)
class Results:
    games: tuple[Game, ...] = ()
    through: date | None = None  # every game up to this day is in. None if there are no results


def read(rows: list[Row], teams: Collection[str]) -> Results:
    games, ends, played = [], [], set()
    for row in rows:
        row.text("source")
        day = row.day("day")
        if row.cells["home"] == NOBODY:
            if (row.cells["away"], row.cells["winner"]) != (NOBODY, NOBODY):
                row.bad(f"the row that ends the results has {NOBODY} for home, away and winner")
            ends.append((row, day))
            continue
        home, away = (row.known(column, teams, "teams.csv") for column in ("home", "away"))
        if home == away:
            row.bad("a team can't play itself")
        winner = row.one_of("winner", (home, away))
        if day and (ends_on := (figures(season_of(day)) or {}).get("regular_season_ends")):
            starts_on = figures(season_of(day))["regular_season_starts"]
            if not starts_on <= day.isoformat() <= ends_on:
                row.bad(f"isn't in the regular season, {starts_on} to {ends_on}")
        for team in (home, away):
            if (day, team) in played:
                row.bad(f"{team} already has a game that day")
            played.add((day, team))
        if day:
            games.append((row, Game(day, home, away, winner)))
    if rows and len(ends) != 1:
        rows[-1].bad(f"the file needs one row with {NOBODY} for the teams, with the last day the results are complete")
    through = ends[0][1] if ends else None
    for row, game in games:
        if through and game.day > through:
            row.bad(f"is after {through}, the last day the results are complete")
    return Results(tuple(game for _, game in games), through)


def totals(games: Iterable[Game]) -> dict[str, tuple[int, int]]:
    """Each team's wins and losses."""
    won, lost = Counter(), Counter()
    for game in games:
        won[game.winner] += 1
        lost[game.away if game.winner == game.home else game.home] += 1
    return {team: (won[team], lost[team]) for team in sorted(won.keys() | lost.keys())}


def _share(record: tuple[int, int] | None) -> Fraction | None:
    return Fraction(record[0], sum(record)) if record and sum(record) else None


def _tie(games: list[Game], team: str, other: str, tied: Collection[str]) -> str:
    """Where other comes against team when all of these have the same record. It goes by the claiming teams' games
    against each other, and we don't know who claims, so every group with these two in it is tried."""
    rest, found = [one for one in tied if one not in (team, other)], set()
    for size in range(len(rest) + 1):
        for more in combinations(rest, size):
            group = {team, other, *more}
            theirs = totals(game for game in games if {game.home, game.away} <= group)
            mine, his = _share(theirs.get(team)), _share(theirs.get(other))
            if not theirs:
                found.add(TOSS)
            elif mine is None or his is None:  # the by-laws don't say what happens to one who hasn't played the others
                found.add(OPEN)
            else:
                found.add(TOSS if his == mine else AHEAD if his < mine else BEHIND)
    return found.pop() if len(found) == 1 else OPEN


def _nobody() -> dict[str, list]:
    """Every place in the order, with nobody in it yet. after has the tied teams that come behind this one."""
    return {place: [] for place in ("worse", "same", "depends", "after", "unknown")}


def _order(games: list[Game], team: str, others: Collection[str]) -> dict[str, list[str]]:
    """The other teams by where they come against this one. A team that hasn't played is in unknown."""
    records = totals(games)
    shares = {one: _share(records.get(one)) for one in (team, *others)}
    mine, order = shares[team], _nobody()
    tied = [one for one in others if mine is not None and shares[one] == mine]
    for one in sorted(others, key=lambda one: (shares[one] or 0, one)):
        if mine is None or shares[one] is None:
            order["unknown"].append(one)
        elif shares[one] < mine:
            order["worse"].append(one)
        elif one in tied:
            order[PLACE[_tie(games, team, one, tied)]].append(one)
    return order


def _by_last_seasons_wins(league: "League", team: str, others: Collection[str]) -> dict[str, list[str]]:
    """We don't keep last season's games. Everyone played 82, so wins will do, but a tie stays open."""
    season = seasons_before(league.season, 1)[0]
    wins = {one: league.team_results.get((one, season)) for one in (team, *others)}
    mine, order = wins[team], _nobody()
    for one in sorted(others, key=lambda one: (wins[one].wins if wins[one] else 0, one)):
        if not mine or not wins[one]:
            order["unknown"].append(one)
        elif wins[one].wins <= mine.wins:
            order["worse" if wins[one].wins < mine.wins else "depends"].append(one)
    return order


def _named(league: "League", team: str, order: dict[str, list[str]], games: Iterable[Game]) -> dict[str, list[dict]]:
    """The order with each team's name, and its record in these games."""
    records = totals(games)
    mine = _share(records.get(team))
    return {
        place: [
            {
                "id": one,
                "name": league.teams[one].full_name,
                "record": "{}-{}".format(*records[one]) if one in records else None,
                "same_record": mine is not None and _share(records.get(one)) == mine,
            }
            for one in those
        ]
        for place, those in order.items()
    }


def who_first(league: "League", team: str, old_team: str, waived: date, *, made_up_waiver: bool = False) -> dict:
    """The teams that would get him before this one if they claim him too. Through November 30 it goes by last season.

    We don't know the hour he was waived, so his day's own games are left out. with_that_day is the order with them, if
    that is another one. A made_up_waiver hasn't happened, so results that stop early can still change.
    """
    this = waived > date(int(league.season[:4]), *LAST_SEASON_COUNTS_UNTIL)
    about = {"rule": "S16", "standings": "this season" if this else "last season", "through": None, "record": None}
    about |= {"older": False, "can_change": False, "with_that_day": None}
    others = [one for one in league.teams if one not in (team, old_team)]
    if not this:
        return about | _named(league, team, _by_last_seasons_wins(league, team, others), ())
    games = [game for game in league.results.games if season_of(game.day) == league.season]
    before = [game for game in games if game.day < waived]
    if not before:
        return about | _nobody()
    order = _order(before, team, others)
    needed = waived - timedelta(days=1)
    if amounts := figures(league.season):
        needed = min(needed, date.fromisoformat(amounts["regular_season_ends"]))
    through = min(needed, league.results.through)
    late = through < needed
    about |= {
        "through": through.isoformat(),
        "older": late and not made_up_waiver,
        "can_change": late and made_up_waiver,
    }
    about |= {"record": "{}-{}".format(*totals(before).get(team, (0, 0)))} | _named(league, team, order, before)
    if league.results.through >= waived:
        until = [game for game in games if game.day <= waived]
        after = _order(until, team, others)
        if any(set(after[place]) != set(order[place]) for place in order):
            about["with_that_day"] = _named(league, team, after, until)
    return about
