"""What a waived player still counts on his old team's books. Rule S17."""

import re
from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta
from math import inf

from .assets import TradeFacts
from .data import Salary
from .facts import DAYS_ON_WAIVERS, figures
from .judge import Limits

NOT_CLEARED = "We're waiting for him to clear waivers. If a team claims him, his old team owes $0"
PART = re.compile(r"partly, \$([\d,]+)")
AT_LEAST = re.compile(r"at least \$([\d,]+)")  # his contract says that the guaranteed part can grow
UNTIL = re.compile(r"until (\d{4}-\d{2}-\d{2})")


def _share(amount: int, days: int, of: int) -> int:
    """Part of an amount, to the nearest dollar."""
    return (2 * amount * days + of) // (2 * of)


def dead_money(
    contract: Sequence[Salary],
    facts: TradeFacts,
    waived: date,
    *,
    signed: date | None = None,
    years: int | None = None,
    later_bonuses: Mapping[str, int] | None = None,
    days: int = DAYS_ON_WAIVERS,
) -> dict[str, Limits]:
    """What he can count in each season of his contract, if nobody claims him.

    contract is his rows, the current season's first. signed is the day his deal began, if that was during the season,
    and years is how long he has been in the league. later_bonuses is the part of each later season's pay that is
    bonuses he was expected to earn. days is how long he is on waivers. A deal that isn't guaranteed usually
    leaves one amount. A guaranteed one leaves a range, because he may have given some up, and best is then all of it.
    Spreading later seasons over more years (rule L9) isn't worked out here.
    """
    now, *later = contract
    return {now.season: _this_season(now, bool(later), facts, waived, signed, years, days)} | {
        salary.season: _later(salary, waived, (later_bonuses or {}).get(salary.season, 0)) for salary in later
    }


def _this_season(
    salary: Salary,
    goes_on: bool,
    facts: TradeFacts,
    waived: date,
    signed: date | None,
    years: int | None,
    days: int,
) -> Limits:
    amounts = figures(salary.season)
    if not amounts:
        return Limits()
    opens, ends = (date.fromisoformat(amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
    begins, clears = max(opens, signed or opens), waived + timedelta(days=days)
    season, deal = (ends - opens).days + 1, (ends - begins).days + 1
    if deal <= 0:
        return Limits()
    past = min(max((clears - begins).days + 1, 0), deal)
    minimums = amounts["full_minimum_by_years"]
    if salary.cap_hit is None:  # at least the minimum for his years, for the days so far
        return Limits(least=_share(minimums[min(years or 0, 10)], past, season))

    charge = salary.cap_hit - (facts.likely_bonus or 0)
    lowest = highest = charge  # what he is paid himself
    two_years = _share(minimums[2], deal, season)
    if facts.minimum_deal is not False and not goes_on and abs(charge - two_years) <= 1:
        # The league pays the part above the two-year minimum, so his own pay depends on his years.
        lowest, highest = (minimums[2], minimums[-1]) if years is None else (minimums[min(max(years, 2), 10)],) * 2
        lowest, highest = (_share(pay, deal, season) for pay in (lowest, highest))
        if facts.minimum_deal is None:
            lowest = charge
    least, earned = (min(_share(pay, past, deal), charge) for pay in (lowest, highest))
    # All of it counts if he is still under contract on January 10. full_pay_counts_from is that less two days.
    all_from = date.fromisoformat(amounts["full_pay_counts_from"]) - timedelta(days=days - DAYS_ON_WAIVERS)
    sure = _guaranteed(salary, charge, waived, all_from)
    most = max(earned, sure)
    if facts.likely_bonus is None:  # some of his pay could be bonuses that no longer count
        return Limits(0, most, most)
    # Without his years, what he has earned is a range, and there is no best figure in it.
    best = most if least == earned or sure >= earned else None
    return Limits(least, most, best, slack=_share(highest, 1, deal))


def _terms(guaranteed: str, waived: date) -> str:
    """yes, no or partly on the day he was waived. unknown if nobody has said."""
    until = UNTIL.search(guaranteed)
    if until and waived >= date.fromisoformat(until[1]):
        return "yes"
    return _says(guaranteed)


def _says(guaranteed: str) -> str:
    """The same before the day it all becomes guaranteed."""
    if PART.match(guaranteed):
        return "partly"
    return next((word for word in ("yes", "no") if re.match(rf"{word}\b(?! reported)", guaranteed)), "unknown")


def _guaranteed(salary: Salary, charge: int, waived: date, all_guaranteed: date) -> int:
    """The guaranteed part of this season's pay. If nobody has said, it's the most it could be."""
    terms = "yes" if waived >= all_guaranteed else _terms(salary.guaranteed, waived)
    return {"no": 0, "partly": min(part_of(salary.guaranteed) or 0, charge)}.get(terms, charge)


def part_of(guaranteed: str) -> int | None:
    """The dollars in "partly, $1,000,000". None if it isn't an amount."""
    part = PART.match(guaranteed)
    return int(part[1].replace(",", "")) if part else None


def at_least(guaranteed: str) -> int:
    """The dollars in "at least $1,000,000", a guaranteed part that can still grow. 0 if it isn't one."""
    part = AT_LEAST.match(guaranteed)
    return int(part[1].replace(",", "")) if part else 0


def guaranteed_in_writing(
    contract: Sequence[Salary], waived: date, as_of: date, amounts: dict, guessed: Collection[str]
) -> tuple[float, float]:
    """The least and the most his contract itself guaranteed on the day he was waived, this season and later ones
    together (rule L14). guessed has the seasons nobody said anything about.

    On January 10 the league guarantees everyone's pay, whatever his contract says. That isn't in writing, but in data
    from that day on a contract that always said yes looks the same.
    """
    by_league, least, most = amounts["pay_guaranteed_from"], 0, 0
    for row in contract:
        if row.option.startswith("team") and "picked up" not in row.option:
            continue
        whole = inf if row.cap_hit is None else row.cap_hit
        until = UNTIL.search(row.guaranteed)
        by_then = until and until[1] == by_league
        terms = _says(row.guaranteed) if by_then else _terms(row.guaranteed, waived)
        now = row.season == contract[0].season
        if row.season in guessed or terms == "yes" and now and not until and as_of >= date.fromisoformat(by_league):
            terms = "unknown"
        sure = {"no": 0, "partly": part_of(row.guaranteed) or 0, "yes": whole}.get(terms)
        least += at_least(row.guaranteed) if sure is None else 0 if sure == inf else sure
        most += whole if sure is None else sure
    return least, most


def _later(salary: Salary, waived: date, bonus: int) -> Limits:
    """A later season. The least is 0, because he may have given it up or it may be spread over more years."""
    if salary.option.startswith("team") and "picked up" not in salary.option:
        return Limits(0, 0, 0)
    terms = _terms(salary.guaranteed, waived)
    sure = {"no": 0, "partly": part_of(salary.guaranteed)}.get(
        terms, None if salary.cap_hit is None else salary.cap_hit - bonus
    )
    grows = terms == "unknown" and at_least(salary.guaranteed)  # then nobody knows how much of it, so none is best
    return Limits(0, sure, None if grows else sure)
