"""Check a trade between two teams, and work out where it leaves them. matching.py does the salary part."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import inf

from . import dates, matching
from .assets import EXCEPTION_KINDS, CapException
from .data import HardCap, League, Salary
from .dates import trade_facts_of as _facts
from .facts import FIRST, figures
from .matching import NO_LIMIT_KNOWN, Amount, Doubt, HeldException, MaybeRoom, Range
from .sheet import DISPUTED_PAY, FACT_NAMES, LINE_NAMES, by_pay, cap_sheet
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
ROOM_UNKNOWN = Doubt("M7", "whether it has cap room. A team that does can't match salaries the plain way", missing=True)
USED_TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out taking back more", missing=True)


@dataclass(frozen=True)
class Sends:
    """What one team gives the other. assets are picks, cash and the like, which we don't check yet."""

    team: str
    players: tuple[str, ...]
    assets: tuple[Doubt, ...] = ()


def move_players(league: League, sends: Sequence[Sends]) -> League:
    """The league with every player's contract on his new team. Dead money stays where it is."""
    one, two = sends
    goes = dict.fromkeys(one.players, two.team) | dict.fromkeys(two.players, one.team)
    moved = [
        replace(s, team=goes[s.player]) if s.player in goes and s.status != "waived" else s for s in league.salaries
    ]
    return replace(league, salaries=tuple(moved))


def _sent(league: League, salary: Salary, amounts: dict) -> Amount:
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


def _got(league: League, salary: Salary) -> Amount:
    """What he counts for on his new team, which can be more than on his old one."""
    name, facts, ranges = league.players[salary.player].name, _facts(league, salary.player), []

    def add(rule: str, known: str, missing: str, fact: object, down: float = 0, up: float = 0) -> None:
        if fact is None or fact:
            what = missing if fact is None else known
            ranges.append(Range(Doubt(rule, what, missing=fact is None), down, up))

    if salary.cap_hit is None:
        ranges.append(Range(Doubt("M2", f"{name}'s salary", missing=True), up=inf))
    add(
        *("L12", f"{name} was just given a rookie extension, so he counts for more on his new team"),
        *(f"whether {name} was just given a rookie extension", facts.rookie_extension),
        *(salary.cap_hit or 0, inf),
    )
    add(
        *("T9", f"{name} gets a bonus if he's traded, which counts for his new team"),
        *(f"whether {name} gets a bonus if he's traded", facts.trade_bonus),
        up=inf,
    )
    unlikely, likely = salary.unlikely_bonus, facts.likely_bonus
    unknown = unlikely is None or likely is None
    add(
        *("M9", f"{name}'s bonuses are judged again on his new team"),
        *(f"{name}'s bonuses", None if unknown else unlikely + likely),
        down=(salary.cap_hit or 0) if likely is None else likely,
        up=inf if unlikely is None else unlikely,
    )
    return Amount(salary.player, salary.cap_hit or 0, tuple(ranges), salary.cap_hit is not None)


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
                *(key, rule, NO_LIMIT_KNOWN if limit is None else limit, e.locks_under, uses),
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


def _minimum_deal(league: League, salary: Salary, amounts: dict) -> Doubt | bool:
    """Rule T7: does he need no matching? A bonus of any kind, such as for being traded, means he does."""
    name, facts = league.players[salary.player].name, _facts(league, salary.player)
    if facts.minimum_deal is False or salary.cap_hit is None or salary.cap_hit > amounts["highest_minimum"]:
        return False
    if facts.minimum_deal is None:
        return Doubt("T7", f"whether {name} is on a minimum deal, which needs no matching", missing=True)
    if facts.trade_bonus is None:
        return Doubt("T9", f"whether {name} gets a bonus if he's traded", missing=True)
    if facts.trade_bonus:
        return Doubt("T9", f"{name} is on a minimum deal that needs no matching if he gives up his trade bonus")
    return True


def _side(league: League, before: dict, after: dict, sent: list[Salary], got: list[Salary], amounts: dict):
    counts = [s for s in sent if s.status != "two-way"]
    arrives = [s for s in got if s.status != "two-way"]
    free = {s.player: _minimum_deal(league, s, amounts) for s in arrives}
    comes = [s for s in arrives if free[s.player] is not True]
    into = tuple(_got(league, s) for s in comes)
    room_status = before["cap_room"]["status"]
    opens, closes = date.fromisoformat(amounts["combining_minimums_opens"]), dates.deadline(amounts)
    few = [s.player for s in counts if _facts(league, s.player).minimum_deal is not False]
    return matching.Side(
        figures=amounts,
        sent=tuple(_sent(league, s, amounts) for s in counts),
        got=into,
        free=tuple(_got(league, s) for s in arrives if free[s.player] is True),
        maybe_free=tuple((s.player, free[s.player]) for s in comes if free[s.player]),
        apron=_apron(after, tuple(_got(league, s) for s in arrives)),
        used_taxpayer=any(cause["rule"] == "S5" for cause in before["hard_cap"]["causes"]),
        maybe_taxpayer=USED_TAXPAYER if before["hard_cap"]["status"] == "unknown" else None,
        locked=before["hard_cap"]["line"],
        has=_has(league, before["team"]["id"], comes, into, amounts),
        rooms=_rooms(league, before, after, arrives, amounts),
        can_match=room_status != "room",
        maybe_room=ROOM_UNKNOWN if room_status == "unknown" else None,
        barred=_barred(league, counts),
        minimums=tuple(few),
        minimums_why=None if opens <= league.day <= closes else FEW_MINIMUMS,
    )


