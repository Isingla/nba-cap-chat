"""Turn the answer about a waiver or a claim into words. Every number comes from the answer."""

from .sheet import LINE_NAMES
from .signing_words import TOOLS, _legal_if, _way_if_off, no_return
from .words import (
    _after,
    _also_unconfirmed,
    _basis,
    _by_the_cba,
    _day,
    _doubt,
    _is_legal,
    _league_ban,
    _list,
    _lock_if_off,
    _money,
    _not_legal,
    _our_calls,
    _too_many_seasons,
    next_season_total,
)

WAYS = TOOLS | {"T3": "a trade exception"}


def _head(move: dict, legal_if: str = "") -> list[str]:
    said = [f"{move['verdict'].upper()}{legal_if}, checked as of {_day(move['day'])}"]
    if move["assumes_todays_rosters"]:
        said.append("  This assumes today's rosters and contracts stay as they are until then.")
    said += [f"  {_doubt(doubt)}" for doubt in move["unclear"]]
    for part in move["rests_on"]:
        reading = f"This rests on: {part['what']} (rule {part['rule']})."
        said.append(f"  {_basis(part) if part['figure'] else reading}")
    said += [f"  {line}" for line in _by_the_cba(move["by_the_cba"])]
    said += [f"  {line}" for line in [*_also_unconfirmed(move["also_unconfirmed"]), *_our_calls(move)]]
    return [*said, ""]


def _left_out(move: dict) -> str:
    parts = "; ".join(f"{part['what']} (rule {part['rule']})" for part in move["not_counted_yet"])
    return f"Not counted yet: {parts}."


def _amount(part: dict) -> str:
    """What he leaves behind in one season, such as "$1 stays as dead money. It could be as little as $0 ..."."""
    least, most, best = part["least"], part["most"], part["best"]
    if best is None:
        if most is None:
            return f"at least {_money(least)} stays as dead money. We don't know his pay" if least else "we can't tell"
        return f"between {_money(least or 0)} and {_money(most)} stays as dead money. It depends on what we don't know"
    if not best:
        return "nothing stays as dead money"
    said = f"{_money(best)} stays as dead money"
    if least is not None and least < best:
        said += f". It can be less, down to {_money(least)}, if he gives some up to be let go (a buyout)"
    if part["option"] and part["option"].startswith("player"):
        said += ". That is his option year, and it may not count. It depends on his contract's own words"
    return said


NOTES = {
    "pay gets guaranteed": "After {day} his whole pay for the season counts, so waiving him later frees nothing",
    "taken as guaranteed": "Nobody said how much of his pay for {seasons} is guaranteed, so this takes all of it as "
    "guaranteed. If less is, less may stay. You can say how much when you type a signing with a salary, like "
    "--guaranteed {last} no",
    "has to refill": "The team is short of players then: {what}",
    "may lock": "He was let go from a deal above the full mid-level. Signing him would lock the team under the first "
    "apron. The CBA's words lean toward no lock for a claim, but no source says it outright",
}


def _notes(move: dict) -> list[str]:
    said = []
    for note in move["notes"]:
        seasons = note.get("seasons") or [""]
        parts = {"day": _day(note["day"]) if note.get("day") else "", "what": note.get("what")}
        about = NOTES[note["note"]].format(**parts, seasons=_list(seasons), last=seasons[-1])
        said.append(f"{about} (rule {note['rule']}).")
    return said


def waiving(move: dict) -> list[str]:
    name, team = move["player"]["name"], move["team"]["name"]
    lines = []
    if move["two_way"]:
        lines.append("His two-way deal never counted, so nothing stays and a two-way spot opens (rule M2).")
    else:
        lines.append("A roster spot opens at once (rule S17).")
    lines += [f"{part['season']}: {_amount(part)} (rule S17)." for part in move["dead_money"]]
    if move["frees"]:
        lines.append(f"That takes {_money(move['frees'])} off the team's salary this season.")
    lines.append(
        f"He is on waivers until 5 p.m. ET on {_day(move['claim_until'])}, or a day longer if he is waived after "
        "5 p.m. ET. If another team claims him, his old team owes nothing and nothing stays (rule S16)."
    )
    lines += _notes(move)
    lines.append(_after(move["after"], {"result": "pass", "too_many": 0, "too_many_two_way": 0}))
    said = f"The {team} waive {name.removesuffix('.')}."
    return [*_head(move), said, *(f"  {line}" for line in lines), "", _left_out(move), ""]


