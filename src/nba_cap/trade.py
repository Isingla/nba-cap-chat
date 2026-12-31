"""Check a trade between any number of teams, and work out where it leaves them. matching.py does the salary part."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import inf

from . import after_season, dates, matching, pick_trades, touch
from .assets import EXCEPTION_KINDS, CapException
from .bonuses import Arrival, arrives
from .data import HardCap, League, Salary
from .dates import trade_facts_of as _facts
from .facts import FIRST, SECOND, figures, season_after
from .matching import NO_LIMIT_KNOWN, Amount, Doubt, HeldException, MaybeRoom, Range
from .parcels import Cash, Deal, Parcel
from .sheet import DISPUTED_PAY, FACT_NAMES, by_pay, cap_sheet
from .ways import Room

# Rule T15.
MOST_STANDARD, FEWEST_FOR_LONG, FEWEST, MOST_TWO_WAY, MOST_BEFORE_SEASON = 15, 14, 12, 3, 21
EXCEPTION_RULES = {
    "trade": "T3",
    "full mid-level": "T8",
    "room mid-level": "T8",
    "bi-annual": "T8",
    "disabled player": "L15",
}
# Rule T8: how many seasons a player's contract can still run, with this one and any option year.
MOST_SEASONS = {"full mid-level": 4, "room mid-level": 3, "bi-annual": 2}
NEW_EXCEPTIONS = {
    "rule": "T3",
    "what": "trade exceptions this trade would make or use up, because we can't tell how the salaries match",
    "changes": [],
}
SEND_SOMETHING = Doubt("X12", "each team has to send something. Only one cap site says so, so it isn't confirmed")
FEW_MINIMUMS = Doubt("L3", "only one player on a minimum deal can be combined at this time of year")
CASH_LIMIT = Doubt("L11", "whether the cash fits in what a team can send and get in cash in a season")
CASH_NEXT_SEASON = Doubt("L1", "cash sent after the regular season also locks the team next season")
ROOM_UNKNOWN = Doubt("M7", "whether it has cap room. A team that does can't match salaries the plain way", missing=True)
USED_TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out taking back more", missing=True)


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
    return Amount(salary.player, salary.cap_hit or 0, tuple(ranges), salary.cap_hit is not None)


def _guaranteed(name: str) -> str:
    return f"whether {name}'s pay is guaranteed"


def _got(league: League, arrival: Arrival) -> Amount:
    """What he counts for on his new team, which can be more or less than on his old one."""
    now = arrival.rows[0]
    name, facts, ranges = league.players[now.player].name, _facts(league, now.player), [*arrival.ranges]
    if now.cap_hit is None:
        ranges.append(Range(Doubt("M2", f"{name}'s salary", missing=True), up=inf))
    if facts.rookie_extension is None:
        what = f"whether {name} was just given a rookie extension"
        ranges.append(Range(Doubt("L12", what, missing=True), now.cap_hit or 0, inf))
    elif facts.rookie_extension:
        what = f"{name} was just given a rookie extension, so he counts for more on his new team"
        ranges.append(Range(Doubt("L12", what), now.cap_hit or 0, inf))
    return Amount(now.player, now.cap_hit or 0, tuple(ranges), now.cap_hit is not None)


def _apron(sheet: dict, got: Sequence[Amount]) -> Amount:
    """The team's apron salary after the trade, with everything that could still raise it."""
    total = sheet["apron_salary"]
    ranges = [
        Range(Doubt("M2" if m["fact"] == "cap_hit" else "M3", f"{m['name']}'s {FACT_NAMES[m['fact']]}", True), up=inf)
        for m in total["missing"]
    ]
    if sheet["holds"]["status"] == "unknown":
        ranges.append(Range(Doubt("M3", "whether it has an open offer to a restricted free agent", True), up=inf))
    ranges += [r for amount in got for r in amount.ranges if r.doubt.rule == "T9"]
    return Amount("", total["at_least"], tuple(ranges))


def _exceptions(league: League, team: str) -> list[tuple[int, CapException]]:
    """The ones that count today, each with its place in the league's list."""
    return [
        (i, e)
        for i, e in enumerate(league.exceptions)
        if e.team == team and e.season == league.season and (e.expires is None or e.expires >= league.day)
    ]