def _lock_check(before: dict, apron: Amount, amounts: dict) -> dict | None:
    """A team that is already locked can't end up over its line (rule M4)."""
    lock = before["hard_cap"]
    check = {"rule": "M4", "about": "hard cap", "line": lock["line"], "over_by": None, "at_least": False, "unclear": []}
    doubts = [r.doubt for r in apron.ranges]
    if lock["status"] == "unknown" and apron.high > amounts[FIRST]:
        unknown = Doubt("M4", "whether it is already locked under an apron", missing=True)
        return check | {"result": "unclear", "unclear": [unknown, *doubts]}
    if lock["status"] != "locked":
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
    check |= {"too_many": 0, "too_many_two_way": 0, "note": None, "unclear": []}
    if not dates.in_season(league.day, amounts):
        too_many, two_too_many = max(0, now + two_now - MOST_BEFORE_SEASON), 0
        grew = two_grew = now + two_now > was + two_was
    else:
        too_many, two_too_many = max(0, now - MOST_STANDARD), max(0, two_now - MOST_TWO_WAY)
        grew, two_grew = now > was, two_now > two_was
        if now < FEWEST_FOR_LONG:
            check["note"] = f"it has to get back to {FEWEST_FOR_LONG} players, within two weeks of dropping below that"
    if dates.after_season(league.day, amounts) and not too_many and now > MOST_STANDARD and grew:
        what = f"whether its season is over. Once it is, it can have {MOST_BEFORE_SEASON} players"
        return check | {"result": "unclear", "unclear": [Doubt("T15", what, missing=True)]}
    already_over = (too_many and not grew) or (two_too_many and not two_grew)
    if (too_many or two_too_many) and not already_over:
        stay, two_stay = (
            len({p["player"] for p in before[kind]} & {p["player"] for p in after[kind]})
            for kind in ("players", "two_way")
        )
        if not dates.in_season(league.day, amounts):  # one limit for both kinds, so either can be waived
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


def _listed(league: League, salaries: Sequence[Salary]) -> list[dict]:
    return [
        {
            "player": s.player,
            "name": league.players[s.player].name,
            "salary": s.cap_hit,
            "two_way": s.status == "two-way",
        }
        for s in by_pay(list(salaries), league)
    ]


def _plain(doubts: Sequence[Doubt]) -> list[dict]:
    kept = dict.fromkeys(doubts)
    return [{"rule": d.rule, "what": d.what, "missing_fact": d.missing, "link": d.link} for d in kept]


def _new_lock(before: dict, line: str | None) -> bool:
    order = list(LINE_NAMES)
    now = before["hard_cap"]["line"]
    return line is not None and (now is None or order.index(line) < order.index(now))


def _names(league: League, players: Sequence[str]) -> list[dict]:
    return [{"player": p, "name": league.players[p].name} for p in players]


def _used(league: League, piece: dict) -> dict:
    """What a piece uses of one of the team's exceptions. Unlikely bonuses count in the ones under rule T8."""
    e = league.exceptions[piece["exception"]]
    got = [league.contract(player) for player in piece["gets"]]
    used = sum((s.cap_hit or 0) + (s.unlikely_bonus or 0) * (piece["rule"] == "T8") for s in got)
    about = {"key": piece["exception"], "exception": e.kind, "detail": e.detail or None, "had": e.amount}
    return about | {"uses": used, "left": max(0, e.amount - used)}