def _way(way: dict) -> str:
    said = f"with {WAYS[way['rule']]} (rule {way['rule']})"
    if way["most"] is not None:
        made = f" ({way['detail']})" if way["detail"] else ""
        shrunk = ", counting what it has lost since January 10 (rule S12)" * way["shrunk"]
        said += f". {'There' if way['rule'] == 'S1' else 'That'} is {_money(way['most'])}{made}{shrunk}"
        said += f", and after this {_money(way['left']) if way['left'] else 'none'} of it is left"
    if way["gives_up"]:
        lost = _list([f"its {_money(e['amount'])} {e['exception']} exception" for e in way["gives_up"]])
        said += f". First it has to give up {lost} (rule M7)"
    if way["renounces"]:
        said += f". First it has to give up its rights to {_list([p['name'] for p in way['renounces']])} (rule M5)"
    return said


def _lock(way: dict, move: dict) -> str:
    line = LINE_NAMES[way["locks_under"]]
    how_long = "this season and all of the next (rule L1 and" if move["next_season"] else "the season (rule"
    return f"It locks the team under the {line} for the rest of {how_long} {way['lock_rule']})."


def _tried(way: dict) -> str:
    said = []
    for why in way["why_not"]:
        by, line = _money(why["by"]) if why["by"] else "", LINE_NAMES.get(why["line"])
        said.append(
            {
                "too much": f"the most it takes is {_money(way['most'])}, so he costs {by} too much",
                "too long": f"it takes players with up to {way['most_seasons']} season"
                f"{'s' * ((way['most_seasons'] or 0) > 1)} left",
                "not the minimum": "he isn't on a minimum deal of one or two seasons",
                "barred": f"a team that used the taxpayer mid-level can't use this one (rule {way['barred_by']})",
                "over the line": f"the team can't end up over the {line}, and it would be {by} over",
                "over next season": f"the team can't end up over the {line} next season, and it would be {by} over",
            }[why["why"]]
        )
    name = WAYS[way["rule"]].removeprefix("its ").removeprefix("the ").removeprefix("an ").removeprefix("a ")
    made = f" ({way['detail']})" if way["detail"] else ""
    why = ", and ".join(said) or "depends on what is unclear"
    return f"  {name.capitalize()}{made} (rule {way['rule']}): {why}."


def _not_allowed(check: dict, move: dict) -> str:
    name, team = move["player"]["name"], move["team"]["name"]
    if check["about"] == "roster":
        return (
            f"NOT LEGAL: the team would have too many players, and not enough others to waive (rule {check['rule']})."
        )
    if check["rule"] == "L18":
        return _league_ban(check)
    if check["rule"] == "L19":
        return _too_many_seasons(check)
    if check["rule"] == "L9":
        return f"{_not_legal(check)}: {no_return(check)} (rule {check['rule']})."
    if check["why"] == "not on waivers":
        if check["cleared"]:
            cleared = f"He cleared waivers on {_day(check['ended'])}" if check["ended"] else "He isn't on waivers"
            said = f"{cleared}, so {name} can only be signed, not claimed"
        else:  # a team may have claimed him
            said = f"His waivers ended on {_day(check['ended'])}, so {name} can't be claimed any more. "
            said += "We don't know for sure if a team claimed him"
    else:
        said = {
            "own waiver": f"the {team} waived him, and only the other teams can claim him",
            "own player": f"{name} already plays for the {team}",
            "traded him away": f"the {team} traded {name} to the {check.get('waived_by')}, "
            f"who {'would be the ones waiving' if move['if_waived'] else 'waived'} him. They can't "
            f"sign or claim him before {_day(check['first_day']) if check.get('first_day') else ''}",
        }[check["why"]]
    return f"NOT LEGAL: {said} (rule {check['rule']})."


def _who_first(first: dict) -> list[str]:
    said = "If several teams claim him, the one with the worst record when he was waived gets him"
    if first["standings"] == "last season":
        return [f"{said}. Through November 30 that is last season's record (rule S16, by-laws 5.05).", *_places(first)]
    if not first["through"] and not any(first[place] for place in PLACES):
        return [f"{said} (rule S16, by-laws 5.05). We don't have this season's results, so we can't say who that is."]
    games = f", through the games of {_day(first['through'])}" if first["through"] else ""
    lines = [f"{said}. That is this season's record{games} (rule S16, by-laws 5.05)."]
    if first["older"]:
        lines.append("  Our results stop there. That is before the day he was waived, so the order could be different.")
    if first["can_change"]:
        lines.append("  Those are the newest results we have, so the order can change by the time he is waived.")
    lines += _places(first)
    if later := first["with_that_day"]:
        lines.append(
            "  We don't know the hour he was waived, and the games of that day change the order. With them it's this:"
        )
        lines += [f"  {line}" for line in _places(later)]
    return lines


