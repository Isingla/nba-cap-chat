"""Do the salaries in a trade match, for one team? Rules T1 to T8, with the hard caps they set (M4) and rule S5.

Each amount has a lowest and a highest value, because some depend on a fact we don't have or a rule we don't check yet.
A team matches only if it does with the worst values, and fails only if it does with the best ones. In between, the
answer is unclear. ways.py looks for the ways to match once the values are set.
"""

from collections.abc import Collection
from dataclasses import dataclass, field, replace
from math import inf

from .facts import FIRST, SECOND
from .ways import Case, Found, Limits, Room, Tool, Way, can, search, send_more, take_less


@dataclass(frozen=True)
class Doubt:
    """Why something isn't settled. missing is a fact we don't have. Without it, the rule isn't checked yet.

    question is the name of an unclear rule that rules/rules.json can have a lean on.
    """

    rule: str | None
    what: str
    missing: bool = False
    link: str | None = None
    question: str | None = None


@dataclass(frozen=True)
class Range:
    """How far one doubt could move an amount."""

    doubt: Doubt
    down: float = 0
    up: float = 0
    top_up: float = 0  # the part of down that only the tax and the aprons count, so it opens no cap room

    @property
    def room(self) -> float:
        """How much cap room there could be on top of what we have."""
        return self.down - self.top_up


@dataclass(frozen=True)
class Amount:
    """What one player counts for. usual is his plain salary, before any doubt. With no salary known, it is 0."""

    player: str
    usual: int
    ranges: tuple[Range, ...] = ()
    known: bool = True

    @property
    def low(self) -> float:
        return max(0, self.usual - sum(r.down for r in self.ranges))

    @property
    def high(self) -> float:
        return self.usual + sum(r.up for r in self.ranges)


@dataclass(frozen=True)
class HeldException:
    """An exception the team has, or may have. uses is what each incoming player counts for in it, or None if his
    contract runs too long. With a doubt, it only counts as a maybe. one and instead_of are for an injured player
    exception: it takes one player, and instead_of is the injured one if the team sends him in this trade."""

    key: int
    rule: str
    limit: float
    lock: str | None
    uses: tuple[Amount | None, ...]
    extra: bool = False
    with_room: bool = False
    doubt: Doubt | None = None
    one: bool = False
    instead_of: str | None = None


@dataclass(frozen=True)
class MaybeRoom:
    room: Room
    doubt: Doubt | None = None


NO_LIMIT_KNOWN = 10**12  # an exception whose size we don't know. Not inf, which marks a player who can't go in at all
TWICE = Doubt(
    "T5", "whether a team can combine salaries for two groups of players in one trade", True, question="T5-two-groups"
)
BOTH = Doubt(
    "T6", "whether a team can use cap room and the room mid-level in one trade", True, question="T6-room-and-mid-level"
)
TOO_MANY = Doubt("T5", "there are too many ways to split this trade to try them all")


