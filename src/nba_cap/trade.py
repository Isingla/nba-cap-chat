"""Check a trade between two teams, and work out where it leaves them. matching.py does the salary part."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import inf

from . import matching
from .assets import TradeFacts
from .data import HardCap, League, Salary
from .facts import FIRST, figures
from .matching import Amount, Doubt, Range, Saved
from .sheet import DISPUTED_PAY, FACT_NAMES, LINE_NAMES, by_pay, cap_sheet

# Rule T15.
MOST_STANDARD, FEWEST_FOR_LONG, FEWEST, MOST_TWO_WAY, MOST_BEFORE_SEASON = 15, 14, 12, 3, 21
EXCEPTION_RULES = {
    "trade": "T3",
    "full mid-level": "T8",
    "room mid-level": "T8",
    "bi-annual": "T8",
    "disabled player": "L15",
}
NEW_EXCEPTIONS = {"rule": "T3", "what": "trade exceptions this trade would make or use up", "changes": []}
SEND_SOMETHING = Doubt("X12", "each team has to send something. Only one cap site says so, so it isn't confirmed")
USED_TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out taking back more", missing=True)


@dataclass(frozen=True)
class Sends:
    """What one team gives the other. assets are picks, cash and the like, which we don't check yet."""

    team: str
    players: tuple[str, ...]
    assets: tuple[Doubt, ...] = ()


