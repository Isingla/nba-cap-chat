"""What a traded player counts for on his new team: his trade bonus (T9), and his other bonuses judged again (M9)."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from fractions import Fraction
from math import inf

from .assets import MOST_TRADE_BONUS, REACHED, Bonus, TeamResult
from .data import League, Salary
from .dates import IN_TRADE, after_season, trade_facts_of
from .dead_money import UNTIL, at_least, part_of
from .facts import season_after, seasons_before
from .matching import Doubt, Range
from .rookie_extensions import bonus_range
from .unconfirmed import Fact, bonus_is_open, salary_is_open, salary_ranges, taken_as_right

MOST_RAISE = Fraction(105, 100)  # Article II 7(f): the maximum is never below 105% of last season's pay

CUT = "T9-cut-by-maximum"  # the question in rules.json


@dataclass(frozen=True)
class TradeBonus:
    """seasons is what it adds to his salary in each one. uncut is this season's part before the maximum cut it, and
    all_paid whether we know the pay of every season that is a percent of. ranges is how far this season's part could be
    off. later is how far next season's could be because of something else. capped is whether his maximum cuts it."""

    seasons: Mapping[str, int]
    uncut: int
    ranges: tuple[Range, ...] = ()
    all_paid: bool = True
    later: tuple[Range, ...] = ()
    capped: bool = False

    def less(self, given_up: int, season: str) -> "TradeBonus":
        """Without the part of this season's share that he gives up. The later seasons shrink with it."""
        now = self.seasons[season]
        keeps = Fraction(now - given_up, now)
        ranges, later = (self.ranges, self.later) if given_up < now else ((), ())
        seasons = {s: round(share * keeps) for s, share in self.seasons.items()}
        return replace(self, seasons=seasons, ranges=ranges, later=later)


NO_BONUS = TradeBonus({}, 0)


@dataclass(frozen=True)
class Arrival:
    """A player on his new team. rows are his seasons there, changes the bonuses that count now or no longer do."""

    rows: tuple[Salary, ...]
    trade_bonus: TradeBonus = NO_BONUS
    ranges: tuple[Range, ...] = ()
    changes: tuple[Bonus, ...] = field(default=())


