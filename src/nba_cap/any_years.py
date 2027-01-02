"""One answer for an offer that isn't legal for any number of years a player may have in the league.

Used when we don't know his years. It only says what is true for all of them, so it never gives one number of years, or
that number's maximum or minimum, as if it were his.
"""

from collections.abc import Hashable, Iterable, Sequence

from .limits import VERDICTS

NOT_LEGAL = [said for said in VERDICTS.values() if "not legal" in said]  # the surest first
DEPENDS = "depends on his years"


def combine(moves: Sequence[dict]) -> dict | None:
    """The answer, from the one for each number of years. None if any of those isn't "not legal", or if it would take
    more than one of our own calls. What they don't agree on is None.

    A check or a way with "any_years" has the limit that is easiest to meet, so he is at least that far off it.
    """
    if any(move["verdict"] not in NOT_LEGAL for move in moves):
        return None
    leans = _every(moves, "leans")
    if len(leans) > 1:
        return None
    found = {part: value if all(move[part] == value for move in moves) else None for part, value in moves[0].items()}
    found["verdict"] = max((move["verdict"] for move in moves), key=NOT_LEGAL.index)
    rests_on = _every(moves, "rests_on")
    # A salary that matters for some numbers of years can't also be said not to matter
    also = [
        salary
        for salary in _every(moves, "also_unconfirmed")
        if not any(salary["what"] in fact["what"] and salary["figure"] == fact["figure"] for fact in rests_on)
    ]
    found |= {"rests_on": rests_on, "also_unconfirmed": also, "leans": leans}
    found["by_the_cba"] = _every(moves, "by_the_cba")
    found |= {part: _shared(moves, part) for part in ("unclear", "notes", "other_ways")}
    found["more_ways"] = found["more_ways"] or 0
    found["deal"] = {
        part: value if all(move["deal"][part] == value for move in moves) else None
        for part, value in moves[0]["deal"].items()
    }
    checks = _in_all([{(c["about"], c["rule"], c.get("why")): c for c in move["checks"]} for move in moves])
    found["checks"] = [_easiest(same) for same in checks if _agree(same) or all(_broken(check) for check in same)]
    found["tried"] = _tried(moves) if all(_no_way_to_pay(move) for move in moves) else []
    if not found["tried"] and not any(map(_broken, found["checks"])):
        # With some numbers of years a rule about the deal stops it, and with the rest the team can't pay it
        rules = {check["rule"] for move in moves for check in move["checks"] if _broken(check)}
        found["checks"].append(
            {"about": "years", "result": "broken", "rule": min(rules), "why": DEPENDS, "rules": sorted(rules)}
        )
        found["tried"] = _tried([move for move in moves if not any(map(_broken, move["checks"]))])
        found["way"] = None
    return found


def _every(moves: Iterable[dict], part: str) -> list:
    found = []
    for move in moves:
        found += [one for one in move[part] if one not in found]
    return found


def _shared(moves: Sequence[dict], part: str) -> list:
    return [one for one in moves[0][part] if all(one in move[part] for move in moves)]


def _broken(check: dict) -> bool:
    return "broken" in check["result"]


def _agree(same: Sequence[dict]) -> bool:
    return all(one == same[0] for one in same)


def _no_way_to_pay(move: dict) -> bool:
    return not move["way"] and all(way["result"] == "broken" for way in move["tried"])


def _in_all(each: Sequence[dict[Hashable, dict]]) -> list[list[dict]]:
    """What every one of them has, matched up."""
    return [[one[key] for one in each] for key in each[0] if all(key in one for one in each)] if each else []


def _easiest(same: Sequence[dict]) -> dict:
    return same[0] if _agree(same) else min(same, key=lambda check: check["by"] or 0) | {"any_years": True}


def _off_by(way: dict) -> tuple[int, int]:
    return len(way["why_not"]), sum(why["by"] or 0 for why in way["why_not"])


def _tried(moves: Sequence[dict]) -> list[dict]:
    """Each way to pay him, with only the reasons that rule it out for every number of years."""

    def by_way(move: dict) -> dict[Hashable, dict]:
        found = {}
        for way in sorted(move["tried"], key=_off_by, reverse=True):  # if two look the same, the one that is closest
            found[way["rule"], way["rights"], way["steps_down"], str(way["renounces"]), str(way["gives_up"])] = way
        return found

    ways = []
    for same in _in_all([by_way(move) for move in moves]):
        if _agree(same):
            ways.append(same[0])
            continue
        reasons = _in_all([{(why["why"], why["line"]): why for why in way["why_not"]} for way in same])
        why_not = [min(each, key=lambda why: why["by"] or 0) for each in reasons]
        most = None if any(way["most"] is None for way in same) else max(way["most"] for way in same)
        about = {"most": most, "why_not": why_not or [{"why": DEPENDS, "by": None, "line": None}]}
        ways.append(same[0] | about | {"any_years": True})
    order = [way["rule"] for way in moves[0]["tried"]] if moves else []
    return sorted(ways, key=lambda way: order.index(way["rule"]))
