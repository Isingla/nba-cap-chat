"""Do the salaries in a trade match, for one team? Rules T1, T2 and T4, with the hard caps they set (M4) and rule S5.

Each amount has a lowest and a highest value, because some depend on a fact we don't have or a rule we don't check yet.
A team matches only if it does with the worst values, and fails only if it does with the best ones. In between, and
where a way of matching we don't look for yet could work, the answer is unclear.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from math import inf

from .facts import FIRST, SECOND

MOST_TO_SPLIT = 8  # more incoming players than this and looking at every split takes too long


@dataclass(frozen=True)
class Doubt:
    """Why something isn't settled. missing is a fact we don't have. Without it, the rule isn't checked yet."""

    rule: str | None
    what: str
    missing: bool = False
    link: str | None = None


@dataclass(frozen=True)
class Range:
    """How far one doubt could move an amount."""

    doubt: Doubt
    down: float = 0
    up: float = 0


@dataclass(frozen=True)
class Amount:
    """What one player counts for. usual is his plain salary, before any doubt."""

    player: str
    usual: int
    ranges: tuple[Range, ...] = ()

    @property
    def low(self) -> float:
        return max(0, self.usual - sum(r.down for r in self.ranges))

    @property
    def high(self) -> float:
        return self.usual + sum(r.up for r in self.ranges)


@dataclass(frozen=True)
class Saved:
    """An exception that might take a player in without matching. We don't check these yet."""

    rule: str
    limit: float
    locks_under: str | None


@dataclass(frozen=True)
class Side:
    """One team's half of the trade. Only players whose pay counts are in sent and got."""

    figures: dict
    sent: tuple[Amount, ...]
    got: tuple[Amount, ...]
    apron: Amount  # its apron salary right after the trade
    used_taxpayer: bool  # rule S5: no first-apron tool for the rest of the season
    maybe_minimum: frozenset[str] = frozenset()  # incoming players who may need no matching (T7)
    saved: tuple[Saved, ...] = ()
    cap_room: float = 0  # the most it could have once it has sent its players (T6)
    combining: tuple[Doubt, ...] = ()  # reasons these players may not be combined

    def worst(self) -> "Numbers":
        return self._numbers(lambda a: a.low, lambda a: a.high)

    def best(self) -> "Numbers":
        return self._numbers(lambda a: a.high, lambda a: a.low)

    def _numbers(self, out: Callable, into: Callable) -> "Numbers":
        return Numbers(
            tuple(out(a) for a in self.sent),
            tuple(into(a) for a in self.got),
            into(self.apron),
            self.figures,
            self.used_taxpayer,
        )

    def doubts(self) -> list[Doubt]:
        return list(dict.fromkeys(r.doubt for a in (*self.sent, *self.got, self.apron) for r in a.ranges))

    def with_only(self, doubt: Doubt | None) -> "Side":
        """The same side with every other doubt settled at the plain salaries."""

        def keep(a: Amount) -> Amount:
            return replace(a, ranges=tuple(r for r in a.ranges if r.doubt == doubt))

        return replace(self, sent=tuple(map(keep, self.sent)), got=tuple(map(keep, self.got)), apron=keep(self.apron))


@lru_cache(maxsize=4096)
def _left_over(sent: tuple[float, ...], got: tuple[float, ...], extra: int) -> float:
    """The least that sticks out when each incoming player is put against one outgoing player (T2). 0 is a match."""
    best = [0.0] + [inf] * (2 ** len(got) - 1)  # for each set of incoming players, using the outgoing ones so far
    totals = [sum(pay for i, pay in enumerate(got) if group >> i & 1) for group in range(len(best))]
    for pay in sent:
        after = list(best)
        for group in range(1, len(best)):
            part = group
            while part:
                after[group] = min(after[group], best[group ^ part] + max(0, totals[part] - pay - extra))
                part = (part - 1) & group
        best = after
    return best[-1]