def _day(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _facts(league: League, player: str) -> TradeFacts:
    return league.trade_facts.get(player, TradeFacts())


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
    elif league.as_of < date.fromisoformat(amounts["full_pay_counts_from"]) and not salary.guaranteed.startswith("yes"):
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


def _saved(sheet: dict) -> tuple[Saved, ...]:
    if sheet["exceptions"]["status"] == "unknown":
        return Saved("T3", inf, None), Saved("T8", inf, None)
    return tuple(
        Saved(
            EXCEPTION_RULES[e["exception"]],
            inf if e["unclear"] or e["amount"] is None else e["amount"],
            e["locks_under"],
        )
        for e in sheet["exceptions"]["list"]
        if e["status"] in ("available", "asked for") and e["exception"] in EXCEPTION_RULES
    )


def _combining(league: League, sent: Sequence[Salary], got: int, amounts: dict) -> tuple[Doubt, ...]:
    """Why these players may not be added together, which rules T1 and T4 need if there are two or more."""
    if len(sent) < 2:
        return ()
    doubts = []
    for salary in sent:
        name, facts = league.players[salary.player].name, _facts(league, salary.player)
        if "combine_from" in facts.unknown:
            doubts.append(Doubt("T13", f"whether {name} joined too recently to be combined with others", missing=True))
        elif facts.combine_from and facts.combine_from > league.as_of:
            doubts.append(Doubt("T13", f"{name} can't be combined with others until {_day(facts.combine_from)}"))
    opens, closes = (date.fromisoformat(amounts[day]) for day in ("combining_minimums_opens", "trade_deadline"))
    minimums = sum(_facts(league, s.player).minimum_deal is not False for s in sent)
    if not opens <= league.as_of <= closes and len(sent) >= 3 and got < len(sent) and minimums > 1:
        doubts.append(Doubt("L3", "only one player on a minimum deal can be combined at this time of year"))
    return tuple(doubts)


def _side(league: League, before: dict, after: dict, sent: list[Salary], got: list[Salary], amounts: dict):
    counts = [s for s in sent if s.status != "two-way"]
    comes = [s for s in got if s.status != "two-way"]
    into = tuple(_got(league, s) for s in comes)
    paid = [*before["players"], *before["dead_money"]]
    return matching.Side(
        figures=amounts,
        sent=tuple(_sent(league, s, amounts) for s in counts),
        got=into,
        apron=_apron(after, into),
        used_taxpayer=any(cause["rule"] == "S5" for cause in before["hard_cap"]["causes"]),
        maybe_taxpayer=USED_TAXPAYER if before["hard_cap"]["status"] == "unknown" else None,
        maybe_minimum=frozenset(
            s.player
            for s in comes
            if _facts(league, s.player).minimum_deal is not False and (s.cap_hit or 0) <= amounts["highest_minimum"]
        ),
        saved=_saved(before),
        cap_room=amounts["cap"] - sum(p["cap_hit"] or 0 for p in paid) + sum(s.cap_hit or 0 for s in counts),
        combining=_combining(league, counts, len(comes), amounts),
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
    """Rule T15. Before the season only the most players matters."""
    was, now = (len(sheet["players"]) for sheet in (before, after))
    two_was, two_now = (len(sheet["two_way"]) for sheet in (before, after))
    check = {"rule": "T15", "about": "roster", "result": "pass", "players": now, "two_way": two_now}
    check |= {"too_many": 0, "too_many_two_way": 0, "note": None, "unclear": []}
    if league.as_of < date.fromisoformat(amounts["regular_season_starts"]):
        too_many, two_too_many = max(0, now + two_now - MOST_BEFORE_SEASON), 0
        grew = two_grew = now + two_now > was + two_was
    else:
        too_many, two_too_many = max(0, now - MOST_STANDARD), max(0, two_now - MOST_TWO_WAY)
        grew, two_grew = now > was, two_now > two_was
        if now < FEWEST_FOR_LONG:
            check["note"] = f"it has to get back to {FEWEST_FOR_LONG} players, within two weeks of dropping below that"
    if (too_many and grew) or (two_too_many and two_grew):
        return check | {"result": "broken", "too_many": too_many, "too_many_two_way": two_too_many}
    if too_many or two_too_many:
        what = "it already has more players than the limit, which is only allowed in special cases"
        return check | {"result": "unclear", "unclear": [Doubt("T15", what)]}
    if check["note"] and now < FEWEST and now < was:
        what = f"it would have {now} players, and it has to be back to {FEWEST} by the end of the day"
        return check | {"result": "unclear", "note": None, "unclear": [Doubt("T15", what)]}
    return check


def _player_doubts(league: League, sent: Sequence[Salary], to: str) -> list[Doubt]:
    """Rules about who can be traded. None of them is checked yet, so one that might apply leaves the answer open."""
    doubts = []
    for salary in sent:
        name, facts = league.players[salary.player].name, _facts(league, salary.player)
        if "tradeable_from" in facts.unknown:
            doubts.append(Doubt("T11", f"whether {name} still has to wait before he can be traded", missing=True))
        elif facts.tradeable_from and facts.tradeable_from > league.as_of:
            doubts.append(Doubt(facts.wait_rule, f"{name} has to wait until {_day(facts.tradeable_from)} to be traded"))
        if facts.can_veto is not False:
            what = f"{name} can block a trade" if facts.can_veto else f"whether {name} can block a trade"
            doubts.append(Doubt("T14", what, missing=facts.can_veto is None))
        if "traded_away_by" in facts.unknown:
            what = f"whether the {league.teams[to].name} already traded {name} away this season"
            doubts.append(Doubt("L13", what, missing=True))
        elif to in facts.traded_away_by:
            what = f"the {league.teams[to].name} traded {name} away this season and may not be able to get him back"
            doubts.append(Doubt("L13", what))
    return doubts


def _date_doubts(day: date, amounts: dict) -> list[Doubt]:
    if day > date.fromisoformat(amounts["trade_deadline"]):
        return [Doubt("T10", "the trade deadline has passed, and we don't check trades after it yet")]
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


def _team(league: League, after_league: League, ours: Sends, theirs: Sends, amounts: dict) -> dict:
    team = league.teams[ours.team]
    before, after = cap_sheet(league, team), cap_sheet(after_league, team)
    sent, got = ([league.contract(p) for p in side.players] for side in (ours, theirs))
    side = _side(league, before, after, sent, got, amounts)
    match = {"about": "salary matching", **matching.check(side)}
    checks = [match, *filter(None, [_lock_check(before, side.apron, amounts)])]
    checks.append(_roster_check(league, before, after, amounts))
    unclear = [doubt for check in checks for doubt in check["unclear"]] + _player_doubts(league, sent, theirs.team)
    checks = [check | {"unclear": _plain(check["unclear"])} for check in checks]
    line = match["locks_under"]
    lock = {
        "line": line,
        "rule": match["way"][0] if line else None,
        "new": _new_lock(before, line),
        "may_be_avoided_by": match["lock_may_be_avoided_by"] if _new_lock(before, line) else [],
    }
    return {
        "team": {"id": team.id, "name": team.full_name},
        "sends": _listed(league, sent),
        "gets": _listed(league, got),
        "checks": checks,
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
    broken = [check for check in checks if check["result"] == "broken" and check["about"] != "roster"]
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


def _locked(league: League, teams: list[dict]) -> League:
    """The trade's own hard caps, so the next move starts from them."""
    caps = [
        HardCap(
            team=t["team"]["id"],
            season=league.season,
            line=t["locks"]["line"],
            rule=t["locks"]["rule"],
            cause=f"Traded for {' and '.join(p['name'] for p in t['gets'])}",
            day=league.as_of,
        )
        for t in teams
        if t["locks"]
    ]
    return replace(league, hard_caps=(*league.hard_caps, *caps))


def trade(league: League, sends: Sequence[Sends]) -> tuple[dict, League]:
    """The answer, and the league after the trade. If the trade isn't legal, the league stays as it was."""
    one, two = sorted(sends, key=lambda side: side.team)
    amounts = figures(league.season)
    move = {"kind": "trade", "day": league.as_of.isoformat(), "verdict": "can't tell", "teams": [], "unclear": []}
    move["not_counted_yet"] = []
    if not amounts:
        no_lines = Doubt("M1", f"the cap, tax and apron lines for {league.season}", missing=True)
        return move | {"unclear": _plain([no_lines])}, league
    after = move_players(league, (one, two))
    teams = [_team(league, after, ours, theirs, amounts) for ours, theirs in ((one, two), (two, one))]
    unclear = [*_date_doubts(league.as_of, amounts), *one.assets, *two.assets]
    if not all(side.players or side.assets for side in (one, two)):
        unclear.append(SEND_SOMETHING)
    move |= {"teams": teams, "unclear": _plain(unclear), "not_counted_yet": [DISPUTED_PAY, NEW_EXCEPTIONS]}
    if any(t["broken"] for t in teams):
        return move | {"verdict": "not legal"}, league
    if not unclear and not any(t["unclear"] for t in teams):
        move["verdict"] = "legal"
    return move, _locked(after, teams)


def rules_in(move: dict) -> set[str]:
    """Every rule the answer rests on."""
    rules = {doubt["rule"] for doubt in move["unclear"]}
    for team in move["teams"]:
        rules |= {doubt["rule"] for doubt in team["unclear"]}
        for check in team["checks"]:
            if check["about"] != "salary matching":
                rules.add(check["rule"])
                continue
            tried = check["tried"]
            rules |= {*check["way"], *(way["rule"] for way in tried), *(way["barred_by"] for way in tried)}
            rules |= {"M4"} if check["locks_under"] else set()
            rules |= {*check["lock_may_be_avoided_by"], *check["smaller_change_by"]}
    return rules - {None}
