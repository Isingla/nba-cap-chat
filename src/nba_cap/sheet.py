"""Work out one team's cap sheet."""

from . import draft_rights
from .data import League, Salary, Team
from .facts import figures, last_day
from .judge import MINIMUM
from .picks import PARTS, picks
from .room import HOLD_PERCENTS, cap_room, empty_spots, exceptions, holds
from .tax import tax_bill

# Each line, the total it is compared with, and the rule that says so.
LINES = {
    "cap": ("team_salary", "M2"),
    "tax": ("tax_salary", "M8"),
    "first_apron": ("apron_salary", "M3"),
    "second_apron": ("apron_salary", "M3"),
}
LINE_NAMES = {"cap": "salary cap", "tax": "luxury tax", "first_apron": "first apron", "second_apron": "second apron"}
FACT_NAMES = {
    "cap_hit": "salary",
    "unlikely_bonus": "unlikely bonuses",
    "min_top_up": "minimum top-up",
    "hold": "hold",
    "offer": "offer",
}

# What goes into each total. Rule M3 lists more changes for the aprons, and M8 for the tax. See NOT_COUNTED_YET.
# Holds and empty spots are only in team salary. The tax ignores them, and the aprons count open offers instead.
TOTALS = {
    "team_salary": ("cap_hit",),
    "tax_salary": ("cap_hit", "min_top_up"),
    "apron_salary": ("cap_hit", "min_top_up", "unlikely_bonus"),
}
HOLDS_UNKNOWN = {
    "rule": "M5",
    "what": "holds for the team's own unsigned players and open offers to them, because we don't know if it has any",
    "changes": ["team_salary", "apron_salary"],
}
DISPUTED_PAY = {
    "rule": "M3",
    "what": "disputed pay, and open offers to unsigned draft picks",
    "changes": ["apron_salary"],
}
NOT_COUNTED_YET = [
    {
        "rule": "M8",
        "what": "bonuses earned or missed by the end of the season, suspensions, and late trade bonuses",
        "changes": ["tax_salary"],
    },
    DISPUTED_PAY,
]


def by_pay(salaries: list[Salary], league: League) -> list[Salary]:
    """Highest first, missing amounts last."""
    return sorted(salaries, key=lambda s: (s.cap_hit is None, -(s.cap_hit or 0), league.players[s.player].name))


def _person(salary: Salary, league: League) -> dict:
    return {"player": salary.player, "name": league.players[salary.player].name}


def being_checked(salary: Salary) -> dict | None:
    """Where an amount comes from that isn't confirmed. at_least is for the minimum, when nobody has reported one."""
    return {"source": salary.checking, "at_least": salary.checking == MINIMUM} if salary.checking else None


def _contract(salary: Salary, league: League) -> dict:
    terms = {"option": salary.option or None, "guaranteed": salary.guaranteed or None}
    return _person(salary, league) | {"cap_hit": salary.cap_hit, "being_checked": being_checked(salary)} | terms


def _later(salary: Salary, league: League) -> dict:
    """Some deals are set as a share of a cap that isn't out yet, so they have no dollars."""
    return _contract(salary, league) | {"share_of_cap": list(salary.share_of_cap) or None}


def _dead(salary: Salary, league: League) -> dict:
    return _person(salary, league) | {"cap_hit": salary.cap_hit, "being_checked": being_checked(salary)}


def _extras(salary: Salary) -> dict:
    """What counts this season on top of the salary."""
    return {"unlikely_bonus": salary.unlikely_bonus, "min_top_up": salary.min_top_up}


def _total(salaries: list[Salary], facts: tuple[str, ...], league: League) -> dict:
    """Add up the facts. If one is missing there is no total, only the part we know."""
    known = sum(getattr(s, fact) or 0 for s in salaries for fact in facts)
    missing = [_person(s, league) | {"fact": fact} for s in salaries for fact in facts if getattr(s, fact) is None]
    return {"amount": None if missing else known, "at_least": known, "missing": missing}


def _plus(total: dict, amount: int, missing: list[dict]) -> dict:
    known, missing = total["at_least"] + amount, total["missing"] + missing
    return {"amount": None if missing else known, "at_least": known, "missing": missing}


def _with_holds(totals: dict, held: dict, spots: dict) -> dict:
    def missing(fact: str, key: str) -> list[dict]:
        rows = [h for h in held["list"] if h[key] is None and (key == "amount" or h["rule"] == "M5")]
        return [{"player": h["player"], "name": h["name"], "fact": fact} for h in rows]

    amounts = sum(h["amount"] or 0 for h in held["list"])
    offers = sum(h["offer"] or 0 for h in held["list"])
    return totals | {
        "team_salary": _plus(totals["team_salary"], amounts + spots["amount"], missing("hold", "amount")),
        "apron_salary": _plus(totals["apron_salary"], offers, missing("offer", "offer")),
    }


