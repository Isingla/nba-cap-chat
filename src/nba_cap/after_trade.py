"""What a trade changes about the players in it, so that the next move in a row starts from it.

The daily job does the same for a real trade, from what the sources say (daily_trades.py).
"""

from collections.abc import Collection
from dataclasses import replace

from . import dates
from .assets import TRADED, Bonus, LastTrade
from .bonuses import arrives
from .data import TRADE_BONUS, League, Salary
from .departures import with_departure
from .judge import OURS
from .parcels import Deal
from .rookie_extensions import after_a_trade, extension_of
from .trade_back import traded_away


def with_new_facts(before: League, after: League, deal: Deal, by_room: Collection[str], amounts: dict) -> League:
    """The league after the trade, with each player's waits, bonuses and last trade brought up to date.

    before is the league without the trade. by_room is the players who came with cap room, who can be combined with
    others at once (rule T13).
    """
    facts, paid_a_bonus, not_sure, not_later, judged = dict(after.trade_facts), set(), set(), set(), set()
    trades, noted = list(after.last_trades), before
    for parcel in deal.parcels:
        for player in parcel.players:
            trades = [t for t in trades if t.player != player or t.waived and (t.team, t.to) != _way(parcel)]
            trades.append(LastTrade(player, *_way(parcel), before.day))
            noted = with_departure(noted, _as_he_left(before, after, player), TRADED)
            if not (his := facts.get(player)):  # still someone we know nothing about
                continue
            arrival = arrives(before, player, parcel.taker, amounts)
            changes = arrival.changes
            judged.update(changes)
            extension = extension_of(before, player)
            if his.trade_bonus is None or arrival.ranges or (extension and extension.may_have_bonus):
                not_sure.add(player)
            elif arrival.trade_bonus.later:
                not_later.add(player)
            after = after_a_trade(after, player)
            if his.trade_bonus != 0:
                paid_a_bonus.add(player)
            facts[player] = replace(
                his,
                trade_bonus=0,  # rule T9: he gets it once
                bonus_limit=None,
                traded_away_by=traded_away(his.traded_away_by, parcel.giver, before.day),
            )
            if his.likely_bonus is not None:
                facts[player] = replace(facts[player], likely_bonus=his.likely_bonus + likely_bonus_change(changes))
            if before.contract(player).status != "two-way":
                until = None if player in by_room else dates.combine_from(before.day, amounts)
                unknown = his.unknown - {"combine_from"}
                facts[player] = replace(facts[player], combine_from=until, unknown=unknown)
    return replace(
        after,
        departures=noted.departures,
        trade_facts=facts,
        last_trades=tuple(trades),
        bonuses=judged_again(after.bonuses, judged),
        salaries=tuple(
            _paid(
                s, s.player in paid_a_bonus, s.player in not_sure or s.season > before.season and s.player in not_later
            )
            for s in after.salaries
        ),
    )


def likely_bonus_change(changes: Collection[Bonus]) -> int:
    """How much more of his pay is likely bonuses, once a new team's last season has turned those around (rule M9)."""
    return sum(-b.amount if b.counts else b.amount for b in changes)


def judged_again(bonuses: Collection[Bonus], changes: Collection[Bonus]) -> tuple[Bonus, ...]:
    """Every bonus, with those turned around, so the next team judges them from there."""
    return tuple(replace(b, counts=not b.counts) if b in changes else b for b in bonuses)


def _as_he_left(before: League, after: League, player: str) -> list[Salary]:
    """The contract he was traded with, with an option as this trade decided it."""
    now = {row.season: row for row in after.contract_rows(player)}
    return [
        replace(row, option=now[row.season].option, guaranteed=now[row.season].guaranteed)
        for row in before.contract_rows(player)
        if row.season in now  # an option he turned down isn't part of it any more
    ]


def _way(parcel) -> tuple[str, str]:
    return parcel.giver, parcel.taker


def _paid(salary: Salary, had_a_bonus: bool, not_sure: bool) -> Salary:
    """His pay on the new team. If we don't know what he gets for being traded, the amount is only our estimate, and it
    can be further off than a report of his old one."""
    if salary.status == "waived" or salary.cap_hit is None:
        return salary
    source = salary.checking or (OURS if not_sure else "")
    return replace(salary, checking=source, just_changed=TRADE_BONUS) if source and had_a_bonus | not_sure else salary
