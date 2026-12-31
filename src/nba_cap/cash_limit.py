"""Rule L11: how much cash a team can send, and how much it can get, in trades in one season.

The two are counted apart, so getting cash back never frees up room to send (CBA VII 8(a)). Rule M4 has the hard cap
that sending cash brings, and touch.py the least that counts as something.
"""

from collections.abc import Sequence
from dataclasses import replace

from .assets import CashPaid
from .data import League
from .facts import day_in_words, season_of
from .matching import Doubt
from .parcels import Deal, Parcel, PickSent
from .unconfirmed import Fact, links_in

# How close to the limit an amount that only one source has starts to matter. Our choice, not a league rule (#75).
CLOSE = 500_000
SIGNING_BONUS = {
    "rule": "L11",
    "what": "a signing bonus that the old team pays in a sign-and-trade, which also counts as cash. We don't check "
    "sign-and-trades yet",
    "changes": [],
}
TRADED_ON = {
    "rule": "L11",
    "what": "the cash that waits for a pick, counted again if that pick is traded on. Only cbaguide says it is",
    "changes": [],
}


def not_counted(deal: Deal) -> list[dict]:
    return [SIGNING_BONUS] * bool(_cash(deal.parcels)) + [TRADED_ON] * bool(_promised(deal.parcels))


def check(league: League, deal: Deal, amounts: dict) -> dict[str, list[dict]]:
    """One check for each way that cash moves for a team, so none if it moves no cash."""
    return {
        team: [
            _check(league, team, way, cash, amounts["cash_limit"])
            | {"only_if_a_pick_stays": _promised(deal.out_of(team) if way == "send" else deal.into(team))}
            for way, cash in _ways(deal, team)
        ]
        for team in deal.teams
    }


def facts(league: League, deal: Deal) -> list[Fact]:
    """The amounts from one source in the totals this trade adds to."""
    paid = [
        one
        for team in deal.teams
        for way, _ in _ways(deal, team)
        for one in _paid(league, team, way)
        if one.checking and one.amount is not None
    ]
    return [
        Fact(_key(p), "L11", _is_right(league, p), p.amount, p.checking, links_in(p.source), CLOSE)
        for p in dict.fromkeys(paid)
    ]


def pay(league: League, deal: Deal) -> League:
    """The league with this trade's cash in the totals, so the next trade starts from them."""
    paid = [
        CashPaid(league.day, p.giver, p.taker, None if None in cash else sum(cash), "", "this trade")
        for p in deal.parcels
        if (cash := _cash([p]))
    ]
    return replace(league, cash=(*league.cash, *paid))


def _cash(parcels: Sequence[Parcel]) -> list[int | None]:
    """Every amount, with the ones that only go if a pick stays. Those count in full on the day of the trade too."""
    return [cash.amount for parcel in parcels for cash in (*parcel.cash(), *parcel.promised())]


def _promised(parcels: Sequence[Parcel]) -> dict | None:
    """The part that only goes if a pick stays. The amount is None if nobody said how much. several is whether it waits
    for more than one pick, each with its own cash."""
    each = [
        cash
        for parcel in parcels
        for asset in parcel.assets
        if isinstance(asset, PickSent)
        for cash in [asset.promised()]
    ]
    amounts = [cash.amount for promised in each for cash in promised]
    several = sum(map(bool, each)) > 1
    return {"amount": None if None in amounts else sum(amounts), "several": several} if amounts else None


def _ways(deal: Deal, team: str) -> list[tuple[str, list[int | None]]]:
    """The ways cash moves for a team in this trade, with the amounts."""
    ways = (("send", _cash(deal.out_of(team))), ("get", _cash(deal.into(team))))
    return [(way, cash) for way, cash in ways if cash]


def _paid(league: League, team: str, way: str) -> list[CashPaid]:
    """What the team sent or got this season. The count restarts on July 1."""
    return [
        one
        for one in league.cash
        if team == (one.giver if way == "send" else one.taker) and season_of(one.day) == league.season
    ]


def _key(one: CashPaid) -> tuple[str, ...]:
    return "cash", one.day.isoformat(), one.giver, one.taker


def _who_paid(league: League, one: CashPaid) -> str:
    return f"the {league.teams[one.giver].name} sent the {league.teams[one.taker].name} on {day_in_words(one.day)}"


def _is_right(league: League, one: CashPaid) -> str:
    return f"whether the ${one.amount:,} in cash {_who_paid(league, one)} is right"


def _check(league: League, team: str, way: str, cash: list[int | None], limit: int) -> dict:
    paid = _paid(league, team, way)
    missing = [one for one in paid if one.amount is None]
    not_sure = [one for one in paid if one.checking and one.amount is not None and _key(one) not in league.trusted]
    left = limit - sum(one.amount or 0 for one in paid)
    known, unknown = sum(amount or 0 for amount in cash), None in cash
    over = known + unknown - left  # an amount nobody said is at least a dollar
    # How far off the total can be. The payments can't have been less than nothing, but any of them can have been more.
    too_high, too_low = min(CLOSE, sum(one.amount for one in not_sure)), CLOSE if not_sure else 0
    result = {"rule": "L11", "about": "cash", "way": way, "result": "pass", "what": None, "unclear": []}
    result |= {"amount": None if unknown else known, "left": left, "over_by": None}
    result["left_after"] = None if unknown or missing else left - known
    most = "at most " * bool(missing)
    if over > too_high:
        this = f"${known:,}{' and more' * unknown}" if known else "some"
        what = f"the {league.teams[team].name} can {way} {most}${left:,} more in cash this season, and this trade "
        what += f"{way}s {this}" if way == "send" else f"gives them {this}"
        return result | {"result": "broken", "what": what, "over_by": over}
    doubts = []
    if unknown:
        what = f"how much cash it {way}s in this trade. It can {way} {most}${left:,} more this season"
        doubts.append(Doubt("L11", what, missing=True))
    doubts += [Doubt("L11", f"how much cash {_who_paid(league, one)}", missing=True) for one in missing]
    if not_sure and over + too_low >= 0:
        doubts += [Doubt("L11", _is_right(league, one), missing=True) for one in not_sure]
    return result | ({"result": "unclear", "unclear": doubts} if doubts else {})
