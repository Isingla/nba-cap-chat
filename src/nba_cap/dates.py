"""Who can be traded on a day, and the first day a trade could happen. Rules T10 to T14, T16 and T17.

The data holds each player's own days (docs/DATA-FORMAT.md). The league's days come from the figures for the season.
"""

from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta

from .assets import TradeFacts
from .data import League, Salary
from .facts import last_day
from .matching import Doubt


def day_in_words(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def trade_facts_of(league: League, player: str) -> TradeFacts:
    return league.trade_facts.get(player, TradeFacts())


def deadline(amounts: dict) -> date:
    return date.fromisoformat(amounts["trade_deadline"])


def _reopens(amounts: dict) -> date:
    """By-laws 4.01(a): the day after the last regular-season game."""
    return date.fromisoformat(amounts["regular_season_ends"]) + timedelta(days=1)


def _closed(day: date, amounts: dict) -> bool:
    return deadline(amounts) < day < _reopens(amounts)


def in_season(day: date, amounts: dict) -> bool:
    return date.fromisoformat(amounts["regular_season_starts"]) <= day < _reopens(amounts)


def after_season(day: date, amounts: dict) -> bool:
    return day >= _reopens(amounts)


def closes_at(day: date, amounts: dict) -> str | None:
    """The time trades stop in New York, such as 15:00. Only on deadline day."""
    return amounts["trade_deadline_time"] if day == deadline(amounts) else None


def next_open_day(now: datetime, amounts: dict | None) -> date:
    """Today, or tomorrow once the deadline has passed on deadline day."""
    closes = amounts and closes_at(now.date(), amounts)
    late = closes and now.time() >= time.fromisoformat(closes)
    return now.date() + timedelta(days=1) if late else now.date()


def league_checks(day: date, amounts: dict) -> list[dict]:
    """Rule T10 for the trade as a whole. It covers picks and cash too."""
    if not _closed(day, amounts):
        return []
    first = _reopens(amounts).isoformat()
    return [{"rule": "T10", "about": "trade deadline", "result": "broken", "first_day": first}]


def _could_end(league: League, player: str) -> bool | None:
    """Could his contract end this season, counting an option nobody has picked up? None if we don't know."""
    rows = [s for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"]
    later = min((s for s in rows if s.season > league.season), key=lambda s: s.season, default=None)
    if later:
        return "option" in later.option and "picked up" not in later.option
    return None if any(s.status == "two-way" for s in rows) else True  # the data only has a two-way deal's first season


def player_checks(league: League, sent: Sequence[Salary], to: str, amounts: dict) -> list[dict]:
    """The players who can't be traded to that team on this day. first_day is None if no day this season would do."""
    late, found = league.day > deadline(amounts), []
    for salary in sent:
        own, name = trade_facts_of(league, salary.player), league.players[salary.player].name
        check = {"about": "trade date", "result": "broken", "player": salary.player, "name": name}
        if own.tradeable_from and own.tradeable_from > league.day:
            day = own.tradeable_from.isoformat()
            found.append(check | {"rule": own.wait_rule, "why": "has to wait", "first_day": day})
        if late and _could_end(league, salary.player):
            found.append(check | {"rule": "T10", "why": "deal could end", "first_day": None})
        if to in own.cannot_go_to:
            team = league.teams[to].name
            found.append(check | {"rule": "T14", "why": "offer sheet", "first_day": None, "offer_from": team})
    return found


def player_doubts(league: League, sent: Sequence[Salary], to: str, amounts: dict) -> list[Doubt]:
    """What we don't know about who can be traded, and rule L13, which isn't checked yet."""
    doubts = []
    for salary in sent:
        own, name = trade_facts_of(league, salary.player), league.players[salary.player].name
        if "tradeable_from" in own.unknown:
            doubts.append(Doubt("T11", f"whether {name} still has to wait before he can be traded", missing=True))
        if league.day > deadline(amounts) and _could_end(league, salary.player) is None:
            doubts.append(Doubt("T10", f"whether {name}'s two-way deal ends this season", missing=True))
        if own.can_veto is None:
            doubts.append(Doubt("T14", f"whether {name} can block a trade", missing=True))
        elif own.can_veto and "cannot_go_to" in own.unknown:
            what = f"whether {name}'s team matched an offer the {league.teams[to].name} made him"
            doubts.append(Doubt("T14", what, missing=True))
        if "traded_away_by" in own.unknown:
            what = f"whether the {league.teams[to].name} already traded {name} away this season"
            doubts.append(Doubt("L13", what, missing=True))
        elif to in own.traded_away_by:
            what = f"the {league.teams[to].name} traded {name} away this season and may not be able to get him back"
            doubts.append(Doubt("L13", what))
    return doubts


def conditions(league: League, sent: Sequence[Salary], to: str) -> list[dict]:
    """Rule T14: the players who have to agree. We never guess whether they would.

    One who can't go to that team even if he agrees isn't listed.
    """
    return [
        {"rule": "T14", "player": s.player, "name": league.players[s.player].name, "what": "agrees to it"}
        for s in sent
        if trade_facts_of(league, s.player).can_veto and to not in trade_facts_of(league, s.player).cannot_go_to
    ]


def after_season_doubts(league: League, team: str, sent: Sequence[Salary], amounts: dict) -> list[Doubt]:
    """The rules for trades after the regular season aren't checked yet (T20, T21 and L1)."""
    if not after_season(league.day, amounts) or not sent:
        return []
    name = league.teams[team].name
    return [
        Doubt("T21", f"whether the {name} are still in the playoffs, where no player can be traded", missing=True),
        Doubt("T20", "players count for different amounts in trades after the regular season"),
        Doubt("L1", "next season's aprons can count too after the regular season"),
    ]


FREE_BY = 12, 16  # someone who came by this day of the season is free the day before the deadline


def combine_from(day: date, amounts: dict) -> date:
    """Rule T13: when someone who came in a trade that day can be combined with others. It's two months on, or the
    first of the next month if that day doesn't exist."""
    month = day.month + 2
    year, month = day.year + (month > 12), (month - 1) % 12 + 1
    try:
        free = date(year, month, day.day)
    except ValueError:
        free = date(year, month + 1, 1)
    if day <= date(date.fromisoformat(amounts["regular_season_starts"]).year, *FREE_BY):
        free = min(free, deadline(amounts) - timedelta(days=1))
    return free


def a_year_on(day: date) -> date:
    """The last day of a trade exception made that day (rule T3)."""
    return date(day.year + 1, day.month, min(day.day, 28) if day.month == 2 else day.day)


def combine_days(league: League, sent: Sequence[Salary]) -> dict[str, date]:
    """Rule T13: the players who can't be combined with others yet, and the first day they can be."""
    days = {s.player: trade_facts_of(league, s.player).combine_from for s in sent}
    return {player: day for player, day in days.items() if day and day > league.day}


def first_day(league: League, checks: Sequence[dict], sent: Iterable[Salary], amounts: dict) -> dict | None:
    """The first day that all the broken date rules allow, or None if no date rule is broken.

    checks are the broken ones, each with a first_day. If no day up to June 30 would do, day is None, and because lists
    the players whose deals could end this season. rule is T10 if that, or the weeks without trades, decided it.
    """
    if not checks:
        return None
    nothing = {"day": None, "verdict": None, "because": [], "rule": None, "conditions": []}
    ends = [{"player": s.player, "name": league.players[s.player].name} for s in sent if _could_end(league, s.player)]
    if any(check["first_day"] is None and check["rule"] != "T10" for check in checks):
        return nothing
    day = max((date.fromisoformat(check["first_day"]) for check in checks if check["first_day"]), default=None)
    if day is None or (day > deadline(amounts) and ends):
        return nothing | {"because": ends, "rule": "T10"}
    if day > last_day(league.season):
        return nothing
    if moved := _closed(day, amounts):
        day = _reopens(amounts)
    return nothing | {"day": day.isoformat(), "rule": "T10" if moved else None}
