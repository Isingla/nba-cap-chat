"""Trades from the day after the regular season to June 30: rules T20 and T21. Rule L1 is in next_season.py."""

from collections.abc import Sequence
from dataclasses import replace
from math import inf

from .bonuses import Arrival, bonuses_in, protected
from .data import HardCap, League, Salary
from .dates import after_season, could_end
from .dead_money import at_least, part_of
from .facts import day_in_words, figures, season_after
from .matching import Amount, Doubt, Range
from .sheet import LINE_NAMES
from .unconfirmed import salary_ranges

NO_PART_GUARANTEED = 0
MOST_THE_CAP_RISES = (
    110  # percent, from one season to the next (Article VII 2(a)). Minimum salaries rise with it (Article I)
)


def next_season(league: League, player: str) -> Salary | None:
    later = season_after(league.season)
    rows = (s for s in league.salaries if (s.player, s.season) == (player, later) and s.status != "waived")
    return next(rows, None)


def _guaranteed(league: League, later: Salary) -> int | None:
    """Next season's salary without the base pay that isn't guaranteed. His bonuses stay in. None if we don't know."""
    part = protected(later, league.day)
    if part == NO_PART_GUARANTEED:
        return bonuses_in(league, later)
    if part is None and later.cap_hit is None and (amount := part_of(later.guaranteed)) is not None:
        return amount + bonuses_in(league, later)  # next season's minimum isn't out yet, but this part of it is known
    if later.share_of_cap and part == 1:
        # The cap never falls (Article VII 2(a)), so that share of this season's is the least he can be paid
        least = int(figures(league.season)["cap"] * min(later.share_of_cap) / 100)
        return least if least >= (league.contract(later.player).cap_hit or inf) else None
    if part is None or later.cap_hit is None:
        return None
    return min(later.cap_hit, int(part * later.cap_hit) + bonuses_in(league, later))


def sent_amount(league: League, salary: Salary) -> Amount | None:
    """Rule T20: the lower of this season's salary and the guaranteed part of next season's.

    None for a player it can't settle anything for, because his deal could end and he can't be traded at all (T10).
    """
    if could_end(league, salary.player) is not False:
        return None
    later, name, now = next_season(league, salary.player), league.players[salary.player].name, salary.cap_hit
    sure = _guaranteed(league, later)
    if now is None:
        most = inf if later.cap_hit is None else later.cap_hit if sure is None else sure
        unknown = Range(Doubt("M2", f"{name}'s salary", missing=True), up=most)
        return Amount(salary.player, 0, (unknown, *salary_ranges(league, later)), known=False)
    if sure is not None:
        counts = min(now, sure)
        return Amount(salary.player, counts, _unconfirmed(league, salary, later, counts, sure))
    most = now if later.cap_hit is None else min(now, later.cap_hit)
    what = f"what {name} is paid next season" if later.cap_hit is None else f"how much of {name}'s pay next season is"
    what += " guaranteed" * (later.cap_hit is not None) + ", which can lower what he counts for"
    least = min(now, at_least(later.guaranteed) + bonuses_in(league, later))
    doubt = Doubt("T20", what, missing=True)
    unsure = (Range(doubt, down=most - least),) if least < most or later.cap_hit is None else ()
    ranges = *unsure, *_unconfirmed(league, salary, later, most, later.cap_hit)
    return Amount(salary.player, most, ranges, later.cap_hit is not None)


def _unconfirmed(league: League, now: Salary, later: Salary, counts: int, next_pay: int | None) -> tuple[Range, ...]:
    """How far what he counts for could be off, because one of the two amounts it is the lower of isn't confirmed.

    next_pay is what can count next season, or None if we don't know that at all.
    """
    later_can_change = protected(later, league.day) in (None, 1)  # else a set amount is guaranteed, whatever he's paid
    next_pay = inf if next_pay is None else next_pay
    next_year = salary_ranges(league, later) if later_can_change else ()
    this_year = salary_ranges(league, now)
    found = [replace(r, down=counts - min(later.cap_hit - r.down, counts), up=now.cap_hit - counts) for r in next_year]
    for r in this_year:  # if both are open, next year's range already brings it up to what he is paid now
        up = r.up if next_year else min(now.cap_hit + r.up, next_pay) - counts
        found.append(replace(r, down=counts - min(now.cap_hit - r.down, counts), up=up))
    return tuple(found)


