"""Check a trade between any number of teams, and work out where it leaves them. matching.py does the salary part."""

from collections import Counter
from collections.abc import Callable, Collection, Hashable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property, partial
from math import inf

from . import (
    after_season,
    cash_limit,
    dates,
    draft_rights,
    injured_player,
    leans,
    matching,
    next_season,
    options,
    pick_trades,
    reasons,
    rookie_extensions,
    take_in,
    touch,
    trade_back,
)
from .after_trade import with_new_facts
from .assets import DISABLED, EXCEPTION_KINDS, CapException
from .bonuses import Arrival, arrives, cut_fact
from .certainty import Tried, Weighed, weigh
from .data import HardCap, League, Salary
from .dates import trade_facts_of as _facts
from .facts import FIRST, SECOND, all_cited, figures, season_after
from .limits import (
    BROKEN,
    CANT_TELL,
    UNCLEAR,
    USED_TAXPAYER,
    apron,
    current_exceptions,
    how_sure,
    lock_check,
    lock_if_off,
    next_season_check,
    plain,
    roster_check,
    under_cap,
    used_taxpayer,
    verdict,
)
from .matching import NO_LIMIT_KNOWN, Amount, Doubt, HeldException, MaybeRoom, Range
from .parcels import TURNED_DOWN, Deal, Parcel
from .remember import remembering
from .room import hold_facts, hold_ranges
from .sheet import DISPUTED_PAY, by_pay, cap_sheet
from .unconfirmed import (
    Fact,
    also_unconfirmed,
    exception_can_be_used,
    exception_is_open,
    facts_for,
    ranges_on,
    salary_ranges,
    trusting,
)
from .ways import OVER_EVERY_LINE, Room

EXCEPTION_RULES = {
    "trade": "T3",
    "full mid-level": "T8",
    "room mid-level": "T8",
    "bi-annual": "T8",
}
# Rule T8: how many seasons a player's contract can still run, with this one and any option year.
MOST_SEASONS = {"full mid-level": 4, "room mid-level": 3, "bi-annual": 2}
NEW_EXCEPTIONS = {
    "rule": "T3",
    "what": "trade exceptions this trade would make or use up, because we can't tell how the salaries match",
    "changes": [],
}
FEW_MINIMUMS = Doubt("L3", "only one player on a minimum deal can be combined at this time of year")
ROOM_UNKNOWN = Doubt("M7", "whether it has cap room. A team that does can't match salaries the plain way", missing=True)
ROOM_IT_OPENS = Doubt(
    *("T6", "whether a team over the cap can use the cap room that this trade itself opens", True),
    question="T6-room-it-opens",
)


def move_players(league: League, arrivals: dict[str, Arrival]) -> League:
    """The league with these players' contracts on their new teams. Dead money stays where it is."""
    leaves = sorted(arrivals)
    stays = [s for s in league.salaries if s.player not in leaves or s.status == "waived" or s.season < league.season]
    moved = [row for player in leaves for row in arrivals[player].rows]
    return replace(league, salaries=(*stays, *moved))


def _arrivals(league: League, parcels: Sequence[Parcel], amounts: dict, given_up: dict[str, int]) -> dict[str, Arrival]:
    return {
        player: arrives(league, player, parcel.taker, amounts, given_up.get(player, 0))
        for parcel in parcels
        for player in parcel.players
    }


def _sent(league: League, salary: Salary, amounts: dict) -> Amount:
    if dates.after_season(league.day, amounts) and (now := after_season.sent_amount(league, salary)):
        return now
    name, ranges = league.players[salary.player].name, []
    if salary.cap_hit is None:
        ranges.append(Range(Doubt("M2", f"{name}'s salary", missing=True), up=inf))
    elif league.day < date.fromisoformat(amounts["full_pay_counts_from"]) and not salary.guaranteed.startswith("yes"):
        known = salary.guaranteed and not salary.guaranteed.startswith("not reported")
        what = f"{name} counts for less, because his pay isn't fully guaranteed" if known else _guaranteed(name)
        ranges.append(Range(Doubt("L2", what, missing=not known), down=salary.cap_hit))
    ranges += salary_ranges(league, salary)
    return Amount(salary.player, salary.cap_hit or 0, tuple(ranges), salary.cap_hit is not None)


def _guaranteed(name: str) -> str:
    return f"whether {name}'s pay is guaranteed"


def _got(league: League, arrival: Arrival) -> Amount:
    """What he is paid on his new team, which can be more or less than on his old one."""
    now = arrival.rows[0]
    name, ranges = league.players[now.player].name, [*arrival.ranges]
    if now.cap_hit is None:
        ranges.append(Range(Doubt("M2", f"{name}'s salary", missing=True), up=inf))
    ranges += salary_ranges(league, league.contract(now.player))  # his pay before any trade bonus is what could be off
    return Amount(now.player, now.cap_hit or 0, tuple(ranges), now.cap_hit is not None)


def _has(
    league: League,
    team: str,
    sends: Collection[str],
    comes: Sequence[Salary],
    into: Sequence[Amount],
    over: bool,
    amounts: dict,
) -> tuple[HeldException, ...]:
    """The exceptions that could take in a player: rules T3, T8 and L15."""
    ours = current_exceptions(league, team)
    with_bonuses = [_with_bonuses(league, salary, amount) for salary, amount in zip(comes, into, strict=True)]
    if not any(e.team == team and e.season == league.season for e in league.exceptions):
        unknown = Doubt("T3", "which exceptions it has left", missing=True)
        return (HeldException(-1, "T3", NO_LIMIT_KNOWN, None, tuple(into), doubt=unknown),)
    late = league.day > dates.deadline(amounts)
    found = []
    for key, e in ours:
        rule = EXCEPTION_RULES.get(e.kind)
        if not exception_can_be_used(league, e) or not rule:
            continue
        what = f"{e.kind} exception{f' ({e.detail})' if e.detail else ''}"
        doubt, limit = None, e.amount
        if exception_is_open(league, e):
            doubt, limit = Doubt(rule, f"how much is left of its {what}", missing=True), None
        elif late and EXCEPTION_KINDS[e.kind].shrinks:
            doubt = Doubt("S12", f"its {what} has shrunk since January 10")
        uses = tuple(into)
        if rule == "T8":
            most = MOST_SEASONS[e.kind]
            uses = tuple(
                amount if _seasons_left(league, salary.player) <= most else None
                for salary, amount in zip(comes, with_bonuses, strict=True)
            )
        found.append(
            HeldException(
                *(key, rule, NO_LIMIT_KNOWN if limit is None else limit, dates.lock_of(e, league.day, amounts), uses),
                extra=rule == "T3",
                with_room=e.kind == "room mid-level",
                doubt=doubt,
            )
        )
    return (*found, *injured_player.held(league, team, sends, comes, into, with_bonuses, amounts, over))