def _way(league: League, before: dict, after: dict, way: dict) -> dict:
    """A way with names, what it uses of each exception, and the trade exceptions it leaves."""
    pieces = [
        piece
        | {
            "sends": _names(league, piece["sends"]),
            "gets": _names(league, piece["gets"]),
            "exception": _used(league, piece) if piece["exception"] is not None else None,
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
        "new_lock": _new_lock(before, way["locks_under"]),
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


def _team(league: League, after_league: League, ours: Sends, theirs: Sends, amounts: dict, all_ways: bool) -> dict:
    team = league.teams[ours.team]
    before, after = cap_sheet(league, team), cap_sheet(after_league, team)
    sent, got = ([league.contract(p) for p in side.players] for side in (ours, theirs))
    side = _side(league, before, after, sent, got, amounts)
    match = {"about": "salary matching", **matching.check(side, all_ways)}
    match = _way(
        league, before, after, match | {"other_ways": [_way(league, before, after, w) for w in match["other_ways"]]}
    )
    match["combine_wait"] = _combine_wait(league, side, sent) if match["result"] == "broken" else None
    checks = [match, *filter(None, [_lock_check(before, side.apron, amounts)])]
    checks.append(roster := _roster_check(league, before, after, amounts))
    unclear = [doubt for check in checks for doubt in check["unclear"]]
    unclear += dates.player_doubts(league, sent, theirs.team, amounts)
    unclear += dates.after_season_doubts(league, ours.team, sent, amounts)
    match["depends_on"] = _plain(match["depends_on"])
    checks = [check | {"unclear": _plain(check["unclear"])} for check in checks]
    checks += dates.player_checks(league, sent, theirs.team, amounts)
    line = match["locks_under"]
    lock = {
        "line": line,
        "rule": match["lock_rule"],
        "new": _new_lock(before, line),
        "may_be_avoided_by": match["lock_may_be_avoided_by"] if _new_lock(before, line) else [],
    }
    return {
        "team": {"id": team.id, "name": team.full_name},
        "sends": _listed(league, sent),
        "gets": _listed(league, got),
        "checks": checks,
        "conditions": dates.conditions(league, sent, theirs.team) + _waive_first(league, team.id, roster),
        "broken": any(check["result"] == "broken" for check in checks),
        "unclear": _plain(unclear),
        "fix": _fix(checks),
        "locks": lock if line else None,
        "after": {
            "players": len(after["players"]),
            "two_way": len(after["two_way"]),
            "team_salary": after["team_salary"],
            "apron_salary": after["apron_salary"],
            "lines": after["lines"],
        },
    }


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
        names = " and ".join(p["name"] for p in team["gets"])
        if lock := team["locks"]:
            cap = HardCap(id_, league.season, lock["line"], lock["rule"], f"Traded for {names}", league.day)
            caps.append(cap)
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
    return replace(league, hard_caps=(*league.hard_caps, *caps), exceptions=(*changed.values(), *new))


def trade(league: League, sends: Sequence[Sends], all_ways: bool = False) -> tuple[dict, League]:
    """The answer, and the league after the trade. If the trade isn't legal, the league stays as it was.

    all_ways adds the other legal ways to match the salaries, besides the one that limits the team least.
    """
    one, two = sorted(sends, key=lambda side: side.team)
    amounts = figures(league.season)
    move = {"kind": "trade", "day": league.day.isoformat(), "verdict": "can't tell", "teams": [], "unclear": []}
    move |= {"not_counted_yet": [], "checks": [], "conditions": [], "first_day": None, "closes_at": None}
    if not amounts:
        no_lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": _plain([no_lines])}, league
    after = move_players(league, (one, two))
    teams = [_team(league, after, ours, theirs, amounts, all_ways) for ours, theirs in ((one, two), (two, one))]
    unclear = [*_date_doubts(league.day), *one.assets, *two.assets]
    if not all(side.players or side.assets for side in (one, two)):
        unclear.append(SEND_SOMETHING)
    move |= {"teams": teams, "unclear": _plain(unclear), "not_counted_yet": [DISPUTED_PAY]}
    if any(t["checks"][0]["result"] == "unclear" for t in teams):
        move["not_counted_yet"] = [DISPUTED_PAY, NEW_EXCEPTIONS]
    sent = [league.contract(player) for side in (one, two) for player in side.players]
    move["checks"] = dates.league_checks(league.day, amounts)
    move["conditions"] = [part for team in teams for part in team.pop("conditions")]
    move["closes_at"] = dates.closes_at(league.day, amounts)
    if move["checks"] or any(t["broken"] for t in teams):
        first = dates.first_day(league, _date_checks(move), sent, amounts)
        if first and first["day"]:
            then, _ = trade(replace(league, day=date.fromisoformat(first["day"])), sends)
            first |= {
                "verdict": then["verdict"],
                "conditions": then["conditions"],
            }  # the roster limit can differ by then
            if then["first_day"]:  # another wait only shows up by then, such as when an exception has run out
                first = then["first_day"]
        return move | {"verdict": "not legal", "first_day": first}, league
    if not unclear and not any(t["unclear"] for t in teams):
        move["verdict"] = "legal"
    return move, _settled(after, teams)


def _date_checks(move: dict) -> list[dict]:
    """The broken checks that another day could pass, or that no day would."""
    checks = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return [c for c in checks if "first_day" in c] + [c["combine_wait"] for c in checks if c.get("combine_wait")]


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    rules = {part["rule"] for key in ("unclear", "checks", "conditions") for part in move[key]}
    rules |= {"T10"} if move["closes_at"] else set()
    if first := move["first_day"]:
        rules |= {first["rule"], *(part["rule"] for part in first["conditions"])}
    for team in move["teams"]:
        rules |= {doubt["rule"] for doubt in team["unclear"]}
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
    return rules - {None}
