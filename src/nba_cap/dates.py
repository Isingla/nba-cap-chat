"""Who can be traded on a day, and the first day a trade could happen. Rules L9, T10 to T14, T16 and T17.

The data holds each player's own days (docs/DATA-FORMAT.md). The league's days come from the figures for the season.
"""

from calendar import monthrange
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta

from .assets import CapException, LetGo, TradeFacts
from .data import League, Salary
from .facts import FIRST, last_day, season_after, season_of, season_start
from .matching import Doubt
from .unconfirmed import let_go_fact


def day_in_words(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def trade_facts_of(league: League, player: str) -> TradeFacts:
    return league.trade_facts.get(player, TradeFacts())


def deadline(amounts: dict) -> date:
    return date.fromisoformat(amounts["trade_deadline"])


def reopens(amounts: dict) -> date:
    """By-laws 4.01(a): the day after the last regular-season game."""
    return date.fromisoformat(amounts["regular_season_ends"]) + timedelta(days=1)


def _closed(day: date, amounts: dict) -> bool:
    return deadline(amounts) < day < reopens(amounts)


def in_season(day: date, amounts: dict) -> bool:
    return date.fromisoformat(amounts["regular_season_starts"]) <= day < reopens(amounts)


def after_season(day: date, amounts: dict) -> bool:
    return day >= reopens(amounts)


def lock_of(e: CapException, day: date, amounts: dict | None) -> str | None:
    """The apron that using this exception on this day locks a team under.

    Once the regular season is over, every trade exception from before that brings the first apron (rule T3). One made
    since then belongs to next season. It runs out a year after it was made, which is how we tell them apart.
    """
    if e.kind != "trade" or not amounts or day < (opens := reopens(amounts)):
        return e.locks_under
    new = e.expires and e.expires >= opens.replace(year=opens.year + 1)
    return e.locks_under if new else FIRST


def closes_at(day: date, amounts: dict) -> str | None:
    """The time trades stop in New York, such as 15:00. Only on deadline day."""
    return amounts["trade_deadline_time"] if day == deadline(amounts) else None


def next_open_day(now: datetime, amounts: dict | None) -> date:
    """Today, or tomorrow once the deadline has passed on deadline day."""
    closes = amounts and closes_at(now.date(), amounts)
    late = closes and now.time() >= time.fromisoformat(closes)
    return now.date() + timedelta(days=1) if late else now.date()


def months_after(day: date, months: int) -> date:
    """The same day of a later month, or its last day if it's shorter: three months from November 30 is February 28."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def signing_wait(day: date, big_raise: bool = False) -> date:
    """Rules T11 and T17: three months, or December 15 if that is later. It's January 15 after a raise of more than 20%
    with Bird rights."""
    fall = day.year if day.month >= 7 else day.year - 1
    return max(months_after(day, 3), date(fall + 1, 1, 15) if big_raise else date(fall, 12, 15))


def _holidays(year: int) -> set[date]:
    """The federal holidays, which the league's text calls legal holidays. One on a Sunday moves to Monday, and one on a
    Saturday to Friday."""

    def monday(month: int, count: int) -> date:
        first = date(year, month, 1)
        return first + timedelta(days=-first.weekday() % 7 + 7 * (count - 1))

    fixed = [date(year, *day) for day in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25))]
    moved = {day + timedelta(days={5: -1, 6: 1}.get(day.weekday(), 0)) for day in fixed}
    thanksgiving = date(year, 11, 22 + (3 - date(year, 11, 22).weekday()) % 7)
    memorial = monday(6, 1) - timedelta(days=7)
    return moved | {monday(1, 3), monday(2, 3), memorial, monday(9, 1), monday(10, 2), thanksgiving}


def claim_wait(day: date, amounts: dict) -> date:
    """Rule T16: the first day a claimed player can be traded. It isn't settled, and this is the later, safe reading."""
    opens = date.fromisoformat(amounts["regular_season_starts"])
    last = day + timedelta(days=30) if day >= opens else opens + timedelta(days=29)
    while last.weekday() >= 5 or last in _holidays(last.year) | _holidays(last.year + 1):  # it can start a day early
        last += timedelta(days=1)
    return last + timedelta(days=1)


def league_checks(day: date, amounts: dict) -> list[dict]:
    """Rule T10 for the trade as a whole. It covers picks and cash too."""
    if not _closed(day, amounts):
        return []
    first = reopens(amounts).isoformat()
    return [{"rule": "T10", "about": "trade deadline", "result": "broken", "first_day": first}]


def could_end(league: League, player: str) -> bool | None:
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
        if late and could_end(league, salary.player):
            found.append(check | {"rule": "T10", "why": "deal could end", "first_day": None})
        if to in own.cannot_go_to:
            team = league.teams[to].name
            found.append(check | {"rule": "T14", "why": "offer sheet", "first_day": None, "offer_from": team})
        if isinstance(ban := getting_back(league, to, salary.player, trade=True), dict):
            found.append(ban)
    return found


def player_doubts(league: League, sent: Sequence[Salary], to: str, amounts: dict) -> list[Doubt]:
    """What we don't know about who can be traded, and rule L13, which isn't checked yet."""
    doubts = []
    for salary in sent:
        own, name = trade_facts_of(league, salary.player), league.players[salary.player].name
        if "tradeable_from" in own.unknown:
            doubts.append(Doubt("T11", f"whether {name} still has to wait before he can be traded", missing=True))
        if league.day > deadline(amounts) and could_end(league, salary.player) is None:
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
        if isinstance(ban := getting_back(league, to, salary.player, trade=True), Doubt):
            doubts.append(ban)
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


def _july_after(season: str) -> date:
    return season_start(season_after(season))


def deal_ends(contract: Sequence[Salary]) -> str | None:
    """The last season of a deal, for rule L13. None if it has an option nobody has picked up, or is a two-way deal,
    because the data only has the first season of those."""
    option = contract[-1].option
    unsettled = "option" in option and "picked up" not in option
    return None if unsettled or contract[0].status == "two-way" else contract[-1].season


def return_ban(league: League, team: str, player: str) -> dict | Doubt | None:
    """Rule L13: a team can't sign or claim a player it traded away if the team it sent him to waived him.

    It lasts a year from the trade, or until the July 1 after his deal ends if that is sooner. If a later team waived
    him instead, nothing stops the first one. The answer is the broken check, a doubt, or None if he can come back.
    """
    bans, doubts, name = [], [], league.players[player].name
    for trade in league.last_trades:
        if (trade.player, trade.team) != (player, team) or not trade.waived:
            continue
        year = a_year_on(trade.day)
        first = min(year, _july_after(trade.deal_ends or season_of(trade.waived)))
        if league.day < first:
            about = {"rule": "L13", "about": "date", "result": "broken", "why": "traded him away"}
            bans.append(about | {"first_day": first.isoformat(), "waived_by": league.teams[trade.to].name})
        elif not trade.deal_ends and league.day < year:
            what = f"when the deal {name} had then ends. The {league.teams[team].name} traded him to the team that "
            what += "waived him, and have to wait up to a year unless that deal ends sooner"
            doubts.append(Doubt("L13", what, missing=True))
    return max(bans, key=lambda check: check["first_day"], default=None) or next(iter(doubts), None)


def _bans(one: LetGo, *, trade: bool) -> list[tuple[str, date, bool]]:
    """Rule L9: what stops the team, the first day it no longer does, and if that day could still be a later one.

    A stretch stops it until the July 1 after the deal's last season, for trades too (CBA VII 7(d)(6)). A buyout stops
    a signing or a claim until then or a year after the deal ended, whichever is later (VII 7(d)(5)).
    """
    year, july = a_year_on(one.ended), _july_after(one.deal_ends) if one.deal_ends else None
    found = [("stretched him", july, False)] if one.stretched and july else []
    if one.bought_out and not trade:
        found.append(("bought him out", max(year, july or year), july is None))
    return found


def _could_be_barred(one: LetGo, day: date, *, trade: bool) -> bool:
    """Whether something we don't know about how he left could stop the team on this day."""
    year, july = a_year_on(one.ended), _july_after(one.deal_ends) if one.deal_ends else None
    by_stretch = one.stretched is not False and (july is None or day < july)
    by_buyout = one.bought_out is not False and not trade and (july is None or day < max(year, july))
    return by_stretch or by_buyout


def getting_back(league: League, team: str, player: str, *, trade: bool = False) -> dict | Doubt | None:
    """Rule L9: a team can't get back a player it bought out or stretched, until a day that the CBA sets.

    The answer is the broken check, a doubt, or None if nothing stops it. A team that owes him money and has no row in
    let_go.csv is a doubt, because it could have done either.
    """
    rows = [one for one in league.let_go if (one.team, one.player) == (team, player)]
    old, name = f"the {league.teams[team].name}", league.players[player].name
    bans = [(one, *ban) for one in rows for ban in _bans(one, trade=trade) if league.day < ban[1]]
    if bans:
        one, why, first, at_least = max(bans, key=lambda ban: (not ban[0].going_by, ban[2]))
        did = {"stretched him": f"stretched what they owe {name}", "bought him out": f"bought {name} out"}[why]
        check = {"rule": "L9", "about": "trade date" if trade else "date", "why": why, "result": "broken"}
        check |= {"first_day": first.isoformat(), "at_least": at_least, "ended": one.ended.isoformat()}
        check |= {"player": player, "name": name, "by": league.teams[team].name, "rests_on": []}
        if one.going_by:
            check |= {"result": "likely broken", "rests_on": [let_go_fact(league, one, did).plain()]}
        return check
    unsure = [one for one in rows if _could_be_barred(one, league.day, trade=trade)]
    now = {"team": team, "player": player, "status": "waived"}
    pays = any(s.season >= league.season for s in league.salaries if now.items() <= vars(s).items())
    if not unsure and (rows or not pays):
        return None
    if unsure and all(one.stretched or one.bought_out for one in unsure):
        what = f"when the deal that {name} had with {old} ends. They have to wait at least until the July 1 after that"
    else:
        did = "stretched what they owe {}" if trade else "bought {} out or stretched what they owe him"
        what = f"whether {old} {did.format(name)}. Then they have to wait to get him back"
    return Doubt("L9", what, missing=True)


def combine_days(league: League, sent: Sequence[Salary]) -> dict[str, date]:
    """Rule T13: the players who can't be combined with others yet, and the first day they can be."""
    days = {s.player: trade_facts_of(league, s.player).combine_from for s in sent}
    return {player: day for player, day in days.items() if day and day > league.day}


def first_day(league: League, checks: Sequence[dict], sent: Iterable[Salary], amounts: dict) -> dict | None:
    """The first day that all the broken date rules allow, or None if no date rule is broken.

    checks are the broken ones, each with a first_day. If no day up to June 30 would do, day is None, and because lists
    the players whose deals could end this season. rule is T10 if that, or the weeks without trades, decided it. If
    it's only waiting for teams to be knocked out of the playoffs, day is None, rule is T21 and because lists them.
    """
    if not checks:
        return None
    nothing = {"day": None, "verdict": None, "because": [], "rule": None, "conditions": []}
    ends = [{"player": s.player, "name": league.players[s.player].name} for s in sent if could_end(league, s.player)]
    if any(check["first_day"] is None and check["rule"] not in ("T10", "T21") for check in checks):
        return nothing
    day = max((date.fromisoformat(check["first_day"]) for check in checks if check["first_day"]), default=None)
    playing = {c["team"]: c["team_name"] for c in checks if c["rule"] == "T21"}
    if ends and (day is None or day > deadline(amounts)):
        return nothing | {"because": ends, "rule": "T10"}
    if day and day > last_day(league.season):
        return nothing
    if playing:
        return nothing | {"because": [{"team": id_, "name": name} for id_, name in playing.items()], "rule": "T21"}
    if moved := _closed(day, amounts):
        day = reopens(amounts)
    return nothing | {"day": day.isoformat(), "rule": "T10" if moved else None}
