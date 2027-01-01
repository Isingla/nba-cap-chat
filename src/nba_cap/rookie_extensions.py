"""Rule L12: a player who was just given an extension of his rookie deal, until it starts on July 1.

The team that gets him counts the average of this season and every season of the extension, but only to see if he fits.
For the team that sends him, and for every total after the trade, it's what he is paid this season.
"""

from dataclasses import replace
from fractions import Fraction
from math import inf

from .assets import MOST_TRADE_BONUS, RookieExtension
from .data import League, Salary
from .dates import trade_facts_of
from .matching import Amount, Doubt, Range
from .unconfirmed import Fact, links_in

BONUS = "L12-trade-bonus"  # the question in rules.json
# CBA VII 8(g): a maximum is worked out as if the cap goes up by this much, and as if he wins no awards
CAP_RISES, MAXIMUM = Fraction(1045, 1000), Fraction(25, 100)


def extension_of(league: League, player: str) -> RookieExtension | None:
    """His extension while it hasn't started. None if he has none, or we don't know what it pays (is_unknown)."""
    if not trade_facts_of(league, player).rookie_extension or league.rookie_extensions is None:
        return None
    found = league.rookie_extensions.get(player)
    return found if found and found.starts > league.season else None


def is_unknown(league: League, player: str) -> bool:
    """Was he given one that we have no amounts for?"""
    if not trade_facts_of(league, player).rookie_extension:
        return False
    his = (league.rookie_extensions or {}).get(player)
    return his is None or his.starts > league.season and None in (his.first_pay, his.total)


def is_averaged(league: League, player: str) -> bool:
    """Does he count for another amount here than he is paid, and do we know which?"""
    return extension_of(league, player) is not None and not is_unknown(league, player)


def seasons_averaged(league: League, player: str) -> int:
    """This season and every one of the extension, for a player who counts for the average (is_averaged)."""
    return extension_of(league, player).seasons + 1


def assumed_cap(amounts: dict) -> int:
    """Next season's cap for this rule, to the nearest $1,000 like a real one."""
    return round(amounts["cap"] * CAP_RISES / 1000) * 1000


def _all_of_it(his: RookieExtension, amounts: dict) -> Fraction:
    """What the extension pays for this rule. One that starts above the assumed maximum comes down with it."""
    most = MAXIMUM * assumed_cap(amounts)
    if his.is_share:
        return his.total * assumed_cap(amounts)
    return his.total * min(1, most / his.first_pay)


def fit(league: League, pay: Amount, amounts: dict) -> Amount:
    """What he counts for when his new team has to have room for him. pay is what he is paid there this season."""
    name, known = league.players[pay.player].name, trade_facts_of(league, pay.player).rookie_extension
    if known is None:
        doubt = Doubt("L12", f"whether {name} was just given a rookie extension", missing=True)
        return replace(pay, ranges=(*pay.ranges, Range(doubt, pay.usual, inf)))
    not_known = Doubt("L12", f"what {name}'s new extension pays", missing=True)
    if is_unknown(league, pay.player):
        return replace(pay, ranges=(*pay.ranges, Range(not_known, pay.usual, inf)))
    if not (his := extension_of(league, pay.player)):
        return pay  # he has none, or it has started
    seasons = his.seasons + 1
    average = round((pay.usual + _all_of_it(his, amounts)) / seasons)
    ranges = [replace(r, down=r.down / seasons, up=r.up / seasons) for r in pay.ranges]  # only about this season
    bonus, whole = _bonus_doubt(league, his), _whole_bonus(his, league.contract(pay.player))
    # Except a trade bonus in the extension. Its part for each new season counts in the average too.
    ranges = [replace(r, up=whole / seasons) if r.doubt == bonus else r for r in ranges]
    if his.going_by and _key(his.player) not in league.trusted:
        ranges.append(Range(not_known, average, inf))
    return replace(pay, usual=average, ranges=tuple(ranges))


def bonus_range(league: League, now: Salary, over: bool) -> tuple[Range, ...]:
    """What the trade bonus in his extension could add to his pay this season, if the limit on rookie pay leaves room.

    He is owed it on the first trade, even before the extension starts (Article XXIV 2(a)). over is whether the regular
    season is over. Then the part for the new seasons matters too, and that limit isn't about those.
    """
    his = extension_of(league, now.player)
    if not his or his.trade_bonus == 0 or _no_room(his, now):
        return ()
    most = _whole_bonus(his, now)
    if his.most_this_season is not None and now.cap_hit is not None and not over:
        most = min(most, his.most_this_season - now.cap_hit - (now.unlikely_bonus or 0))
    return (Range(_bonus_doubt(league, his), up=most),)


def _bonus_doubt(league: League, his: RookieExtension) -> Doubt:
    what = f"how much the trade bonus in {league.players[his.player].name}'s new extension adds to his pay"
    return Doubt("T9", what, missing=True)


def _whole_bonus(his: RookieExtension, now: Salary) -> float:
    """The most it can come to over all his seasons, with nothing cut by the limit on rookie pay."""
    most = inf
    if his.total is not None and not his.is_share and now.cap_hit is not None:
        percent = MOST_TRADE_BONUS if his.trade_bonus is None else his.trade_bonus
        most = round(percent * (now.cap_hit + his.total) / 100)
    return most if his.bonus_limit is None else min(most, his.bonus_limit)


def _no_room(his: RookieExtension, now: Salary) -> bool:
    """Is he at 120% of the rookie scale already? A trade bonus can't take him past that (Article VIII 1(d))."""
    if his.most_this_season is None or now.cap_hit is None:
        return False
    return now.cap_hit + (now.unlikely_bonus or 0) >= his.most_this_season


def bonus_fact(league: League, player: str) -> Fact | None:
    """That the trade bonus in his extension comes to nothing. That is our reading, and no real trade has tested it, so
    an answer about the money of the team that gets him always rests on it (Ishaan, 2026-12-30)."""
    his, now = extension_of(league, player), league.contract(player)
    if not his or his.trade_bonus == 0 or not _no_room(his, now):
        return None
    what = f"that the trade bonus in {league.players[player].name}'s new extension adds nothing, because he is already "
    what += "paid the most a rookie deal allows"
    return Fact(("extension bonus", player), "L12", what, None, "our own reading of the CBA", (), question=BONUS)


def no_bonus_fact(league: League, player: str) -> Fact | None:
    """That his extension has no trade bonus, while only one source says so. With one, his new team's answer would rest
    on our own reading (bonus_fact). It could only make him count for more, so an answer that fails doesn't rest on it."""
    his = extension_of(league, player)
    if not his or not his.no_bonus_by:
        return None
    what = f"that {league.players[player].name}'s new extension has no trade bonus"
    return Fact(("no extension bonus", player), "L12", what, None, his.no_bonus_by, links_in(his.source))


def _key(player: str) -> tuple[str, ...]:
    return "rookie extension", player


def pay_fact(league: League, player: str) -> Fact | None:
    """What his extension pays, while that isn't confirmed."""
    his = extension_of(league, player)
    if not his or not his.going_by or is_unknown(league, player):
        return None
    what = f"what {league.players[player].name}'s new extension pays"
    return Fact(_key(player), "L12", what, None, his.going_by, links_in(his.source))


def after_a_trade(league: League, player: str) -> League:
    """The league once the trade bonus in his extension is used up. It's for the first trade only."""
    if not (his := extension_of(league, player)):
        return league
    return replace(
        league,
        rookie_extensions=league.rookie_extensions | {player: replace(his, trade_bonus=Fraction(0), no_bonus_by="")},
    )