PLACES = {
    "worse": "Ahead of this team",
    "same": "With the same record and nothing between them in their own games, so a coin toss decides",
    "depends": "With the same record, so the claiming teams' games against each other decide, and then a coin toss",
    "after": "With the same record, but after this team by their games against each other",
    "unknown": "We don't have the records to compare with",
}


def _places(first: dict) -> list[str]:
    lines = [
        f"  {about}: {_list([team['name'] for team in first[place]])}."
        for place, about in PLACES.items()
        if first[place]
    ]
    if tied := [team["name"] for team in first["worse"] if team["same_record"]]:
        lines.insert(1, f"    {_list(tied)} by the games of the teams with this team's record against each other.")
    if not any(first[place] for place in PLACES if place != "after"):
        lines.insert(0, "  Nobody comes before this team.")
    return lines


def _offer(move: dict) -> list[str]:
    name, old = move["player"]["name"], move["from_team"]["name"]
    said = f"The {move['team']['name']} claim {name}"
    said += f", if the {old} waive him." if move["if_waived"] else f", whom the {old} waived."
    if move["two_way"]:
        return [said, "  He is on a two-way deal, so he needs no room, only a two-way spot (rule S16)."]
    pay, bonus = move["counts"]["salary"], move["counts"]["unlikely_bonuses"]
    more = f", plus {_money(bonus)} in unlikely bonuses" if bonus else ""
    seasons = len(move["contract"])
    left = f"{seasons} season{'s' * (seasons > 1)}"
    lines = [f"  His whole salary for this season counts, {_money(pay)}{more} (rule S16). His deal has {left} left."]
    for part in move["contract"][1:]:
        terms = f", {part['option']}" if part["option"] else ""
        lines.append(f"  The team takes over {part['season']} too: {_money(part['salary'])}{terms}.")
    if not move["if_waived"]:
        lines.append(f"  The claim has to be in by 5 p.m. ET on {_day(move['claim_until'])}.")
    return [said, *lines]


def claiming(move: dict) -> list[str]:
    legal, way = _is_legal(move["verdict"]), move["way"]
    said = _head(move, _legal_if(move["conditions"]) if legal else "")
    broken = [check for check in move["checks"] if "broken" in check["result"]]
    lines = [_not_allowed(check, move) for check in broken]
    if not move["from_team"]:  # he can't be claimed at all, or we don't know what he is paid
        return [*said, *(f"  {line}" for line in lines), *[""] * bool(lines)]
    if way:
        lines.append(f"{'It works' if legal else 'The money works'} {_way(way)}.")
        lines += [_lock(way, move)] if way["new_lock"] else []
        lines += _way_if_off(move["way_if_off"]) + _lock_if_off(move["lock_if_off"])
        for other in move["other_ways"]:
            lines.append(f"Another way: {_way(other)}.")
            lines += [f"  {_lock(other, move)}"] if other["new_lock"] else []
        if more := move["more_ways"]:
            lines.append(
                f"{more} more way{'s' * (more > 1)} would work. --all-ways shows {'them' if more > 1 else 'it'}."
            )
    elif not move["two_way"]:
        no_way = "not legal" in move["verdict"] and all(way["result"] == "broken" for way in move["tried"])
        nothing = f"{move['verdict'].upper()}: the team has nothing that can take his salary (rule S16)."
        lines.append(nothing if no_way else "Nothing surely works.")
        lines += map(_tried, move["tried"])
    if not broken:
        lines += next_season_total(move["next_season"])
    if not broken and (way or move["two_way"]):
        lines += _notes(move)
        lines += _who_first(move["who_first"])
        lines.append(f"He then can't be traded before {_day(move['tradeable_from'])} (rule {move['wait_rule']}).")
        if move["combine_from"]:
            until = _day(move["combine_from"])
            lines.append(f"In a trade he can't be combined with other players before {until} (rule T13).")
        if move["after"]:
            roster = next(check for check in move["checks"] if check["about"] == "roster")
            if roster["result"] == "waive first":
                lines.append(
                    "Hoops Rumors says a full team can open the spot after it wins the claim. We found no official "
                    "word on that (rule S16)."
                )
            if roster["note"]:
                lines.append(f"Note: {roster['note']} (rule T15).")
            lines.append(_after(move["after"], roster))
    return [*said, *_offer(move), *(f"  {line}" for line in lines), "", _left_out(move), ""]
