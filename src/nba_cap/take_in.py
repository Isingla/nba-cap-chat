"""The most a team can take in for what it sends: by any rule or several together, and never over a line it's held to.

It's for as many incoming players as the trade has, because no two limits are ever added together for one player (rule
T5). Roster spots, dates and picks have no part in it.
"""

from dataclasses import dataclass, replace

from .matching import NO_LIMIT_KNOWN, Side
from .ways import search, take_most


@dataclass(frozen=True)
class TakeIn:
    """One team's numbers, kept until someone asks for the most.

    line is the one it can't go over however it matches, such as by a lock it has or cash it sends (rule M4). With
    line_open we don't know if there is one, and line is the tightest it could be.
    """

    side: Side
    line: str | None
    line_open: bool = False
    works_next_season: bool = True  # less pay this season can't help a team over its line for the next one (rule L1)
    averaged: bool = False  # someone fits at another amount than he is paid, so one number can't say both (rule L12)

    def most(self) -> dict | None:
        """None if nobody it gets needs matching, no amount would do, or one number can't say it."""
        side = self._with_any_pay()
        known = all(a.known for a in (*side.sent, *side.free))
        if not side.got or self.averaged or not self.works_next_season or not known:
            return None
        doubts = side.doubts()
        if not (most := take_most(side.case(doubts, False), self.line)) or most.total >= NO_LIMIT_KNOWN:
            return None
        open_ = self.line_open or bool(side.maybe_free) or not most.tried_all
        if doubts and not open_:
            could = take_most(side.case(doubts, True), self.line)
            open_ = could is None or could.total != most.total
        way, on_minimums = search(most.case).best, sum(a.usual for a in side.free)
        return {
            "amount": int(most.total) + on_minimums,
            "at_least": open_,
            "held_by": most.held_by,
            "locks_under": way.lock,
            "on_minimum_deals": on_minimums,
            "pieces": [
                {
                    "rule": piece.rule,
                    "sends": [side.sent[i].player for i in piece.sent],
                    "players": len(piece.got),
                    "pay": int(sum(most.case.got[i] for i in piece.got)),
                }
                for piece in way.pieces
            ],
        }

    def _with_any_pay(self) -> Side:
        """The side without what we don't know about the pay of the players it gets, because this tries other pay."""
        his = {r.doubt for a in self.side.got for r in a.ranges}

        def sure(amount):
            return amount and replace(amount, ranges=tuple(r for r in amount.ranges if r.doubt not in his))

        return replace(
            self.side,
            got=tuple(map(sure, self.side.got)),
            apron=sure(self.side.apron),
            has=tuple(replace(h, uses=tuple(map(sure, h.uses))) for h in self.side.has),
        )