def _has(
    league: League, team: str, comes: Sequence[Salary], into: Sequence[Amount], amounts: dict
) -> tuple[HeldException, ...]:
    """The exceptions that could take in a player: rules T3, T8, and L15, which isn't checked yet."""
    ours = _exceptions(league, team)
    with_bonuses = [_with_bonuses(salary, amount) for salary, amount in zip(comes, into, strict=True)]
    if not any(e.team == team and e.season == league.season for e in league.exceptions):
        unknown = Doubt("T3", "which exceptions it has left", missing=True)
        return (HeldException(-1, "T3", NO_LIMIT_KNOWN, None, tuple(into), doubt=unknown),)
    late = league.day > dates.deadline(amounts)
    found = []
    for key, e in ours:
        rule = EXCEPTION_RULES.get(e.kind)
        if e.status not in ("available", "asked for") or not rule:
            continue
        what = f"{e.kind} exception{f' ({e.detail})' if e.detail else ''}"
        doubt, limit = None, e.amount
        if rule == "L15":
            doubt = Doubt("L15", "an injured player exception might take in a player")
        elif e.unclear or e.amount is None:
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
                extra=rule in ("T3", "L15"),
                with_room=e.kind == "room mid-level",
                doubt=doubt,
            )
        )
    return tuple(found)


def _seasons_left(league: League, player: str) -> int:
    return len(
        {s.season for s in league.salaries if s.player == player and s.season >= league.season and s.status != "waived"}
    )


def _with_bonuses(salary: Salary, amount: Amount) -> Amount:
    """What he uses up of a mid-level, room or bi-annual exception: his unlikely bonuses count too (rule T8)."""
    ranges = tuple(r for r in amount.ranges if r.doubt.rule != "M9")
    if salary.unlikely_bonus is None:
        ranges += tuple(replace(r, down=0) for r in amount.ranges if r.doubt.rule == "M9")
    return replace(amount, usual=amount.usual + (salary.unlikely_bonus or 0), ranges=ranges)


def _rooms(league: League, before: dict, after: dict, got: Sequence[Salary], amounts: dict) -> tuple[MaybeRoom, ...]:
    """Rule T6: the cap room it has once its own players have left, and why it might not be able to use it."""
    has, status = before["team_salary"], before["cap_room"]["status"]
    room = amounts["cap"] - after["team_salary"]["at_least"] + sum(s.cap_hit or 0 for s in got)
    ours = [e for _, e in _exceptions(league, before["team"]["id"]) if e.status == "available"]
    gives_up = 0 if status == "room" else sum(e.amount or 0 for e in ours if EXCEPTION_KINDS[e.kind].uses_room)
    held = before["holds"]["list"]
    holds = sum(h["amount"] or 0 for h in held)
    doubt = None
    if has["missing"]:
        doubt = Doubt("M2", "all the salaries and holds it has", missing=True)
    elif before["holds"]["status"] == "unknown":
        doubt = Doubt("M5", "whether it holds unsigned players, who use up cap room", missing=True)
    elif has["amount"] >= amounts["cap"]:
        doubt = Doubt(
            "T6", "whether a team over the cap can use the cap room that this trade itself opens", missing=True
        )
    rooms = [MaybeRoom(Room(room, gives_up), doubt)] * (room > 0)
    if holds:
        names = " and ".join(h["name"] for h in held)
        first = Doubt("M5", f"it could open cap room by first giving up its rights to {names}")
        rooms += [MaybeRoom(Room(room + holds, gives_up), first)] * (room + holds > 0)
    return tuple(rooms)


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
    if facts.minimum_deal is False or salary.cap_hit is None or salary.cap_hit > amounts["highest_minimum"]:
        return False
    if facts.minimum_deal is None:
        return Doubt("T7", f"whether {name} is on a minimum deal, which needs no matching", missing=True)
    if facts.trade_bonus is None:
        return Doubt("T9", f"whether {name} gets a bonus if he's traded", missing=True)
    if arrival.trade_bonus.seasons.get(league.season):
        return False
    if any(arrival.trade_bonus.seasons.values()):  # none of it counts this season, but he still has it
        return Doubt("T9", f"whether {name} gives up his trade bonus. Without it he would need no matching")
    return True


