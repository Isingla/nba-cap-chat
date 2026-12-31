"""Work out a team's exceptions, its holds and its real cap room. Rules M5, M6 and M7."""

import math
from datetime import date

from .assets import EXCEPTION_KINDS, EXCEPTION_STATUSES, CapException, Hold
from .data import League
from .dates import deadline, lock_of
from .facts import FIRST, SECOND
from .matching import Doubt
from .unconfirmed import exception_is_open, ranges_on

FULL_ROSTER = 12  # rule M6: with fewer players than this before the season, each empty spot counts

# Rule M5: percent of his last pay, first if that was at least last season's average, then if it was less.
HOLD_PERCENTS = {"full bird": (150, 190), "rookie deal": (250, 300), "early bird": (130, 130), "non-bird": (120, 120)}
PICK_PERCENT = 120  # rule M6, of his rookie scale pay


def _this_season(rows: tuple, league: League, team: str) -> list:
    return [row for row in rows if row.team == team and row.season == league.season]


def _percent(amount: int, percent: int) -> int:
    return (amount * percent + 50) // 100


def maximum(pay: int, years: int, figures: dict) -> int:
    """Rule S9: set by his years in the league, or 105% of his last pay if that's more."""
    level = max(int(start) for start in figures["maximum_by_years"] if int(start) <= years)
    return max(figures["maximum_by_years"][str(level)], _percent(pay, 105))


def left_after_shrinking(exception: CapException, day: date, figures: dict | None) -> int | None:
    """Rule S12: what is left of an exception. Nothing comes off until the trade deadline has passed.

    After it, every day from January 10 through this one takes its share of what was unused on January 10.
    """
    amount = exception.amount
    if not amount or not figures or not EXCEPTION_KINDS[exception.kind].shrinks or day <= deadline(figures):
        return amount
    starts, ends = (date.fromisoformat(figures[f"regular_season_{part}"]) for part in ("starts", "ends"))
    season = (ends - starts).days + 1
    gone = (day - date.fromisoformat(figures["exceptions_shrink_from"])).days + 1
    was = amount if exception.on_january_10 is None else exception.on_january_10
    return max(0, amount - (2 * was * gone + season) // (2 * season))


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
    amount = max(min(amount, maximum(hold.pay, hold.years, figures)), minimum)
    return amount if hold.declined_rookie_option is None else min(amount, hold.declined_rookie_option)


def held_at(hold: Hold, figures: dict | None) -> int | None:
    amount = _own_hold(hold, figures) if figures else None
    if hold.kind == "first-round pick" or amount is None:
        return amount
    return None if hold.offer is None else max(amount, hold.offer)


def holds(league: League, team: str, figures: dict | None) -> dict:
    rows = _this_season(league.holds, league, team)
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


def _blocked_by(line: str | None, over: set[str]) -> str | None:
    """Using it would lock the team under a line it's already over."""
    return line if line in over else None


def exceptions(league: League, team: str, over: set[str], room: dict, figures: dict | None) -> dict:
    """over is the aprons the team is certainly over. shrunk means rule S12 has taken something off some of them."""
    rows = _this_season(league.exceptions, league, team)
    current = [e for e in rows if e.expires is None or e.expires >= league.day]
    kinds = list(EXCEPTION_KINDS)
    current.sort(key=lambda e: (EXCEPTION_STATUSES.index(e.status), kinds.index(e.kind), -(e.amount or 0)))
    left = {id(e): left_after_shrinking(e, league.day, figures) for e in current}
    return {
        "status": "known" if rows else "unknown",
        "shrunk": any(left[id(e)] != e.amount for e in current),
        "list": [
            {
                "exception": e.kind,
                "status": e.status,
                "amount": left[id(e)],
                "expires": e.expires.isoformat() if e.expires else None,
                "locks_under": lock_of(e, league.day, figures),
                "blocked_by": _blocked_by(lock_of(e, league.day, figures), over & {FIRST, SECOND})
                if e.status == "available"
                else None,
                "lost": room["status"] == "room" and e.status == "available" and EXCEPTION_KINDS[e.kind].uses_room,
                "detail": e.detail or None,
                "unclear": e.unclear or None,
                "rule": EXCEPTION_KINDS[e.kind].rule,
            }
            for e in current
        ],
    }


def _filling(league: League, team: str, figures: dict | None) -> tuple[int, float, list[str]]:
    """The least and the most that unused exceptions can take of the room, and why those differ."""
    rows = _this_season(league.exceptions, league, team)
    if not rows:
        return 0, math.inf, ["exceptions"]
    least, most, why = 0, 0, []
    for e in rows:
        kind = EXCEPTION_KINDS[e.kind]
        if not kind.uses_room or (e.expires and e.expires < league.day):
            continue
        if e.unclear and exception_is_open(league, e):  # nobody agrees on the amount, or if it's there at all
            most = math.inf
            why.append("disputed exceptions")
        elif e.status == "available" and e.amount is None:
            most = math.inf
            why.append("exception amounts")
        elif e.status == "available":
            left = left_after_shrinking(e, league.day, figures)
            most += left
            least += left
    return least, most, list(dict.fromkeys(why))


def cap_room(league: League, team: str, figures: dict | None, salary: dict) -> dict:
    """Rule M7. salary is the team salary total, holds included and exceptions left out.

    Unused exceptions fill a gap that is smaller than they are, so there is no room. If the gap is as big as all of them
    or bigger, the team has lost them and the room is real. With something missing, there is only an answer if every
    possible value gives the same one.
    """
    least, most, why = _filling(league, team, figures)
    unsure = ["salaries or holds"] * bool(salary["missing"])
    unsure += ["holds"] * (not _this_season(league.holds, league, team))
    result = {"status": "unknown", "amount": None, "under_cap_by": None, "exceptions_count": None, "if_given_up": None}
    result |= {"missing": [], "rule": "M7"}
    if least == most:
        result["exceptions_count"] = least
    if not figures:
        return result | {"missing": ["cap figures", *unsure, *why]}
    gap = figures["cap"] - salary["at_least"]  # what's missing can only make it smaller
    if not salary["missing"]:
        result["under_cap_by"] = max(gap, 0)
    if gap <= 0 or least > gap:
        opens = gap if gap > 0 and least == most and not unsure else None
        return result | {"status": "no room", "amount": 0, "if_given_up": opens}
    if unsure or most > gap:
        return result | {"missing": unsure + (why if most > gap else [])}
    return result | {"status": "room", "amount": gap}


def may_have_room(league: League, team: str, figures: dict, sheet: dict) -> Doubt | None:
    """An unconfirmed salary that could change whether the team has cap room. None if none could."""
    status, total = sheet["cap_room"]["status"], sheet["team_salary"]
    unconfirmed = ranges_on(league, team) if status != "unknown" else ()
    if not unconfirmed:
        return None
    lowest = total | {"at_least": total["at_least"] - sum(int(r.down) for r in unconfirmed)}
    if status == "room" or cap_room(league, team, figures, lowest)["status"] != status:
        return unconfirmed[0].doubt
    return None
