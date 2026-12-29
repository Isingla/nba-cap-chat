"""Work out a team's exceptions, its holds and its real cap room. Rules M5, M6 and M7."""

from datetime import date

from .assets import EXCEPTION_KINDS, EXCEPTION_STATUSES, CapException, Hold
from .data import League
from .facts import FIRST, SECOND

FULL_ROSTER = 12  # rule M6: with fewer players than this before the season, each empty spot counts

# Rule M5: percent of his last pay, first if that was at least last season's average, then if it was less.
HOLD_PERCENTS = {"full bird": (150, 190), "rookie deal": (250, 300), "early bird": (130, 130), "non-bird": (120, 120)}
PICK_PERCENT = 120  # rule M6, of his rookie scale pay


def _percent(amount: int, percent: int) -> int:
    return (amount * percent + 50) // 100


def _maximum(pay: int, years: int, figures: dict) -> int:
    """Rule S9: set by his years in the league, or 105% of his last pay if that's more."""
    level = max(int(start) for start in figures["maximum_by_years"] if int(start) <= years)
    return max(figures["maximum_by_years"][str(level)], _percent(pay, 105))


def _own_hold(hold: Hold, figures: dict) -> int | None:
    """What he is held at before any offer to him is looked at. None if a fact is missing."""
    minimums = figures["minimum_by_years"]
    if hold.kind == "two-way":
        return minimums[1]
    if hold.kind == "first-round pick":
        return None if hold.pay is None else _percent(hold.pay, PICK_PERCENT)
    if hold.years is None:
        return None
    minimum = minimums[min(hold.years, 2)]
    if hold.kind == "minimum":
        return minimum
    if hold.pay is None:
        return None
    high, low = HOLD_PERCENTS[hold.kind]
    amount = _percent(hold.pay, high if hold.pay >= figures["average_salary_last_season"] else low)
    amount = max(min(amount, _maximum(hold.pay, hold.years, figures)), minimum)
    return amount if hold.declined_option is None else min(amount, hold.declined_option)


def held_at(hold: Hold, figures: dict | None) -> int | None:
    amount = _own_hold(hold, figures) if figures else None
    if hold.kind == "first-round pick" or amount is None:
        return amount
    return None if hold.offer is None else max(amount, hold.offer)


def holds(league: League, team: str, figures: dict | None) -> dict:
    rows = [h for h in league.holds if h.team == team]
    return {
        "status": "known" if rows else "unknown",
        "list": [
            {
                "player": h.player,
                "name": league.players[h.player].name,
                "kind": h.kind,
                "amount": held_at(h, figures),
                "offer": h.offer,
                "rule": "M6" if h.kind == "first-round pick" else "M5",
            }
            for h in rows
            if h.kind
        ],
    }


def empty_spots(as_of: date, players: int, figures: dict | None) -> dict:
    """Charges for a short roster, from July 1 to the day before the season starts."""
    before = figures and as_of < date.fromisoformat(figures["regular_season_starts"])
    count = max(0, FULL_ROSTER - players) if before else 0
    return {"count": count, "amount": count * figures["minimum_by_years"][0] if count else 0, "rule": "M6"}


def _blocked_by(exception: CapException, over: set[str]) -> str | None:
    """Using it would lock the team under a line it's already over."""
    return exception.locks_under if exception.locks_under in over else None


def exceptions(league: League, team: str, over: set[str], room: dict) -> dict:
    """over is the aprons the team is certainly over."""
    rows = [e for e in league.exceptions if e.team == team]
    current = [e for e in rows if e.expires is None or e.expires >= league.as_of]
    kinds = list(EXCEPTION_KINDS)
    current.sort(key=lambda e: (EXCEPTION_STATUSES.index(e.status), kinds.index(e.kind), -(e.amount or 0)))
    return {
        "status": "known" if rows else "unknown",
        "list": [
            {
                "exception": e.kind,
                "status": e.status,
                "amount": e.amount,
                "expires": e.expires.isoformat() if e.expires else None,
                "locks_under": e.locks_under,
                "blocked_by": _blocked_by(e, over & {FIRST, SECOND}) if e.status == "available" else None,
                "lost": room["status"] == "room" and e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room,
                "detail": e.detail or None,
                "unclear": e.unclear or None,
                "rule": EXCEPTION_KINDS[e.kind].rule,
            }
            for e in current
        ],
    }


def shrinking(league: League, team: str, figures: dict | None) -> bool:
    """After the trade deadline, rule S12 has cut what is left of some exceptions. We can't work that out yet."""
    late = figures and league.as_of > date.fromisoformat(figures["trade_deadline"])
    return bool(late) and any(EXCEPTION_KINDS[e.kind].shrinks for e in _using_room(league, team))


def _using_room(league: League, team: str) -> list[CapException]:
    return [
        e
        for e in league.exceptions
        if e.team == team
        and e.status == "available"
        and EXCEPTION_KINDS[e.kind].uses_room
        and e.expires >= league.as_of
    ]


def cap_room(league: League, team: str, figures: dict | None, salary: dict) -> dict:
    """Rule M7. salary is the team salary total, holds included and exceptions left out.

    Unused exceptions fill a gap that is smaller than they are, so there is no room. If the gap is as big as all of them
    or bigger, the team has lost them and the room is real. With something missing, there is only an answer if every
    possible value gives the same one.
    """
    counting = _using_room(league, team)
    known = sum(e.amount or 0 for e in counting)
    missing = []
    if not figures:
        missing.append("cap figures")
    if salary["missing"]:
        missing.append("salaries or holds")
    holds_known = any(h.team == team for h in league.holds)
    if not holds_known:
        missing.append("holds")
    if not any(e.team == team for e in league.exceptions):
        missing.append("exceptions")
    if any(e.amount is None for e in counting):
        missing.append("exception amounts")
    late = shrinking(league, team, figures)
    if late:
        missing.append("how much the exceptions have shrunk")
    gap = figures["cap"] - salary["at_least"] if figures else None  # what's missing can only make it smaller
    result = {"status": "unknown", "amount": None, "under_cap_by": None, "exceptions_count": None, "if_given_up": None}
    if figures and not salary["missing"]:
        result["under_cap_by"] = max(gap, 0)
    if figures and (gap <= 0 or (known > gap and not late)):
        result |= {"status": "no room", "amount": 0}
    elif not missing:
        result |= {"status": "room", "amount": gap}
    if result["status"] != "unknown":
        missing = []
    sure = any(e.team == team for e in league.exceptions) and not late and all(e.amount is not None for e in counting)
    if sure:
        result["exceptions_count"] = known
    if result["status"] == "no room" and gap > 0 and sure and not salary["missing"] and holds_known:
        result["if_given_up"] = gap
    return result | {"missing": missing, "rule": "M7"}