def _side(league: League, before: dict, after: dict, sent: list[Salary], arrivals: Sequence[Arrival], amounts: dict):
    counts = [s for s in sent if s.status != "two-way"]
    paid = {a.rows[0].player: a for a in arrivals if a.rows[0].status != "two-way"}
    got = {player: _got(league, arrival) for player, arrival in paid.items()}
    free = {p: _minimum_deal(league, league.contract(p), arrival, amounts) for p, arrival in paid.items()}
    comes = [arrival.rows[0] for p, arrival in paid.items() if free[p] is not True]
    into = tuple(got[s.player] for s in comes)
    room_status = before["cap_room"]["status"]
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
    return matching.Side(
        figures=amounts,
        sent=tuple(_sent(league, s, amounts) for s in counts),
        got=into,
        free=tuple(amount for p, amount in got.items() if free[p] is True),
        maybe_free=tuple((s.player, free[s.player]) for s in comes if free[s.player]),
        apron=_apron(after, tuple(got.values())),
        used_taxpayer=any(cause["rule"] == "S5" for cause in before["hard_cap"]["causes"]),
        maybe_taxpayer=USED_TAXPAYER if before["hard_cap"]["status"] == "unknown" else None,
        locked=_locked(league, before, amounts),
        has=_has(league, before["team"]["id"], comes, into, amounts),
        rooms=_rooms(league, before, after, [a.rows[0] for a in paid.values()], amounts),
        can_match=room_status != "room",
        maybe_room=ROOM_UNKNOWN if room_status == "unknown" else None,
        barred=_barred(league, counts),
        minimums=tuple(few),
        minimums_why=None if opens <= league.day <= closes else FEW_MINIMUMS,
    )


def _with_cash_lock(before: dict) -> dict:
    """The sheet of a team that sends cash. That needs it under the second apron, as if it were locked there already."""
    lock = before["hard_cap"]
    return before | {"hard_cap": lock | {"line": lock["line"] or SECOND, "sends_cash": True}}


def _lock_check(before: dict, apron: Amount, amounts: dict) -> dict | None:
    """A team that is already locked, or sends cash, can't end up over its line (rule M4)."""
    lock = before["hard_cap"]
    cash = lock.get("sends_cash", False) and lock["status"] != "locked"
    check = {"rule": "M4", "about": "hard cap", "line": lock["line"], "over_by": None, "at_least": False, "unclear": []}
    check["because_of_cash"] = cash
    doubts = [r.doubt for r in apron.ranges]
    if lock["status"] == "unknown" and apron.high > amounts[FIRST] and not (cash and apron.low > amounts[SECOND]):
        unknown = Doubt("M4", "whether it is already locked under an apron", missing=True)
        return check | {"result": "unclear", "unclear": [unknown, *doubts]}
    if lock["status"] != "locked" and not cash:
        return None
    if apron.low > amounts[lock["line"]]:
        over = int(apron.low) - amounts[lock["line"]]
        return check | {"result": "broken", "over_by": over, "at_least": bool(doubts)}
    if apron.high > amounts[lock["line"]]:
        return check | {"result": "unclear", "unclear": doubts}
    return check | {"result": "pass"}


