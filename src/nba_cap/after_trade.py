"""What a trade changes about the players in it, so that the next move in a row starts from it.

The daily job does the same for a real trade, from what the sources say (daily_trades.py).
"""

from collections.abc import Collection
from dataclasses import replace

from . import dates
from .assets import Bonus, LastTrade
from .bonuses import arrives
from .data import TRADE_BONUS, League
from .parcels import Deal
from .trade_back import traded_away


def with_new_facts(before: League, after: League, deal: Deal, by_room: Collection[str], amounts: dict) -> League:
    """The league after the trade, with each player's waits, bonuses and last trade brought up to date.

    before is the league without the trade. by_room is the players who came with cap room, who can be combined with
    others at once (rule T13).
    """
    facts, paid_a_bonus, judged = dict(after.trade_facts), set(), set()
    trades = list(after.last_trades)
    for parcel in deal.parcels:
        for player in parcel.players:
            trades = [t for t in trades if t.player != player or t.waived and (t.team, t.to) != _way(parcel)]
            trades.append(LastTrade(player, *_way(parcel), before.day))
            if not (his := facts.get(player)):  # still someone we know nothing about
                continue
            changes = arrives(before, player, parcel.taker, amounts).changes
            judged.update(changes)
            if his.trade_bonus != 0:
                paid_a_bonus.add(player)
            facts[player] = replace(
                his,
                trade_bonus=0,  # rule T9: he gets it once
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
        trade_facts=facts,
        last_trades=tuple(trades),
        bonuses=judged_again(after.bonuses, judged),
        salaries=tuple(
            replace(s, just_changed=TRADE_BONUS) if s.player in paid_a_bonus and s.checking and _plays(s) else s
            for s in after.salaries
        ),
    )


def likely_bonus_change(changes: Collection[Bonus]) -> int:
    """How much more of his pay is likely bonuses, once a new team's last season has turned those around (rule M9)."""
    return sum(-b.amount if b.counts else b.amount for b in changes)


def judged_again(bonuses: Collection[Bonus], changes: Collection[Bonus]) -> tuple[Bonus, ...]:
    """Every bonus, with those turned around, so the next team judges them from there."""
    return tuple(replace(b, counts=not b.counts) if b in changes else b for b in bonuses)


def _way(parcel) -> tuple[str, str]:
    return parcel.giver, parcel.taker


def _plays(salary) -> bool:
    return salary.status != "waived"
