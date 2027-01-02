"""How sure an answer is. Every kind of move goes through here, after its own rules have been checked.

A move is worked out with our best figures taken as right. If the answer could be another one with other amounts, it
rests on those figures: "likely". If it still can't be settled, one of our own calls on an unclear rule may do it:
"we say". Only one call can. Two together can be worse than even odds, so then it stays "can't tell".
"""

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, replace

from .data import League
from .facts import cited
from .leans import lean
from .limits import CANT_TELL, LEGAL
from .unconfirmed import Fact, trusting


@dataclass(frozen=True)
class Tried[Result]:
    """One way of working the move out. verdict looks only at the rules, with nothing said yet about how sure it is.

    parts are the things that could come out another way, each with how it did. questions are the unclear rules it is
    held up on. cost is how much it limits the teams.
    """

    result: Result
    verdict: str
    parts: dict[Hashable, Hashable]
    questions: tuple[str, ...] = ()
    cost: int = 0


@dataclass(frozen=True)
class Weighed[Result]:
    """best is the answer to give, and plain is the same without any of our calls, for the parts that don't need one.
    rests_on has the facts that could change each part, and by_the_cba what would change it if the CBA didn't settle it
    outright, in the words of facts.by_the_cba. leans are the calls it needs, and our_calls the parts they
    settle.

    surest gives the answer with every fact that could be any amount left open, unless that part rests on it, so how the
    part passes there can't depend on a fact we don't name. if_off leaves open the ones that can only be so far off too.
    The verdict is the same then, but the way it passes can bring a tighter lock."""

    best: Result
    plain: Result
    surest: Callable[[Hashable], Result]
    if_off: Callable[[Hashable], Result]
    rests_on: dict[Hashable, list[Fact]]
    by_the_cba: dict[Hashable, list[dict]]
    leans: tuple[str, ...]
    our_calls: frozenset[Hashable]

    def is_our_call(self, part: Hashable) -> bool:
        """Whether this part is only settled by one of our own calls."""
        return part in self.our_calls


def weigh[Result](
    league: League, facts: Sequence[Fact], work_out: Callable[[League], Tried[Result]]
) -> Weighed[Result]:
    seen: dict[tuple, Tried[Result]] = {}
    settled, facts = [f for f in facts if f.outright], [f for f in facts if not f.outright]

    def look(still_open: Sequence[Fact] = (), leans: Sequence[str] = ()) -> Tried[Result]:
        key = frozenset(still_open), frozenset(leans)
        if key not in seen:
            trusted = trusting(league, [fact for fact in (*facts, *settled) if fact not in key[0]])
            seen[key] = work_out(replace(trusted, leaning=key[1]))
        return seen[key]

    plain = look()
    leans, too_many = _leans_needed(plain, lambda leans: look((), leans))
    used = () if too_many else leans
    best = look((), used)
    ours = frozenset(part for part in best.parts if used and best.parts[part] != plain.parts.get(part))

    def could_change(part: Hashable, these: Sequence[Fact] = facts) -> list[Fact]:
        return named(
            these, lambda some: look(some, used if part in ours else ()).parts.get(part) != best.parts.get(part)
        )

    rests_on = {part: could_change(part) for part in best.parts}
    by_itself = {part: cited(fact.outright for fact in could_change(part, settled)) for part in best.parts}

    def with_open(part: Hashable, some: Sequence[Fact]) -> Result:
        others = [fact for fact in some if fact not in rests_on[part]]
        return look(others, used if part in ours else ()).result

    def surest(part: Hashable) -> Result:
        return with_open(part, [fact for fact in facts if fact.off_by is None])

    def if_off(part: Hashable) -> Result:
        return with_open(part, facts)

    return Weighed(best.result, plain.result, surest, if_off, rests_on, by_itself, leans, ours)


def _leans_needed(plain: Tried, look: Callable[[Sequence[str]], Tried]) -> tuple[tuple[str, ...], bool]:
    """The one call that settles it. A call that rules the move out comes first, then the one that limits the teams
    least. If it takes more than one to be legal, all of those, and True."""
    ours = tuple(q for q in dict.fromkeys(plain.questions) if lean(q))
    if plain.verdict != CANT_TELL or not ours:
        return (), False
    tried = {question: look([question]) for question in ours}
    settles = [question for question in ours if tried[question].verdict != CANT_TELL]
    if settles:
        return (min(settles, key=lambda q: (tried[q].verdict == LEGAL, tried[q].cost)),), False
    return (ours, True) if len(ours) > 1 and look(ours).verdict == LEGAL else ((), False)


def named(facts: Sequence[Fact], changes: Callable[[Sequence[Fact]], bool]) -> list[Fact]:
    """The facts that could change the answer: each one that could alone, then the fewest of the rest that could
    together."""
    if not facts or not changes(facts):
        return []
    found = [fact for fact in facts if changes([fact])] if len(facts) > 1 else list(facts)
    rest = [fact for fact in facts if fact not in found]
    while rest and changes(rest):
        needed = rest
        for fact in rest:
            if changes(fewer := [other for other in needed if other != fact]):
                needed = fewer
        found += needed
        rest = [fact for fact in rest if fact not in needed]
    return [fact for fact in facts if fact in found]