def _roster_check(league: League, before: dict, after: dict, amounts: dict) -> dict:
    """Rule T15. Before and after the season only the most players matters.

    A waived player is off the roster as soon as the league has the request (by-laws 6.11), so a team with too many can
    make room itself: "waive first". Only one without enough others to waive breaks the rule, because a player it is
    getting can't be the one.
    """
    was, now = (len(sheet["players"]) for sheet in (before, after))
    two_was, two_now = (len(sheet["two_way"]) for sheet in (before, after))
    check = {"rule": "T15", "about": "roster", "result": "pass", "players": now, "two_way": two_now}
    is_over = dates.after_season(league.day, amounts)
    check |= {"too_many": 0, "too_many_two_way": 0, "note": None, "unclear": []}
    # By-laws 6.03: a team in the playoffs keeps the season's limits until its last game.
    playing = after_season.still_playing(league, before["team"]["id"]) if is_over else None
    strict = playing or dates.in_season(league.day, amounts)
    if not strict:
        too_many, two_too_many = max(0, now + two_now - MOST_BEFORE_SEASON), 0
        grew = two_grew = now + two_now > was + two_was
    else:
        too_many, two_too_many = max(0, now - MOST_STANDARD), max(0, two_now - MOST_TWO_WAY)
        grew, two_grew = now > was, two_now > two_was
        if now < FEWEST_FOR_LONG:
            check["note"] = f"it has to get back to {FEWEST_FOR_LONG} players, within two weeks of dropping below that"
    if is_over and playing is None and not too_many and now > MOST_STANDARD and grew:
        what = f"whether its season is over. Once it is, it can have {MOST_BEFORE_SEASON} players"
        return check | {"result": "unclear", "unclear": [Doubt("T15", what, missing=True)]}
    already_over = (too_many and not grew) or (two_too_many and not two_grew)
    if (too_many or two_too_many) and not already_over:
        stay, two_stay = (
            len({p["player"] for p in before[kind]} & {p["player"] for p in after[kind]})
            for kind in ("players", "two_way")
        )
        if not strict:  # one limit for both kinds, so either can be waived
            stay += two_stay
        result = "waive first" if too_many <= stay and two_too_many <= two_stay else "broken"
        return check | {"result": result, "too_many": too_many, "too_many_two_way": two_too_many}
    if already_over:
        what = "it already has more players than the limit, which is only allowed in special cases"
        return check | {"result": "unclear", "unclear": [Doubt("T15", what)]}
    if check["note"] and now < FEWEST and now < was:
        what = f"it would have {now} players, and it has to be back to {FEWEST} by the end of the day"
        return check | {"result": "unclear", "note": None, "unclear": [Doubt("T15", what)]}
    return check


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


def _date_doubts(day: date) -> list[Doubt]:
    if day.month == 7 and day.day <= 6:
        return [Doubt("L17", "teams can't complete trades until noon ET on July 6")]
    return []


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
        }
        for s in by_pay(list(salaries), league)
    ]


def _plain(doubts: Sequence[Doubt]) -> list[dict]:
    kept = dict.fromkeys(doubts)
    return [{"rule": d.rule, "what": d.what, "missing_fact": d.missing, "link": d.link} for d in kept]


def _cash_lock(before: dict) -> dict | None:
    """What sending cash does. new is False if the team is already locked under an apron."""
    if not before["hard_cap"].get("sends_cash"):
        return None
    status = before["hard_cap"]["status"]
    return {"line": SECOND, "rule": "M4", "new": None if status == "unknown" else status == "not locked"}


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


def _names(league: League, players: Sequence[str]) -> list[dict]:
    return [{"player": p, "name": league.players[p].name} for p in players]


def _used(league: League, after_league: League, piece: dict) -> dict:
    """What a piece uses of one of the team's exceptions. Unlikely bonuses count in the ones under rule T8."""
    e = league.exceptions[piece["exception"]]
    got = [after_league.contract(player) for player in piece["gets"]]
    used = sum((s.cap_hit or 0) + (s.unlikely_bonus or 0) * (piece["rule"] == "T8") for s in got)
    about = {"key": piece["exception"], "exception": e.kind, "detail": e.detail or None, "had": e.amount}
    return about | {"uses": used, "left": max(0, e.amount - used)}


def _way(league: League, after_league: League, before: dict, after: dict, way: dict, locked: str | None) -> dict:
    """A way with names, what it uses of each exception, and the trade exceptions it leaves."""
    pieces = [
        piece
        | {
            "sends": _names(league, piece["sends"]),
            "gets": _names(league, piece["gets"]),
            "exception": _used(league, after_league, piece) if piece["exception"] is not None else None,
        }
        for piece in way["pieces"]
    ]
    day = league.day
    until = date(day.year + 1, day.month, min(day.day, 28) if day.month == 2 else day.day)
    new = [e | {"name": league.players[e["player"]].name, "expires": until.isoformat()} for e in way["new_exceptions"]]
    into_room = any(piece["rule"] == "T6" for piece in pieces)
    given_up = into_room and before["cap_room"]["status"] != "room"
    ours = _exceptions(league, before["team"]["id"])
    gives_up = [i for i, e in ours if given_up and e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room]
    # Rule M7: a team that ends up under the cap by as much as all its exceptions, new ones too, loses them.
    left = {i: e.amount or 0 for i, e in ours if e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room}
    left |= {p["exception"]["key"]: p["exception"]["left"] for p in pieces if p["exception"]}
    under = _under_cap(after)
    if new and under is not None and 0 < under >= sum(left.values()) + sum(e["amount"] or 0 for e in new):
        new = []
    return way | {
        "new_lock": _new_lock(locked, way["locks_under"]),
        "pieces": pieces,
        "new_exceptions": new,
        "gives_up": [
            {"key": i, "exception": league.exceptions[i].kind, "amount": league.exceptions[i].amount} for i in gives_up
        ],
    }


