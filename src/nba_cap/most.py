"""The most a team could offer a free agent. It tries every salary where the answer could change on the signing check
itself, so the most is always legal when it's typed in. It never says what he is worth or would accept."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from functools import cache

from .data import League
from .facts import figures
from .limits import CANT_TELL, LEGAL_VERDICTS
from .own import BIGGER_RAISE, LONGER, RAISE
from .signing import MINIMUM, Offer, sign, turning_points

LESS_SURE = (CANT_TELL, "we say not legal", "likely not legal")  # what makes the most less than certain
# Rules that stop a bigger deal whatever the team has to spend
CAPS_HIS_PAY = ("over his maximum", "over his old option", "offer sheet too big")


@dataclass(frozen=True)
class AskedMost:
    """seasons is how long the deal has to be, or None for any length."""

    team: str
    player: str
    seasons: int | None = None


def most_offer(league: League, asked: AskedMost, all_ways: bool = False) -> tuple[dict, League]:
    """The biggest offer the team could make, as a signing, and the league after it.

    First by this season's pay, then by length. On top of what a signing has, "most_offer" says:
    salary, seasons, and raise_percent, the most his pay can go up each year. They're None if no offer is legal. Then
    the rest of the answer is about the biggest one we can't tell about, or else the smallest there is.
    up_to: if we can't tell what the most is, the highest it could be, with what that depends on.
    stopped_by: why he can't get a dollar more, if it isn't just that the money runs out.
    above: a bigger offer that isn't surely ruled out, with what that depends on. In both, salary and seasons are None
    if we don't know how high it could go.
    without_lock: if this brings a new lock, the most that doesn't, as a signing, or None if every offer does.
    later: this same answer for the first day a bigger offer could be signed, if a date is all that is in the way.
    """
    found = {"salary": None, "seasons": None, "raise_percent": None, "asked_seasons": asked.seasons}
    found |= {"up_to": None, "stopped_by": None, "above": None, "without_lock": None, "later": None}

    @cache
    def check(salary: int | str, seasons: int) -> dict:
        offer = Offer(asked.team, asked.player, salary, seasons)
        move, _ = sign(league, offer)
        if not move["deal"] and salary != MINIMUM and _never_legal(league, offer):
            move |= {"verdict": "not legal", "unclear": []}
        tried[salary, seasons] = move
        return move

    tried: dict[tuple[int | str, int], dict] = {}
    lengths = [asked.seasons] if asked.seasons else list(range(LONGER, 0, -1))
    if asked.player not in league.free_agents or not figures(league.season):
        return check(MINIMUM, lengths[-1]) | {"counted_as": None, "most_offer": found}, league
    points = {n: sorted(turning_points(league, asked.team, asked.player, n), reverse=True) for n in lengths}
    best = _biggest(points, check)
    if best:
        salary, seasons = best
        for n in lengths:
            check(salary + 1, n)
        usual = check(salary, seasons)
        found |= {"salary": salary, "seasons": seasons, "raise_percent": _raise(league, asked, best, usual)}
        found |= {"stopped_by": _stopped_by(usual, check(salary + 1, seasons)), "above": _above(tried, check, salary)}
        if usual["lock"]:
            free = _biggest(points, check, lambda move: not move["lock"])
            found["without_lock"] = check(*free) if free else None
    # Two seasons at least for an offer sheet, and one for anyone else: the smallest offer has the fewest problems
    smallest = min((check(MINIMUM, n) for n in reversed(lengths)), key=lambda move: len(_broken(move)))
    found["later"] = _later(league, asked, tried, best[0] if best else 0)
    if best:
        move, after = sign(league, Offer(asked.team, asked.player, *best), all_ways)
        return move | {"most_offer": found}, after
    found["up_to"] = _above(tried, check, 0)
    # An offer that wasn't worked out, because of his years, says no more than the minimum does
    unsure = [offer for offer, move in tried.items() if move["verdict"] == CANT_TELL and move["deal"]]
    move = (
        check(*max(unsure, key=lambda offer: (0 if offer[0] == MINIMUM else offer[0], offer[1])))
        if unsure
        else smallest
    )
    return move | {"fix": None, "counted_as": None, "most_offer": found}, league  # no offer to go on from


def _biggest(
    points: dict[int, list[int]],
    check: Callable[[int, int], dict],
    fits: Callable[[dict], bool] = lambda move: True,
) -> tuple[int, int] | None:
    """The salary and seasons of the biggest legal offer that fits. points has the longest deals first."""
    best = None
    for seasons, salaries in points.items():
        for salary in salaries:
            if best and salary <= best[0]:
                break
            move = check(salary, seasons)
            if move["verdict"] in LEGAL_VERDICTS and fits(move):
                best = salary, seasons
                break
    return best


def _never_legal(league: League, offer: Offer) -> bool:
    """Whether an offer to a player whose years in the league we don't know is not legal for any number of them."""
    free, levels = league.free_agents[offer.player], range(len(figures(league.season)["full_minimum_by_years"]))
    known = (league.free_agents | {offer.player: replace(free, years=years)} for years in levels)
    return all(sign(replace(league, free_agents=one), offer)[0]["verdict"] == "not legal" for one in known)


