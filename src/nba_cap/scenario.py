"""Several moves in a row: what each one builds on, and how the whole line of them came out."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from .data import League
from .facts import figures
from .limits import LEGAL, roster_check
from .sheet import cap_sheet


def builds_on(earlier: Sequence[dict]) -> list[dict]:
    """The earlier moves that aren't plainly legal, or that could count differently once his pay is confirmed or known.

    may_lock is the line of a lock it may have brought, if what decides that isn't settled.
    pay_not_reported is a reported signing that counts at the most the team could pay, because nobody said what it is.
    left_out is one whose effect we couldn't work out, so the teams are as if it hadn't happened.
    """
    found = []
    for move in earlier:
        off, no_pay, lock = _if_off(move), _no_pay(move), move.get("lock") or {}
        may_lock = lock["line"] if lock.get("depends_on") else None
        if off or no_pay or may_lock or move["verdict"] != LEGAL:
            about = {"move": move["number"], "verdict": move["verdict"], "left_out": move["left_out"]}
            found.append(about | {"if_pay_is_off": off, "pay_not_reported": no_pay, "may_lock": may_lock})
    return found


def _no_pay(move: dict) -> bool:
    one = move.get("reported")
    return bool(one) and one["kind"] == "sign" and one["salary"] is None


def _if_off(move: dict) -> bool:
    parts = [move, *move["teams"]]
    return any(part.get(key) for part in parts for key in ("lock_if_off", "way_if_off", "gives_up_if_off"))


def settled(before: League, after: League, move: dict) -> League:
    """The league the next move starts from. It remembers which teams still have to waive someone for this move."""
    owes = {part["team"] for part in move["conditions"] if part["rule"] == "T15"}
    return replace(after, day=before.day, owes_waivers=after.owes_waivers | owes)


def in_short(league: League, moves: int, stopped: dict | None, start: date, end: date) -> dict:
    """How many moves there were, the one it stopped at and why, the teams that still have too many players, and
    the days that started_from and cap_sheets are for."""
    amounts, waive = figures(league.season), []
    for team in sorted(league.owes_waivers) if amounts else ():
        sheet = cap_sheet(league, league.teams[team])
        found = roster_check(league, sheet, sheet, amounts)
        if found["too_many"] or found["too_many_two_way"]:
            about = {"team": {"id": team, "name": league.teams[team].full_name}, "rule": "T15"}
            waive.append(about | {"players": found["too_many"], "two_way": found["too_many_two_way"]})
    return {"moves": moves, "stopped_at": stopped, "still_to_waive": waive} | {
        "started_on": start.isoformat(),
        "ended_on": end.isoformat(),
    }
