"""The checks that every kind of move shares: the hard cap, the roster limit, and how a doubt is said."""

from collections.abc import Iterable, Sequence
from math import inf

from . import after_season, dates, leans, next_season
from .assets import CapException
from .data import League
from .facts import FIRST, SECOND, figures
from .matching import Amount, Doubt, Range
from .sheet import FACT_NAMES

USED_TAXPAYER = Doubt("S5", "whether it used the taxpayer mid-level, which rules out taking back more", missing=True)
PROMISED = Doubt(
    "M4",
    "whether cash that only goes if a pick stays already locks the team that promised it under the second apron",
    question="M4-promised-cash",
)
# Rule T15.
MOST_STANDARD, FEWEST_FOR_LONG, FEWEST, MOST_TWO_WAY, MOST_BEFORE_SEASON = 15, 14, 12, 3, 21


def apron(sheet: dict, got: Sequence[Amount], unconfirmed: Sequence[Range] = ()) -> Amount:
    """The team's apron salary after the trade, with everything that could still change it."""
    total = sheet["apron_salary"]
    ranges = [
        Range(
            Doubt("M2" if m["fact"] == "cap_hit" else "M3", f"{m['name']}'s {FACT_NAMES[m['fact']]}", True),
            up=_most_top_up(sheet, m["player"]) if m["fact"] == "min_top_up" else inf,
        )
        for m in total["missing"]
    ]
    if sheet["holds"]["status"] == "unknown":
        ranges.append(Range(Doubt("M3", "whether it has an open offer to a restricted free agent", True), up=inf))
    ranges += [r for amount in got for r in amount.ranges if r.doubt.rule == "T9"]
    ranges += unconfirmed
    return Amount("", total["at_least"], tuple(ranges))


def _most_top_up(sheet: dict, player: str) -> float:
    """Rule M3: a top-up never lifts anyone over a full season at the 2-year minimum."""
    paid = next((p["cap_hit"] for p in (*sheet["players"], *sheet["dead_money"]) if p["player"] == player), None)
    amounts = figures(sheet["season"])
    return max(0, amounts["full_minimum_by_years"][2] - (paid or 0)) if amounts else inf


def held_by_promise(league: League, sheet: dict) -> str | Doubt | None:
    """The line a team can't go over because it promised cash, by our own call. A Doubt while that call isn't used."""
    if not sheet["hard_cap"]["by_promise"]:
        return None
    return _promise(league)


def _promise(league: League) -> str | Doubt | None:
    our_call = leans.settled(league, PROMISED.question)
    return SECOND if our_call == leans.NOT_LEGAL else None if our_call else PROMISED


def under_promise(
    league: League, sheet: dict, line: str | None, after: Amount, amounts: dict
) -> tuple[str | None, list]:
    """The line a signing or claim can't go over, with a promise of cash counted, and what that leaves open."""
    promise = held_by_promise(league, sheet)
    if line or promise is None:
        return line, []
    if isinstance(promise, Doubt):
        return None, [promise] if after.high > amounts[SECOND] else []
    return promise, []


def lock_check(league: League, before: dict, apron: Amount, amounts: dict) -> dict | None:
    """A team that is already locked, or sends or promises cash, can't end up over its line (rule M4)."""
    lock = before["hard_cap"]
    cash = lock.get("sends_cash", False) and lock["status"] != "locked"
    check = {"rule": "M4", "about": "hard cap", "line": lock["line"], "over_by": None, "at_least": False, "unclear": []}
    promise = None if cash or lock["line"] else held_by_promise(league, before)
    check |= {"because_of_cash": cash, "by_promise": bool(promise), "line": SECOND if promise else lock["line"]}
    doubts = [r.doubt for r in apron.ranges]
    open_ = [promise] if isinstance(promise, Doubt) and apron.high > amounts[SECOND] else []
    held = cash or promise == SECOND
    if lock["status"] == "unknown" and apron.high > amounts[FIRST] and not (held and apron.low > amounts[SECOND]):
        unknown = Doubt("M4", "whether it is already locked under an apron", missing=True)
        return check | {"result": "unclear", "unclear": [unknown, *open_, *doubts]}
    if open_:
        return check | {"result": "unclear", "unclear": [*open_, *doubts]}
    if lock["status"] != "locked" and not held:
        return None
    line = amounts[check["line"]]
    if apron.low > line:
        return check | {"result": "broken", "over_by": int(apron.low) - line, "at_least": bool(doubts)}
    if apron.high > line:
        return check | {"result": "unclear", "unclear": doubts}
    return check | {"result": "pass"}


