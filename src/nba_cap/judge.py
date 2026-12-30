"""Decide if one amount is confirmed, and which number shows when it isn't. The rules are "Daily updates" in
docs/PRODUCT.md. Every kind of move uses this, and nothing else may call an amount confirmed.
"""

from collections.abc import Sequence
from dataclasses import dataclass

STORY, CAPSHEETS, BALLDONTLIE = "news story", "Capsheets", "BALLDONTLIE"
OURS, MINIMUM = "our estimate", "minimum"
SITES = (STORY, CAPSHEETS, BALLDONTLIE)  # who can make a claim, and whose number shows first
FIGURES = (*SITES, OURS, MINIMUM)  # where a number that isn't confirmed can come from

# A story that credits one of these rests on it. JJNBA follows Capsheets, and BALLDONTLIE is probably Spotrac. The other
# salary sites copy each other, so none of them can confirm Capsheets either.
OWNERS = {
    CAPSHEETS: ("capsheets", "gozlan", "thirdapron", "jjnba"),
    BALLDONTLIE: (
        *("balldontlie", "spotrac", "hoopshype", "basketballreference", "bballref", "realgm", "salaryswish", "fanspo"),
        *("salaryleaks", "keithsmith"),
    ),
}
ROUNDING = 1  # two exact figures can each round to their own dollar


@dataclass(frozen=True)
class Claim:
    """What one source says. rounded_to is 100000 for "$1.6MM", and 0 when every dollar is printed."""

    source: str
    link: str
    amount: int
    rounded_to: int = 0
    credits: tuple[str, ...] = ()

    @property
    def rests_on(self) -> str:
        """The source it really is. A story that credits a salary site is that site, and never a second source."""
        credited = ["".join(filter(str.isalnum, name.lower())) for name in self.credits]
        for site in (BALLDONTLIE, CAPSHEETS):  # the weaker one first, for a story that credits both
            if any(owner in name for owner in OWNERS[site] for name in credited):
                return site
        return self.source


@dataclass(frozen=True)
class Limits:
    """What the pay rules allow: the least, the most, and our own best estimate. None is a figure we can't work out."""

    least: int | None = None
    most: int | None = None
    best: int | None = None
    slack: int = 0  # how far outside two sources that agree can be, such as for a day we can't see

    @property
    def only(self) -> int | None:
        """The one amount the rules allow, if there is just one."""
        return self.least if self.least == self.most else None

    def allow(self, amount: int) -> bool:
        low = self.least is None or amount >= self.least - self.slack - ROUNDING
        return low and (self.most is None or amount <= self.most + self.slack + ROUNDING)


@dataclass(frozen=True)
class Judged:
    amount: int | None
    confirmed: bool
    source: str  # one of FIGURES, or empty when there is no number
    links: tuple[str, ...] = ()
    by_rule: bool = False  # confirmed by one source and a rule, not by two sources
    notes: tuple[str, ...] = ()


def _agree(one: Claim, other: Claim) -> bool:
    return abs(one.amount - other.amount) <= max(ROUNDING, (one.rounded_to + other.rounded_to) / 2)


def judge(claims: Sequence[Claim], limits: Limits, minimum: int | None = None) -> Judged:
    """claims are in the order they should be trusted within one kind of source, the newest first."""
    exact = [claim for claim in claims if not claim.rounded_to]
    shown = next((claim for site in SITES for claim in exact if claim.rests_on == site), None)
    if not shown:
        amount, source = (limits.best, OURS) if limits.best is not None else (minimum, MINIMUM)
        notes = tuple(f"{claim.rests_on} says about ${claim.amount:,}" for claim in claims)
        return Judged(amount, False, source if amount is not None else "", notes=notes)

    notes = [f"{c.rests_on} says ${c.amount:,}" for c in claims if not _agree(shown, c)]
    if not limits.allow(shown.amount):
        least, most = ("nobody knows" if x is None else f"${x:,}" for x in (limits.least, limits.most))
        notes.append(f"The pay rules allow {least} to {most}")
    counted = [claim for claim in claims if claim.rests_on in (STORY, CAPSHEETS)]
    settled = shown in counted and all(_agree(shown, c) for c in counted) and limits.allow(shown.amount)
    two = {claim.rests_on for claim in counted} == {STORY, CAPSHEETS}
    ruled = limits.only is not None and abs(limits.only - shown.amount) <= ROUNDING
    backers = counted if settled and two else [shown]
    return Judged(
        shown.amount,
        settled and (two or ruled),
        shown.rests_on,
        tuple(dict.fromkeys(claim.link for claim in backers)),
        by_rule=settled and ruled and not two,
        notes=tuple(dict.fromkeys(notes)),
    )