def arrives(league: League, player: str, team: str, amounts: dict, gives_up: int = 0) -> Arrival:
    """gives_up is how much of this season's share of his trade bonus he agrees to lose."""
    rows = [s for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"]
    rows.sort(key=lambda s: s.season)
    now = league.contract(player)
    if now.status == "two-way":
        return Arrival(tuple(replace(s, team=team) for s in rows))
    bonus = _trade_bonus(league, now, rows, amounts)
    if gives_up:
        bonus = bonus.less(gives_up, league.season)
    likely, ranges, changes = _judged_again(league, now, team)
    moved = []
    for s in rows:
        add = bonus.seasons.get(s.season, 0) + likely * (s.season == league.season)
        moved.append(replace(s, team=team, cap_hit=None if s.cap_hit is None else s.cap_hit + add))
        if s.season == league.season and s.unlikely_bonus is not None:
            moved[-1] = replace(moved[-1], unlikely_bonus=s.unlikely_bonus - likely)
        if likely and s.season == season_after(league.season) and s.unlikely_bonus is None and s.bonus_guess is None:
            moved[-1] = replace(moved[-1], bonus_guess=now.unlikely_bonus)
    return Arrival(tuple(moved), bonus, (*bonus.ranges, *ranges), changes)


def protected(row: Salary, day: date) -> Fraction | None:
    """The part of that season's pay that is guaranteed on this day, or None if we don't know."""
    if (until := UNTIL.search(row.guaranteed)) and day >= date.fromisoformat(until[1]):
        return Fraction(1)
    if known := re.match(r"(yes|no)\b", row.guaranteed):
        return Fraction(known[1] == "yes")
    part = part_of(row.guaranteed)
    return Fraction(part, row.cap_hit) if part is not None and row.cap_hit else None


def _could_be_protected(row: Salary, day: date) -> tuple[Fraction, Fraction]:
    """The least and the most of that season's pay that could be guaranteed."""
    if (known := protected(row, day)) is not None:
        return known, known
    return Fraction(at_least(row.guaranteed), row.cap_hit) if row.cap_hit else Fraction(0), Fraction(1)


def _this_seasons_share(now: Fraction, later: Fraction) -> Fraction:
    """The part of a trade bonus that counts this season, when the seasons are guaranteed this much (VII 3(b)(2))."""
    return now / (now + later) if now + later else Fraction(1)


def _days_left(day: date, amounts: dict) -> Fraction:
    """The part of the regular season still to be played. The day of the trade counts as one of those days."""
    first, last = (date.fromisoformat(amounts[f"regular_season_{end}"]) for end in ("starts", "ends"))
    left = (last - max(day, first)).days + 1
    return Fraction(max(0, left), (last - first).days + 1)


def _trade_bonus(league: League, now: Salary, rows: Sequence[Salary], amounts: dict) -> TradeBonus:
    """His trade bonus, with how far it could be off when his pay this season is only known to within so much.

    More pay means a bigger bonus, or a smaller one if his maximum is what limits it. So the bonus is worked out for the
    least and the most he could be paid, and its range can go the other way from the one on his pay.
    """
    limits = salary_ranges(league, now)
    if not limits or limits[0].up == inf or any(salary_is_open(league, row) for row in rows if row != now):
        return _bonus_for(league, now, rows, amounts)
    league = taken_as_right(league, now)

    def paid(amount: int) -> TradeBonus:
        him = replace(now, cap_hit=amount)
        return _bonus_for(league, him, [him if row == now else row for row in rows], amounts)

    def reach(bonus: TradeBonus, way: str) -> float:
        most = sum(getattr(r, way) for r in bonus.ranges)
        return 0 if most == inf else most

    usual, least, most = paid(now.cap_hit), paid(now.cap_hit - limits[0].down), paid(now.cap_hit + limits[0].up)
    adds, less, more = (bonus.seasons.get(now.season, 0) for bonus in (usual, least, most))
    down = adds - less + reach(least, "down") - reach(usual, "down")
    up = more - adds + reach(most, "up") - reach(usual, "up")
    if not down and not up:
        return usual
    name = league.players[now.player].name
    his_pay = Doubt("T9", f"what {name} is paid, which his trade bonus depends on", missing=True)
    return replace(usual, ranges=(*usual.ranges, Range(his_pay, down, up)))


def _bonus_for(league: League, now: Salary, rows: Sequence[Salary], amounts: dict) -> TradeBonus:
    """Article XXIV 2(a): a percent of the base pay still to be earned, without option years nobody has picked up.

    VII 3(b)(2) spreads it over those seasons by how much of each one's pay is guaranteed.
    """
    name, facts = league.players[now.player].name, trade_facts_of(league, now.player)
    if facts.trade_bonus == 0:
        ranges = bonus_range(league, now, after_season(league.day, amounts))  # one in an extension has its own file
        return TradeBonus({}, 0, ranges) if ranges else NO_BONUS
    unknown = Doubt("T9", f"whether {name} gets a bonus if he's traded", missing=True)
    if now.cap_hit is None:
        return TradeBonus({}, 0, (Range(unknown if facts.trade_bonus is None else _amount(name), up=inf),))
    covered = []
    for row in rows:
        if row.season > now.season and row.option and "picked up" not in row.option:
            break
        covered.append(row)
    base = {row.season: (row.cap_hit or 0) - bonuses_in(league, row) for row in covered}
    base[now.season] *= _days_left(league.day, amounts)
    percent = Fraction(MOST_TRADE_BONUS) if facts.trade_bonus is None else facts.trade_bonus
    most_in_all = inf if facts.bonus_limit is None else facts.bonus_limit
    total = min(percent / 100 * sum(base.values()), most_in_all)
    parts = [protected(row, league.day) for row in covered]
    could_be = [_could_be_protected(row, league.day) for row in covered]
    if league.day >= date.fromisoformat(amounts["full_pay_counts_from"]):  # rule L2: from then on this season's is
        parts[0] = Fraction(1)
        could_be[0] = Fraction(1), Fraction(1)
    even = [least or Fraction(part is None) for part, (least, _) in zip(parts, could_be, strict=True)]
    if not sum(even):
        even[0] = Fraction(1)
    shares = {row.season: total * part / sum(even) for row, part in zip(covered, even, strict=True)}
    uncut = share = shares[now.season]
    smallest = _this_seasons_share(could_be[0][0], sum(most for _, most in could_be[1:]))
    biggest = _this_seasons_share(could_be[0][1], sum(least for least, _ in could_be[1:]))
    doubts, high, all_bonuses = [], share, False
    if len(covered) > 1 and None in parts:
        what = f"how much of {name}'s pay is guaranteed, which decides how his trade bonus is spread"
        doubts.append(Doubt("T9", what, missing=True))
        high = total * biggest
    if any(row.cap_hit is None for row in covered):
        what = f"what {name} is paid in later seasons, which his trade bonus depends on"
        doubts.append(Doubt("T9", what, missing=True))
        high = most_in_all * biggest if biggest else 0
    if facts.likely_bonus is None and not any(b.player == now.player for b in league.bonuses):
        what = f"how much of {name}'s pay is bonuses, which his trade bonus isn't a percent of"
        doubts.append(Doubt("T9", what, missing=True))
        all_bonuses = True
    unconfirmed = any(salary_is_open(league, row) for row in covered)
    if unconfirmed:
        doubts.append(Doubt("T9", f"what {name} is paid, which his trade bonus depends on", missing=True))
        high = most_in_all * biggest if biggest else 0
    room, most_room, doubt = _room_to_maximum(league, now, high, amounts)
    if salary_is_open(league, now):
        room, most_room = Fraction(0), inf
    if doubt and high > room:
        doubts.append(doubt)
    capped = high > most_room
    low, share, high = (
        (0 if all_bonuses or unconfirmed else min(total * smallest, room)),
        min(share, most_room),
        min(high, most_room),
    )
    whole = shares
    if uncut:
        shares = {season: amount * share / uncut for season, amount in shares.items()}
    if facts.trade_bonus is None:  # it could be anything from nothing to the most the rules allow
        return TradeBonus({}, 0, (Range(unknown, up=_whole(high)),))
    if any(row.option.endswith(IN_TRADE) for row in covered):  # XXIV 2(a)(ii): "if not yet exercised"
        without = [replace(r, option=r.option.removesuffix(IN_TRADE)) for r in rows]
        other = _bonus_for(league, now, without, amounts).seasons.get(now.season, 0)
        if other != round(share):
            doubts.append(
                Doubt(
                    "T9",
                    f"whether an option year picked up in the trade itself counts toward {name}'s trade bonus",
                    missing=True,
                )
            )
            low, high = min(low, other), max(high, other)
    down, up = _whole(share - low), _whole(high - share)
    ranges = tuple(Range(d, down, up) for d in doubts if down or up)
    if len(ranges) > 1:  # they all move the same amount, so together they can't move it further than one would
        ranges = (Range(_amount(name), ranges[0].down, ranges[0].up),)
    all_paid = all(row.cap_hit is not None for row in covered)
    later = ()
    if len(covered) > 1:
        next_one, pay_known = season_after(now.season), all_paid and not unconfirmed
        most = inf if not pay_known else total if None in parts else whole[next_one]
        if not ranges and not capped:
            later = doubts
        elif not ranges and share and None in parts:  # the maximum sets this season's part, and the rest follows it
            later, most = doubts[:1], share / could_be[0][0] if could_be[0][0] else inf
        later = tuple(Range(doubt, round(shares[next_one]), _whole(most - shares[next_one])) for doubt in later[:1])
        if capped and _cut_key(now.player) not in league.trusted:
            most = inf if not pay_known else total if None in parts else whole[next_one]
            later = (*later, Range(_cut_doubt(name), up=_whole(most - shares[next_one])))
    seasons = {s: round(amount) for s, amount in shares.items()}
    return TradeBonus(seasons, round(uncut), ranges, all_paid, later, capped)


def _cut_key(player: str) -> tuple[str, ...]:
    return "cut bonus", player


def _cut_doubt(name: str) -> Doubt:
    what = f"whether the part of {name}'s trade bonus that his maximum cuts is gone for later seasons too"
    return Doubt("T9", what, missing=True)


def cut_fact(league: League, player: str, amounts: dict) -> Fact | None:
    """That what his maximum salary cuts from his trade bonus this season is gone for the later ones too. That is our
    reading. It only matters once next season's total does (rule L1)."""
    now = league.contract(player)
    if not after_season(league.day, amounts) or now.status == "two-way":
        return None
    rows = [s for s in league.contract_rows(player) if s.season >= league.season]
    if len(rows) < 2 or not _trade_bonus(league, now, rows, amounts).capped:
        return None
    what = f"that the part of {league.players[player].name}'s trade bonus that his maximum cuts is gone for later "
    what += "seasons too"
    return Fact(_cut_key(player), "T9", what, None, "our own reading of the CBA", (), question=CUT)


def _whole(amount: Fraction | float) -> float:
    return amount if amount == inf else round(amount)


def _amount(name: str) -> Doubt:
    return Doubt("T9", f"how big {name}'s trade bonus is", missing=True)


def bonuses_in(league: League, row: Salary) -> int:
    """The bonuses in his salary that season. They aren't base pay."""
    listed = sum(b.amount for b in league.bonuses if (b.player, b.season) == (row.player, row.season) and b.counts)
    return listed or (trade_facts_of(league, row.player).likely_bonus or 0) * (row.season == league.season)


def _room_to_maximum(
    league: League, now: Salary, share: Fraction | float, amounts: dict
) -> tuple[Fraction, Fraction | float, Doubt | None]:
    """How much a trade bonus can add this season: the least and the most it could be, and what we'd need to know.

    Article II 7(f): his salary and unlikely bonuses can't go over his share of the cap, or 105% of last season's pay.
    """
    facts, name = trade_facts_of(league, now.player), league.players[now.player].name
    paid = now.cap_hit + (now.unlikely_bonus or 0)
    lowest = min(amounts["maximum_by_years"].values())
    share_of_cap = Fraction(facts.max_percent * amounts["cap"], 100) if facts.max_percent else lowest
    least = Fraction(max(0, max(share_of_cap, MOST_RAISE * (facts.pay_last_season or 0)) - paid))
    if share <= least or (facts.max_percent and facts.pay_last_season is not None):
        return least, least, None
    return least, inf, Doubt("T9", f"{name}'s maximum salary, which limits his trade bonus", missing=True)


def _reached(result: TeamResult | None, needs: Sequence[str]) -> bool | None:
    if result is None:
        return None
    return all(
        result.wins >= int(need.split()[0])
        if need.endswith("wins")
        else REACHED.index(result.reached) >= REACHED.index(need)
        for need in needs
    )


def _would_earn(league: League, bonus: Bonus, team: str) -> bool | None:
    """Rule M9: would he earn it if he and this team did what they did last season? None if we don't know."""
    if bonus.team_part == ():  # his own results move with him, so it keeps its status
        return bonus.counts
    result = league.team_results.get((team, seasons_before(league.season, 1)[0]))
    team_part = None if bonus.team_part is None else _reached(result, bonus.team_part)
    if False in (bonus.own_part, team_part):
        return False
    return None if None in (bonus.own_part, team_part) else True


def _judged_again(league: League, now: Salary, team: str) -> tuple[int, list[Range], tuple[Bonus, ...]]:
    """How much more of his bonuses counts in his salary on the new team, or less if it's below zero."""
    name, facts = league.players[now.player].name, trade_facts_of(league, now.player)
    more, ranges, changes = 0, [], []
    mine = [b for b in league.bonuses if (b.player, b.season) == (now.player, now.season)]
    unknown = Doubt("M9", f"what {name}'s bonuses are for, so whether they count on his new team", missing=True)
    down = up = 0
    for bonus in mine:
        earns = _would_earn(league, bonus, team)
        if earns is False or (earns and bonus.all_known):
            if earns != bonus.counts:
                more += bonus.amount if earns else -bonus.amount
                changes.append(bonus)
            if not bonus.all_known and bonus_is_open(league, now.player):
                what = f"what all of {name}'s bonuses are for. By the ones that are reported, none of this counts"
                ranges.append(Range(Doubt("M9", what, missing=True), up=bonus.amount))
        elif bonus.counts:
            down += bonus.amount
        else:
            up += bonus.amount
    if not mine:
        down = (now.cap_hit or 0) if facts.likely_bonus is None else facts.likely_bonus
        up = inf if now.unlikely_bonus is None else now.unlikely_bonus
    if down or up:
        ranges.append(Range(unknown, down, up))
    return more, ranges, tuple(changes)
