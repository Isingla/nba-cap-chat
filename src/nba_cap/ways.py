"""Look for every way to match one team's half of a trade, and pick the one that limits it least (rules T1 to T8).

A way is a list of pieces. Each piece puts some incoming players against one tool: one outgoing player (T2), several
added together (T4), the bigger matching rule (T1), an exception the team already has (T3, T8 or L15) or cap room (T6).
No player is in two pieces, and no two tools are ever added together for one player (T5).

This part knows only numbers. What isn't certain is settled before it gets here, in matching.py.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import product
from math import inf

from .facts import FIRST, SECOND

LINES = (None, SECOND, FIRST)  # from no limit to the tightest one
MOST_STEPS = 400_000  # how much one search may do before it says it couldn't try everything
MOST_SPLITS = 1500
ENOUGH_SPLITS = 60  # once a way uses no exception, this many splits are compared for the best leftover exception


@dataclass(frozen=True)
class Limits:
    """The season's numbers the search needs."""

    first_apron: int
    second_apron: int
    extra: int  # the $250,000
    bigger_extra: int

    def bigger(self, out: float) -> float:
        """The most a team can take back for this much with the bigger matching rule (T1)."""
        if out == inf:
            return inf
        return max(min(2 * out + self.extra, out + self.bigger_extra), out * 5 // 4 + self.extra)

    def line(self, name: str) -> int:
        return self.first_apron if name == FIRST else self.second_apron


@dataclass(frozen=True)
class Tool:
    """An exception the team has. takes is what each incoming player would use of it: inf if he can't go in.

    extra says if the $250,000 comes on top of the limit, once for everyone in it. with_room is only for the room
    mid-level, which a team with cap room keeps. one is for an injured player exception (L15): it takes one player, and
    what he doesn't use is lost, so using it costs the team nothing it could keep. instead_of is the injured player's
    place in the case's sent, if he goes out in the same trade.
    """

    key: int
    rule: str
    limit: float
    lock: str | None
    takes: tuple[float, ...]
    extra: bool = False
    with_room: bool = False
    one: bool = False
    instead_of: int | None = None


@dataclass(frozen=True)
class Room:
    """Cap room after the outgoing players have left. gives_up is what the team loses in exceptions to have it."""

    amount: float
    gives_up: float = 0


@dataclass(frozen=True)
class Case:
    """One team's numbers. got leaves out players on minimum deals, who need no matching (T7)."""

    limits: Limits
    sent: tuple[float, ...]
    got: tuple[float, ...]
    apron: float  # its apron salary after the trade
    next_apron: float = 0  # and next season's, once the regular season is over (rule L1)
    tools: tuple[Tool, ...] = ()
    rooms: tuple[Room, ...] = ()
    locked: str | None = None  # the line it can't go over already, so a lock there costs nothing more
    can_match: bool = True  # False for a team with cap room, which has only T1 and T6 (6(j)(2) and 6(n))
    no_big_rule: bool = False  # rule S5: no first-apron tool for the rest of the season
    alone: frozenset[int] = frozenset()  # outgoing players who can't be added to others
    minimums: frozenset[int] = frozenset()  # outgoing players of whom only one may be in a group of three or more
    combine_twice: bool = False  # T4 for two groups in one trade, which no source confirms
    room_and_tools: bool = False  # cap room and the room mid-level in one trade, which no source confirms
    replaced: frozenset[int] = frozenset()  # outgoing players whose injury exception is used: no exception for them
    maybe_replaced: frozenset[int] = frozenset()  # and the ones for whom we don't know that
    replaced_can_match: bool = False  # whether their pay can still bring someone back in this trade

    @property
    def extra(self) -> int:
        """The $250,000, which a team over the first apron after the trade doesn't get (T2)."""
        return self.limits.extra if self.apron <= self.limits.first_apron else 0

    def cost(self, lock: str | None) -> int:
        """How much tighter this lock is than what the team has now. 0 is no new limit."""
        return LINES.index(lock) if LINES.index(lock) > LINES.index(self.locked) else 0

    def allows(self, lock: str | None, most: int = len(LINES)) -> bool:
        """most is the place in LINES of the tightest lock it may bring."""
        if LINES.index(lock) > most:
            return False
        fits = lock is None or max(self.apron, self.next_apron) <= self.limits.line(lock)
        return fits and not (lock == FIRST and self.no_big_rule)

    @property
    def cannot_match(self) -> frozenset[int]:
        """Outgoing players whose pay brings nobody back (L15)."""
        return frozenset() if self.replaced_can_match else self.replaced | self.maybe_replaced

    def can_combine(self, sent: tuple[int, ...], back: int) -> bool:
        """May these outgoing players go as one group for this many players? (T13 and L3)"""
        if self.cannot_match & set(sent) or len(sent) > 1 and self.alone & set(sent):
            return False
        return len(sent) < 3 or back >= len(sent) or len(self.minimums & set(sent)) < 2


@dataclass(frozen=True)
class Piece:
    """sent and got are places in the case's own lists. limit is the most this piece can take."""

    rule: str
    got: tuple[int, ...]
    sent: tuple[int, ...] = ()
    tool: int | None = None
    limit: float = 0
    lock: str | None = None


@dataclass(frozen=True)
class Way:
    pieces: tuple[Piece, ...]
    cost: int
    used: float  # how much pay went into exceptions that would have kept it, or what was given up to have cap room
    saved: tuple[tuple[int, float], ...]  # each outgoing player who could leave a trade exception, and how big
    ones: int = 0  # how many injured player exceptions it uses

    @property
    def lock(self) -> str | None:
        return max((piece.lock for piece in self.pieces), key=LINES.index, default=None)

    @property
    def order(self) -> tuple:
        """The least limiting way comes first. Then the least used, then the biggest exceptions left behind.

        A lock the team already has limits it no further, so it costs nothing."""
        left = sorted((amount for _, amount in self.saved if amount > 0), reverse=True)
        big = [*(-amount for amount in left), 0]
        return self.cost, self.used, big, self.ones, LINES.index(self.lock), len(self.pieces)

    @property
    def kind(self) -> tuple:
        return tuple(sorted({piece.rule for piece in self.pieces})), self.lock


@dataclass(frozen=True)
class Found:
    """ways is the best way of each kind, best first. missed is the lowest cost it couldn't try everything for."""

    ways: tuple[Way, ...]
    missed: int | None = None

    @property
    def best(self) -> Way | None:
        return self.ways[0] if self.ways else None

    @property
    def may_have_missed(self) -> bool:
        """There could be a lighter way than the best one, or one at all, that it ran out of steps to find."""
        return self.missed is not None and (not self.ways or self.missed < self.ways[0].cost)


@dataclass(frozen=True)
class _Bin:
    """takes is what each player fills of it. One that holds a single player is full with anyone who fits in it."""

    limit: float
    takes: tuple[float, ...]
    sent: tuple[int, ...] = ()
    tool: Tool | None = None

    @property
    def one(self) -> bool:
        return self.tool is not None and self.tool.one


class _Steps:
    def __init__(self, most: int):
        self.left = most

    def take(self, how_many: int) -> bool:
        if how_many > self.left:
            return False
        self.left -= how_many
        return True


def _pack(bins: list[_Bin], count: int) -> tuple[list, list]:
    """For each set of incoming players, the earliest bin it can be packed up to and how full that one is.

    An earlier bin, or a less full one, can hold everything a later one could, so one entry for each set is enough.
    """
    size = 1 << count
    table: list = [None] * size
    last = [-1] * size
    table[0] = (0, 0)
    limits, takes, most = [b.limit for b in bins], [b.takes for b in bins], len(bins)
    for group in range(size if bins else 0):
        if table[group] is None:
            continue
        at, full = table[group]
        for player in range(count):
            if group >> player & 1:
                continue
            spot, filled = at, full + takes[at][player]
            while filled > limits[spot]:
                spot += 1
                if spot == most:
                    break
                filled = takes[spot][player]
            else:
                bigger = group | 1 << player
                if table[bigger] is None or (spot, filled) < table[bigger]:
                    table[bigger], last[bigger] = (spot, filled), player
    return table, last


def _read(packed: tuple[list, list], group: int) -> dict[int, list[int]]:
    """Which players went into which bin."""
    table, last = packed
    where: dict[int, list[int]] = {}
    while group:
        where.setdefault(table[group][0], []).append(last[group])
        group ^= 1 << last[group]
    return where


def _quick(bins: list[_Bin], players: range) -> dict[int, list[int]] | None:
    """Biggest player first, each into the tightest bin with space. It can miss a way, but it's fast."""
    left, where = [b.limit for b in bins], {}
    for player in sorted(players, key=lambda p: -min((b.takes[p] for b in bins), default=0)):
        fits = [(left[i] - b.takes[player], i) for i, b in enumerate(bins) if b.takes[player] <= left[i]]
        if not fits:
            return None
        spot = min(fits)[1]
        left[spot] -= bins[spot].takes[player]
        where.setdefault(spot, []).append(player)
    return where


def _splits(case: Case) -> Iterator[list[tuple[int, ...]]]:
    """Every way to put the outgoing players into groups. Everyone on his own comes first, then as many as can be
    together, then the rest."""
    players = list(range(len(case.sent)))
    if not players:
        yield []
        return
    useless = case.alone | case.cannot_match
    apart = useless | set(sorted(case.minimums - useless, key=lambda i: case.sent[i])[:-1])
    alone, together = [(p,) for p in players], [tuple(players)]
    most = [(p,) for p in sorted(apart)] + [tuple(p for p in players if p not in apart)] * (len(apart) < len(players))
    # Two players on minimum deals can be combined at any time of year. Only three or more players are limited (L3).
    small = sorted(case.minimums - useless, key=lambda i: -case.sent[i])[:2]
    pair = [tuple(sorted(small)), *((p,) for p in players if p not in small)] if len(small) == 2 else alone
    first = [alone, *(groups for groups in (together, most, pair) if groups != alone)]
    first = [groups for i, groups in enumerate(first) if groups not in first[:i]]
    yield from first
    if len(case.got) == 1 or len(players) < 3:
        return  # one incoming player needs one group at most, so the biggest group will do

    def grow(at: int, groups: list[tuple[int, ...]]) -> Iterator[list[tuple[int, ...]]]:
        if at == len(players):
            yield groups
            return
        for i, group in enumerate(groups):
            yield from grow(at + 1, [*groups[:i], (*group, players[at]), *groups[i + 1 :]])
        yield from grow(at + 1, [*groups, (players[at],)])

    yield from (groups for groups in grow(0, []) if groups not in first)


def _piece(case: Case, sent: tuple[int, ...], got: list[int], most: int) -> Piece | None:
    """The lightest rule that lets these outgoing players bring back these incoming ones, with no lock past most."""
    out, into = sum(case.sent[i] for i in sent), sum(case.got[i] for i in got)
    if not case.can_combine(sent, len(got)):
        return None
    plain, bigger = out + case.extra, case.limits.bigger(out)
    if case.can_match and len(sent) == 1 and into <= plain:
        return Piece("T2", tuple(got), sent, limit=plain)
    if case.can_match and len(sent) > 1 and into <= plain and case.allows(SECOND, most):
        return Piece("T4", tuple(got), sent, limit=plain, lock=SECOND)
    if into <= bigger and case.allows(FIRST, most):
        return Piece("T1", tuple(got), sent, limit=bigger, lock=FIRST)
    return None


def _most(case: Case, sent: tuple[int, ...], most: int) -> float:
    """The most these outgoing players can bring back as one group, or -1 if they can't be one."""
    if not case.can_combine(sent, len(case.got)):
        return -1
    out = sum(case.sent[i] for i in sent)
    if case.allows(FIRST, most):
        return case.limits.bigger(out)
    if not case.can_match or (len(sent) > 1 and not (case.allows(SECOND, most))):
        return -1
    return out + case.extra


def _tools(case: Case, most: int) -> list[_Bin]:
    usable = [t for t in case.tools if case.allows(t.lock, most)]
    found = [_Bin(t.limit + case.extra * t.extra, t.takes, tool=t) for t in usable if case.can_match or t.with_room]
    return [replace(b, takes=tuple(b.limit if p <= b.limit else inf for p in b.takes)) if b.one else b for b in found]


def _both(packed: tuple, exceptions: tuple, full: int, group: int) -> tuple[dict, dict]:
    return _read(packed, full ^ group), _read(exceptions, group)


def _finish(case: Case, matched: list[_Bin], where: dict, into: dict, tools: list[_Bin], most: int) -> Way | None:
    """Turn a packing into a way, with no outgoing player in it who isn't needed."""
    pieces, idle = [], {i for b in matched for i in b.sent}
    for spot, got in sorted(where.items()):
        group = matched[spot].sent
        piece = _piece(case, group, sorted(got), most)
        for player in sorted(group, key=lambda i: -case.sent[i]):
            smaller = tuple(i for i in group if i != player)
            less = _piece(case, smaller, sorted(got), most) if smaller else None
            if less:
                group, piece = smaller, less
        if not piece:
            return None
        pieces.append(piece)
        idle -= set(group)
    if sum(piece.rule == "T4" for piece in pieces) > 1 and not case.combine_twice:
        twice = [p for p in pieces if p.rule == "T4"][1:]
        if not (case.allows(FIRST, most)):
            return None
        for piece in twice:
            out = sum(case.sent[i] for i in piece.sent)
            pieces[pieces.index(piece)] = replace(piece, rule="T1", limit=case.limits.bigger(out), lock=FIRST)
    for spot, got in sorted(into.items()):
        tool = tools[spot].tool
        pieces.append(Piece(tool.rule, tuple(sorted(got)), tool=tool.key, limit=tools[spot].limit, lock=tool.lock))
    saved = {i: case.sent[i] for i in idle}
    for piece in pieces:
        if piece.rule == "T2":
            saved[piece.sent[0]] = case.sent[piece.sent[0]] - sum(case.got[i] for i in piece.got)
    left = tuple(sorted((i, a) for i, a in saved.items() if i not in case.replaced)) if case.can_match else ()
    ones = sum(tools[spot].one for spot in into)
    cost = max((case.cost(piece.lock) for piece in pieces), default=0)
    return Way(tuple(pieces), cost, _kept_for_later(case, tools, into), left, ones)


def _kept_for_later(case: Case, tools: list[_Bin], into: dict) -> float:
    """The pay that goes into exceptions that would otherwise have kept it for another day."""
    return sum(case.got[i] for spot, got in into.items() if not tools[spot].one for i in got)


def _keep(best: dict, way: Way | None) -> None:
    if way and (way.kind not in best or way.order < best[way.kind].order):
        best[way.kind] = way


def _match(case: Case, most: int, best: dict, steps: _Steps, one_will_do: bool = False) -> bool:
    """Add the ways with no lock tighter than LINES[most]. False if there may be one it didn't get to."""
    count, everyone = len(case.got), range(len(case.got))
    full = (1 << count) - 1
    tools = _tools(case, most)
    tools.sort(key=lambda b: (LINES.index(b.tool.lock), b.tool.rule, b.limit))
    total = sum(case.got)
    alone = [_most(case, (i,), most) for i in range(len(case.sent))]
    if total > sum(cap for cap in alone if cap > 0) + sum(b.limit for b in tools):
        return True  # one group never takes more than its players would one by one, so nothing can work
    size = max(1, count << count)
    small = steps.take(size)
    exceptions = _pack(tools, count) if small and tools else ([0] + [None] * full, []) if small else None
    free = sum(b.limit for b in tools if b.one)
    # For each set of players who fit in exceptions: what they use up of ones that would have kept it, and their pay
    spent = {}
    for group in (g for g in range(full + 1) if exceptions and exceptions[0][g] is not None):
        pay = sum(case.got[i] for i in everyone if group >> i & 1)
        spent[group] = (_kept_for_later(case, tools, _read(exceptions, group)) if free else pay), pay
    tried_all, done, least = small, 0, inf
    known: dict[tuple[int, ...], float] = {}
    for groups in _splits(case):
        if one_will_do and best:
            return True
        done += 1
        if least == 0 and done > ENOUGH_SPLITS:
            break
        if done > MOST_SPLITS:
            return False
        for group in groups:
            if group not in known:
                known[group] = _most(case, group, most)
        if any(known[group] < 0 for group in groups if len(group) > 1):
            continue  # a group that isn't allowed. Splits without it come up on their own
        bins = [_Bin(known[g], case.got, sent=g) for g in groups if known[g] >= 0]
        idle = [_Bin(-1, case.got, sent=g) for g in groups if known[g] < 0]
        bins.sort(key=lambda b: b.limit)
        most_matched = sum(b.limit for b in bins)
        if total > most_matched + sum(b.limit for b in tools) or total - most_matched - free > least:
            continue
        if not small or not steps.take(size):
            tried_all = False
            where = _quick([*bins, *tools], everyone)
            if where is not None:
                into = {i - len(bins): got for i, got in where.items() if i >= len(bins)}
                way = _finish(case, bins + idle, {i: g for i, g in where.items() if i < len(bins)}, into, tools, most)
                _keep(best, way)
                least = min(least, way.used) if way else least
            continue
        packed = _pack(bins, count) if bins else ([0] + [None] * full, [])
        matched = packed[0]
        fits = sorted((g for g in spent if matched[full ^ g] is not None), key=spent.get)
        ways = ((g, _finish(case, bins + idle, *_both(packed, exceptions, full, g), tools, most)) for g in fits)
        at, way = next(((g, way) for g, way in ways if way), (None, None))
        if way:
            least = min(least, way.used)
            _keep(best, way)
            # An injured player exception uses up nothing (L15), so several sets can cost the same. The order picks one.
            for group in fits[fits.index(at) + 1 :] if free else ():
                if spent[group][0] > spent[at][0]:
                    break
                _keep(best, _finish(case, bins + idle, *_both(packed, exceptions, full, group), tools, most))
            # Using exceptions as much as possible is another way teams do it, to save the outgoing players' pay.
            fullest = max(reversed(fits), key=lambda g: spent[g][1])
            _keep(best, _finish(case, bins + idle, *_both(packed, exceptions, full, fullest), tools, most))
        elif fits:
            tried_all = False
    return tried_all


def _into_room(case: Case, best: dict) -> None:
    """Rule T6. A team that uses cap room can't match anyone in the same trade."""
    everyone = tuple(range(len(case.got)))
    for room in case.rooms:
        limit = room.amount + case.extra
        space = _Bin(limit, case.got)
        others = [b for b in _tools(case, 0) if b.tool.with_room] if case.room_and_tools else []
        where = _quick([space, *others], range(len(everyone)))
        if room.amount <= 0 or where is None or 0 not in where:
            continue
        pieces = [Piece("T6", tuple(sorted(where.pop(0))), limit=limit)]
        for spot, got in where.items():
            tool = others[spot - 1].tool
            pieces.append(Piece(tool.rule, tuple(sorted(got)), tool=tool.key, limit=others[spot - 1].limit))
        used = room.gives_up + sum(case.got[i] for piece in pieces[1:] for i in piece.got)
        _keep(best, Way(tuple(pieces), 0, used, ()))


def _choices(case: Case) -> list[Case]:
    """The case once for each choice about an injured player who goes out in the same trade: match with his pay, or use
    the exception for him. It can't do both (L15)."""
    found = [replace(case, tools=tuple(t for t in case.tools if t.instead_of is None))]
    for tool in case.tools:
        if tool.instead_of is not None:
            plain = replace(tool, instead_of=None)
            found += [
                replace(one, tools=(*one.tools, plain), replaced=one.replaced | {tool.instead_of}) for one in found
            ]
    return found


@lru_cache(maxsize=4096)
def search(case: Case, steps: int = MOST_STEPS) -> Found:
    """The best way of each kind, the least limiting first."""
    if len(choices := _choices(case)) > 1:
        each = [search(one, steps) for one in choices]
        best = {}
        for way in (way for found in each for way in found.ways):
            _keep(best, way)
        missed = min((found.missed for found in each if found.missed is not None), default=None)
        return Found(tuple(sorted(best.values(), key=lambda way: way.order)), missed)
    best: dict[tuple, Way] = {}
    if not case.got:
        saved = tuple((i, pay) for i, pay in enumerate(case.sent) if case.can_match and i not in case.replaced)
        return Found((Way((), 0, 0, saved),))
    _into_room(case, best)
    missed = None
    for most, line in enumerate(LINES):
        if not _match(case, most, best, _Steps(steps)) and missed is None:
            missed = case.cost(line)
    return Found(tuple(sorted(best.values(), key=lambda way: way.order)), missed)


@lru_cache(maxsize=4096)
def can(case: Case, below: int | None = None) -> bool:
    """Is there a legal way at all, or one that costs less than below? Faster than finding the best one."""
    if len(choices := _choices(case)) > 1:
        return any(can(one, below) for one in choices)
    best: dict[tuple, Way] = {}
    _into_room(case, best)
    for most, line in enumerate(LINES):
        if best or not case.got:
            return True
        if below is not None and case.cost(line) >= below:
            return False
        _match(case, most, best, _Steps(MOST_STEPS // 8), one_will_do=True)
    return bool(best)


def _too_much(bins: list[_Bin], count: int) -> float:
    """The least pay that sticks out when every incoming player is put somewhere."""
    size = 1 << count
    best: list[float] = [0] + [inf] * (size - 1)
    for b in bins:
        takes = b.tool.takes if b.one else b.takes
        totals = [
            inf if b.one and group.bit_count() > 1 else sum(takes[i] for i in range(count) if group >> i & 1)
            for group in range(size)
        ]
        after = list(best)
        for group in range(1, size):
            part = group
            while part:
                after[group] = min(after[group], best[group ^ part] + max(0, totals[part] - b.limit))
                part = (part - 1) & group
        best = after
    return best[-1]


@lru_cache(maxsize=512)
def take_less(case: Case) -> tuple[int | None, bool]:
    """The least less pay it would have to take back to match, and whether every split was tried."""
    into, count = sum(case.got), len(case.got)
    if inf in (into, case.apron, *case.sent):
        return None, True
    if len(choices := _choices(case)) > 1:
        each = [take_less(one) for one in choices]
        return min(less for less, _ in each), all(tried_all for _, tried_all in each)
    least, tried_all = into, True
    for line in LINES:
        floor = max(0, case.apron - case.limits.line(line)) if line else 0
        there = replace(case, apron=case.apron - floor)
        options = [[_Bin(room.amount + there.extra, case.got)] for room in case.rooms if room.amount > 0]
        tools = _tools(there, len(LINES))
        for done, groups in enumerate(_splits(there)):
            if done > 2 and (count > 5 or len(case.sent) > 5):
                tried_all = False
                break
            caps = [(_most(there, group, len(LINES)), group) for group in groups]
            if sum(len(g) > 1 for g in groups) > 1 and not (there.allows(FIRST) or there.combine_twice):
                continue
            options.append([*(_Bin(cap, case.got, sent=group) for cap, group in caps if cap >= 0), *tools])
        for bins in options:
            if count > 8:  # too many to try, so only the sums are compared, one bin at a time
                tried_all = False
                over = min((max(0, sum(b.takes) - b.limit) for b in bins if not b.one), default=inf)
            else:
                gone = _Bin(0, case.got)  # leaving a player out of the trade is a way to take back less too
                over = _too_much([*bins, gone], count)
            least = min(least, max(floor, over))
    return int(-(-least // 1)), tried_all


@lru_cache(maxsize=512)
def send_more(case: Case) -> int | None:
    """How much one more outgoing player would have to be paid for it to match."""
    into = sum(case.got)
    if inf in (into, case.apron, *case.sent):
        return None

    def works(more: int) -> bool:
        rooms = tuple(replace(room, amount=room.amount + more) for room in case.rooms)
        changed = replace(case, sent=(*case.sent, more), apron=case.apron - more, rooms=rooms)
        return can(changed)

    low, high = 0, int(into)
    if not works(high):
        return None
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if works(middle) else (middle + 1, high)
    return low


MOST_TRIED = 60  # how many of the biggest totals take_most tries before it gives up
OVER_EVERY_LINE = 10**13


@dataclass(frozen=True)
class Most:
    """The most pay that can come back, and the case with exactly that much. held_by is the line that leaves room for
    less than the salary rules alone would allow. tried_all is False if there were too many ways to try, so it could be
    more."""

    total: float
    case: Case
    held_by: str | None = None
    tried_all: bool = True


@lru_cache(maxsize=512)
def take_most(case: Case, line: str | None) -> Most | None:
    """The most pay this many incoming players could have together, if the team can't end up over line however it
    matches. None if no amount works.

    What holds a team back only gets tighter as the pay goes up: the limits stay, and the room under each line shrinks.
    So whatever is legal at some amount is legal below it, and a dollar over the most never is.
    """
    found, tried_all = [], True
    for choice in _choices(case):
        for name, by, room in _lines(choice, line):
            pays, all_splits = _full(replace(choice, apron=choice.limits.line(name) if name else OVER_EVERY_LINE))
            tried_all &= all_splits
            found += [(-min(sum(pay), room), sum(pay) > room, _cut(pay, room), by, choice) for pay in pays]
    found.sort(key=lambda one: one[:3])
    for total, cut, pays, by, choice in found[:MOST_TRIED]:
        if can(exact := _paid(choice, pays)):
            return Most(-total, exact, by if cut else None, tried_all)
    return None


def _lines(case: Case, line: str | None) -> Iterator[tuple[str | None, str | None, float]]:
    """Each line the team could stay under, or none, the one that then holds it back and the room for pay under that."""
    held = case.limits.line(line) if line else inf
    for name in (FIRST, SECOND, None):
        top = case.limits.line(name) if name else inf
        if (room := min(top, held) - case.apron + sum(case.got)) >= 0:
            yield name, name if top <= held else line, room
        if top >= held:
            return


def _paid(case: Case, pays: tuple[float, ...]) -> Case:
    """The same trade with this pay for the players it gets."""
    takes = [tuple(pay + _on_top(case, tool, i) for i, pay in enumerate(pays)) for tool in case.tools]
    tools = tuple(replace(tool, takes=uses) for tool, uses in zip(case.tools, takes, strict=True))
    return replace(case, got=pays, tools=tools, apron=case.apron - sum(case.got) + sum(pays))


def _full(case: Case) -> tuple[set[tuple[float, ...]], bool]:
    """What each incoming player could be paid, with the biggest limits filled up. And if every split was tried."""
    players, tried_all = range(len(case.got)), True
    tools = _tools(case, len(LINES))
    caps_of, splits = {}, set()
    for done, groups in enumerate(_splits(case)):
        if done > MOST_SPLITS:
            tried_all = False
            break
        for group in groups:
            if group not in caps_of:
                caps_of[group] = _most(case, group, len(LINES))
        # Nobody needs more groups than there are players to take in
        splits.add(tuple(sorted((cap for g in groups if (cap := caps_of[g]) >= 0), reverse=True)[: len(players)]))
    with_room = [b for b in _tools(case, 0) if b.tool.with_room and case.room_and_tools]
    found = set()
    for caps, usable in (
        *(((room.amount + case.extra,), with_room) for room in case.rooms if room.amount > 0),
        *((caps, tools) for caps in splits),
    ):
        # One that counts him at more than his pay, or won't take everyone, is tried with each player. Others are alike
        apart = [b for b in usable if b.one or any(_on_top(case, b.tool, i) for i in players)]
        alike = sorted([*caps, *(b.limit for b in usable if b not in apart)], reverse=True)
        for who in product((None, *players), repeat=len(apart)):
            held = [(b, i) for b, i in zip(apart, who, strict=True) if i is not None]
            found.add(_fill(case, alike, held))
    return found - {None}, tried_all


def _fill(case: Case, caps: list[float], held: list[tuple[_Bin, int]]) -> tuple[float, ...] | None:
    """caps are for anyone, the biggest first. held are exceptions with the player who goes in each."""
    pays = {i: b.limit - _on_top(case, b.tool, i) for b, i in held}
    if len(pays) < len(held) or any(pay < 0 for pay in pays.values()):
        return None
    for at, i in enumerate(i for i in range(len(case.got)) if i not in pays):
        pays[i] = caps[at] if at < len(caps) else 0
        if not caps:  # he has to share an exception with someone
            shared = next((one for b, one in held if not b.one and _on_top(case, b.tool, i) <= pays[one]), None)
            if shared is None:
                return None
            pays[shared] -= next(_on_top(case, b.tool, i) for b, one in held if one == shared)
    return tuple(pays[i] for i in range(len(case.got)))


def _on_top(case: Case, tool: Tool, player: int) -> float:
    """What he uses of an exception besides his pay, such as unlikely bonuses. inf if his deal runs too long."""
    return tool.takes[player] - case.got[player]


def _cut(pays: tuple[float, ...], room: float) -> tuple[float, ...]:
    """The same with as much less pay as it takes to fit in this room."""
    over, kept = max(0, sum(pays) - room), []
    for pay in pays:
        kept.append(pay - min(pay, over))
        over -= min(pay, over)
    return tuple(kept)