def counts(league: League, sent: Sequence[Salary], arrivals: Sequence[Arrival]) -> dict | None:
    """What each player counts for on the two sides, for the answer. None before the season is over."""

    def one(player: str) -> dict | None:
        salary = league.contract(player)
        amount = None if salary.status == "two-way" else sent_amount(league, salary)
        if not amount:
            return None
        settled = amount.known and not amount.ranges
        about = {"rule": "T20", "player": player, "name": league.players[player].name, "this_season": salary.cap_hit}
        about["from_team"] = league.teams[salary.team].name
        bonus = bonuses_in(league, next_season(league, player))
        return about | {"counts": amount.usual if settled else None, "bonus_next_season": bonus}

    gets = []
    for new in (arrival.rows[0] for arrival in arrivals):
        if about := one(new.player):
            gets.append(about | {"counts": new.cap_hit, "on_old_team": about["counts"]})
    return {"sends": [about for s in sent if (about := one(s.player))], "gets": gets}


def may_be_minimum(league: League, player: str, amounts: dict) -> bool:
    """Could he be on the minimum next season? Rule L3 goes by that now, and the new minimums aren't out yet."""
    later = next_season(league, player)
    if later is None or (later.cap_hit is None and not later.share_of_cap):
        return True
    if later.share_of_cap:
        return False
    return later.cap_hit * 100 <= amounts["highest_minimum"] * MOST_THE_CAP_RISES


def still_playing(league: League, team: str) -> bool | None:
    """Is this team still in the play-in or the playoffs? None if we don't know."""
    found = league.postseason.get((team, league.season))
    if not found:
        return None
    if found.status != "still in":
        return False
    return True if league.day == found.checked_on else None  # it can be knocked out on any later day


def _on_roster(league: League, salary: Salary) -> bool | None:
    roster = league.postseason[salary.team, league.season].roster
    return salary.player in roster if roster else None


def player_checks(league: League, sent: Sequence[Salary], amounts: dict) -> list[dict]:
    """Rule T21: the players who can't be traded until their team is out. Nobody can say which day that will be."""
    if not after_season(league.day, amounts):
        return []
    return [
        {"rule": "T21", "about": "trade date", "result": "broken", "why": "still in the playoffs", "first_day": None}
        | {"player": s.player, "name": league.players[s.player].name}
        | {"team": s.team, "team_name": league.teams[s.team].name}
        for s in sent
        if still_playing(league, s.team) and _on_roster(league, s)
    ]


def player_doubts(league: League, team: str, sent: Sequence[Salary], amounts: dict) -> list[Doubt]:
    """What we don't know about rule T21 for the players this team sends."""
    sent = [s for s in sent if s.status != "two-way"]  # the by-laws keep them off the playoff roster
    if not after_season(league.day, amounts) or not sent:
        return []
    name, playing = league.teams[team].name, still_playing(league, team)
    if playing is False:
        return []
    if playing is None:
        what = f"whether the {name} are still in the playoffs, where a team can't trade its playoff roster"
        if known := league.postseason.get((team, league.season)):
            what += f". On {day_in_words(known.checked_on)} they were"
        return [Doubt("T21", what, missing=True)]
    doubts = []
    for salary in sent:
        who = league.players[salary.player].name
        if _on_roster(league, salary) is None:
            doubts.append(Doubt("T21", f"whether {who} is on the {name}' playoff roster", missing=True))
    return doubts


def next_lock(league: League, team: str) -> str | None:
    """The line it is already locked under next season, by a move it made since this regular season ended."""
    return tightest(*(h.line for h in _next_locks(league, team) if not h.by_promise))


def next_lock_by_promise(league: League, team: str) -> bool:
    """Whether it promised cash since then, which by our own reading locks it next season too (rule M4)."""
    return any(h.by_promise for h in _next_locks(league, team))


def _next_locks(league: League, team: str) -> list[HardCap]:
    return [h for h in league.hard_caps if (h.team, h.season) == (team, season_after(league.season))]


def tightest(*lines: str | None) -> str | None:
    return min(filter(None, lines), key=list(LINE_NAMES).index, default=None)
