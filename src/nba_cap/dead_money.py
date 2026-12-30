"""What a waived player still counts on his old team's books. Rule S17."""

import re
from collections.abc import Sequence
from datetime import date, timedelta

from .assets import TradeFacts
from .data import Salary
from .facts import figures
from .judge import Limits

DAYS_ON_WAIVERS = 2  # by-laws 5.04: other teams have 48 hours to claim him
PART = re.compile(r"partly, \$([\d,]+)")
UNTIL = re.compile(r"until (\d{4}-\d{2}-\d{2})")


def _share(amount: int, days: int, of: int) -> int:
    """Part of an amount, to the nearest dollar."""
    return (2 * amount * days + of) // (2 * of)


def dead_money(
    contract: Sequence[Salary], facts: TradeFacts, waived: date, *, signed: date | None = None, years: int | None = None
) -> dict[str, Limits]:
    """What he can count in each season of his contract, if nobody claims him.

    contract is his rows, the current season's first. signed is the day his deal began, if that was during the season,
    and years is how long he has been in the league. A deal that isn't guaranteed usually leaves one amount. A
    guaranteed one leaves a range, because he may have given some up, and best is then all of it.
    Spreading later seasons over more years (rule L9) isn't worked out here.
    """
    now, *later = contract
    return {now.season: _this_season(now, bool(later), facts, waived, signed, years)} | {
        salary.season: _later(salary, waived) for salary in later
    }


def _this_season(
    salary: Salary, goes_on: bool, facts: TradeFacts, waived: date, signed: date | None, years: int | None
) -> Limits:
    amounts = figures(salary.season)
    if salary.cap_hit is None or not amounts:
        return Limits()
    opens, ends = (date.fromisoformat(amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
    begins, clears = max(opens, signed or opens), waived + timedelta(days=DAYS_ON_WAIVERS)
    season, deal = (ends - opens).days + 1, (ends - begins).days + 1
    past = min(max((clears - begins).days + 1, 0), deal)

    charge = salary.cap_hit - (facts.likely_bonus or 0)
    lowest = highest = charge  # what he is paid himself
    minimums = amounts["full_minimum_by_years"]
    two_years = _share(minimums[2], deal, season)
    if facts.minimum_deal and not goes_on and abs(charge - two_years) <= 1:
        # The league pays the part above the two-year minimum, so his own pay depends on his years.
        lowest, highest = (minimums[2], minimums[-1]) if years is None else (minimums[min(max(years, 2), 10)],) * 2
        lowest, highest = (_share(pay, deal, season) for pay in (lowest, highest))
    least, earned = (min(_share(pay, past, deal), charge) for pay in (lowest, highest))
    sure = _guaranteed(salary, charge, waived, date.fromisoformat(amounts["full_pay_counts_from"]))
    most = max(earned, sure)
    # Without his years, what he has earned is a range, and there is no best figure in it.
    best = most if least == earned or sure >= earned else None
    return Limits(least, most, best, slack=_share(highest, 1, deal))


def _terms(guaranteed: str, waived: date) -> str:
    """yes, no or partly on the day he was waived. unknown if nobody has said."""
    until = UNTIL.search(guaranteed)
    if until and waived >= date.fromisoformat(until[1]):
        return "yes"
    if PART.match(guaranteed):
        return "partly"
    return next((word for word in ("yes", "no") if re.match(rf"{word}\b(?! reported)", guaranteed)), "unknown")


def _guaranteed(salary: Salary, charge: int, waived: date, all_guaranteed: date) -> int:
    """The guaranteed part of this season's pay. If nobody has said, it's the most it could be."""
    terms = "yes" if waived >= all_guaranteed else _terms(salary.guaranteed, waived)
    return {"no": 0, "partly": min(_part(salary), charge)}.get(terms, charge)


def _part(salary: Salary) -> int:
    part = PART.match(salary.guaranteed)
    return int(part[1].replace(",", "")) if part else 0


def _later(salary: Salary, waived: date) -> Limits:
    """A later season. The least is 0, because he may have given it up or it may be spread over more years."""
    if salary.option.startswith("team") and "picked up" not in salary.option:
        return Limits(0, 0, 0)
    terms = _terms(salary.guaranteed, waived)
    sure = {"no": 0, "partly": _part(salary)}.get(terms, salary.cap_hit)
    return Limits(0, sure, sure)
