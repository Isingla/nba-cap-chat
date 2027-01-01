"""Rule L1: from the day after the regular season to June 30, most moves that lock a team under an apron need it to fit
under next season's too, and to stay there.

Article VII 2(e)(3) says how to count before July 1. Next season's cap and aprons are taken to be this season's, every
option is picked up, and nobody else moves. The total has next season's contracts and dead money, with their unlikely
bonuses and minimum top-ups (rule M3). Holds, empty roster spots and two-way players aren't in it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import inf

from .bonuses import Arrival
from .data import League, Salary
from .dates import after_season
from .facts import MOST_UNLIKELY, season_after
from .matching import Amount, Doubt, Range
from .unconfirmed import next_bonus_guess, next_bonus_is_open, salary_ranges

OFFERS = {
    "rule": "L1",
    "what": "offers for next season that a team makes in June, to its own free agents or a draft pick",
    "changes": ["next_season"],
}


@dataclass(frozen=True)
class NextSeason:
    """A team's apron salary next season, right after a move. options has everyone whose option isn't picked up yet."""

    season: str
    apron: Amount
    options: tuple[dict, ...]

    def plain(self) -> dict:
        """For the answer. with_line adds the line it has to stay under, once the way it matches is settled."""
        missing = [r.doubt.what for r in self.apron.ranges if r.doubt.missing]
        return {
            "rule": "L1",
            "season": self.season,
            "line": None,
            "line_amount": None,
            "by_promise": False,
            "room": None,
            "apron_salary": {"amount": None if missing else self.apron.usual, "at_least": self.apron.usual},
            "missing": missing,
            "options_counted": list(self.options),
        }


def _pay(league: League, row: Salary, amounts: dict) -> int | None:
    """What he counts for. A deal set as a share of next season's cap goes by this season's."""
    if row.cap_hit is not None or not row.share_of_cap:
        return row.cap_hit
    return round(amounts["cap"] * max(row.share_of_cap) / 100)


def _extras(league: League, row: Salary, pay: int | None, amounts: dict) -> tuple[int, list[Range]]:
    """His unlikely bonuses and his minimum top-up."""
    name = f"{league.players[row.player].name}'s"
    now = next(
        (
            s
            for s in league.salaries
            if (s.player, s.season, s.status == "waived") == (row.player, league.season, row.status == "waived")
            and (s.team == row.team or row.status != "waived")
        ),
        None,
    )
    found, ranges = row.min_top_up or 0, []
    if row.min_top_up is None and now and now.status != "two-way" and now.min_top_up != 0:
        # The gap to a two-year veteran's minimum gets smaller each season, and only a free agent's new deal has one.
        # If this season's isn't known either, it lifts him to that minimum at most.
        most = max(0, amounts["full_minimum_by_years"][2] - (pay or 0)) if now.min_top_up is None else now.min_top_up
        if most:
            what = Doubt("M3", f"{name} minimum top-up in {row.season}", missing=True)
            ranges.append(Range(what, up=most))
    if row.unlikely_bonus is not None:
        return found + row.unlikely_bonus, ranges
    if row.status == "waived":  # he can't earn one
        return found, ranges
    guess = next_bonus_guess(row, now)
    most = inf if pay is None else pay * MOST_UNLIKELY // 100
    if guess is None or next_bonus_is_open(league, row.player):
        what = Doubt("M3", f"{name} unlikely bonuses in {row.season}", missing=True)
        ranges.append(Range(what, down=guess or 0, up=max(0, most - (guess or 0))))
    return found + (guess or 0), ranges


def total(league: League, team: str, amounts: dict, arrivals: Sequence[Arrival] = ()) -> NextSeason | None:
    """league is the one after the move, and arrivals are the players it brought. None before the season is over."""
    if not after_season(league.day, amounts):
        return None
    later = season_after(league.season)
    usual, ranges, options = 0, [], []
    for row in (s for s in league.salaries if (s.team, s.season) == (team, later) and s.status != "two-way"):
        name, pay = league.players[row.player].name, _pay(league, row, amounts)
        more, unsure = _extras(league, row, pay, amounts)
        usual += (pay or 0) + more
        if pay is None:
            ranges.append(Range(Doubt("M2", f"{name}'s {later} salary", missing=True), up=inf))
        ranges += [*salary_ranges(league, row), *unsure]
        if row.option and "picked up" not in row.option and row.status == "active":
            options.append(
                {"player": row.player, "name": name, "option": row.option.partition(" option")[0] + " option"}
            )
    for bonus in (a.trade_bonus for a in arrivals if a.trade_bonus.ranges):
        # Next season's share is never more than this season's, but which season gets what may not be known.
        adds, up = bonus.seasons.get(later, 0), sum(r.up for r in bonus.ranges)
        ranges.append(Range(bonus.ranges[0].doubt, down=adds, up=sum(bonus.seasons.values()) - adds + up))
    ranges += [r for arrival in arrivals for r in arrival.trade_bonus.later]
    return NextSeason(later, Amount("", usual, tuple(ranges)), tuple(options))


def with_line(part: dict, line: str | None, amounts: dict, by_promise: bool = False) -> dict:
    """Before July 1 the line is this season's (VII 2(e)(3)(ii)). by_promise is a lock by our own reading (rule M4)."""
    if not line:
        return part
    amount = part["apron_salary"]["amount"]
    return part | {
        "line": line,
        "line_amount": amounts[line],
        "by_promise": by_promise,
        "room": None if amount is None else amounts[line] - amount,
    }


def check(then: NextSeason, line: str, amounts: dict) -> dict:
    """Whether it ends up over that line next season."""
    found = {"rule": "L1", "about": "next season", "line": line, "over_by": None, "at_least": False, "unclear": []}
    found |= {"season": then.season, "because_of_cash": False, "by_promise": False}
    doubts = [r.doubt for r in then.apron.ranges]
    if then.apron.low > amounts[line]:
        return found | {"result": "broken", "over_by": int(then.apron.low) - amounts[line], "at_least": bool(doubts)}
    if then.apron.high > amounts[line]:
        return found | {"result": "unclear", "unclear": doubts}
    return found | {"result": "pass"}
