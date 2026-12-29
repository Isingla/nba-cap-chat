"""Work out one team's cap sheet."""

from .data import League, Salary, Team
from .facts import figures, last_day

# Each line, the total it is compared with, and the rule that says so.
LINES = {
    "cap": ("team_salary", "M2"),
    "tax": ("tax_salary", "M8"),
    "first_apron": ("apron_salary", "M3"),
    "second_apron": ("apron_salary", "M3"),
}
LINE_NAMES = {"cap": "salary cap", "tax": "luxury tax", "first_apron": "first apron", "second_apron": "second apron"}

# What goes into each total. Rule M3 lists more changes for the aprons, and M8 for the tax. See NOT_COUNTED_YET.
TOTALS = {
    "team_salary": ("cap_hit",),
    "tax_salary": ("cap_hit", "min_top_up"),
    "apron_salary": ("cap_hit", "min_top_up", "unlikely_bonus"),
}
NOT_COUNTED_YET = [
    {"rule": "M5", "what": "holds for the team's own unsigned free agents"},
    {"rule": "M6", "what": "holds for unsigned first-round picks, and charges for empty roster spots"},
    {"rule": "M7", "what": "unused exceptions, which can use up cap room"},
    {"rule": "M8", "what": "bonuses that end up earned or missed by the end of the season, which change the tax total"},
    {"rule": "M3", "what": "disputed pay and open offers, which count toward the aprons"},
]


def by_pay(salaries: list[Salary], league: League) -> list[Salary]:
    """Highest first, missing amounts last."""
    return sorted(salaries, key=lambda s: (s.cap_hit is None, -(s.cap_hit or 0), league.players[s.player].name))


def _person(salary: Salary, league: League) -> dict:
    return {"player": salary.player, "name": league.players[salary.player].name}


def _contract(salary: Salary, league: League) -> dict:
    terms = {"option": salary.option or None, "guaranteed": salary.guaranteed or None}
    return _person(salary, league) | {"cap_hit": salary.cap_hit} | terms


def _total(salaries: list[Salary], facts: tuple[str, ...], league: League) -> dict:
    """Add up the facts. If one is missing there is no total, only the part we know."""
    known = sum(getattr(s, fact) or 0 for s in salaries for fact in facts)
    missing = [_person(s, league) | {"fact": fact} for s in salaries for fact in facts if getattr(s, fact) is None]
    return {"amount": None if missing else known, "at_least": known, "missing": missing}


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
    rows = [h for h in league.hard_caps if h.team == team.id and h.season == league.season]
    causes = [
        {"line": h.line, "cause": h.cause, "date": h.day.isoformat() if h.day else None, "rule": h.rule}
        for h in rows
        if h.line
    ]
    status = "locked" if causes else "not locked" if rows else "unknown"
    line = min((cause["line"] for cause in causes), key=list(LINES).index, default=None)
    until = last_day(league.season).isoformat() if causes else None
    return {"status": status, "line": line, "until": until, "causes": causes, "rule": "M4"}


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
    lines = [_line(line, amounts[line], totals[LINES[line][0]]) for line in LINES] if amounts else []
    hard_cap = _hard_cap(league, team)
    return {
        "team": {"id": team.id, "name": team.full_name},
        "season": season,
        "players": [
            _contract(s, league) | {"unlikely_bonus": s.unlikely_bonus, "min_top_up": s.min_top_up} for s in players
        ],
        "dead_money": [_person(s, league) | {"cap_hit": s.cap_hit} for s in dead],
        "dead_money_total": _total(dead, ("cap_hit",), league),
        "two_way": [_person(s, league) for s in now if s.status == "two-way"],
        **totals,
        "lines": lines,
        "hard_cap": hard_cap,
        "later_seasons": [
            {
                "season": later,
                "players": [_contract(s, league) for s in ours if s.season == later and s.status == "active"],
                "dead_money": [
                    _person(s, league) | {"cap_hit": s.cap_hit}
                    for s in ours
                    if s.season == later and s.status == "waived"
                ],
            }
            for later in sorted({s.season for s in ours if s.season > season and s.status != "two-way"})
        ],
        "not_counted_yet": NOT_COUNTED_YET,
        "warnings": _warnings(season, lines, hard_cap),
    }


def rules_used(sheet: dict) -> set[str]:
    rules = {"M2", "M3", "M8", sheet["hard_cap"]["rule"]}
    rules |= {rule for line in sheet["lines"] for rule in line["rules"]}
    return rules | {cause["rule"] for cause in sheet["hard_cap"]["causes"]}