def next_season_check(
    league: League,
    before: dict,
    then: next_season.NextSeason,
    line: str | None,
    amounts: dict,
    *,
    because_of_cash: bool = False,
) -> dict | None:
    """A team that is locked for next season already, or sends or promises cash, can't end up over that line, however it
    matches (rule L1). line is the one we're sure of."""
    lock, promise = before["hard_cap"], None
    if not line and (lock.get("promises_cash") or after_season.next_lock_by_promise(league, before["team"]["id"])):
        promise = _promise(league)
    if isinstance(promise, Doubt):
        found = next_season.check(then, SECOND, amounts)
        if found["result"] == "pass":
            return None
        return found | {
            "result": "unclear",
            "over_by": None,
            "unclear": [promise, *(r.doubt for r in then.apron.ranges)],
        }
    if not (line or promise):
        return None
    how = {"because_of_cash": because_of_cash, "by_promise": promise is not None}
    return next_season.check(then, line or SECOND, amounts) | how


def roster_check(league: League, before: dict, after: dict, amounts: dict) -> dict:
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
        two_too_many = max(0, two_now - MOST_TWO_WAY)  # all year, II 11(b)(i) and by-laws 6.04
        too_many = max(0, now + two_now - two_too_many - MOST_BEFORE_SEASON)
        grew, two_grew = now + two_now > was + two_was, two_now > two_was
    else:
        too_many, two_too_many = max(0, now - MOST_STANDARD), max(0, two_now - MOST_TWO_WAY)
        grew, two_grew = now > was, two_now > two_was
        if now < FEWEST_FOR_LONG:
            check["note"] = f"it has to get back to {FEWEST_FOR_LONG} players, within two weeks of dropping below that"
    if before["team"]["id"] in league.owes_waivers:  # it isn't over the limit by a special case, but by a made-up move
        grew = two_grew = True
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
            stay += two_stay - two_too_many
        result = "waive first" if too_many <= stay and two_too_many <= two_stay else "broken"
        return check | {"result": result, "too_many": too_many, "too_many_two_way": two_too_many}
    if already_over:
        what = "it already has more players than the limit, which is only allowed in special cases"
        return check | {"result": "unclear", "unclear": [Doubt("T15", what)]}
    if check["note"] and now < FEWEST and now < was:
        what = f"it would have {now} players, and it has to be back to {FEWEST} by the end of the day"
        return check | {"result": "unclear", "note": None, "unclear": [Doubt("T15", what)]}
    return check


def current_exceptions(league: League, team: str) -> list[tuple[int, CapException]]:
    """The exceptions that count today, each with its place in the league's list."""
    return [
        (i, e)
        for i, e in enumerate(league.exceptions)
        if e.team == team and e.season == league.season and (e.expires is None or e.expires >= league.day)
    ]


def used_taxpayer(league: League, sheet: dict) -> bool | Doubt:
    """Whether the team is held to the taxpayer mid-level's rules, which bar every first-apron tool (S5).

    One whose data still has part of a full mid-level never went over the first apron with that signing. By the CBA it
    used the full one then (VII 6(f)(1)), so it isn't barred until a move takes it over.
    """
    ours = [e for _, e in current_exceptions(league, sheet["team"]["id"])]
    if any(e.kind == "full mid-level" and e.status == "available" for e in ours):
        return False
    if any(cause["rule"] == "S5" for cause in sheet["hard_cap"]["causes"]):
        return True
    if sheet["hard_cap"]["status"] != "unknown":
        return False
    return any(e.kind == "taxpayer mid-level" and e.status == "used up" for e in ours) or USED_TAXPAYER


