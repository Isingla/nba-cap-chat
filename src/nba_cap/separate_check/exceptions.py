"""The trade exceptions a team can have after a trade or a claim, worked out every way the rules allow.

From the CBA (Article VII 6(j), our rules T1 to T8): a player who is sent alone for less, or for nothing, leaves the
difference as an exception for a year. Combined players, the bigger matching rule and cap room leave none. A player who
comes in can also go into an exception the team already has, and someone on a minimum deal needs no room at all.
What a team chose isn't published, so every choice is kept until Capsheets' list leaves one.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import product

MOST = 200_000  # choices to try
Key = tuple[str, str]  # the exception's name in our data and its last day


class TooMany(Exception):
    pass


@dataclass
class Books:
    """One team's trade exceptions. Each way has what is left of every exception after the team's own choices."""

    start: dict[Key, int]
    ways: list[dict[Key, int]] = field(default_factory=list)
    why_not: str = ""  # why this team's exceptions can't be worked out

    def __post_init__(self) -> None:
        self.ways = self.ways or [dict(self.start)]


@dataclass(frozen=True)
class Coming:
    salary: int
    minimum: bool


def most_back(sent: Sequence[int], bigger: bool, combine: bool, extra: int, step: int) -> int:
    """The most salary that can come back for these players together, if none of it leaves an exception."""
    if not bigger:  # one player matched on his own always leaves what's over, so only combining is left
        return sum(sent) if len(sent) > 1 and combine else -1

    def rule(pay: int) -> int:
        return max(min(2 * pay + extra, pay + step), pay * 5 // 4 + extra)

    return max(rule(sum(sent)), sum(rule(pay) for pay in sent), -1)  # a trade can be split into groups (rule T5)


def after_move(
    books: Books,
    sent: dict[Key, int],
    coming: Sequence[Coming],
    others: Sequence[int],
    day: str,
    *,
    bigger: bool,
    combine: bool,
    extra: int,
    step: int,
) -> None:
    """Every way the team's exceptions can look after this move. others are its mid-level and bi-annual amounts."""
    tried = 0
    found: dict[tuple, dict[Key, int]] = {}
    room = extra if bigger else 0
    for way in books.ways:
        live = [key for key, amount in way.items() if amount > 0 and key[1] >= day]
        size = way | sent
        places = [*sent, *live, "other", "together", "minimum"]
        for roles in product((True, False), repeat=len(sent)):  # is each player who leaves matched alone?
            alone = {key for key, role in zip(sent, roles, strict=True) if role}
            together = [pay for key, pay in sent.items() if key not in alone]
            for picks in product(places, repeat=len(coming)):
                tried += 1
                if tried > MOST:
                    raise TooMany
                sums: dict[object, int] = {}
                for one, place in zip(coming, picks, strict=True):
                    sums[place] = sums.get(place, 0) + one.salary
                if any(key in sent and key not in alone for key in sums):
                    continue
                if any(place == "minimum" and not one.minimum for one, place in zip(coming, picks, strict=True)):
                    continue
                if sums.get("other") and not _fits_others(coming, picks, others):
                    continue
                if together and "together" not in sums:
                    continue  # a player who leaves and isn't matched with anyone always leaves an exception
                if "together" in sums and sums["together"] > most_back(together, bigger, combine, extra, step):
                    continue
                if any(key in size and amount > size[key] + room for key, amount in sums.items()):
                    continue
                left = {key: way[key] - sums[key] if key in sums else way[key] for key in way}
                left |= {key: sent[key] - sums.get(key, 0) for key in alone}
                left = {key: max(amount, 0) for key, amount in left.items() if amount > 0 or key in books.start}
                found[tuple(sorted(left.items()))] = left
    books.ways = list(found.values())
    if not books.ways:
        books.why_not = "no way we know of makes this trade work, so our own math is missing something"
        books.ways = [dict(books.start)]


def _fits_others(coming: Sequence[Coming], picks: Sequence[object], others: Sequence[int]) -> bool:
    """Do the players who go into a mid-level or bi-annual exception fit? There is no extra (rule T8)."""
    into = [one.salary for one, place in zip(coming, picks, strict=True) if place == "other"]
    return sum(into) <= sum(others) and max(into) <= max(others, default=0)