def _under_cap(sheet: dict) -> int | None:
    """How far under the cap it is, below zero when it's over. None if we can't tell."""
    return next((line["room"] for line in sheet["lines"] if line["line"] == "cap"), None)


def _combine_wait(league: League, side: matching.Side, sent: Sequence[Salary]) -> dict | None:
    """Rule T13: the first day the salaries could match, if they only fail because players can't be combined yet."""
    days = dates.combine_days(league, sent)
    for day in sorted(set(days.values())):
        still = tuple((player, why) for player, why in side.barred if player not in days or days[player] > day)
        if matching.check(replace(side, barred=still))["result"] != "broken":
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


def _part(league: League, before: dict, deal: Deal, team: str, amounts: dict, given_up: dict[str, int]) -> _Part:
    comes = _arrivals(league, deal.into(team), amounts, given_up)
    after_league = move_players(league, comes | _arrivals(league, deal.out_of(team), amounts, {}))
    after = cap_sheet(after_league, league.teams[team])
    sent = [league.contract(p) for parcel in deal.out_of(team) for p in parcel.players]
    return _Part(after_league, after, _side(league, before, after, sent, list(comes.values()), amounts), comes)


def _works(before: dict, part: _Part, amounts: dict, *, maybe: bool = False) -> bool:
    """Whether the money is legal, going by the best figures where we have one. With maybe, whether it could be."""
    side = part.side.on_best_figures()
    lock = _lock_check(before, side.apron, amounts)
    if maybe:
        return (not lock or lock["result"] != "broken") and matching.check(side)["result"] != "broken"
    return (not lock or lock["result"] == "pass") and matching.matches(side)


def _give_up(league: League, before: dict, deal: Deal, team: str, amounts: dict) -> tuple[dict[str, int], bool]:
    """Rule T9: the least of their trade bonuses the players it gets have to give up. False if even all isn't enough.

    If something else is unclear even without them, it's the least that leaves the trade possible.
    """

    def part(given_up: dict[str, int]) -> _Part:
        return _part(league, before, deal, team, amounts, given_up)

    full = part({})
    everything = {p: a.trade_bonus.seasons.get(league.season, 0) for p, a in full.arrivals.items()}
    everything = {p: amount for p, amount in everything.items() if amount}
    if not everything or _works(before, full, amounts):
        return {}, True
    maybe = not _works(before, part(everything), amounts)
    if maybe and not _works(before, part(everything), amounts, maybe=True):
        return everything, False
    if maybe and _works(before, full, amounts, maybe=True):
        return {}, True
    given_up = dict(everything)
    for player in sorted(everything, key=lambda p: (-everything[p], p)):
        too_little, enough = -1, everything[player]
        while enough - too_little > 1:
            middle = (too_little + enough) // 2
            works = _works(before, part(given_up | {player: middle}), amounts, maybe=maybe)
            too_little, enough = (too_little, middle) if works else (middle, enough)
        given_up[player] = enough
    return {p: amount for p, amount in given_up.items() if amount}, True


def _match(side: matching.Side, all_ways: bool) -> tuple[dict, list[Doubt]]:
    """How the salaries match, and what that rests on if it's only by our best figures.

    Those figures leave out bonuses that might count, which only helps, so a trade that fails with them fails for sure.
    """
    match = matching.check(side, all_ways)
    if match["result"] != "unclear":
        return match, []
    best = matching.check(side.on_best_figures(), all_ways)
    if best["result"] == "unclear":
        return match, []
    guesses = [doubt for doubt in side.doubts() if doubt.best_figure]
    return best, [doubt for doubt in match["unclear"] if doubt.best_figure] or guesses