def _line(line: str, amount: int, total: dict) -> dict:
    """room is what's left under the line, and below zero when the team is over it."""
    room = amount - total["at_least"]
    if room < 0:
        side = "over"
    elif total["missing"]:
        side = "unknown"
    else:
        side = "at" if room == 0 else "under"
    return {
        "line": line,
        "name": LINE_NAMES[line],
        "amount": amount,
        "compared_with": LINES[line][0],
        "room": None if total["missing"] else room,
        "room_at_most": room,
        "side": side,
        "rules": ["M1", LINES[line][1]],
    }


def _hard_cap(league: League, team: Team) -> dict:
    """An apron the team can't go over for the rest of the season. If it has two, the lower one holds it."""
    ours = [h for h in league.hard_caps if h.team == team.id and h.season == league.season]
    rows = [h for h in ours if not h.by_promise]
    causes = [
        {"line": h.line, "cause": h.cause, "date": h.day.isoformat() if h.day else None, "rule": h.rule}
        for h in rows
        if h.line
    ]
    status = "locked" if causes else "not locked" if rows else "unknown"
    line = min((cause["line"] for cause in causes), key=list(LINES).index, default=None)
    by_promise = not causes and len(rows) < len(ours)  # a lock we're sure of is never looser than this one
    until = last_day(league.season).isoformat() if causes or by_promise else None
    return {"status": status, "line": line, "until": until, "causes": causes, "rule": "M4", "by_promise": by_promise}


def _warnings(season: str, lines: list[dict], hard_cap: dict) -> list[str]:
    if not lines:
        return [f"We don't have the cap, tax and apron lines for {season}, so there is no distance to them."]
    if any(line["line"] == hard_cap["line"] and line["side"] == "over" for line in lines):
        name = LINE_NAMES[hard_cap["line"]]
        return [
            f"These numbers put the team over the {name}, the line it can't go over. Something in the data is wrong."
        ]
    return []


def cap_sheet(league: League, team: Team) -> dict:
    season = league.season
    ours = by_pay([s for s in league.salaries if s.team == team.id], league)
    now = [s for s in ours if s.season == season]
    players = [s for s in now if s.status == "active"]
    dead = [s for s in now if s.status == "waived"]
    totals = {name: _total(players + dead, facts, league) for name, facts in TOTALS.items()}
    amounts = figures(season)
    held = holds(league, team.id, amounts)
    spots = empty_spots(league.day, len(players) + len(held["list"]), amounts)
    totals = _with_holds(totals, held, spots)
    lines = [_line(line, amounts[line], totals[LINES[line][0]]) for line in LINES] if amounts else []
    hard_cap = _hard_cap(league, team)
    room = cap_room(league, team.id, amounts, totals["team_salary"])
    over = {line["line"] for line in lines if line["side"] == "over"}
    return {
        "team": {"id": team.id, "name": team.full_name},
        "season": season,
        "players": [_contract(s, league) | _extras(s) for s in players],
        "dead_money": [_dead(s, league) | _extras(s) for s in dead],
        "dead_money_total": _total(dead, ("cap_hit",), league),
        "two_way": [_person(s, league) for s in now if s.status == "two-way"],
        **totals,
        "being_checked": [_person(s, league) | checked for s in players + dead if (checked := being_checked(s))],
        "holds": held,
        "empty_spots": spots,
        "lines": lines,
        "cap_room": room,
        "exceptions": exceptions(league, team.id, over, room, amounts),
        "tax_bill": tax_bill(league, team.id, amounts, totals["tax_salary"]),
        "picks": picks(league, team.id),
        "draft_rights": (rights := draft_rights.listed(league, team.id)),
        "hard_cap": hard_cap,
        "later_seasons": [
            {
                "season": later,
                "players": [_later(s, league) for s in ours if s.season == later and s.status == "active"],
                "dead_money": [_dead(s, league) for s in ours if s.season == later and s.status == "waived"],
            }
            for later in sorted({s.season for s in ours if s.season > season and s.status != "two-way"})
        ],
        "not_counted_yet": [HOLDS_UNKNOWN] * (held["status"] == "unknown")
        + draft_rights.not_counted(league, [one["player"] for one in rights])
        + NOT_COUNTED_YET,
        "warnings": _warnings(season, lines, hard_cap),
    }


def rules_used(sheet: dict) -> set[str]:
    rules = {rule for _, rule in LINES.values()} | {sheet["hard_cap"]["rule"]}
    rules |= {rule for line in sheet["lines"] for rule in line["rules"]}
    rules |= {sheet["cap_room"]["rule"]} | {e["rule"] for e in sheet["exceptions"]["list"]}
    listed = [pick for part in PARTS for pick in sheet["picks"][part]]
    rules |= {"P5"} if listed or sheet["draft_rights"] else set()
    rules |= {"P3"} if any(pick["frozen"] for pick in listed) else set()
    rules |= {"S12"} if sheet["exceptions"]["shrunk"] else set()
    rules |= {"S9"} if any(hold["kind"] in HOLD_PERCENTS for hold in sheet["holds"]["list"]) else set()  # his maximum
    rules |= {hold["rule"] for hold in sheet["holds"]["list"]} | ({"M6"} if sheet["empty_spots"]["count"] else set())
    return rules | {cause["rule"] for cause in sheet["hard_cap"]["causes"]}
