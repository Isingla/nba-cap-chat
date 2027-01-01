"""The one test inside the front door: the search for ways to match a trade.

It is compared with a slow, simple version that tries every way to put players together. The slow version was written
from the CBA's own words (Article VII 2(e), 6(j), 6(m)) and shares no code with the search.
"""

import random
import time
from dataclasses import replace
from itertools import combinations, product

import pytest

from nba_cap.facts import FIRST, SECOND
from nba_cap.ways import Case, Limits, Room, Tool, search, send_more, take_less

LIMITS = Limits(first_apron=209_015_000, second_apron=221_686_000, extra=250_000, bigger_extra=9_096_000)
TIGHT = {None: 0, SECOND: 1, FIRST: 2}


def allowed(case, lock):
    if lock == FIRST:
        return case.apron <= 209_015_000 and not case.no_big_rule
    return lock is None or case.apron <= 221_686_000


def new_limit(case, lock):
    return TIGHT[lock] if TIGHT[lock] > TIGHT[case.locked] else 0


def group_locks(case, sent, got):
    """Every lock that would let these outgoing players bring back these incoming ones."""
    out, into = sum(case.sent[i] for i in sent), sum(case.got[i] for i in got)
    extra = 250_000 if case.apron <= 209_015_000 else 0
    if len(sent) > 1 and any(i in case.alone for i in sent):
        return []
    if len(sent) >= 3 and len(got) < len(sent) and sum(i in case.minimums for i in sent) > 1:
        return []
    locks = []
    if case.can_match and into <= out + extra:
        locks.append(None if len(sent) == 1 else SECOND)
    most = max(min(out * 2 + 250_000, out + 9_096_000), out * 5 // 4 + 250_000)
    if into <= most:
        locks.append(FIRST)
    return [lock for lock in locks if allowed(case, lock)]


def tool_limit(case, tool):
    return tool.limit + (250_000 if tool.extra and case.apron <= 209_015_000 else 0)


def slow(case):
    """The least new limit and the least pay put into exceptions, or None if there is no way at all."""
    found = []
    for room in case.rooms:
        if room.amount > 0 and sum(case.got) <= room.amount + (250_000 if case.apron <= 209_015_000 else 0):
            found.append((0, room.gives_up))
    m, tools = len(case.sent), [t for t in case.tools if allowed(case, t.lock) and (case.can_match or t.with_room)]
    for groups in product(range(m), repeat=m):
        if any(group > len(set(groups[:i])) for i, group in enumerate(groups)):
            continue  # the same groups with their numbers swapped, which can't give a different answer
        for spots in product(range(m + len(tools)), repeat=len(case.got)):
            limit, used, fits = 0, 0, True
            for k, tool in enumerate(tools):
                inside = [i for i, spot in enumerate(spots) if spot == m + k]
                if inside:
                    fits &= sum(tool.takes[i] for i in inside) <= tool_limit(case, tool)
                    used += sum(case.got[i] for i in inside)
                    limit = max(limit, new_limit(case, tool.lock))
            together = 0
            for g in range(m):
                got = [i for i, spot in enumerate(spots) if spot == g]
                if not got:
                    continue
                sent = [i for i, group in enumerate(groups) if group == g]
                locks = group_locks(case, sent, got) if sent else []
                if not locks:
                    fits = False
                    break
                lock = min(locks, key=lambda lock: (new_limit(case, lock), TIGHT[lock]))
                together += lock == SECOND
                limit = max(limit, new_limit(case, lock))
            if fits and together <= 1:
                found.append((limit, used))
    return min(found, default=None)


def holds_up(case, way):
    """No player twice, no limit broken, and nobody left out."""
    got = [i for piece in way.pieces for i in piece.got]
    sent = [i for piece in way.pieces for i in piece.sent]
    assert sorted(got) == list(range(len(case.got))) and len(sent) == len(set(sent))
    keys = [piece.tool for piece in way.pieces if piece.tool is not None]
    assert len(keys) == len(set(keys))
    for piece in way.pieces:
        assert allowed(case, piece.lock)
        if piece.rule == "T6":
            assert sum(case.got[i] for i in piece.got) <= piece.limit and len(way.pieces) == 1
        elif piece.tool is not None:
            (tool,) = [t for t in case.tools if t.key == piece.tool]
            assert sum(tool.takes[i] for i in piece.got) <= tool_limit(case, tool) and piece.lock == tool.lock
        else:
            assert piece.lock in group_locks(case, piece.sent, piece.got)
    for player, amount in way.saved:
        used = [piece for piece in way.pieces if player in piece.sent]
        assert all(piece.rule == "T2" for piece in used)
        assert amount == case.sent[player] - sum(case.got[i] for piece in used for i in piece.got)


def made_up(rng):
    """A small trade near the limits, where a mistake would show."""
    pay = [250_000 * n for n in (4, 5, 8, 9, 12, 16, 17, 20, 24, 33, 40, 41, 60, 80, 81, 120)]
    sent = tuple(rng.choice(pay) for _ in range(rng.randint(0, 4)))
    got = tuple(rng.choice(pay) + rng.choice([0, 0, 1]) for _ in range(rng.randint(1, 3)))
    if sent and rng.random() < 0.6:  # near what the outgoing players could bring back
        got = tuple(p + rng.choice([0, 250_000, 250_001, 9_096_000]) for p in rng.sample(sent, min(len(sent), 3)))
    tools = []
    for key in range(rng.randint(0, 2)):
        rule = rng.choice(["T3", "T8"])
        takes = tuple(p + rng.choice([0, 0, 500_000]) * (rule == "T8") for p in got)
        limit = rng.choice(got) + rng.choice([-1, 0, 250_000])
        lock = rng.choice([None, FIRST, SECOND])
        tools.append(Tool(key, rule, limit, lock, takes, extra=rule == "T3", with_room=rng.random() < 0.3))
    everyone = range(len(sent))
    return Case(
        limits=LIMITS,
        sent=sent,
        got=got,
        apron=rng.choice([180_000_000, 209_015_000, 209_015_001, 221_686_000, 221_686_001]),
        tools=tuple(tools),
        rooms=(Room(rng.choice(got) + rng.choice([-250_000, 0]), rng.choice([0, 3_000_000])),) * (rng.random() < 0.15),
        locked=rng.choice([None, None, FIRST, SECOND]),
        can_match=rng.random() > 0.1,
        no_big_rule=rng.random() < 0.15,
        alone=frozenset(i for i in everyone if rng.random() < 0.15),
        minimums=frozenset(i for i in everyone if rng.random() < 0.15),
    )


@pytest.mark.parametrize("seed", range(12))
def test_the_search_gives_the_same_answers_as_trying_everything(seed):
    rng = random.Random(seed)
    for _ in range(40):
        case = made_up(rng)
        found = search(case)
        answer = (found.best.cost, found.best.used) if found.best else None
        assert (answer == slow(case)) or (found.missed is not None and not found.best), case
        for way in found.ways:
            holds_up(case, way)


def test_the_injured_player_does_not_take_the_place_of_another_minimum_player():
    """Rule L15 bars player 0. Of players on minimum deals one can go in a group of three, and that is player 1."""
    sent = (2_300_000, 2_000_000, 10_000_000, 8_000_000)
    both = Case(LIMITS, sent, (20_000_000,), 215_000_000, minimums=frozenset({0, 1}), replaced=frozenset({0}))
    (way,) = search(both).ways
    assert [(piece.rule, piece.sent) for piece in way.pieces] == [("T4", (1, 2, 3))]


def cut(case, less):
    """Could it match if it took back this much less pay in all? Every cut that lands on a limit is tried."""
    limits = {sum(case.sent[i] for i in group) for r in range(4) for group in combinations(range(len(case.sent)), r)}
    limits = {f(out) + extra for out in limits for extra in (0, 250_000) for f in (lambda x: x, LIMITS.bigger)}
    limits |= (
        {t.limit + extra for t in case.tools for extra in (0, 250_000, -500_000)}
        | {room.amount + 250_000 for room in case.rooms}
        | {0}
    )
    firsts = {less, 0} | {case.got[0] - limit for limit in limits}
    if len(case.got) == 2:
        firsts |= {less - (case.got[1] - limit) for limit in limits}
    for first in firsts:
        cuts = (first, less - first)[: len(case.got)]
        if sum(cuts) == less and all(0 <= c <= pay for c, pay in zip(cuts, case.got, strict=True)):
            stays = [i for i, c in enumerate(cuts) if c < case.got[i]]  # someone paid nothing needs no matching
            tools = tuple(replace(t, takes=tuple(t.takes[i] - cuts[i] for i in stays)) for t in case.tools)
            got = tuple(case.got[i] - cuts[i] for i in stays)
            if not got or slow(replace(case, got=got, tools=tools, apron=case.apron - less)):
                return True
    return False


def test_the_gap_is_the_smallest_one():
    """A dollar less than the gap isn't enough, by the slow version. The gap itself is."""
    rng, looked = random.Random(5), 0
    while looked < 60:
        case = made_up(rng)
        if slow(case) or len(case.got) > 2 or len(case.sent) > 3:
            continue
        looked += 1

        def adding(amount, case=case):
            rooms = tuple(Room(r.amount + amount, r.gives_up) for r in case.rooms)
            return bool(slow(replace(case, sent=(*case.sent, amount), apron=case.apron - amount, rooms=rooms)))

        more = send_more(case)
        assert not adding(more - 1) and adding(more) if more else not adding(sum(case.got)), case
        less, tried_all = take_less(case)
        assert tried_all and cut(case, less) and not cut(case, less - 1), (case, less)


@pytest.mark.parametrize(("sends", "gets"), [(8, 8), (12, 12), (15, 15), (15, 3), (3, 14)])
def test_a_trade_with_many_players_takes_a_few_seconds_at_most(sends, gets):
    rng = random.Random(sends * gets)
    slowest = 0.0
    for tightness in (0.8, 1.0, 1.05, 1.3):
        sent = tuple(rng.randrange(1_357_763, 30_000_000) for _ in range(sends))
        shares = [rng.random() + 0.2 for _ in range(gets)]
        got = tuple(int(sum(sent) * tightness * share / sum(shares)) for share in shares)
        for apron in (190_000_000, 215_000_000, 230_000_000):
            start = time.perf_counter()
            case = Case(LIMITS, sent, got, apron, tools=(Tool(0, "T3", 9_000_000, None, got),))
            for way in search(case).ways:
                holds_up(case, way)
            slowest = max(slowest, time.perf_counter() - start)
    assert slowest < 5