@dataclass(frozen=True)
class Numbers:
    """One set of values for a side. The over_... parts say how far each way of matching is from working."""

    sent: tuple[float, ...]
    got: tuple[float, ...]
    apron: float
    figures: dict = field(hash=False)
    used_taxpayer: bool

    @cached_property
    def out(self) -> float:
        return sum(self.sent)

    @cached_property
    def into(self) -> float:
        return sum(self.got)

    @property
    def extra(self) -> int:
        """The $250,000, which a team over the first apron after the trade doesn't get (T2)."""
        return self.figures["matching_extra"] if self.apron <= self.figures[FIRST] else 0

    def bigger(self, out: float) -> float:
        """The most a team can take back for this much with the bigger matching rule (T1)."""
        extra, more = self.figures["matching_extra"], self.figures["bigger_matching_extra"]
        if out == inf:
            return inf
        return max(min(2 * out + extra, out + more), out * 5 // 4 + extra)

    def one_by_one(self) -> bool:
        if len(self.got) > MOST_TO_SPLIT or inf in self.got:
            return False
        return _left_over(self.sent, self.got, self.extra) == 0

    def combined(self) -> bool:
        return len(self.sent) > 1 and self.into <= self.out + self.extra and self.apron <= self.figures[SECOND]

    def with_bigger(self) -> bool:
        if not self.sent or self.used_taxpayer:
            return False
        return self.into <= self.bigger(self.out) and self.apron <= self.figures[FIRST]

    def matches(self) -> bool:
        return self.one_by_one() or self.combined() or self.with_bigger()


# The ways to match we look for, the one that limits the team least first.
WAYS = (("T2", Numbers.one_by_one, None), ("T4", Numbers.combined, SECOND), ("T1", Numbers.with_bigger, FIRST))


def _way(side: Side) -> tuple[str, str | None] | None:
    """The least limiting way that works whatever the unsettled amounts turn out to be, and the lock it brings."""
    numbers = side.worst()
    for rule, works, lock in WAYS:
        combines = rule != "T2" and len(side.sent) > 1
        if works(numbers) and not (combines and side.combining):
            return rule, lock
    return None


def _helpers(side: Side, lock: str | None) -> list[str]:
    """Rules we don't check yet that could make it match, or with lock, make it match with a lighter lock or none.

    Every guess here is on the generous side, so an empty list is certain.
    """
    best, figures, extra = side.best(), side.figures, side.figures["matching_extra"]
    lines = {None: (FIRST, SECOND), FIRST: (SECOND,), SECOND: ()}[lock]  # the locks that are still worth finding
    lines = [line for line in lines if best.apron <= figures[line]]
    saved = [s for s in side.saved if s.locks_under is None or s.locks_under in lines]

    def could(rules: set[str]) -> bool:
        use = [s for s in saved if s.rule in rules]
        left = [a.low for a in side.got if not ("T7" in rules and a.player in side.maybe_minimum)]
        stay = tuple(pay for pay in left if not any(pay <= s.limit + extra for s in use))
        total = max(sum(stay), sum(left) - sum(s.limit + extra for s in use))
        if "T6" in rules and total <= side.cap_room + extra:
            return True
        groups = min(len(best.sent), len(left)) if "T5" in rules else 1  # each incoming player goes with one group
        if total <= best.out + len(best.sent) * best.extra and (
            "T5" in rules if len(stay) > MOST_TO_SPLIT else _left_over(best.sent, stay, best.extra) == 0
        ):
            return True
        if SECOND in lines and len(best.sent) > 1 and total <= best.out + groups * best.extra:
            return True
        if FIRST in lines and best.sent and not best.used_taxpayer:
            return total <= (sum(map(best.bigger, best.sent)) if groups > 1 else best.bigger(best.out))
        return False

    if could(set()):
        return []
    rules = [*dict.fromkeys(s.rule for s in saved), "T5", "T6", *["T7"] * bool(side.maybe_minimum)]
    alone = [rule for rule in rules if could({rule})]
    return sorted(alone or (rules if could(set(rules)) else []))


def _least(works: Callable[[int], bool], most: float) -> int:
    """The smallest whole number that works, when every bigger one does too."""
    low, high = 0, int(most)
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if works(middle) else (middle + 1, high)
    return low


def _gaps(numbers: Numbers) -> tuple[int | None, int | None]:
    """The least it has to take back less, or send more, to match. Everything else in the trade stays the same."""
    if inf in (numbers.into, numbers.out, numbers.apron):
        return None, None
    n, first = numbers, numbers.figures[FIRST]

    def together(less: int, more: int) -> bool:
        if not n.sent and not more:
            return less >= n.into
        changed = replace(n, sent=(n.out + more,), got=(n.into - less,), apron=n.apron - less - more)
        combined = changed.into <= changed.out + changed.extra
        combines = len(n.sent) + bool(more) > 1
        return (combined and (not combines or changed.apron <= n.figures[SECOND])) or changed.with_bigger()

    ways = [_least(lambda x: together(x, 0), n.into)], [_least(lambda x: together(0, x), n.into)]
    if n.sent and len(n.got) <= MOST_TO_SPLIT:
        plain = int(_left_over(n.sent, n.got, 0))
        with_extra = int(max(_left_over(n.sent, n.got, n.figures["matching_extra"]), n.apron - first))
        for way in ways:
            way.append(min(plain, with_extra))
    return min(ways[0]), min(ways[1])


def _tried(numbers: Numbers) -> list[dict]:
    """What each way allows, for a team that doesn't match."""

    def way(rule: str, limit: float | None, line: str | None, barred_by: str | None = None) -> dict:
        def whole(amount: float | None) -> int | None:
            return None if amount in (None, inf) else int(amount)

        over_line = numbers.apron - numbers.figures[line] if line else 0
        return {
            "rule": rule,
            "most_it_can_take": whole(limit),
            "too_much_by": None if limit is None else whole(max(0, numbers.into - limit)),
            "needs_to_be_under": line,
            "over_that_by": whole(max(0, over_line)),
            "barred_by": barred_by,
        }

    if not numbers.sent:
        return [way("T2", 0, None)]
    one = len(numbers.sent) == 1
    ways = [way("T2", numbers.out + numbers.extra if one else None, None)]
    if not one:
        ways.append(way("T4", numbers.out + numbers.extra, SECOND))
    ways.append(way("T1", numbers.bigger(numbers.out), FIRST, "S5" if numbers.used_taxpayer else None))
    return ways


def _split(numbers: Numbers) -> bool:
    return len(numbers.sent) > 1 and len(numbers.got) > 1


def check(side: Side) -> dict:
    """The result for one team: pass, broken or unclear, with the way it matches or how far off it is."""
    usual = side.with_only(None).best()
    result = {
        "result": "pass",
        "sends": int(usual.out),
        "takes_back": int(usual.into),
        "way": [],
        "locks_under": None,
        "lock_may_be_avoided_by": [],
        "take_back_less": None,
        "or_send_more": None,
        "at_least": False,
        "tried": [],
        "unclear": [],
    }
    if not side.got:
        return result
    if found := _way(side):
        rule, lock = found
        rules = [rule, *["T5"] * (rule == "T2" and _split(usual))]
        return result | {
            "way": rules,
            "locks_under": lock,
            "lock_may_be_avoided_by": _helpers(side, lock) if lock else [],
        }
    best = side.best()
    if not best.matches() and not _helpers(side, None):
        less, more = _gaps(best)
        return result | {
            "result": "broken",
            "take_back_less": less,
            "or_send_more": more,
            "at_least": bool(side.doubts()),
            "tried": _tried(usual),
        }
    return result | {"result": "unclear", "tried": _tried(usual), "unclear": _why_unclear(side)}


def _why_unclear(side: Side) -> list[Doubt]:
    usual = side.with_only(None)
    why = [doubt for doubt in side.doubts() if _unclear(side.with_only(doubt))]
    if not usual.best().matches():
        why += [Doubt(rule, NOT_LOOKED_FOR[rule]) for rule in _helpers(usual, None)]
    elif not _way(usual):
        why += side.combining
    return why or [*side.doubts(), *side.combining]


def _unclear(side: Side) -> bool:
    return not _way(side) and (side.best().matches() or bool(_helpers(side, None)))


NOT_LOOKED_FOR = {
    "T3": "a saved trade exception might take in a player",
    "T5": "splitting the trade into pieces might make it match",
    "T6": "cap room might take in the players",
    "T7": "a player on a minimum deal might need no matching",
    "T8": "the mid-level, room or bi-annual exception might take in a player",
    "L15": "an injured player exception might take in a player",
}