def _counts(league: League, team: str, arrival: Arrival, uncut: Arrival, gives_up: int) -> dict | None:
    """Why a player counts for a different amount on his new team. None if he doesn't.

    uncut is him before he gives up any of his trade bonus.
    """
    new, old, bonus = arrival.rows[0], league.contract(arrival.rows[0].player), arrival.trade_bonus
    if not bonus.uncut and not arrival.changes:
        return None
    adds = bonus.seasons.get(league.season, 0)
    changes = [
        {"rule": "M9", "amount": b.amount, "counts": not b.counts, "condition": b.condition} for b in arrival.changes
    ]
    trade_bonus = {"rule": "T9", "adds": adds, "gives_up": gives_up, "before_maximum": bonus.uncut}
    trade_bonus["unclear"] = _plain([r.doubt for r in uncut.trade_bonus.ranges])
    return {
        "player": new.player,
        "name": league.players[new.player].name,
        "on_old_team": old.cap_hit,
        "on_new_team": new.cap_hit,
        "trade_bonus": trade_bonus if bonus.uncut else None,
        "bonuses": changes,
        "new_team": league.teams[team].name,
    }


def _gives_up(league: League, given_up: dict[str, int], counts: Sequence[dict]) -> list[dict]:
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
            "or_shared_with": [c["name"] for p, c in kept.items() if p != player and of[p]["adds"]],
        }
        for player, amount in given_up.items()
    ]


def _team(
    league: League, deal: Deal, id_: str, amounts: dict, all_ways: bool, more_checks: list[dict]
) -> tuple[dict, dict[str, Arrival]]:
    """The answer for one team, and the players it gets as they count there.

    more_checks are the ones on its picks and cash, and on which teams it deals with.
    """
    team, gives, takes = league.teams[id_], deal.out_of(id_), deal.into(id_)
    before = cap_sheet(league, team)
    cash = [asset for parcel in gives for asset in parcel.assets if isinstance(asset, Cash)]
    if cash:
        before = _with_cash_lock(before)
    given_up, enough = _give_up(league, before, deal, id_, amounts)
    part = _part(league, before, deal, id_, amounts, given_up)
    after_league, after, side = part.after_league, part.after, part.side
    goes_to = {player: parcel.taker for parcel in gives for player in parcel.players}
    comes_from = {player: parcel.giver for parcel in takes for player in parcel.players}
    sent = [league.contract(p) for p in goes_to]
    got = [arrival.rows[0] for arrival in part.arrivals.values()]
    uncut = _arrivals(league, takes, amounts, {})
    counts = [_counts(league, id_, a, uncut[p], given_up.get(p, 0)) for p, a in part.arrivals.items()]
    counts = [c for c in counts if c]
    match, rests_on = _match(side, all_ways)
    ways = [_way(league, after_league, before, after, w, side.locked) for w in match["other_ways"]]
    match = {"about": "salary matching", **match, "other_ways": ways}
    match = _way(league, after_league, before, after, match, side.locked)
    match["combine_wait"] = _combine_wait(league, side, sent) if match["result"] == "broken" else None
    checks = [match, *filter(None, [_lock_check(before, side.apron, amounts)])]
    checks.append(roster := _roster_check(league, before, after, amounts))
    checks += more_checks
    unclear = [doubt for check in checks for doubt in check["unclear"]]
    unclear += [
        doubt for salary in sent for doubt in dates.player_doubts(league, [salary], goes_to[salary.player], amounts)
    ]
    is_over = dates.after_season(league.day, amounts)
    unclear += after_season.player_doubts(league, id_, sent, amounts)
    if is_over and match["result"] != "broken":
        sure = match["result"] == "pass"
        line = match["locks_under"] if sure else matching.could_lock(side)
        moves_players = bool(sent or got)
        unclear += after_season.next_season_doubts(
            league, id_, line, sure=sure, moves_players=moves_players, cash=bool(cash)
        )
    if cash:
        unclear.append(CASH_LIMIT)
        unclear += [CASH_NEXT_SEASON] * is_over
    match["depends_on"] = _plain(match["depends_on"])
    rests_on = [*rests_on, *(doubt for check in more_checks for doubt in check["rests_on"])]
    checks = [check | {key: _plain(check[key]) for key in ("unclear", "rests_on") if key in check} for check in checks]
    checks += [c for salary in sent for c in dates.player_checks(league, [salary], goes_to[salary.player], amounts)]
    checks += after_season.player_checks(league, sent, amounts)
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
            *(_gives_up(league, given_up, counts) if enough else ()),
            *_waive_first(league, team.id, roster),
        ],
        "counts": counts,
        "after_season": after_season.counts(league, sent, list(part.arrivals.values())) if is_over else None,
        "without_trade_bonuses": [] if enough else _names(league, tuple(given_up)),
        "rests_on": _plain(rests_on),
        "broken": any(check["result"] == "broken" for check in checks),
        "likely_broken": any(check["result"] == "likely broken" for check in checks),
        "unclear": _plain(unclear),
        "fix": _fix(checks),
        "locks": lock if line else None,
        "cash_lock": by_cash | {"next_season": is_over} if (by_cash := _cash_lock(before)) else None,
        "after": {
            "players": len(after["players"]),
            "two_way": len(after["two_way"]),
            "team_salary": after["team_salary"],
            "apron_salary": after["apron_salary"],
            "lines": after["lines"],
        },
    }, part.arrivals