@dataclass(frozen=True)
class Side:
    """One team's half of the trade. Only players whose pay counts are in sent and got."""

    figures: dict = field(hash=False)
    sent: tuple[Amount, ...]
    got: tuple[Amount, ...]  # without the players in free
    apron: Amount  # its apron salary right after the trade
    next_apron: Amount  # and next season's, or nothing before the regular season is over (rule L1)
    used_taxpayer: bool  # rule S5: no first-apron tool for the rest of the season
    maybe_taxpayer: Doubt | None = None  # when we don't know if it used the taxpayer mid-level
    locked: str | None = None
    free: tuple[Amount, ...] = ()  # incoming players on minimum deals, who need no matching (T7)
    maybe_free: tuple[tuple[str, Doubt], ...] = ()  # players in got who may be on one
    has: tuple[HeldException, ...] = ()
    rooms: tuple[MaybeRoom, ...] = ()
    can_match: bool = True  # False for a team with cap room
    maybe_room: Doubt | None = None  # when we don't know if it has cap room
    barred: tuple[tuple[str, Doubt | None], ...] = ()  # outgoing players who can't be combined, or may not be
    minimums: tuple[str, ...] = ()  # outgoing players of whom only one can be combined, with the reason
    minimums_why: Doubt | None = None
    twice: Doubt | bool = TWICE  # whether it can combine salaries for two groups in one trade
    both: Doubt | bool = BOTH  # whether it can use cap room and the room mid-level in one trade
    replaced: frozenset[str] = frozenset()  # outgoing players whose injury exception it used before this trade (L15)
    maybe_replaced: frozenset[str] = frozenset()  # and the ones for whom we don't know that
    replaced_can_match: Doubt | None = None  # when we leave open that their pay could still match someone
    unconfirmed: frozenset[str] = frozenset()  # players whose amount we take as right, though it isn't confirmed

    @property
    def may_be_replaced(self) -> frozenset[str]:
        """The injured players whose exception it has used, or could use in this trade."""
        return self.replaced | self.maybe_replaced | {h.instead_of for h in self.has if h.instead_of}

    def rule_doubts(self) -> list[Doubt]:
        """Doubts about whether a way of matching can be used at all."""
        found = [*(h.doubt for h in self.has), *(r.doubt for r in self.rooms), self.maybe_taxpayer, self.maybe_room]
        found += [doubt for _, doubt in (*self.maybe_free, *self.barred)]
        found += [self.minimums_why] * (len(self.minimums) > 1) + [self.twice] * (len(self.sent) > 3)
        found += [self.both] * (bool(self.rooms) and any(h.with_room for h in self.has))
        found += [self.replaced_can_match] * any(a.player in self.may_be_replaced for a in self.sent)
        return [doubt for doubt in dict.fromkeys(found) if isinstance(doubt, Doubt)]

    def doubts(self) -> list[Doubt]:
        amounts = [*self.sent, *self.got, self.apron, self.next_apron, *(a for h in self.has for a in h.uses if a)]
        return list(dict.fromkeys([*(r.doubt for a in amounts for r in a.ranges), *self.rule_doubts()]))

    def case(self, doubts: Collection[Doubt], kind: bool) -> Case:
        """The numbers with these doubts settled all in the team's favour (kind) or all against it.

        Any other doubt is settled the usual way: plain salaries, and nothing the team isn't sure to have.
        """
        kept = set(doubts)

        def up(a: Amount) -> float:
            return a.usual + sum(r.up for r in a.ranges if r.doubt in kept)

        def down(a: Amount) -> float:
            return max(0, a.usual - sum(r.down for r in a.ranges if r.doubt in kept))

        def sure(doubt: Doubt | None) -> bool:
            return doubt is None or (kind and doubt in kept)

        def allowed(answer: Doubt | bool) -> bool:
            return sure(answer) if isinstance(answer, Doubt) else answer

        out, into = (up, down) if kind else (down, up)
        stays = [i for i, a in enumerate(self.got) if not any(p == a.player and sure(d) for p, d in self.maybe_free)]
        stopped = {player for player, doubt in self.barred if doubt is None or not sure(doubt)}
        places = {a.player: i for i, a in enumerate(self.sent)}
        few = () if self.minimums_why is None or sure(self.minimums_why) else self.minimums
        return Case(
            limits=limits(self.figures),
            sent=tuple(map(out, self.sent)),
            got=tuple(into(self.got[i]) for i in stays),
            apron=into(self.apron),
            next_apron=into(self.next_apron),
            tools=tuple(
                Tool(
                    *(h.key, h.rule, h.limit, h.lock),
                    tuple(inf if h.uses[i] is None else into(h.uses[i]) for i in stays),
                    h.extra,
                    h.with_room,
                    h.one,
                    places.get(h.instead_of),
                )
                for h in self.has
                if sure(h.doubt)
            ),
            rooms=tuple(r.room for r in self.rooms if sure(r.doubt)),
            locked=self.locked,
            can_match=self.can_match if self.maybe_room is None else sure(self.maybe_room),
            no_big_rule=self.used_taxpayer or (self.maybe_taxpayer in kept and not kind),
            alone=frozenset(i for i, a in enumerate(self.sent) if a.player in stopped),
            minimums=frozenset(i for i, a in enumerate(self.sent) if a.player in few),
            combine_twice=allowed(self.twice),
            room_and_tools=allowed(self.both),
            replaced=frozenset(i for player, i in places.items() if player in self.replaced),
            maybe_replaced=frozenset(i for player, i in places.items() if player in self.maybe_replaced),
            replaced_can_match=self.replaced_can_match is not None and sure(self.replaced_can_match),
        )


def limits(figures: dict) -> Limits:
    return Limits(figures[FIRST], figures[SECOND], figures["matching_extra"], figures["bigger_matching_extra"])