def _seasons_left(league: League, player: str) -> int:
    return len(
        {s.season for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"}
    )


def _on_top_key(player: str) -> tuple[str, ...]:
    return "bonuses on top", player


def _bonuses_fact(league: League, player: str) -> Fact | None:
    """That someone who counts for an average brings his unlikely bonuses on top of it, in an exception that they have
    to fit in (rules T8 and L12)."""
    now, listed = league.contract(player), any(b.player == player for b in league.bonuses)  # a new team can judge those
    if not rookie_extensions.is_averaged(league, player) or not (now.unlikely_bonus or listed):
        return None
    what = f"that {league.players[player].name}'s unlikely bonuses have to fit too, on top of his average"
    return Fact(_on_top_key(player), "L12", what, None, "", (), question="L12-bonuses-on-top")


def _with_bonuses(league: League, salary: Salary, amount: Amount) -> Amount:
    """What he uses up of a mid-level, room or bi-annual exception: his unlikely bonuses count too (rule T8).

    So it doesn't matter if a bonus is likely, unless he counts for an average. Then a likely one is only in there for
    one season's share of it, and an unlikely one is added whole.
    """
    ranges = tuple(r for r in amount.ranges if r.doubt.rule != "M9")
    if rookie_extensions.is_averaged(league, salary.player):
        others = rookie_extensions.seasons_averaged(league, salary.player) - 1
        judged = (r for r in amount.ranges if r.doubt.rule == "M9")
        ranges += tuple(replace(r, down=r.up * others, up=r.down * others) for r in judged)
        if salary.unlikely_bonus and _on_top_key(salary.player) not in league.trusted:
            why = Doubt("L12", "whether his unlikely bonuses have to fit on top of his average", missing=True)
            ranges += (Range(why, down=salary.unlikely_bonus),)
    if salary.unlikely_bonus is None:
        ranges += tuple(replace(r, down=0) for r in amount.ranges if r.doubt.rule == "M9")
    return replace(amount, usual=amount.usual + (salary.unlikely_bonus or 0), ranges=ranges)


def _rooms(
    league: League, before: dict, after: dict, got: Sequence[Salary], amounts: dict, unconfirmed: Sequence[Range]
) -> tuple[MaybeRoom, ...]:
    """Rule T6: the cap room it has once its own players have left, and why it might not be able to use it.

    unconfirmed is how far the pay of everyone else on the team could be from what we have.
    """
    has, status = before["team_salary"], before["cap_room"]["status"]
    room = amounts["cap"] - after["team_salary"]["at_least"] + sum(s.cap_hit or 0 for s in got)
    most, sure = room + _together(unconfirmed, "room"), room - _together(unconfirmed, "up")
    ours = [e for _, e in current_exceptions(league, before["team"]["id"]) if e.status == "available"]
    gives_up = 0 if status == "room" else sum(e.amount or 0 for e in ours if EXCEPTION_KINDS[e.kind].uses_room)
    stays = {h["player"] for h in after["holds"]["list"]}
    held = [h for h in before["holds"]["list"] if h["player"] in stays]  # one it sends isn't its to give up
    holds = sum(h["amount"] or 0 for h in held)
    doubt = None
    if has["missing"]:
        doubt = Doubt("M2", "all the salaries and holds it has", missing=True)
    elif before["holds"]["status"] == "unknown":
        doubt = Doubt("M5", "whether it holds unsigned players, who use up cap room", missing=True)
    elif hold := draft_rights.unknown_hold(league, before["team"]["id"]):
        doubt = hold
    elif has["amount"] >= amounts["cap"]:
        our_call = leans.settled(league, ROOM_IT_OPENS.question)
        if our_call == leans.NOT_LEGAL:
            return ()
        doubt = None if our_call else ROOM_IT_OPENS
    starts = (
        *ranges_on(league, before["team"]["id"]),
        *hold_ranges(league, before),
    )  # with the players it sends, who decide if it starts under the cap
    if not doubt and starts:
        lowest, highest = has["amount"] - _together(starts, "room"), has["amount"] + _together(starts, "up")
        doubt = starts[0].doubt if lowest < amounts["cap"] <= highest else None
    rooms = []
    if not doubt and unconfirmed:
        doubt = unconfirmed[0].doubt
        rooms += [MaybeRoom(Room(sure, gives_up))] * (sure > 0)
    rooms += [MaybeRoom(Room(most, gives_up), doubt)] * (most > 0)
    if holds:
        names = " and ".join(h["name"] for h in held)
        first = Doubt("M5", f"it could open cap room by first giving up its rights to {names}")
        rooms += [MaybeRoom(Room(most + holds, gives_up), first)] * (most + holds > 0)
    return tuple(rooms)


def _together(ranges: Sequence[Range], way: str) -> float:
    return sum(getattr(r, way) for r in ranges)


def _maybe_room(league: League, before: dict) -> Doubt | None:
    """Why it isn't settled if the team has cap room now, which keeps it from matching salaries the plain way.

    A little less room than we have can be none at all. A little more room is never a problem: whatever matched without
    it then fits in the room.
    """
    if (status := before["cap_room"]["status"]) != "room":
        return ROOM_UNKNOWN if status == "unknown" else None
    ranges = (*ranges_on(league, before["team"]["id"]), *hold_ranges(league, before))
    left = before["cap_room"]["amount"] - _together(ranges, "up")
    return ranges[0].doubt if ranges and left < max(1, before["cap_room"]["exceptions_count"] or 0) else None


def _barred(league: League, sent: Sequence[Salary]) -> tuple[tuple[str, Doubt | None], ...]:
    """Players who may not be added to others, which T4 needs, and T1 for two or more (rule T13)."""
    barred = [(player, None) for player in dates.combine_days(league, sent)]
    for salary in sent:
        name, facts = league.players[salary.player].name, _facts(league, salary.player)
        if "combine_from" in facts.unknown:
            what = f"whether {name} joined too recently to be combined with others"
            barred.append((salary.player, Doubt("T13", what, missing=True)))
    return tuple(barred)


def _minimum_deal(league: League, salary: Salary, arrival: Arrival, amounts: dict) -> Doubt | bool:
    """Rule T7: does he need no matching? With a trade bonus he does, unless he gives up all of it.

    The CBA's exception for minimum deals (VII 6(i)) is for ones "with no bonuses of any kind".
    """
    name, facts = league.players[salary.player].name, _facts(league, salary.player)
    if facts.minimum_deal is False or salary.cap_hit is None:
        return False
    if salary.cap_hit > amounts["highest_minimum"]:
        ranges = salary_ranges(league, salary)
        could_be = ranges and salary.cap_hit - ranges[0].down <= amounts["highest_minimum"]
        return ranges[0].doubt if could_be else False
    if facts.minimum_deal is None:
        return Doubt("T7", f"whether {name} is on a minimum deal, which needs no matching", missing=True)
    if facts.trade_bonus is None:
        return Doubt("T9", f"whether {name} gets a bonus if he's traded", missing=True)
    if arrival.trade_bonus.seasons.get(league.season):
        return False
    if any(arrival.trade_bonus.seasons.values()):  # none of it counts this season, but he still has it
        return Doubt("T9", f"whether {name} gives up his trade bonus. Without it he would need no matching")
    return True


def _our_call(league: League, doubt: Doubt) -> Doubt | bool:
    """Whether the team can do this, by our own call on the unclear rule. The doubt itself while there is none."""
    found = leans.settled(league, doubt.question)
    return found == leans.LEGAL if found else doubt


def _not_confirmed(league: League, players: Sequence[Salary]) -> frozenset[str]:
    partly = {b.player for b in league.bonuses if b.season == league.season and not b.all_known}
    return frozenset(s.player for s in players if s.checking or s.player in partly)


def _side(
    league: League,
    after_league: League,
    before: dict,
    after: dict,
    sent: list[Salary],
    arrivals: Sequence[Arrival],
    amounts: dict,
    then: next_season.NextSeason | None,
) -> matching.Side:
    counts = [s for s in sent if s.status != "two-way"]
    paid = {a.rows[0].player: a for a in arrivals if a.rows[0].status != "two-way"}
    pays = {player: _got(league, arrival) for player, arrival in paid.items()}
    got = {player: rookie_extensions.fit(league, amount, amounts) for player, amount in pays.items()}
    free = {p: _minimum_deal(league, league.contract(p), arrival, amounts) for p, arrival in paid.items()}
    comes = [arrival.rows[0] for p, arrival in paid.items() if free[p] is not True]
    into = tuple(got[s.player] for s in comes)
    team, on_arrival = before["team"]["id"], [a.rows[0] for a in paid.values()]
    others = ranges_on(after_league, team, but=paid)

    def his_pay(player: str) -> tuple[Range, ...]:
        return salary_ranges(league, league.contract(player))

    opens, closes = date.fromisoformat(amounts["combining_minimums_opens"]), dates.deadline(amounts)
    is_over = dates.after_season(league.day, amounts)
    few = [
        s.player
        for s in counts
        if (
            after_season.may_be_minimum(league, s.player, amounts)
            if is_over
            else _facts(league, s.player).minimum_deal is not False
        )
    ]
    replaced, maybe_replaced, can_match = injured_player.replaced(league, team, [s.player for s in counts])
    apron_after = apron(after, tuple(pays.values()), [*others, *(r for p in paid for r in his_pay(p))])
    over = apron_after.high > amounts[FIRST]
    return matching.Side(
        figures=amounts,
        sent=tuple(_sent(league, s, amounts) for s in counts),
        got=into,
        free=tuple(amount for p, amount in got.items() if free[p] is True),
        maybe_free=tuple((s.player, free[s.player]) for s in comes if free[s.player]),
        apron=apron_after,
        next_apron=then.apron if then else matching.Amount("", 0),
        used_taxpayer=used_taxpayer(league, before) is True,
        maybe_taxpayer=USED_TAXPAYER if before["hard_cap"]["status"] == "unknown" else None,
        locked=_locked(league, before, amounts),
        has=_has(league, team, [s.player for s in sent], comes, into, over, amounts),
        replaced=replaced,
        maybe_replaced=maybe_replaced,
        replaced_can_match=can_match,
        rooms=_rooms(league, before, after, on_arrival, amounts, [*others, *hold_ranges(league, after)]),
        can_match=before["cap_room"]["status"] != "room",
        maybe_room=_maybe_room(league, before),
        barred=_barred(league, counts),
        minimums=tuple(few),
        minimums_why=None if opens <= league.day <= closes else FEW_MINIMUMS,
        twice=_our_call(league, matching.TWICE),
        both=_our_call(league, matching.BOTH),
        unconfirmed=_not_confirmed(league, [*counts, *on_arrival])
        | {player for player in got if rookie_extensions.is_averaged(league, player)},
    )


def _take_in(league: League, before: dict, part: "_Part", amounts: dict, averaged: bool) -> take_in.TakeIn:
    """What the most it can take in depends on. Its line is the one that no apron salary, however high, gets past."""
    found = lock_check(league, before, Amount("", OVER_EVERY_LINE), amounts)
    then = part.then and next_season_check(league, before, part.then, part.side.locked, amounts)
    return take_in.TakeIn(
        part.side,
        line=found and (found["line"] or FIRST),
        line_open=bool(found) and found["result"] == UNCLEAR,
        works_next_season=not then or then["result"] != BROKEN,
        averaged=averaged,
    )


def _with_cash_lock(before: dict, gives: Sequence[Parcel]) -> dict:
    """The sheet of a team that sends cash. That needs it under the second apron, as if it were locked there already.
    So does cash that only goes if a pick stays, but that is our own reading."""
    lock = before["hard_cap"]
    if not any(parcel.cash() for parcel in gives):
        if not any(parcel.promised() for parcel in gives):
            return before
        return before | {"hard_cap": lock | {"by_promise": not lock["line"], "promises_cash": True}}
    return before | {"hard_cap": lock | {"line": lock["line"] or SECOND, "sends_cash": True}}


def _waive_first(league: League, team: str, roster: dict) -> list[dict]:
    if roster["result"] != "waive first":
        return []
    what = {
        "rule": "T15",
        "team": team,
        "name": league.teams[team].name,
        "what": "first waives players it isn't trading",
    }
    return [what | {"players": roster["too_many"], "two_way": roster["too_many_two_way"]}]


def _short(league: League, team: str) -> dict:
    return {"id": team, "name": league.teams[team].full_name}


def _listed(league: League, salaries: Sequence[Salary], way: str, others: dict[str, str]) -> list[dict]:
    """The players a team sends or gets. way is "to_team" or "from_team", and others has that team for each player."""
    return [
        {
            "player": s.player,
            "name": league.players[s.player].name,
            "salary": s.cap_hit,
            "two_way": s.status == "two-way",
            way: _short(league, others[s.player]),
            **({"combine": None} if way == "from_team" else {}),
        }
        for s in by_pay(list(salaries), league)
    ]


def _cash_lock(before: dict) -> dict | None:
    """What sending or promising cash does. new is False if the team is already locked under an apron."""
    lock = before["hard_cap"]
    if not lock.get("sends_cash") and not lock.get("promises_cash"):
        return None
    new = None if lock["status"] == "unknown" else lock["status"] == "not locked"
    return {"line": SECOND, "rule": "M4", "new": new, "by_promise": not lock.get("sends_cash")}


def _locked(league: League, before: dict, amounts: dict) -> str | None:
    """The line it can't go over whatever way it matches, so a lock there costs nothing more.

    Once the season is over a new lock also covers the next one, so this season's doesn't make it free (rule L1).
    """
    if not dates.after_season(league.day, amounts):
        return before["hard_cap"]["line"]
    cash = SECOND if before["hard_cap"].get("sends_cash") else None
    return after_season.tightest(after_season.next_lock(league, before["team"]["id"]), cash)


def _new_lock(locked: str | None, line: str | None) -> bool:
    return line is not None and after_season.tightest(line, locked) != locked


def _new_lines(team: dict) -> list[str | None]:
    """The aprons that this trade itself locks the team under, apart from by our own reading."""
    locks = team["locks"], team["cash_lock"]
    return [lock["line"] for lock in locks if lock and not lock.get("by_promise")]


def _names(league: League, players: Sequence[str]) -> list[dict]:
    return [{"player": p, "name": league.players[p].name} for p in players]


def _used(league: League, after_league: League, piece: dict, fits_at: dict[str, int]) -> dict:
    """What a piece uses of one of the team's exceptions. Unlikely bonuses count in the ones under rule T8.

    fits_at has the players who had to fit at another amount than they are paid (rule L12). The CBA doesn't say which of
    the two an exception shrinks by, so left is the lower one, and not_sure_because_of has their names.
    """
    e = league.exceptions[piece["exception"]]
    got = [after_league.contract(player) for player in piece["gets"]]
    used = sum((s.cap_hit or 0) + (s.unlikely_bonus or 0) * (piece["rule"] == "T8") for s in got)
    about = {"key": piece["exception"], "exception": e.kind, "detail": e.detail or None, "had": e.amount}
    more = sum(max(0, fits_at[s.player] - (s.cap_hit or 0)) for s in got if s.player in fits_at)
    names = [league.players[s.player].name for s in got if s.player in fits_at]
    left = 0 if piece["rule"] == "L15" else max(0, e.amount - used - more)  # it takes one player, and the rest is lost
    return about | {"uses": used + more, "left": left, "not_sure_because_of": names}


def _way(
    league: League,
    after_league: League,
    before: dict,
    after: dict,
    way: dict,
    locked: str | None,
    fits_at: dict,
    sends: Collection[str],
) -> dict:
    """A way with names, what it uses of each exception, and the trade exceptions it leaves."""
    pieces = [
        piece
        | {
            "sends": _names(league, piece["sends"]),
            "gets": _names(league, piece["gets"]),
            "exception": _used(league, after_league, piece, fits_at) if piece["exception"] is not None else None,
        }
        for piece in way["pieces"]
    ]
    day = league.day
    until = dates.a_year_on(day)
    new = []
    for e in way["new_exceptions"]:
        # The same question as for what is left of an exception that took him in (see _used).
        for_him = next((piece for piece in way["pieces"] if e["player"] in piece["sends"]), {"gets": []})
        unsure = [league.players[player].name for player in for_him["gets"] if player in fits_at]
        about = {"name": league.players[e["player"]].name, "expires": until.isoformat(), "not_sure_because_of": unsure}
        new.append(e | about)
    used = {piece["exception"]["key"] for piece in pieces if piece["exception"]}
    into_room = any(piece["rule"] == "T6" for piece in pieces)
    given_up = into_room and before["cap_room"]["status"] != "room"
    ours = current_exceptions(league, before["team"]["id"])
    gives_up = [i for i, e in ours if given_up and e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room]
    # Rule M7: a team that ends up under the cap by as much as all its exceptions, new ones too, loses them.
    injured = injured_player.effects(league, before["team"]["id"], sends, used)
    gone = {one["key"] for one in injured["loses"]}
    counts = [
        (i, e) for i, e in ours if e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room and i not in gone
    ]
    left = {i: e.amount or 0 for i, e in counts}
    left |= {p["exception"]["key"]: p["exception"]["left"] for p in pieces if p["exception"]}
    under = under_cap(after)
    if new and under is not None and 0 < under >= sum(left.values()) + sum(e["amount"] or 0 for e in new):
        new = []
    new = [e | {"sure": e["sure"] and not injured_player.leaves_none(injured, e["player"])} for e in new]
    return way | {
        "new_lock": _new_lock(locked, way["locks_under"]),
        "pieces": pieces,
        "new_exceptions": new,
        "injured": injured,
        "gives_up": [
            {"key": i, "exception": league.exceptions[i].kind, "amount": league.exceptions[i].amount} for i in gives_up
        ],
    }


def _combine_wait(league: League, side: matching.Side, sent: Sequence[Salary]) -> dict | None:
    """Rule T13: the first day the salaries could match, if they only fail because players can't be combined yet."""
    days = dates.combine_days(league, sent)
    for day in sorted(set(days.values())):
        still = tuple((player, why) for player, why in side.barred if player not in days or days[player] > day)
        if matching.check(replace(side, barred=still), how_far_off=False)["result"] != "broken":
            waiting = [p | {"first_day": days[p["player"]].isoformat()} for p in _names(league, tuple(days))]
            return {"rule": "T13", "first_day": day.isoformat(), "players": waiting}
    return None


@dataclass(frozen=True)
class _Part:
    """One team's part of the trade, with what each player it gets counts for."""

    after_league: League
    after: dict
    side: matching.Side
    arrivals: dict[str, Arrival]
    then: next_season.NextSeason | None  # where it leaves the team next season, once this one is over (rule L1)


def _part(league: League, before: dict, deal: Deal, team: str, amounts: dict, given_up: dict[str, int]) -> _Part:
    comes = _arrivals(league, deal.into(team), amounts, given_up)
    after_league = move_players(league, comes | _arrivals(league, deal.out_of(team), amounts, {}))
    after_league = draft_rights.move(after_league, deal)
    after = cap_sheet(after_league, league.teams[team])
    sent = [league.contract(p) for parcel in deal.out_of(team) for p in parcel.players]
    then = next_season.total(after_league, team, amounts, list(comes.values()))
    side = _side(league, after_league, before, after, sent, list(comes.values()), amounts, then)
    return _Part(after_league, after, side, comes, then)


def _works(league: League, before: dict, part: _Part, amounts: dict, *, maybe: bool = False) -> bool:
    """Whether the money is legal. With maybe, whether it could be."""
    side = part.side
    found = [lock_check(league, before, side.apron, amounts)]
    if part.then:
        found.append(next_season_check(league, before, part.then, side.locked, amounts))
    results = {check["result"] for check in found if check}
    if maybe:
        return "broken" not in results and matching.check(side, how_far_off=False)["result"] != "broken"
    return results <= {"pass"} and matching.matches(side)


def _give_up(league: League, before: dict, deal: Deal, team: str, amounts: dict) -> tuple[dict[str, int], bool]:
    """Rule T9: the least of their trade bonuses the players it gets have to give up. False if even all isn't enough.

    If something else is unclear even without them, it's the least that leaves the trade possible.
    """

    def part(given_up: dict[str, int]) -> _Part:
        return _part(league, before, deal, team, amounts, given_up)

    full = part({})
    everything = {p: a.trade_bonus.seasons.get(league.season, 0) for p, a in full.arrivals.items()}
    everything = {p: amount for p, amount in everything.items() if amount}
    if not everything or _works(league, before, full, amounts):
        return {}, True
    maybe = not _works(league, before, part(everything), amounts)
    if maybe and not _works(league, before, part(everything), amounts, maybe=True):
        return everything, False
    if maybe and _works(league, before, full, amounts, maybe=True):
        return {}, True
    given_up = dict(everything)
    for player in sorted(everything, key=lambda p: (-everything[p], p)):
        too_little, enough = -1, everything[player]
        while enough - too_little > 1:
            middle = (too_little + enough) // 2
            works = _works(league, before, part(given_up | {player: middle}), amounts, maybe=maybe)
            too_little, enough = (too_little, middle) if works else (middle, enough)
        given_up[player] = enough
    return {p: amount for p, amount in given_up.items() if amount}, True


def _counts(
    league: League, team: str, arrival: Arrival, uncut: Arrival, gives_up: int, fits_at: dict[str, int]
) -> dict | None:
    """Why a player counts for a different amount on his new team. None if he doesn't.

    uncut is him before he gives up any of his trade bonus. fits_at is what he has to fit at, by rule L12.
    """
    new, old, bonus = arrival.rows[0], league.contract(arrival.rows[0].player), arrival.trade_bonus
    counts_bonus = bonus.uncut or not bonus.all_paid
    if not counts_bonus and not arrival.changes and new.player not in fits_at:
        return None
    adds = bonus.seasons.get(league.season, 0)
    changes = [
        {"rule": "M9", "amount": b.amount, "counts": not b.counts, "condition": b.condition} for b in arrival.changes
    ]
    trade_bonus = {"rule": "T9", "adds": adds, "gives_up": gives_up, "before_maximum": bonus.uncut}
    trade_bonus |= {"size_known": bonus.all_paid, "at_maximum": bonus.capped}
    trade_bonus["unclear"] = plain([r.doubt for r in uncut.trade_bonus.ranges])
    return {
        "player": new.player,
        "name": league.players[new.player].name,
        "on_old_team": old.cap_hit,
        "on_new_team": new.cap_hit,
        "trade_bonus": trade_bonus if counts_bonus else None,
        "bonuses": changes,
        "fits_at": {"rule": "L12", "amount": fits_at[new.player]} if new.player in fits_at else None,
        "old_team": league.teams[old.team].name,
        "new_team": league.teams[team].name,
    }


def _gives_up(league: League, given_up: dict[str, int], counts: Sequence[dict], by_promise: bool) -> list[dict]:
    """by_promise is whether it's only this much because of our own call on promised cash (rule M4)."""
    of = {c["player"]: c["trade_bonus"] for c in counts if c["trade_bonus"]}
    kept = {c["player"]: c for c in counts if c["trade_bonus"]}
    return [
        {
            "rule": "T9",
            "player": player,
            "name": league.players[player].name,
            "what": "gives up some of his trade bonus",
            "amount": amount,
            "whole": not of[player]["adds"],
            "by_promise": by_promise,
            "or_shared_with": [c["name"] for p, c in kept.items() if p != player and of[p]["adds"]],
        }
        for player, amount in given_up.items()
    ]


def _team(
    league: League, deal: Deal, id_: str, amounts: dict, all_ways: bool, more_checks: list[dict], in_full: bool
) -> tuple[dict, dict[str, Arrival]]:
    """The answer for one team, and the players it gets as they count there.

    more_checks are the ones on its picks and its cash, and on which teams it deals with. Without in_full, a team whose
    salaries don't match has no word on how far off they are, or on which day they could match.
    """
    team, gives, takes = league.teams[id_], deal.out_of(id_), deal.into(id_)
    before = _with_cash_lock(cap_sheet(league, team), gives)
    cash = any(parcel.cash() or parcel.promised() for parcel in gives)
    given_up, enough = _give_up(league, before, deal, id_, amounts)
    by_promise = False
    if given_up:
        without = before | {"hard_cap": before["hard_cap"] | {"by_promise": False, "promises_cash": False}}
        no_promise = replace(league, hard_caps=tuple(cap for cap in league.hard_caps if not cap.by_promise))
        if without != before or no_promise.hard_caps != league.hard_caps:
            by_promise = _give_up(no_promise, without, deal, id_, amounts)[0] != given_up
    part = _part(league, before, deal, id_, amounts, given_up)
    after_league, after, side = part.after_league, part.after, part.side
    goes_to = {player: parcel.taker for parcel in gives for player in parcel.players}
    comes_from = {player: parcel.giver for parcel in takes for player in parcel.players}
    sent = [league.contract(p) for p in goes_to]
    got = [arrival.rows[0] for arrival in part.arrivals.values()]
    uncut = _arrivals(league, takes, amounts, {})
    fits_at = {a.player: a.usual for a in side.got if a.known and rookie_extensions.is_averaged(league, a.player)}
    counts = [_counts(league, id_, a, uncut[p], given_up.get(p, 0), fits_at) for p, a in part.arrivals.items()]
    counts = [c for c in counts if c]
    match = matching.check(side, all_ways, how_far_off=in_full)
    ways = [_way(league, after_league, before, after, w, side.locked, fits_at, goes_to) for w in match["other_ways"]]
    match = {"about": "salary matching", **match, "other_ways": ways}
    match = _way(league, after_league, before, after, match, side.locked, fits_at, goes_to)
    match["combine_wait"] = _combine_wait(league, side, sent) if in_full and match["result"] == "broken" else None
    checks = [match, *filter(None, [lock_check(league, before, side.apron, amounts)])]
    if part.then and (sent or got or cash):
        by_cash = side.locked != after_season.next_lock(league, id_)
        found = next_season_check(league, before, part.then, side.locked, amounts, because_of_cash=by_cash)
        checks += filter(None, [found])
    checks.append(roster := roster_check(league, before, after, amounts))
    checks += more_checks
    unclear = [
        doubt for salary in sent for doubt in dates.player_doubts(league, [salary], goes_to[salary.player], amounts)
    ]
    is_over = dates.after_season(league.day, amounts)
    unclear += after_season.player_doubts(league, id_, sent, amounts)
    match["depends_on"] = plain(match["depends_on"])
    not_in_a_check = bool(unclear)
    unclear = [*(doubt for check in checks for doubt in check["unclear"]), *unclear]
    checks = [check | {key: plain(check[key]) for key in ("unclear", "rests_on") if key in check} for check in checks]
    checks += [c for salary in sent for c in dates.player_checks(league, [salary], goes_to[salary.player], amounts)]
    turned_down = {player for player, how in deal.options if how == TURNED_DOWN}
    checks = [c | {"turned_down": c["player"] in turned_down} if "turned_down" in c else c for c in checks]
    checks += after_season.player_checks(league, sent, amounts) + options.checks(league, sent, amounts)
    checks = [{"rests_on": [], "leans": [], "by_the_cba": []} | check for check in checks]
    line, new_lock = match["locks_under"], _new_lock(side.locked, match["locks_under"])
    lock = {
        "line": line,
        "rule": match["lock_rule"],
        "new": new_lock,
        "next_season": is_over,
        "may_be_avoided_by": match["lock_may_be_avoided_by"] if new_lock else [],
    }
    return {
        "team": {"id": team.id, "name": team.full_name},
        "other_teams": len(deal.teams) - 1,
        "most_it_can_take_in": _take_in(league, before, part, amounts, bool(fits_at)),
        "sends": _listed(league, sent, "to_team", goes_to),
        "gets": _listed(league, got, "from_team", comes_from),
        "sends_assets": [
            pick_trades.shown(league, id_, asset) | {"to_team": _short(league, parcel.taker)}
            for parcel in gives
            for asset in parcel.assets
        ],
        "gets_assets": [
            pick_trades.shown(league, parcel.giver, asset, True) | {"from_team": _short(league, parcel.giver)}
            for parcel in takes
            for asset in parcel.assets
        ],
        "checks": checks,
        "conditions": [
            *(c for salary in sent for c in dates.conditions(league, [salary], goes_to[salary.player])),
            *(_gives_up(league, given_up, counts, by_promise) if enough else ()),
            *_waive_first(league, team.id, roster),
        ],
        "counts": counts,
        "after_season": after_season.counts(league, sent, list(part.arrivals.values())) if is_over else None,
        "next_season": part.then.plain() if part.then and (sent or got or cash) else None,
        "without_trade_bonuses": [] if enough else _names(league, tuple(given_up)),
        "rests_on": [],
        "by_the_cba": [],
        "also_unconfirmed": [],
        "not_in_a_check": not_in_a_check,
        "unclear": plain(unclear),
        "fix": _fix(checks, bool(fits_at)),
        "locks": lock if line else None,
        "lock_if_off": None,
        "way_if_off": None,
        "gives_up_if_off": None,
        "cash_lock": by_cash | {"next_season": is_over} if (by_cash := _cash_lock(before)) else None,
        "after": {
            "players": len(after["players"]),
            "two_way": len(after["two_way"]),
            "team_salary": after["team_salary"],
            "apron_salary": after["apron_salary"],
            "lines": after["lines"],
        },
    }, part.arrivals


def _fix(checks: list[dict], averaged: bool) -> dict | None:
    """How much less it would have to take back, or how much more it would have to send, to pass on money.

    With someone who fits at another amount than he is paid (averaged), one number can't say how much less to take."""
    broken = [
        check for check in checks if check["result"] == "broken" and check["about"] in ("salary matching", "hard cap")
    ]
    over_next = any(check["result"] == "broken" and check["about"] == "next season" for check in checks)
    if not broken or over_next:  # its own line says by how much, and that goes by next season's pay
        return None

    def most(key: str) -> int | None:
        gaps = [check["over_by"] if check["about"] == "hard cap" else check[key] for check in broken]
        return None if None in gaps else max(gaps)

    return {
        "take_back_less": None if averaged else most("take_back_less"),
        "or_send_more": most("or_send_more"),
        "at_least": any(check["at_least"] for check in broken),
        "smaller_change_by": [rule for check in broken for rule in check.get("smaller_change_by", ())],
    }


def _settled(before: League, league: League, deal: Deal, teams: list[dict], amounts: dict) -> League:
    """The trade's own hard caps, the exceptions it used or made, and what is new about its players, so the next move
    starts from them. before is the league without the trade."""
    caps, changed, new = [], dict(enumerate(league.exceptions)), []
    by_room = {
        p["player"] for t in teams for piece in t["checks"][0]["pieces"] if piece["rule"] == "T6" for p in piece["gets"]
    }
    late = league.day >= date.fromisoformat(amounts["exceptions_shrink_from"])
    for team in teams:
        id_, match = team["team"]["id"], team["checks"][0]
        names = " and ".join(p["name"] for p in (*team["gets"], *team["gets_assets"]))
        if lock := team["locks"]:
            why = f"Traded for {names}"
            caps.append((HardCap(id_, league.season, lock["line"], lock["rule"], why, league.day), lock))
        if lock := team["cash_lock"]:
            why = "Promised cash in a trade" if lock["by_promise"] else "Sent cash in a trade"
            caps.append((HardCap(id_, league.season, SECOND, "M4", why, league.day, lock["by_promise"]), lock))
        used_up = {piece["exception"]["key"] for piece in match["pieces"] if piece["exception"]}
        for used in filter(None, (piece["exception"] for piece in match["pieces"])):
            status = "available" if used["left"] else "used up"
            old = changed[used["key"]]
            was = old.on_january_10
            if late and EXCEPTION_KINDS[old.kind].shrinks:  # rule S12 goes by what was unused that day
                was = (old.amount if was is None else was) if used["left"] else None
            unclear = old.unclear
            if old.kind == DISABLED:  # whether the league granted it was open, and not if some is left
                unclear = injured_player.MAY_BE_KEPT if match["could_keep_it"] else ""
            if used["not_sure_because_of"]:
                unclear = "The CBA doesn't say if an exception shrinks by what he is paid or by what he had to fit at"
            new_row = {"amount": used["left"], "status": status, "on_january_10": was, "unclear": unclear}
            changed[used["key"]] = replace(old, **new_row)
        gone = {"status": "not available", "amount": None, "expires": None, "unclear": "", "on_january_10": None}
        for lost in match["gives_up"]:
            changed[lost["key"]] = replace(changed[lost["key"]], **gone, detail="Given up to use cap room")
        for lost in match["injured"]["loses"]:
            changed[lost["key"]] = replace(changed[lost["key"]], **gone, detail=f"Lost when {lost['name']} was traded")
        for maybe in match["injured"]["unknown"]:
            if maybe["status"] == "available" and maybe["key"] not in used_up:
                changed[maybe["key"]] = replace(changed[maybe["key"]], unclear=injured_player.NOT_THE_PLAYER)
            elif maybe["status"] == "used up" and maybe["player"]:  # used or not, it's gone now that he is
                changed[maybe["key"]] = replace(changed[maybe["key"]], unclear="")
        if cap_sheet(before, before.teams[id_])["cap_room"]["status"] == "room":  # rule M7: they don't come back
            for key, e in current_exceptions(before, id_):
                if e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room:
                    changed[key] = replace(changed[key], **gone, detail="Lost to cap room")
        known = any(e.team == id_ and e.season == league.season for e in league.exceptions)
        for e in match["new_exceptions"] if known else ():  # one row would look like all the exceptions it has
            unclear = "" if e["sure"] else "The amount depends on something we don't know"
            if e["not_sure_because_of"]:
                unclear = "The CBA doesn't say if it goes by what he is paid or by what he had to fit at"
            row = (e["amount"], date.fromisoformat(e["expires"]), None, f"Made by trading {e['name']}", unclear)
            new.append(CapException(id_, league.season, "trade", "available", *row))
    later = season_after(league.season)
    lasting = [cap for cap, _ in caps] + [replace(cap, season=later) for cap, lock in caps if lock["next_season"]]
    league = replace(league, hard_caps=(*league.hard_caps, *lasting), exceptions=(*changed.values(), *new))
    return with_new_facts(before, league, deal, by_room, amounts)


@dataclass(frozen=True)
class _Worked:
    """The trade worked out one way. unclear is about the trade as a whole, and after is the league once it's done.

    Most tries are only there to see if a check comes out another way, so a team's full answer waits until it's asked
    for. Asking again gives the same one, with what has been written on it since.
    """

    full_answers: tuple[Callable[[], dict], ...]
    unclear: list[Doubt]
    after: League

    @cached_property
    def _answers(self) -> dict[int, dict]:
        return {}

    def team(self, place: int) -> dict:
        """The answer for the team in this place in the trade."""
        if place not in self._answers:
            self._answers[place] = self.full_answers[place]()
        return self._answers[place]

    @property
    def teams(self) -> list[dict]:
        return [self.team(place) for place in range(len(self.full_answers))]


def _keyed(team: dict) -> list[tuple[Hashable, dict]]:
    """A name for each check that stays the same however the amounts and the other players' checks turn out."""
    id_, seen, found = team["team"]["id"], Counter(), []
    for check in team["checks"]:
        about = check["about"], check.get("rule"), check.get("player")
        found.append(((id_, *about[:2], (about[2], seen[about]) if about[2] else seen[about]), check))
        seen[about] += 1
    return found


def _bonus_cuts(team: dict) -> list[dict]:
    return [condition for condition in team["conditions"] if condition["rule"] == "T9"]


def _outcomes(team: dict) -> dict[Hashable, Hashable]:
    """How each check came out. What a player has to give up for a pass is part of that, and "matches" is without it."""
    id_, gives_up = team["team"]["id"], [c["amount"] for c in _bonus_cuts(team)]
    found: dict[Hashable, Hashable] = {
        (id_, "hard cap", "M4", 0): "pass",  # a team that can't be over its line has no such check
        (id_, "next season", "L1", 0): "pass",  # the same goes for next season's
        (id_, "doubts"): UNCLEAR if team["not_in_a_check"] else "pass",
    }
    found |= {key: check["result"] for key, check in _keyed(team)}
    matching_ = id_, "salary matching", None, 0
    found[id_, "matches"] = found[matching_]
    return found | ({matching_: ("pass", *gives_up)} if found[matching_] == "pass" else {})


def _only_the_give_up(weighed: Weighed[_Worked], team: dict) -> list[Fact]:
    """Pay that can only be so far off, and changes how much of a trade bonus a player gives up but not the verdict."""
    match = _keyed(team)[0][0]
    settled = weighed.rests_on[team["team"]["id"], "matches"]
    return [fact for fact in weighed.rests_on[match] if fact.off_by is not None and fact not in settled]


type _TeamHalf = tuple[dict, dict[str, Arrival]]  # what _team gives


def _remembered_teams(deal: Deal, amounts: dict, all_ways: bool) -> Callable[..., _TeamHalf]:
    """_team for this trade, only worked out again if something it looked at has changed (remember.py)."""

    def work_out(league: League, id_: str, more: list[dict], salaries: tuple[Salary, ...], in_full: bool) -> _TeamHalf:
        # salaries is only there to be compared: picking up an option changes the league's
        return _team(league, deal, id_, amounts, all_ways, more, in_full)

    remembered = remembering(work_out)

    def team_of(league: League, id_: str, more: list[dict], *, in_full: bool) -> _TeamHalf:
        half = remembered(league, id_, more, league.salaries, False)
        if in_full and half[0]["checks"][0]["result"] == BROKEN:
            return remembered(league, id_, more, league.salaries, True)
        return half

    return team_of


def _own_copy(team: dict) -> dict:
    """The same answer for a team, for one try to add to. How sure each check is gets written on it later."""
    return team | {"checks": [check | {"rests_on": [*check["rests_on"]]} for check in team["checks"]]}


def _work_out(league: League, deal: Deal, amounts: dict, team_of: Callable[..., _TeamHalf]) -> Tried[_Worked]:
    league = options.apply(league, deal, amounts)
    pick_checks, picked = pick_trades.check(league, deal, amounts)
    touches, cash = touch.check(league, deal, amounts), cash_limit.check(league, deal, amounts)
    rights = draft_rights.check(league, deal, amounts)
    more = {id_: pick_checks[id_] + rights[id_] + touches[id_] + cash[id_] for id_ in deal.teams}
    parts = [team_of(league, id_, more[id_], in_full=False) for id_ in deal.teams]
    teams = [team for team, _ in parts]
    after = move_players(
        draft_rights.move(cash_limit.pay(picked, deal), deal),
        {player: arrival for _, arrivals in parts for player, arrival in arrivals.items()},
    )
    unclear = dates.freeze_doubts(league.day, amounts)
    results = [check["result"] for team in teams for check in team["checks"]]
    results += [UNCLEAR] * (bool(unclear) or any(team["not_in_a_check"] for team in teams))
    results += [check["result"] for check in dates.league_checks(league.day, amounts)]
    locks = [team["locks"]["line"] for team in teams if team["locks"] and team["locks"]["new"]]

    def in_full(id_: str) -> dict:
        return _own_copy(team_of(league, id_, more[id_], in_full=True)[0])

    return Tried(
        _Worked(tuple(partial(in_full, id_) for id_ in deal.teams), unclear, after),
        verdict(results),
        {key: outcome for team in teams for key, outcome in _outcomes(team).items()},
        tuple(doubt["question"] for team in teams for doubt in team["unclear"] if doubt["question"]),
        cost=sum({SECOND: 1, FIRST: 2}[line] for line in locks),
    )


def _shown(weighed: Weighed[_Worked]) -> list[dict]:
    """The answer to show for each team. Only a team that needs one of our own calls gets the answer that uses it, so it
    can't change how another team matches, or its lock."""
    both = zip(weighed.best.teams, weighed.plain.teams, strict=True)
    return [ours if any(map(weighed.is_our_call, _outcomes(ours))) else without for ours, without in both]


MONEY = ("salary matching", "hard cap", "next season")


def _say_how_sure(weighed: Weighed[_Worked], teams: list[dict], league: League) -> list[str]:
    """Put on every check what it rests on, and give what each one comes to."""
    came_to = []
    for team in teams:
        always = list(filter(None, (rookie_extensions.bonus_fact(league, p["player"]) for p in team["gets"])))
        if_it_passes = list(filter(None, (rookie_extensions.no_bonus_fact(league, p["player"]) for p in team["gets"])))
        for key, check in _keyed(team):
            facts, ours = weighed.rests_on[key], weighed.is_our_call(key)
            if check["about"] == "salary matching" and check["result"] == "pass":
                facts = [fact for fact in facts if fact not in _only_the_give_up(weighed, team)]
            if check["about"] in MONEY:
                facts = [*facts, *always, *(if_it_passes if check["result"] == "pass" else ())]
            rests_on = [fact.plain() for fact in facts] if check["result"] != UNCLEAR else []
            came_to.append(how_sure(check["result"], rests_on=bool(rests_on), our_call=ours))
            check["rests_on"] += rests_on
            check["by_the_cba"] = [
                *check["by_the_cba"],
                *(weighed.by_the_cba[key] if check["result"] != UNCLEAR else ()),
            ]
            check["leans"] = list(weighed.leans) * ours
            check["result"] = came_to[-1] if BROKEN in came_to[-1] else check["result"]
        id_ = team["team"]["id"]
        checks = {(id_, "hard cap", "M4", 0), (id_, "next season", "L1", 0), (id_, "doubts")} - {
            key for key, _ in _keyed(team)
        }
        more = [fact.plain() for key in sorted(checks) for fact in weighed.rests_on[key]]
        came_to += [
            how_sure("pass", rests_on=bool(more), our_call=False),
            UNCLEAR if team["not_in_a_check"] else "pass",
        ]
        every = [*(fact for check in team["checks"] for fact in check["rests_on"]), *more]
        team["rests_on"] = [fact for i, fact in enumerate(every) if fact not in every[:i]]
        team["by_the_cba"] = all_cited(team["checks"], (c for key in sorted(checks) for c in weighed.by_the_cba[key]))
    return came_to


def _say_the_most(weighed: Weighed[_Worked], teams: list[dict]) -> None:
    """Put the most each team can take in on it. It's sure if nothing unconfirmed and no call of ours is behind it."""
    for i, team in enumerate(teams):
        key = team["team"]["id"], "matches"
        most, if_off = (one["most_it_can_take_in"].most() for one in (team, weighed.if_off(key).team(i)))
        rests = weighed.rests_on[key] or team["checks"][0]["leans"]
        team["most_it_can_take_in"] = most and most | {"sure": most == if_off and not rests}


def _say_when_he_can_be_combined(league: League, teams: list[dict], amounts: dict) -> None:
    """Put on each player a team gets the first day his pay can be combined with another's (rule T13). No day means at
    once, because he came with cap room. It isn't sure while we can't tell if he would."""
    for team in teams:
        match, other = team["checks"][0], team["way_if_off"]
        by_room = {p["player"] for piece in match["pieces"] if piece["rule"] == "T6" for p in piece["gets"]}
        open_ = match["result"] == UNCLEAR and (not match["tried"] or any(w["rule"] == "T6" for w in match["tried"]))
        sure = not (open_ or match["depends_on"] or other and ("T6" in other["way"]) != bool(by_room))
        for player in (one for one in team["gets"] if not one["two_way"]):
            day = None if player["player"] in by_room else dates.combine_from(league.day, amounts).isoformat()
            player["combine"] = {"rule": "T13", "first_day": day, "sure": sure}


def _say_what_was_tried(teams: list[dict], league: League, facts: Sequence[Fact]) -> None:
    """Put on every team the unconfirmed pay, of its own players and the ones it gets, that can't change the verdict."""
    named = [fact for team in teams for fact in team["rests_on"]]
    rests_on = [fact for fact in facts if fact.plain() in named]
    for team in teams:
        id_ = team["team"]["id"]
        theirs = {s.player for s in league.salaries if s.team == id_} | {p["player"] for p in team["gets"]}
        ours = [f for f in facts if f.key[0] == "salary" and f.key[1] in theirs and f.key[3] in ("", id_)]
        team["also_unconfirmed"] = also_unconfirmed(ours, rests_on)


def _with_safe_locks(weighed: Weighed[_Worked], teams: list[dict]) -> None:
    """Show a way to match, and its lock, that only depends on the unconfirmed amounts we name."""
    for i, team in enumerate(teams):
        key, match = _keyed(team)[0]
        if match["result"] == "pass":
            safe, if_off = weighed.surest(key).team(i), weighed.if_off((team["team"]["id"], "matches")).team(i)
            said = {part: match[part] for part in ("result", "rests_on", "leans", "by_the_cba")}
            team["checks"][0], team["locks"] = safe["checks"][0] | said, safe["locks"]
            team["lock_if_off"] = lock_if_off(team["locks"], if_off["locks"])
            ours, other = ((one["way"], one["gives_up"]) for one in (team["checks"][0], if_off["checks"][0]))
            if ours != other and if_off["checks"][0]["result"] == "pass":
                team["way_if_off"] = dict(zip(("way", "gives_up"), other, strict=True))
            if facts := _only_the_give_up(weighed, team):
                most = [{part: c[part] for part in ("player", "name", "amount")} for c in _bonus_cuts(if_off)]
                team["gives_up_if_off"] = {"rule": "T9", "pay": [fact.plain() for fact in facts], "at_most": most}


def trade(league: League, deal: Deal, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, with its reason in a few words, and the league after the trade."""
    move, after = _trade(league, deal, all_ways)
    return move | {"reason": reasons.reason(move, lambda team: league.teams[team].name)}, after


def _trade(league: League, deal: Deal, all_ways: bool) -> tuple[dict, League]:
    """The answer, and the league after the trade. If the trade isn't legal, or likely isn't, the league stays
    as it was.

    all_ways adds the other legal ways to match the salaries, besides the one that limits the team least.
    """
    amounts = figures(league.season)
    move = {"kind": "trade", "day": league.day.isoformat(), "verdict": CANT_TELL, "teams": [], "unclear": []}
    move |= {"not_counted_yet": [], "checks": [], "conditions": [], "first_day": None, "closes_at": None, "notes": []}
    move |= {"leans": []}
    if not amounts:
        no_lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": plain([no_lines])}, league
    sent = [league.contract(player) for parcel in deal.parcels for player in parcel.players]
    facts = facts_for(league, deal.teams, [salary.player for salary in sent]) + options.facts(league, deal, amounts)
    facts += hold_facts(league, deal.teams, amounts)
    facts += (
        cash_limit.facts(league, deal) + draft_rights.facts(league, deal, amounts) + pick_trades.facts(league, deal)
    )
    then = options.apply(league, deal, amounts)
    facts += injured_player.facts(then, deal)
    players = [player for parcel in deal.parcels for player in parcel.players]
    facts += [fact for player in players if (fact := cut_fact(then, player, amounts))]
    goes_to = [(player, parcel.taker) for parcel in deal.parcels for player in parcel.players]
    facts += filter(None, (rookie_extensions.pay_fact(league, player) for player, _ in goes_to))
    facts += filter(None, (_bonuses_fact(league, player) for player, _ in goes_to))
    facts += filter(None, (dates.second_trade_fact(league, player) for player, _ in goes_to))
    facts += filter(None, (dates.buyout_trade_fact(league, to, player) for player, to in goes_to))
    facts += filter(None, (trade_back.free_again(league, to, player, amounts) for player, to in goes_to))
    team_of = _remembered_teams(deal, amounts, all_ways)
    weighed = weigh(league, facts, lambda one: _work_out(one, deal, amounts, team_of))
    teams, unclear = _shown(weighed), weighed.best.unclear
    came_to = _say_how_sure(weighed, teams, league)
    _with_safe_locks(weighed, teams)
    _say_the_most(weighed, teams)
    for team in filter(lambda team: team["next_season"], teams):
        id_ = team["team"]["id"]
        line = after_season.tightest(after_season.next_lock(league, id_), *_new_lines(team))
        ours = not line and (team["cash_lock"] is not None or after_season.next_lock_by_promise(league, id_))
        team["next_season"] = next_season.with_line(team["next_season"], SECOND if ours else line, amounts, ours)
    move |= {"teams": teams, "unclear": plain(unclear), "not_counted_yet": [DISPUTED_PAY]}
    move["notes"] = [*dates.freeze_notes(league.day, amounts), *touch.notes(deal), *options.notes(league, deal)]
    move["notes"] += _taken_as_guaranteed(options.apply(league, deal, amounts), sent, amounts)
    if any(t["checks"][0]["result"] == UNCLEAR for t in teams):
        move["not_counted_yet"] = [DISPUTED_PAY, NEW_EXCEPTIONS]
    if any((t["next_season"] or {}).get("line") for t in teams):
        move["not_counted_yet"].append(next_season.OFFERS)
    move["not_counted_yet"] = [*move["not_counted_yet"], *cash_limit.not_counted(deal)]
    rights = [asset.player for _, _, asset in draft_rights.sent(deal) if asset.player]
    move["not_counted_yet"] += draft_rights.not_counted(league, rights)
    move["checks"] = dates.league_checks(league.day, amounts)
    move["conditions"] = [part for team in teams for part in team.pop("conditions")]
    move["conditions"] += options.conditions(league, deal, sent, amounts)
    move["closes_at"] = dates.closes_at(league.day, amounts)
    move["leans"] = [leans.plain(question) for question in weighed.leans]
    for team in teams:
        team.pop("not_in_a_check")
        team["broken"] = any(check["result"] == BROKEN for check in team["checks"])
    move["verdict"] = verdict([*came_to, *(check["result"] for check in move["checks"]), *[UNCLEAR] * bool(unclear)])
    if move["verdict"] != CANT_TELL:
        _say_what_was_tried(teams, league, facts)
    if "not legal" in move["verdict"]:
        rests_on = [fact for part in weighed.rests_on.values() for fact in part]
        known = trusting(options.apply(league, deal, amounts), rests_on)
        first = dates.first_day(known, _date_checks(move), sent, amounts)
        if first and first["day"]:
            then, _ = _trade(replace(league, day=date.fromisoformat(first["day"])), deal, False)
            first |= {
                "verdict": then["verdict"],
                "conditions": then["conditions"],
            }  # the roster limit can differ by then
            if then["first_day"]:  # another wait only shows up by then, such as when an exception has run out
                first = then["first_day"]
        return move | {"first_day": first}, league
    _say_when_he_can_be_combined(league, teams, amounts)
    after = replace(options.settle(league, weighed.best.after), trusted=league.trusted, leaning=league.leaning)
    return move, _settled(league, after, deal, teams, amounts)


def _taken_as_guaranteed(league: League, sent: Sequence[Salary], amounts: dict) -> list[dict]:
    """The players who may count for less than we say, because nobody said how much of a made-up deal is guaranteed.

    That is about next season's pay once the season is over (rule T20), and this season's before all of it is guaranteed
    (rule L2). league has the options decided the way this trade does. Someone whose deal could end can't be traded.
    """
    if dates.after_season(league.day, amounts):
        rule, season = "T20", season_after(league.season)
    elif league.day < date.fromisoformat(amounts["full_pay_counts_from"]):
        rule, season = "L2", league.season
    else:
        return []
    return [
        {
            "rule": rule,
            "what": f"nobody said how much of {league.players[s.player].name}'s pay for {season} is guaranteed when he "
            "was signed, so this counts all of it as guaranteed. If less is, he can count for less",
        }
        for s in sent
        if (s.player, season) in league.taken_as_guaranteed
        and not (rule == "T20" and dates.could_end(league, s.player))
    ]


def _date_checks(move: dict) -> list[dict]:
    """The broken checks that another day could pass, or that no day would."""
    checks = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return [c for c in checks if "first_day" in c] + [c["combine_wait"] for c in checks if c.get("combine_wait")]


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    rules = {part["rule"] for key in ("unclear", "checks", "conditions", "notes") for part in move[key]}
    rules |= {"T10"} if move["closes_at"] else set()
    rules |= {lean["rule"] for lean in move["leans"]}
    if first := move["first_day"]:
        rules |= {first["rule"], *(part["rule"] for part in first["conditions"])}
    for team in move["teams"]:
        rules |= {doubt["rule"] for doubt in (*team["unclear"], *team["rests_on"], *team["by_the_cba"])}
        rules |= {"T13"} if any(player["combine"] for player in team["gets"]) else set()
        rules |= {"T20"} if any((team["after_season"] or {}).values()) else set()
        rules |= {"L1"} if (team["next_season"] or {}).get("line") else set()
        rules |= {"T9"} if any(c["trade_bonus"] for c in team["counts"]) else set()
        rules |= {"M9"} if any(c["bonuses"] for c in team["counts"]) else set()
        rules |= {"L12"} if any(c["fits_at"] for c in team["counts"]) else set()
        for check in team["checks"]:
            if check["about"] != "salary matching":
                rules.add(check["rule"])
                continue
            tried = check["tried"]
            rules |= {*check["way"], *(way["rule"] for way in tried), *(way["barred_by"] for way in tried)}
            rules |= {"L1"} if any(way["over_next_season_by"] for way in tried) else set()
            rules |= {"M4"} if any(way["locks_under"] for way in (check, *check["other_ways"])) else set()
            rules |= {doubt["rule"] for doubt in check["depends_on"]}
            rules |= {"T3"} if check["new_exceptions"] else set()
            rules |= {"T13"} if check["combine_wait"] or any(way["not_combined"] for way in tried) else set()
            rules |= {"M7"} if check["gives_up"] else set()
            rules |= {"L15"} if check["result"] == "pass" and any(check["injured"].values()) else set()
            rules |= {rule for way in check["other_ways"] for rule in way["way"]}
            rules |= {*check["lock_may_be_avoided_by"], *check["smaller_change_by"]}
    rules |= {"T18"} if len(move["teams"]) > 2 else set()
    return rules - {None}