def _fix(checks: list[dict]) -> dict | None:
    """How much less it would have to take back, or how much more it would have to send, to pass on money."""
    broken = [
        check for check in checks if check["result"] == "broken" and check["about"] in ("salary matching", "hard cap")
    ]
    if not broken:
        return None

    def most(key: str) -> int | None:
        gaps = [check["over_by"] if check["about"] == "hard cap" else check[key] for check in broken]
        return None if None in gaps else max(gaps)

    return {
        "take_back_less": most("take_back_less"),
        "or_send_more": most("or_send_more"),
        "at_least": any(check["at_least"] for check in broken),
        "smaller_change_by": [rule for check in broken for rule in check.get("smaller_change_by", ())],
    }


def _settled(league: League, teams: list[dict]) -> League:
    """The trade's own hard caps, and the exceptions it used or made, so the next move starts from them."""
    caps, changed, new = [], dict(enumerate(league.exceptions)), []
    for team in teams:
        id_, match = team["team"]["id"], team["checks"][0]
        names = " and ".join(p["name"] for p in (*team["gets"], *team["gets_assets"]))
        if lock := team["locks"]:
            why = f"Traded for {names}"
            caps.append((HardCap(id_, league.season, lock["line"], lock["rule"], why, league.day), lock))
        if lock := team["cash_lock"]:
            caps.append((HardCap(id_, league.season, SECOND, "M4", "Sent cash in a trade", league.day), lock))
        for used in filter(None, (piece["exception"] for piece in match["pieces"])):
            status = "available" if used["left"] else "used up"
            changed[used["key"]] = replace(changed[used["key"]], amount=used["left"], status=status)
        for lost in match["gives_up"]:
            gone = {
                "status": "not available",
                "amount": None,
                "expires": None,
                "detail": "Given up to use cap room",
                "unclear": "",
            }
            changed[lost["key"]] = replace(changed[lost["key"]], **gone)
        known = any(e.team == id_ and e.season == league.season for e in league.exceptions)
        for e in match["new_exceptions"] if known else ():  # one row would look like all the exceptions it has
            unclear = "" if e["sure"] else "The amount depends on something we don't know"
            row = (e["amount"], date.fromisoformat(e["expires"]), None, f"Made by trading {e['name']}", unclear)
            new.append(CapException(id_, league.season, "trade", "available", *row))
    later = season_after(league.season)
    lasting = [cap for cap, _ in caps] + [replace(cap, season=later) for cap, lock in caps if lock["next_season"]]
    return replace(league, hard_caps=(*league.hard_caps, *lasting), exceptions=(*changed.values(), *new))