def _broken(move: dict) -> list[dict]:
    return [check for check in move["checks"] if "broken" in check["result"]]


def _raise(league: League, asked: AskedMost, best: tuple[int, int], usual: dict) -> int | None:
    """The biggest yearly raise that changes nothing else about the answer. None for one season."""
    if best[1] == 1:
        return None

    def same(percent: int) -> bool:
        move, _ = sign(league, Offer(asked.team, asked.player, *best, raise_percent=percent))
        return all(move[part] == usual[part] for part in ("verdict", "lock")) and (
            move["way"]["rule"] == usual["way"]["rule"]
        )

    return next((percent for percent in (BIGGER_RAISE, RAISE) if same(percent)), 0)


def _stopped_by(usual: dict, more: dict) -> dict | None:
    for check in _broken(more):
        if check.get("why") in CAPS_HIS_PAY:
            return {"rule": check["rule"], "why": check["why"], "line": None}
    about = ("rule", "rights", "steps_down", "renounces")
    for way in more["tried"]:
        if usual["way"] and all(way[part] == usual["way"][part] for part in about):
            for why in way["why_not"]:
                if why["why"] == "over the line":
                    return {"rule": "M4", "why": why["why"], "line": why["line"]}
    return None


def _above(tried: dict[tuple[int | str, int], dict], check: Callable[[int, int], dict], salary: int) -> dict | None:
    """The bigger offer that says most about how sure the most is. One we can't tell about comes first, the highest.
    Otherwise a dollar more, if that isn't plainly ruled out."""
    more = [(offer, move) for offer, move in tried.items() if offer[0] != MINIMUM and offer[0] > salary]
    for verdict in LESS_SURE:
        found = [one for one in more if one[1]["verdict"] == verdict]
        if verdict != CANT_TELL:
            found = [one for one in found if one[0][0] == salary + 1]
        if found:
            (pays, seasons), move = max(found, key=lambda one: one[0])
            about = {part: move[part] for part in ("verdict", "unclear", "rests_on", "leans")}
            if verdict == CANT_TELL and check(pays + 1, seasons)["verdict"] == CANT_TELL:
                pays = seasons = None  # nothing we know of stops it there
            return {"salary": pays, "seasons": seasons} | about
    return None


def _later(league: League, asked: AskedMost, tried: dict[tuple[int | str, int], dict], salary: int) -> dict | None:
    """Only when a day is all that stops a bigger offer, such as the July freeze or a player still on waivers."""
    waits = [
        move["first_day"]["day"]
        for offer, move in tried.items()
        if move["first_day"] and move["first_day"]["verdict"] in (*LEGAL_VERDICTS, CANT_TELL)
        if offer[0] == MINIMUM or offer[0] > salary
    ]
    if not waits:
        return None
    move, _ = most_offer(replace(league, day=date.fromisoformat(min(waits))), asked)
    if move["verdict"] == CANT_TELL or (move["most_offer"]["salary"] or 0) > salary:
        return move
    return None
