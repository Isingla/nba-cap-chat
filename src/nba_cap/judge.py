"""Decide if one amount is confirmed, and which number shows when it isn't. The rules are "Daily updates" in
docs/PRODUCT.md. Every kind of move uses this, and nothing else may call an amount confirmed.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

STORY, CAPSHEETS, BALLDONTLIE = "news story", "Capsheets", "BALLDONTLIE"
ESPN = (
    "ESPN"  # a story there, or one that credits it. It can confirm like any story, but its own numbers had big mistakes
)
OURS, MINIMUM = "our estimate", "minimum"
SITES = (STORY, CAPSHEETS, BALLDONTLIE)  # who can make a claim, and whose number shows first
SOURCES = (*SITES, ESPN, OURS, MINIMUM)  # where a number that isn't confirmed can come from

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


def site(link: str) -> str:
    """The site a link goes to, so that two parts of one site count once. Empty if it isn't one link."""
    found = re.fullmatch(r"https?://([A-Za-z0-9.-]+)(/\S*)?", link)
    return ".".join(found[1].lower().split(".")[-2:]) if found else ""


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
        for owner in (BALLDONTLIE, CAPSHEETS):  # the weaker one first, for a story that credits both
            if self._credits(OWNERS[owner]):
                return owner
        return self.source

    def _credits(self, names: Sequence[str]) -> bool:
        credited = ["".join(filter(str.isalnum, name.lower())) for name in self.credits]
        return any(name in one for name in names for one in credited)

    @property
    def named(self) -> str:
        """What to call it in an answer. BALLDONTLIE itself said nothing if a story only credits Spotrac."""
        if self.rests_on == STORY and (site(self.link) == "espn.com" or self._credits(("espn",))):
            return ESPN
        return self.source if self.rests_on == BALLDONTLIE else self.rests_on


@dataclass(frozen=True)
class Limits:
    """What the pay rules allow: the least, the most, and our own best estimate. None is a figure we can't work out."""

    least: int | None = None
    most: int | None = None
    best: int | None = None
    slack: int = 0  # how far outside two sources that agree can be, such as for a day we can't see
    exact: tuple[int, ...] = ()  # amounts on the pay scale. A deal can pay more, but one that pays this is on the scale

    @property
    def only(self) -> int | None:
        """The one amount the rules allow, if there is just one."""
        return self.least if self.least == self.most else None

    def settles(self, amount: int) -> bool:
        """Do the rules give exactly this amount?"""
        given = self.exact if self.only is None else (self.only,)
        return any(abs(one - amount) <= ROUNDING for one in given)

    def allow(self, amount: int) -> bool:
        low = self.least is None or amount >= self.least - self.slack - ROUNDING
        return low and (self.most is None or amount <= self.most + self.slack + ROUNDING)


@dataclass(frozen=True)
class Judged:
    amount: int | None
    confirmed: bool
    source: str  # one of SOURCES, or empty when there is no number
    links: tuple[str, ...] = ()
    by_rule: bool = False  # confirmed by one source and a rule, not by two sources
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settled:
    """What the sources say in words, such as the exception that paid for a deal."""

    says: str
    confirmed: bool  # by two sources. One source and a rule is for whoever knows the rule to decide
    source: str
    links: tuple[str, ...]
    notes: tuple[str, ...]
    disputed: bool = False


def settle(claims: Sequence[tuple[str, Claim]]) -> Settled | None:
    """The same rules as for an amount, for something that is said in words. None if nobody says anything."""
    shown = next((one for site in SITES for one in claims if one[1].rests_on == site), None)
    if not shown:
        return None
    says, first = shown
    counted = [(what, claim) for what, claim in claims if claim.rests_on in (STORY, CAPSHEETS)]
    agree = [claim for what, claim in counted if what == says]
    two = {claim.rests_on for claim in agree} == {STORY, CAPSHEETS} and len({site(c.link) for c in agree}) > 1
    disputed = len(agree) < len(counted)
    return Settled(
        says,
        two and not disputed,
        first.named,
        tuple(dict.fromkeys(claim.link for claim in (agree if two else [first]))),
        tuple(dict.fromkeys(f"{claim.named} says {what}" for what, claim in claims if what != says)),
        disputed,
    )


def follows_from(settled: Judged, amount: int) -> Judged:
    """Another amount that a rule works out from one that is confirmed, and that nothing else can change."""
    return Judged(
        amount, settled.confirmed, "" if settled.confirmed else OURS, settled.links, by_rule=settled.confirmed
    )


def _agree(one: Claim, other: Claim) -> bool:
    return abs(one.amount - other.amount) <= max(ROUNDING, (one.rounded_to + other.rounded_to) / 2)


def judge(claims: Sequence[Claim], limits: Limits, minimum: int | None = None) -> Judged:
    """claims are in the order they should be trusted within one kind of source, the newest first."""
    if not claims and limits.only == 0:  # nothing is guaranteed, and nobody prints a zero
        return Judged(0, True, "", by_rule=True)
    exact = [claim for claim in claims if not claim.rounded_to]
    shown = next((claim for site in SITES for claim in exact if claim.rests_on == site), None)
    if not shown:
        amount, source = (limits.best, OURS) if limits.best is not None else (minimum, MINIMUM)
        notes = tuple(f"{claim.named} says about ${claim.amount:,}" for claim in claims)
        return Judged(amount, False, source if amount is not None else "", notes=notes)

    notes = [f"{c.named} says ${c.amount:,}" for c in claims if not _agree(shown, c)]
    if shown.named == shown.source != shown.rests_on:
        notes.append(f"The {shown.named} credits {', '.join(shown.credits)}")
    if not limits.allow(shown.amount):
        least, most = ("nobody knows" if x is None else f"${x:,}" for x in (limits.least, limits.most))
        notes.append(f"The pay rules allow {least} to {most}")
    counted = [claim for claim in claims if claim.rests_on in (STORY, CAPSHEETS)]
    settled = shown in counted and all(_agree(shown, c) for c in counted) and limits.allow(shown.amount)
    two = {claim.rests_on for claim in counted} == {STORY, CAPSHEETS} and len({site(c.link) for c in counted}) > 1
    ruled = limits.settles(shown.amount)
    backers = counted if settled and two else [shown]
    return Judged(
        shown.amount,
        settled and (two or ruled),
        shown.named,
        tuple(dict.fromkeys(claim.link for claim in backers)),
        by_rule=settled and ruled and not two,
        notes=tuple(dict.fromkeys(notes)),
    )