def trade(league: League, deal: Deal, all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league after the trade. If the trade isn't legal, or likely isn't, the league stays
    as it was.

    all_ways adds the other legal ways to match the salaries, besides the one that limits the team least.
    """
    amounts = figures(league.season)
    move = {"kind": "trade", "day": league.day.isoformat(), "verdict": "can't tell", "teams": [], "unclear": []}
    move |= {"not_counted_yet": [], "checks": [], "conditions": [], "first_day": None, "closes_at": None, "notes": []}
    if not amounts:
        no_lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": _plain([no_lines])}, league
    pick_checks, picked = pick_trades.check(league, deal, amounts)
    touches = touch.check(league, deal, amounts)
    parts = [_team(league, deal, id_, amounts, all_ways, pick_checks[id_] + touches[id_]) for id_ in deal.teams]
    teams = [team for team, _ in parts]
    after = move_players(picked, {player: arrival for _, arrivals in parts for player, arrival in arrivals.items()})
    unclear = _date_doubts(league.day)
    if not deal.is_multi_team and not all(map(deal.out_of, deal.teams)):
        unclear.append(SEND_SOMETHING)
    move |= {"teams": teams, "unclear": _plain(unclear), "not_counted_yet": [DISPUTED_PAY]}
    move["notes"] = touch.notes(deal)
    if any(t["checks"][0]["result"] == "unclear" for t in teams):
        move["not_counted_yet"] = [DISPUTED_PAY, NEW_EXCEPTIONS]
    sent = [league.contract(player) for parcel in deal.parcels for player in parcel.players]
    move["checks"] = dates.league_checks(league.day, amounts)
    move["conditions"] = [part for team in teams for part in team.pop("conditions")]
    move["closes_at"] = dates.closes_at(league.day, amounts)
    if move["checks"] or any(t["broken"] for t in teams):
        first = dates.first_day(league, _date_checks(move), sent, amounts)
        if first and first["day"]:
            then, _ = trade(replace(league, day=date.fromisoformat(first["day"])), deal)
            first |= {
                "verdict": then["verdict"],
                "conditions": then["conditions"],
            }  # the roster limit can differ by then
            if then["first_day"]:  # another wait only shows up by then, such as when an exception has run out
                first = then["first_day"]
        return move | {"verdict": "not legal", "first_day": first}, league
    if any(t["likely_broken"] for t in teams):
        return move | {"verdict": "likely not legal"}, league
    if not unclear and not any(t["unclear"] for t in teams):
        move["verdict"] = "likely legal" if any(t["rests_on"] for t in teams) else "legal"
    return move, _settled(after, teams)


def _date_checks(move: dict) -> list[dict]:
    """The broken checks that another day could pass, or that no day would."""
    checks = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return [c for c in checks if "first_day" in c] + [c["combine_wait"] for c in checks if c.get("combine_wait")]


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    rules = {part["rule"] for key in ("unclear", "checks", "conditions", "notes") for part in move[key]}
    rules |= {"T10"} if move["closes_at"] else set()
    if first := move["first_day"]:
        rules |= {first["rule"], *(part["rule"] for part in first["conditions"])}
    for team in move["teams"]:
        rules |= {doubt["rule"] for doubt in (*team["unclear"], *team["rests_on"])}
        rules |= {"T20"} if any((team["after_season"] or {}).values()) else set()
        rules |= {"L1"} if any(lock and lock["next_season"] for lock in (team["locks"], team["cash_lock"])) else set()
        rules |= {"T9"} if any(c["trade_bonus"] for c in team["counts"]) else set()
        rules |= {"M9"} if any(c["bonuses"] for c in team["counts"]) else set()
        for check in team["checks"]:
            if check["about"] != "salary matching":
                rules.add(check["rule"])
                continue
            tried = check["tried"]
            rules |= {*check["way"], *(way["rule"] for way in tried), *(way["barred_by"] for way in tried)}
            rules |= {"M4"} if any(way["locks_under"] for way in (check, *check["other_ways"])) else set()
            rules |= {doubt["rule"] for doubt in check["depends_on"]}
            rules |= {"T3"} if check["new_exceptions"] else set()
            rules |= {"T13"} if check["combine_wait"] or any(way["not_combined"] for way in tried) else set()
            rules |= {"M7"} if check["gives_up"] else set()
            rules |= {rule for way in check["other_ways"] for rule in way["way"]}
            rules |= {*check["lock_may_be_avoided_by"], *check["smaller_change_by"]}
    rules |= {"T18"} if move["notes"] else set()  # only a trade with three or more teams has them
    return rules - {None}
