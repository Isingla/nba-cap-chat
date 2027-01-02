"""Who can be traded on a day, and the first day a trade could happen. Rules L9, L13, T10 to T14, T16, T17 and
L17.

The data holds each player's own days (docs/DATA-FORMAT.md). The league's days come from the figures for the season.
"""

from calendar import monthrange
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from . import trade_back, two_way_seasons
from .assets import CapException, LetGo, TradeFacts
from .data import League, Salary
from .facts import FIRST, cited, last_day, season_after, season_of, season_start
from .matching import Doubt
from .unconfirmed import (
    Fact,
    let_go_fact,
    second_day_fact,
    second_day_is_open,
    two_way_end_is_open,
)


def trade_facts_of(league: League, player: str) -> TradeFacts:
    return league.trade_facts.get(player, TradeFacts())


def deadline(amounts: dict) -> date:
    return date.fromisoformat(amounts["trade_deadline"])


def reopens(amounts: dict) -> date:
    """By-laws 4.01(a): the day after the last regular-season game."""
    return date.fromisoformat(amounts["regular_season_ends"]) + timedelta(days=1)


def freeze_ends(amounts: dict) -> date | None:
    """By-laws 4.01(a)(ii): the July day when trades can be completed again, from noon ET. None if we don't have it."""
    ends = amounts.get("moratorium_ends")
    return date.fromisoformat(ends) if ends else None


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


def _day_30(day: date, free_from: date) -> bool:
    """Whether that is the 30th day after a claim, which isn't settled (rule T16). A last day on a weekend or a holiday
    moves to the next business day, and from free_from alone we can't tell which of those days was the 30th."""
    last = free_from - timedelta(days=1)
    while last > day and (last - timedelta(days=1)) in _holidays(last.year) | _weekend(last - timedelta(days=1)):
        last -= timedelta(days=1)
    return last <= day < free_from


def _weekend(day: date) -> set[date]:
    return {day} if day.weekday() >= 5 else set()


def league_checks(day: date, amounts: dict) -> list[dict]:
    """The weeks with no trades at all, rules T10 and L17. They stop a trade of only picks or draft rights too."""
    found = []
    if _closed(day, amounts):
        found.append({"rule": "T10", "about": "trade deadline", "first_day": reopens(amounts).isoformat()})
    if (ends := freeze_ends(amounts)) and day < ends:
        found.append({"rule": "L17", "about": "July freeze", "first_day": ends.isoformat()})
    return [check | {"result": "broken"} for check in found]


def freeze_doubts(day: date, amounts: dict) -> list[Doubt]:
    """Rule L17 in a season whose figures don't have the day. The freeze is always over before the games start."""
    if freeze_ends(amounts) or day >= date.fromisoformat(amounts["regular_season_starts"]):
        return []
    return [Doubt("L17", "the day the July freeze on trades ends this season", missing=True)]


def freeze_notes(day: date, amounts: dict) -> list[dict]:
    if day != freeze_ends(amounts):
        return []
    return [{"rule": "L17", "what": "the July freeze on trades ends this day, so the trade has to be after noon ET"}]


IN_TRADE = ", picked up in this trade"  # after the kind of option, while a trade that picks it up is worked out
LAST_DAY = 6, 29  # Article XII 4: an option has to be used by 5 p.m. ET that day


def open_option(league: League, player: str) -> Salary | None:
    """Next season's option, if nobody has picked it up. A later one often can't be used yet (Article VIII 1)."""
    rows = (s for s in league.salaries if s.player == player and s.status != "waived")
    row = next((s for s in rows if s.season == season_after(league.season)), None)
    return row if row and row.option and "picked up" not in row.option else None


def kind(row: Salary) -> str:
    """Such as "player option"."""
    return " ".join(row.option.split(",")[0].split()[:2])


def option_day(league: League, month_and_day: tuple[int, int]) -> date:
    return date(season_start(league.season).year + 1, *month_and_day)