def lock_if_off(usual: dict | None, if_off: dict | None) -> dict | None:
    """The lock if unconfirmed pay is a little off. None if it's no tighter than the one by our numbers."""
    line = if_off and if_off.get("new", True) and if_off["line"]
    held = usual and usual["line"]
    if not line or after_season.tightest(line, held) == held:
        return None
    return {"line": line, "rule": if_off["rule"]}


def if_pay_is_off(ours: dict, if_off: dict) -> dict:
    """What an answer adds when unconfirmed pay that is a little off can't change the verdict: a tighter lock, and
    another way to pay for it, which works however far off that pay is."""
    how = [(way["rule"], way["renounces"], way["gives_up"]) for way in (ours["way"], if_off["way"]) if way]
    other = if_off["way"] if len(how) == 2 and how[0] != how[1] else None
    if spare := if_off.get("way_if_off"):  # neither works for all of that pay, so it's the one we don't go by
        other = spare if ours["way"]["rule"] == if_off["way"]["rule"] else if_off["way"]
    return {"lock_if_off": lock_if_off(ours["lock"], if_off["lock"]), "way_if_off": other}


BROKEN, LIKELY_BROKEN, WE_SAY_BROKEN = "broken", "likely broken", "we say broken"
UNCLEAR, WE_SAY, LIKELY = "unclear", "we say", "likely"
LEGAL, CANT_TELL = "legal", "can't tell"
LEGAL_VERDICTS = (LEGAL, "likely legal", "we say legal")
# The first of these that any rule comes to is the verdict. A broken rule always comes before one that isn't.
VERDICTS = {
    BROKEN: "not legal",
    LIKELY_BROKEN: "likely not legal",
    WE_SAY_BROKEN: "we say not legal",
    UNCLEAR: CANT_TELL,
    WE_SAY: "we say legal",
    LIKELY: "likely legal",
}


def how_sure(result: str, *, rests_on: bool, our_call: bool) -> str:
    """What one rule comes to. rests_on is whether an unconfirmed fact could change it, and our_call whether it's only
    settled by our own call on an unclear rule."""
    if "broken" in result:
        return WE_SAY_BROKEN if our_call else LIKELY_BROKEN if rests_on else result
    if result == UNCLEAR:
        return UNCLEAR
    return WE_SAY if our_call else LIKELY if rests_on else "pass"


def verdict(results: Iterable[str]) -> str:
    """The one place that turns what each rule came to into a verdict, for every kind of move. That a move can't need
    two of our own calls is in certainty.py, which picks the call before this looks at it."""
    found = set(results)
    return next((said for result, said in VERDICTS.items() if result in found), LEGAL)


def not_worked_out(league: League, team: str, player: str, doubts: Sequence[Doubt]) -> dict:
    """The parts of the answer when we don't know enough about him to check the money. A league ban (L18) stops the
    team all the same."""
    bans = [ban for ban in [dates.league_ban(league, team, player)] if ban]
    results = [*(ban["result"] for ban in bans), *[UNCLEAR] * bool(doubts)]
    return {"checks": bans, "unclear": plain(doubts), "verdict": verdict(results)}


def plain(doubts: Sequence[Doubt]) -> list[dict]:
    kept = dict.fromkeys(doubts)
    return [
        {
            "rule": d.rule,
            "what": d.what,
            "missing_fact": d.missing,
            "link": d.link,
            "question": d.question,
            "figure": None,
        }
        for d in kept
    ]


def under_cap(sheet: dict) -> int | None:
    """How far under the cap it is, below zero when it's over. None if we can't tell."""
    return next((line["room"] for line in sheet["lines"] if line["line"] == "cap"), None)