def _deciding(side: Side, below: int | None = None) -> list[Doubt]:
    """The doubts the answer turns on: the ones that would each change it alone, or else the fewest that do together."""
    everything = side.doubts()

    def look(doubts: Collection[Doubt], kind: bool) -> bool:
        return can(side.case(doubts, kind), below)

    usual = look((), True)

    def changes(doubts: Collection[Doubt]) -> bool:
        return look(doubts, not usual) != usual

    alone = [doubt for doubt in everything if changes([doubt])]
    if alone or not changes(everything):
        return alone
    needed = everything
    for doubt in everything:
        rest = [d for d in needed if d != doubt]
        if changes(rest):
            needed = rest
    return needed


def _tried(side: Side) -> list[dict]:
    """What each way allows, for a team that doesn't match."""
    case = side.case((), True)
    sent = [pay for i, pay in enumerate(case.sent) if i not in case.cannot_match]
    out, into = sum(sent), sum(case.got)

    def whole(amount: float | None) -> int | None:
        return None if amount is None or amount >= NO_LIMIT_KNOWN else int(amount)

    def way(rule: str, limit: float | None, line: str | None = None, compare: bool = True) -> dict:
        return {
            "rule": rule,
            "most_it_can_take": whole(limit),
            "too_much_by": whole(max(0, into - limit)) if limit is not None and compare else None,
            "needs_to_be_under": line,
            "over_that_by": whole(max(0, case.apron - case.limits.line(line))) if line else 0,
            "over_next_season_by": whole(max(0, case.next_apron - case.limits.line(line))) if line else 0,
            "too_long": False,
            "not_combined": rule in ("T1", "T4") and len(sent) > 1 and any(why is None for _, why in side.barred),
            "barred_by": "S5" if line == FIRST and case.no_big_rule else None,
        }

    ways = []
    one = len(sent) == 1
    if case.can_match:
        ways.append(way("T2", out + case.extra if one else None if sent else 0))
    if len(sent) > 1 and case.can_match:
        ways.append(way("T4", out + case.extra, SECOND))
    if sent:
        ways.append(way("T1", case.limits.bigger(out), FIRST))
    for rule in ("T3", "T8", "L15"):
        ours = [t for t in case.tools if t.rule == rule and (case.can_match or t.with_room)]
        if ours:
            best = max(ours, key=lambda t: (case.allows(t.lock), t.limit))
            alone = rule == "L15" and len(case.got) == 1 and inf not in best.takes
            tried = way(rule, best.limit + case.extra * best.extra, best.lock, compare=alone)
            ways.append(tried | {"too_long": inf in best.takes})
    if case.rooms:
        ways.append(way("T6", max(room.amount for room in case.rooms) + case.extra))
    if len(sent) + len(case.tools) > 1:
        ways.append(way("T5", None))
    return ways


def _smaller_change(side: Side, less: int | None, more: int | None, tried_all: bool) -> list[str]:
    """Rules in doubt that could make it match with a smaller change than these."""

    def helps(doubt: Doubt) -> bool:
        case = side.case([doubt], True)
        smaller, bigger = take_less(case)[0], send_more(case)
        return any(new is not None and old is not None and new < old for new, old in ((smaller, less), (bigger, more)))

    found = {d.rule for d in side.rule_doubts() if helps(d)} | (set() if tried_all else {"T5"})
    # These amounts are for this season's pay. Getting under next season's line instead goes by next season's.
    under = replace(side.case((), True), next_apron=0)
    changes = (take_less(under)[0], less), (send_more(under), more)
    by_next = any(new is not None and (old is None or new < old) for new, old in changes)
    return sorted(found | ({"L1"} if by_next else set()))


def _plain_way(side: Side, way: Way) -> dict:
    """A way as plain data. Players are ids and exceptions are keys: trade.py puts the names in."""
    pieces = [
        {
            "rule": piece.rule,
            "sends": [side.sent[i].player for i in piece.sent],
            "gets": [side.got[i].player for i in piece.got],
            "exception": piece.tool,
            "most_it_can_take": None if piece.limit >= NO_LIMIT_KNOWN else int(piece.limit),
            "locks_under": piece.lock,
        }
        for piece in way.pieces
    ]
    rules = [p["rule"] for p in pieces]
    if side.free:
        nothing = {"sends": [], "exception": None, "most_it_can_take": None, "locks_under": None}
        pieces.append({"rule": "T7", "gets": [a.player for a in side.free]} | nothing)
    return {
        "way": [*dict.fromkeys([*rules, *["T5"] * (len(rules) > 1), *["T7"] * bool(side.free)])],
        "locks_under": way.lock,
        "lock_rule": next((p["rule"] for p in pieces if way.lock and p["locks_under"] == way.lock), None),
        "pieces": pieces,
        "new_exceptions": _left(side, way),
    }