def ran_out(league: League, player: str) -> bool:
    """Is it too late to use the option on next season?"""
    return bool(open_option(league, player)) and league.day > option_day(league, LAST_DAY)


def can_use_option(league: League, player: str) -> bool:
    return bool(open_option(league, player)) and not ran_out(league, player)


def could_end(league: League, player: str) -> bool | None:
    """Could his contract end this season, counting an option nobody has picked up? None if we don't know."""
    rows = [s for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"]
    later = min((s for s in rows if s.season > league.season), key=lambda s: s.season, default=None)
    if later:
        return "option" in later.option and "picked up" not in later.option
    if any(s.status == "two-way" for s in rows):  # salaries.csv never has a row for its second season
        ends = trade_facts_of(league, player).two_way_ends
        return None if ends is None or two_way_end_is_open(league, player) else ends == league.season
    return True


def _trade_bans(league: League, team: str, player: str, amounts: dict) -> list[dict | Doubt | None]:
    """What stops a team from trading for someone it let go or traded away (rules L9 and L13)."""
    return [getting_back(league, team, player, trade=True), trade_back.ban(league, team, player, amounts)]


def player_checks(league: League, sent: Sequence[Salary], to: str, amounts: dict) -> list[dict]:
    """The players who can't be traded to that team on this day. first_day is None if no day this season would do."""
    late, found = league.day > deadline(amounts), []
    for salary in sent:
        own, name = trade_facts_of(league, salary.player), league.players[salary.player].name
        check = {"about": "trade date", "result": "broken", "player": salary.player, "name": name}
        if own.tradeable_from and own.tradeable_from > league.day:
            day = own.tradeable_from.isoformat()
            wait = check | {"rule": own.wait_rule, "why": "has to wait", "first_day": day}
            if own.wait_rule == "T16" and _day_30(league.day, own.tradeable_from):
                what = f"that {name} can't be traded yet on the 30th day after he was claimed"
                fact = Fact(("day 30", salary.player), "T16", what, None, "", (), question="T16-day-30")
                wait |= {"result": "likely broken", "rests_on": [fact.plain()]}
            found.append(wait)
        if late and could_end(league, salary.player):
            option = open_option(league, salary.player)
            found.append(
                check
                | {"rule": "T10", "why": "deal could end", "first_day": None}
                | {"option": option and kind(option), "can_use_option": can_use_option(league, salary.player)}
                | {"turned_down": False, "use_option_by": option_day(league, LAST_DAY).isoformat()}
            )
        if to in own.cannot_go_to:
            team = league.teams[to].name
            found.append(check | {"rule": "T14", "why": "offer sheet", "first_day": None, "offer_from": team})
        found += [ban for ban in _trade_bans(league, to, salary.player, amounts) if isinstance(ban, dict)]
        if ban := league_ban(league, to, salary.player):
            found.append(ban | {"about": "trade date"})
        if isinstance(ban := two_way_seasons.ban(league, to, salary.player), dict):
            found.append(ban | {"about": "trade date"})
    return found


def player_doubts(league: League, sent: Sequence[Salary], to: str, amounts: dict) -> list[Doubt]:
    """What we don't know about who can be traded."""
    doubts = []
    for salary in sent:
        own, name = trade_facts_of(league, salary.player), league.players[salary.player].name
        if "tradeable_from" in own.unknown:
            doubts.append(Doubt("T11", f"whether {name} still has to wait before he can be traded", missing=True))
        if second_day_is_open(league, salary.player):
            doubts.append(Doubt("T11", second_day_fact(league, salary.player).what, missing=True))
        if league.day > deadline(amounts) and could_end(league, salary.player) is None:
            doubts.append(Doubt("T10", f"whether {name}'s two-way deal ends this season", missing=True))
        if own.can_veto is None:
            doubts.append(Doubt("T14", f"whether {name} can block a trade", missing=True))
        elif own.can_veto and "cannot_go_to" in own.unknown:
            what = f"whether {name}'s team matched an offer the {league.teams[to].name} made him"
            doubts.append(Doubt("T14", what, missing=True))
        elif _moved_since_a_match(league, salary.player) and _second_trade_key(salary.player) not in league.trusted:
            what = f"whether {name} has to agree to another trade after his first one"
            doubts.append(Doubt("T14", what, missing=True))
        if "traded_away_by" in own.unknown:
            what = f"whether the {league.teams[to].name} already traded {name} away this season"
            doubts.append(Doubt("L13", what, missing=True))
        doubts += [ban for ban in _trade_bans(league, to, salary.player, amounts) if isinstance(ban, Doubt)]
        if isinstance(ban := two_way_seasons.ban(league, to, salary.player), Doubt):
            doubts.append(ban)
    return doubts


def _second_trade_key(player: str) -> tuple[str, ...]:
    return "second trade", player


def _moved_since_a_match(league: League, player: str) -> bool:
    """Was he traded after his team matched an offer sheet to him? Only that team needs his yes, by our reading of rule
    T14. Offer sheets start in July, so a trade this season came after it."""
    own, his = trade_facts_of(league, player), league.contract(player)
    return bool(own.can_veto and own.cannot_go_to and his) and any(
        trade.player == player and trade.to == his.team and not trade.waived
        for trade in league.last_trades
        if trade.day >= season_start(league.season)
    )


def second_trade_fact(league: League, player: str) -> Fact | None:
    """That he doesn't have to agree to his second trade after a matched offer sheet (rule T14)."""
    if not _moved_since_a_match(league, player):
        return None
    name = league.players[player].name
    what = f"that {name} doesn't have to agree, because his old team matched an offer to him and has traded him since"
    return Fact(_second_trade_key(player), "T14", what, None, "", (), question="T14-next-trade-after-a-match")


def conditions(league: League, sent: Sequence[Salary], to: str) -> list[dict]:
    """Rule T14: the players who have to agree. We never guess whether they would.

    One who can't go to that team even if he agrees isn't listed. Nor is one who was traded since his team matched an
    offer to him: he likely doesn't have to.
    """
    return [
        {"rule": "T14", "player": s.player, "name": league.players[s.player].name, "what": "agrees to it"}
        for s in sent
        if trade_facts_of(league, s.player).can_veto
        and not _moved_since_a_match(league, s.player)
        and to not in trade_facts_of(league, s.player).cannot_go_to
        and not league_ban(league, to, s.player)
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
    """The last season of a deal, for rules L9 and L13. None if it has an option nobody has picked up, or is a two-way
    deal: those rules don't use two_way_ends yet."""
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


@dataclass(frozen=True)
class _Ban:
    """Rule L9: what stops the team, and the first day it no longer does. at_least means it could be later still.
    facts are the ones it rests on that aren't confirmed, and by_the_cba the points only the CBA settles."""

    row: LetGo
    why: str
    first: date
    at_least: bool = False
    facts: tuple[Fact, ...] = ()
    by_the_cba: tuple[str, ...] = ()


def _return_days(one: LetGo) -> tuple[date, date | None, date | None]:
    """A year after his deal ended, the July 1 after its last season, and the same without an option nobody used."""
    july = _july_after(one.deal_ends) if one.deal_ends else None
    sure = july.replace(year=july.year - 1) if july and one.unused_option else july
    return a_year_on(one.ended), july, sure


def _bans(league: League, one: LetGo, *, trade: bool) -> list[_Ban]:
    """A stretch stops it until the July 1 after the deal's last season, for trades too (CBA VII 7(d)(6)). A buyout
    stops a signing or a claim until then or a year after the deal ended, whichever is later (VII 7(d)(5))."""
    year, july, sure = _return_days(one)
    name = league.players[one.player].name
    found = []
    if one.stretched and july:
        what = f"stretched what they owe {name}" + ", on a deal with an unused option year" * one.unused_option
        facts = (let_go_fact(league, one, what),) if one.going_by else ()
        option_counts = ("L9-unused-option",) * one.unused_option  # only the CBA says that year counts too
        found.append(_Ban(one, "stretched him", july, facts=facts, by_the_cba=option_counts))
    if one.bought_out and not trade:
        facts = (let_go_fact(league, one, f"bought {name} out"),) if one.going_by else ()
        first = max(year, sure or year)
        found.append(_Ban(one, "bought him out", first, july is None or july > first, facts))
    return [ban for ban in found if league.day < ban.first]


def _still_open(one: LetGo, day: date, *, trade: bool) -> list[str]:
    """What nobody has said about how he left that could stop the team on this day, as words that follow "whether"."""
    year, july, _ = _return_days(one)
    ways = [("stretched", one.stretched, july)]
    if not trade:
        ways.append(("bought out", one.bought_out, july and max(year, july)))
    return [way for way, did, until in ways if did is not False and (until is None or day < until)]


def _not_known(league: League, one: LetGo | None, team: str, player: str, *, trade: bool) -> str:
    """The rest of "We don't know" when that could stop the team. one is None if no row says how he left."""
    old, name = f"the {league.teams[team].name}", league.players[player].name
    left = _still_open(one, league.day, trade=trade) if one else ["stretched", "bought out"][: 1 if trade else 2]
    did = {"stretched": one and one.stretched, "bought out": one and one.bought_out}
    if one and any(did[way] for way in left):
        whose = f", going by {one.going_by}" if one.going_by else ""
        how = "bought him out" if one.bought_out and not trade and not one.stretched else "stretched what they owe him"
        what = f"when the deal {name} had with {old} counts as over. They {how}{whose}"
        return what + ", so they have to wait at least until the July 1 after its last season"
    words = {"stretched": f"stretched what they owe {name}", "bought out": f"bought {name} out"}
    both = f"bought {name} out or stretched what they owe him"
    return f"whether {old} {both if len(left) > 1 else words[left[0]]}. Then they have to wait to get him back"


def getting_back(league: League, team: str, player: str, *, trade: bool = False) -> dict | Doubt | None:
    """Rule L9: a team can't get back a player it bought out or stretched, until a day that the CBA sets.

    The answer is the broken check, a doubt, or None if nothing stops it. A team that owes him money and has no row in
    let_go.csv is a doubt, because it could have done either.
    """
    rows = [one for one in league.let_go if (one.team, one.player) == (team, player)]
    if bans := [ban for one in rows for ban in _bans(league, one, trade=trade)]:
        ban = max(bans, key=lambda ban: (not ban.facts, ban.first))
        check = {"rule": "L9", "about": "trade date" if trade else "date", "why": ban.why}
        check |= {
            "result": "likely broken" if ban.facts else "broken",
            "rests_on": [fact.plain() for fact in ban.facts],
            "by_the_cba": cited(ban.by_the_cba),
        }
        check |= {"first_day": ban.first.isoformat(), "at_least": ban.at_least, "ended": ban.row.ended.isoformat()}
        return check | {"player": player, "name": league.players[player].name, "by": league.teams[team].name}
    unsure = next((one for one in rows if _still_open(one, league.day, trade=trade)), None)
    owed = any(
        (s.team, s.player, s.status) == (team, player, "waived") and s.season >= league.season for s in league.salaries
    )
    if unsure is None and (rows or not owed):
        if trade and _buyout_trade_key(team, player) not in league.trusted and buyout_trade_fact(league, team, player):
            return Doubt("L9", "whether a buyout stops a trade too", missing=True)
        return None
    return Doubt("L9", _not_known(league, unsure, team, player, trade=trade), missing=True)


def _buyout_trade_key(team: str, player: str) -> tuple[str, ...]:
    return "trade after a buyout", team, player


def buyout_trade_fact(league: League, team: str, player: str) -> Fact | None:
    """Rule L9: that a team can trade for a player it bought out, or may have, while it can't sign him yet. The CBA only
    names signing and claiming him."""
    now = getting_back(league, team, player)
    rows = [one for one in league.let_go if (one.team, one.player) == (team, player)]
    bought = isinstance(now, dict) and now["why"] == "bought him out"
    maybe = isinstance(now, Doubt) and any("bought out" in _still_open(one, league.day, trade=False) for one in rows)
    if not bought and not maybe:
        return None
    what = f"that the {league.teams[team].name} can trade for {league.players[player].name}"
    what += " though they bought him out" if bought else ", also if they bought him out"
    question = "L9-trade-after-a-buyout"
    return Fact(_buyout_trade_key(team, player), "L9", what, None, "", (), question=question)


def league_ban(league: League, team: str, player: str) -> dict | None:
    """Rule L18: the league barred this team from getting him, by any kind of move. first_day is None if the league
    gave no end."""
    for ban in league.bans:
        if (ban.player, ban.team) == (player, team) and ban.holds_on(league.day):
            first = (ban.last_day + timedelta(days=1)).isoformat() if ban.last_day else None
            check = {"rule": "L18", "about": "date", "result": "broken", "why": "barred by the league"}
            check |= {"last_day": ban.last_day.isoformat() if ban.last_day else None}
            check |= {"first_day": first, "announced": ban.announced.isoformat(), "words": ban.words, "link": ban.link}
            return check | {"player": player, "name": league.players[player].name, "by": league.teams[team].name}
    return None


def return_bans(league: League, team: str, player: str) -> list[dict | Doubt | None]:
    """What stops a team from signing or claiming someone it let go or traded away (rules L9 and L13), or whom the
    league barred it from getting (L18)."""
    return [getting_back(league, team, player), return_ban(league, team, player), league_ban(league, team, player)]


def combine_days(league: League, sent: Sequence[Salary]) -> dict[str, date]:
    """Rule T13: the players who can't be combined with others yet, and the first day they can be."""
    days = {s.player: trade_facts_of(league, s.player).combine_from for s in sent}
    return {player: day for player, day in days.items() if day and day > league.day}


def first_day(league: League, checks: Sequence[dict], sent: Iterable[Salary], amounts: dict) -> dict | None:
    """The first day that all the broken date rules allow, or None if no date rule is broken.

    checks are the broken ones, each with a first_day. If no day up to June 30 would do, day is None, and because lists
    the players whose deals could end this season. rule is T10 if that, or the weeks without trades, decided it. It's
    L13 if it's only waiting for the season's last Finals game, whose day isn't known yet. If
    it's only waiting for teams to be knocked out of the playoffs, day is None, rule is T21 and because lists them.
    likely is there if only one source says when those deals end.
    """
    if not checks:
        return None
    nothing = {"day": None, "verdict": None, "because": [], "rule": None, "conditions": []}
    ends = [
        {"player": s.player, "name": league.players[s.player].name, "can_use_option": can_use_option(league, s.player)}
        for s in sent
        if could_end(league, s.player)
    ]
    open_finals = [c for c in checks if c["rule"] == "L13" and not c["first_day"] and c["until"] == trade_back.THIS]
    never = [c for c in checks if c["first_day"] is None and c["rule"] not in ("T10", "T21") and c not in open_finals]
    if never:
        return nothing
    day = max((date.fromisoformat(check["first_day"]) for check in checks if check["first_day"]), default=None)
    playing = {c["team"]: c["team_name"] for c in checks if c["rule"] == "T21"}
    if ends and (day is None or open_finals or day > deadline(amounts)):
        one_source = all(trade_facts_of(league, player["player"]).two_way_ends_by for player in ends)
        return nothing | {"because": ends, "rule": "T10"} | ({"likely": True} if one_source else {})
    if day and day > last_day(league.season):
        return nothing
    if open_finals:  # no team can still be playing after it
        return nothing | {"rule": "L13"}
    if playing:
        return nothing | {"because": [{"team": id_, "name": name} for id_, name in playing.items()], "rule": "T21"}
    if moved := _closed(day, amounts):
        day = reopens(amounts)
    return nothing | {"day": day.isoformat(), "rule": "T10" if moved else None}
