"""Look for every way to match one team's half of a trade, and pick the one that limits it least (rules T1 to T8).

A way is a list of pieces. Each piece puts some incoming players against one tool: one outgoing player (T2), several
added together (T4), the bigger matching rule (T1), an exception the team already has (T3 or T8) or cap room (T6). No
player is in two pieces, and no two tools are ever added together for one player (T5).

This part knows only numbers. What isn't certain is settled before it gets here, in matching.py.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import lru_cache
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
    mid-level, which a team with cap room keeps.
    """

    key: int
    rule: str
    limit: float
    lock: str | None
    takes: tuple[float, ...]
    extra: bool = False
    with_room: bool = False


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

    def can_combine(self, sent: tuple[int, ...], back: int) -> bool:
        """May these outgoing players go as one group for this many players? (T13 and L3)"""
        if len(sent) > 1 and self.alone & set(sent):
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
    used: float  # how much pay went into exceptions, or what was given up to have cap room
    saved: tuple[tuple[int, float], ...]  # each outgoing player who could leave a trade exception, and how big

    @property
    def lock(self) -> str | None:
        return max((piece.lock for piece in self.pieces), key=LINES.index, default=None)

    @property
    def order(self) -> tuple:
        """The least limiting way comes first. Then the least used, then the biggest exceptions left behind.

        A lock the team already has limits it no further, so it costs nothing."""
        left = sorted((amount for _, amount in self.saved if amount > 0), reverse=True)
        return self.cost, self.used, [*(-amount for amount in left), 0], LINES.index(self.lock), len(self.pieces)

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
    limit: float
    takes: tuple[float, ...]
    sent: tuple[int, ...] = ()
    tool: Tool | None = None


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
    apart = case.alone | set(sorted(case.minimums - case.alone, key=lambda i: case.sent[i])[:-1])
    alone, together = [(p,) for p in players], [tuple(players)]
    most = [(p,) for p in sorted(apart)] + [tuple(p for p in players if p not in apart)] * (len(apart) < len(players))
    # Two players on minimum deals can be combined at any time of year. Only three or more players are limited (L3).
    small = sorted(case.minimums - case.alone, key=lambda i: -case.sent[i])[:2]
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
    return [_Bin(t.limit + case.extra * t.extra, t.takes, tool=t) for t in usable if case.can_match or t.with_room]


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
    left = tuple(sorted(saved.items())) if case.can_match else ()
    used = sum(case.got[i] for piece in pieces if piece.tool is not None for i in piece.got)
    return Way(tuple(pieces), max((case.cost(piece.lock) for piece in pieces), default=0), used, left)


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
        if total > most_matched + sum(b.limit for b in tools) or total - most_matched > least:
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
        fits = [g for g in range(full + 1) if matched[full ^ g] is not None and exceptions[0][g] is not None]
        fits.sort(key=lambda g: sum(case.got[i] for i in everyone if g >> i & 1))
        ways = (_finish(case, bins + idle, *_both(packed, exceptions, full, group), tools, most) for group in fits)
        way = next(filter(None, ways), None)
        if way:
            least = min(least, way.used)
            _keep(best, way)
            # Using exceptions as much as possible is another way teams do it, to save the outgoing players' pay.
            _keep(best, _finish(case, bins + idle, *_both(packed, exceptions, full, fits[-1]), tools, most))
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


@lru_cache(maxsize=4096)
def search(case: Case, steps: int = MOST_STEPS) -> Found:
    """The best way of each kind, the least limiting first."""
    best: dict[tuple, Way] = {}
    if not case.got:
        saved = tuple(enumerate(case.sent)) if case.can_match else ()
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
        totals = [sum(b.takes[i] for i in range(count) if group >> i & 1) for group in range(size)]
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
                over = min((max(0, sum(b.takes) - b.limit) for b in bins), default=inf)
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
