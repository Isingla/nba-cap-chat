"""Don't work a thing out twice when nothing it looked at has changed.

certainty.py tries a move many times, each with other unconfirmed facts taken as right. Most of one try is the same as
the last one: a team's half of a trade doesn't change with pay that team never looks at. So this writes down which facts
and calls were asked about on the way to a result, and what the answers were. The result is used again only while every
one of those answers is still the same.
Anything else that can differ from one try to the next has to be passed along as well, such as the salaries once a trade
picks up an option.
"""

from collections.abc import Callable, Collection, Hashable
from dataclasses import dataclass, field, replace

from .data import League


@dataclass(frozen=True, eq=False)
class Noted:
    """League.trusted or League.leaning, noting each question about it. It can only be asked "is this in it?" and be
    added to, so nothing can look at it without being noted."""

    holds: Collection[Hashable]
    asked: dict[Hashable, bool] = field(default_factory=dict)

    def __contains__(self, key: Hashable) -> bool:
        self.asked[key] = found = key in self.holds
        return found

    def __or__(self, more: Collection[Hashable]) -> "_Added":
        return _Added(self, frozenset(more))


@dataclass(frozen=True, eq=False)
class _Added:
    """The same with more in it. Only what those don't settle is asked of the one before."""

    before: "Noted | _Added"
    more: frozenset[Hashable]

    def __contains__(self, key: Hashable) -> bool:
        return key in self.more or key in self.before

    def __or__(self, more: Collection[Hashable]) -> "_Added":
        return _Added(self, frozenset(more))


@dataclass(frozen=True)
class _Kept[Result]:
    given: tuple
    trusted: dict[Hashable, bool]
    leaning: dict[Hashable, bool]
    result: Result

    def still_right(self, league: League, given: tuple) -> bool:
        def same(asked: dict[Hashable, bool], now: Collection[Hashable]) -> bool:
            return all((key in now) == found for key, found in asked.items())

        return self.given == given and same(self.trusted, league.trusted) and same(self.leaning, league.leaning)


def remembering[Result](work_out: Callable[..., Result]) -> Callable[..., Result]:
    """work_out(league, *given), without doing it again when it can't come out another way.

    Use a new one for each move, and give it leagues that only differ in trusted, leaning, or something in given. The
    result is shared, so whoever changes it has to copy it first.
    """
    kept: list[_Kept[Result]] = []

    def ask(league: League, *given: object) -> Result:
        for one in kept:
            if one.still_right(league, given):
                return one.result
        trusted, leaning = Noted(league.trusted), Noted(league.leaning)
        result = work_out(replace(league, trusted=trusted, leaning=leaning), *given)
        kept.append(_Kept(given, trusted.asked, leaning.asked, result))
        return result

    return ask