def _left(side: Side, way: Way) -> list[dict]:
    """The trade exceptions it leaves, at plain salaries. sure is False if a doubt could change the amount."""
    left = []
    for i, _ in way.saved:
        got = [side.got[j] for piece in way.pieces if i in piece.sent for j in piece.got]
        amount = side.sent[i].usual - sum(a.usual for a in got)
        sure = all(a.known and not a.ranges and a.player not in side.unconfirmed for a in (side.sent[i], *got))
        left.append({"player": side.sent[i].player, "amount": amount if side.sent[i].known else None, "sure": sure})
    return [e for e in left if e["amount"] is None or e["amount"] > 0]


def matches(side: Side) -> bool:
    """Whether the salaries match for sure. check() says how, or why not."""
    return search(side.case(side.doubts(), False)).best is not None


def check(side: Side, all_ways: bool = False, *, how_far_off: bool = True) -> dict:
    """The result for one team: pass, broken or unclear, with the way it matches or how far off it is.

    Finding out how far off it is takes the longest by far. how_far_off=False leaves that out, for the same result.
    """
    into = [*side.got, *side.free]
    result = {
        "result": "pass",
        "sends": sum(a.usual for a in side.sent) if all(a.known for a in side.sent) else None,
        "takes_back": sum(a.usual for a in into) if all(a.known for a in into) else None,
        "way": [],
        "locks_under": None,
        "lock_rule": None,
        "pieces": [],
        "new_exceptions": [],
        "could_keep_it": False,
        "lock_may_be_avoided_by": [],
        "other_ways": [],
        "depends_on": [],
        "take_back_less": None,
        "or_send_more": None,
        "at_least": False,
        "smaller_change_by": [],
        "tried": [],
        "unclear": [],
    }
    doubts = side.doubts()
    found = search(side.case(doubts, False))
    if way := found.best:
        result |= _plain_way(side, way)
        unknown = side.maybe_room and side.maybe_room.rule == "M7"  # and not only by a little
        if unknown and _plain_way(side, search(replace(side.case(doubts, False), can_match=True)).best) != (
            _plain_way(side, way)
        ):
            result["depends_on"] = [side.maybe_room]
        if way.cost:
            result["lock_may_be_avoided_by"] = _lighter(side, way.cost, found)
        # Another way limits it no more and keeps its injured player exception for a later move
        result["could_keep_it"] = way.ones > min(w.ones for w in found.ways if w.cost == way.cost)
        if all_ways:
            result["other_ways"] = [_plain_way(side, other) for other in found.ways[1:]]
        return result
    best = search(side.case(doubts, True))
    if not best.best and best.missed is None and not how_far_off:
        return result | {"result": "broken"}
    tried = _tried(side) if None not in (result["sends"], result["takes_back"]) else []
    if not best.best and best.missed is None:
        # The gap leaves out the ways that are in doubt. smaller_change_by says when one of those could need less.
        rules = set(side.rule_doubts())
        case = side.case([d for d in doubts if d not in rules], True)
        (less, tried_all), more = take_less(case), send_more(case)
        smaller = _smaller_change(side, less, more, tried_all)
        return result | {
            "result": "broken",
            "take_back_less": less,
            "or_send_more": more,
            "at_least": bool(smaller) or any(doubt not in rules for doubt in doubts),
            "smaller_change_by": smaller,
            "tried": tried,
        }
    why = _deciding(side)
    return result | {"result": "unclear", "tried": tried, "unclear": why or [TOO_MANY]}


def _lighter(side: Side, cost: int, found: Found) -> list[str]:
    """Rules that could make it match with a lighter lock, or none. Empty means every way brings this one."""
    best = search(side.case(side.doubts(), True))
    lighter = best.best is not None and best.best.cost < cost
    rules = {doubt.rule for doubt in _deciding(side, cost)} if lighter else set()
    return sorted(rules | ({"T5"} if found.may_have_missed or best.may_have_missed else set()))
