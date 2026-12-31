"""Turn a signing's answer into words. Every number comes from the answer. Nothing is worked out here."""

from .sheet import LINE_NAMES
from .words import _after, _basis, _day, _doubt, _is_legal, _list, _money, _our_calls

TOOLS = {
    "S1": "cap room",
    "S4": "its full mid-level exception",
    "S5": "its taxpayer mid-level exception",
    "S6": "its room mid-level exception",
    "S7": "its bi-annual exception",
    "S8": "the minimum exception",
    "L15": "an injured player exception",
}


def _seasons(count: int) -> str:
    return f"{count} season{'s' * (count > 1)}"


def _offer(move: dict) -> list[str]:
    deal, name = move["deal"], move["player"]["name"]
    pays = f"his minimum, {_money(deal['pays'])}," if deal["at_minimum"] else _money(deal["pays"])
    said = f"The {move['team']['name']} sign {name} for {_seasons(deal['seasons'])}, paid {pays} this season"
    if deal["unlikely_bonuses"]:
        said += f" plus {_money(deal['unlikely_bonuses'])} in unlikely bonuses, which have to fit too (rule S11)"
    lines = [f"{said}."]
    if deal["seasons"] > 1 and not deal["at_minimum"]:
        change = deal["raise_percent"]
        up = (
            f"goes {'up' if change > 0 else 'down'} by {abs(change):g}% of that each year"
            if change
            else "stays the same"
        )
        lines.append(f"  After that his pay {up} (rule S10).")
    if deal["counts"] < deal["pays"]:
        lines.append(f"  He counts for {_money(deal['counts'])}. The league pays the rest (rule S8).")
    if deal["top_up"]:
        lines.append(f"  He counts for {_money(deal['top_up'])} more in the tax and apron totals (rule M3).")
    return lines


def _most(way: dict) -> str:
    return _money(way["most"]) + ", counting what it has lost since January 10 (rule S12)" * way["shrunk"]


def _way(way: dict) -> str:
    """How the team can do it, such as "With its bi-annual exception (rule S7). $1 of it is left"."""
    said = f"with {TOOLS[way['rule']]} (rule {way['rule']})"
    if way["most"] is not None:
        said += f". {'There' if way['rule'] == 'S1' else 'That'} is {_most(way)}"
        said += f", and after this {_money(way['left']) if way['left'] else 'none'} of it is left"
    if way["gives_up"]:
        lost = _list([f"its {_money(e['amount'])} {e['exception']} exception" for e in way["gives_up"]])
        said += f". First it has to give up {lost} (rule M7)"
    if way["renounces"]:
        said += f". First it has to give up its rights to {_list([p['name'] for p in way['renounces']])} (rule M5)"
    return said


def _lock(way: dict, avoided_by: list[str] = (), depends_on: dict | None = None) -> str:
    if depends_on:
        first = LINE_NAMES["first_apron"]
        said = f"It may lock the team under the {first} for the rest of the season (rule {depends_on['rule']})."
        return f"{said} {_doubt(depends_on)}"
    line = LINE_NAMES[way["locks_under"]]
    because = f"rule {way['lock_rule']}" + ", because of what he was paid before" * (way["lock_rule"] == "S13")
    said = f"It locks the team under the {line} for the rest of the season ({because})."
    if avoided_by:
        said += f" There may be a way that avoids it, but we can't be sure (rules: {', '.join(avoided_by)})."
    return said


def _why(why: dict, way: dict) -> str:
    kind, line = why["why"], LINE_NAMES.get(why["line"])
    most = "it can never be more than" if way["most_is_whole"] else "the most is"
    return {
        "too much": lambda: f"{most} {_most(way)}, so this is {_money(why['by'])} too much",
        "too long": lambda: f"it allows {_seasons(way['most_seasons'])} at most",
        "not the minimum": lambda: "this isn't a plain minimum deal",
        "barred": lambda: f"not allowed (rule {way['barred_by']})",
        "over the line": lambda: f"the team can't end up over the {line}, and it would be {_money(why['by'])} over",
        "not over the line": lambda: f"it is only for a team over the {line} after the signing",
    }[kind]()


def _tried(way: dict) -> str:
    name = TOOLS[way["rule"]].removeprefix("its ").removeprefix("the ").removeprefix("an ").capitalize()
    why = [_why(one, way) for one in way["why_not"]]
    if not why:
        why = ["depends on what is unclear"]
        if way["new_lock"]:
            why.append(f"it would lock the team under the {LINE_NAMES[way['locks_under']]} (rule {way['lock_rule']})")
    return f"  {name} (rule {way['rule']}): {', and '.join(why)}."


def _check(check: dict, move: dict) -> list[str]:
    name, rule, why = move["player"]["name"], f"(rule {check['rule']})", check.get("why")
    if check["about"] == "roster":
        if check["result"] == "broken":
            return [f"NOT LEGAL: the team would have too many players, and not enough others to waive {rule}."]
        return [f"Note: {check['note']} {rule}."] if check["note"] and check["result"] == "pass" else []
    if check["about"] == "date":
        said = {
            "season over": "nobody can sign from the team's last game of the regular season until June 30",
            "moratorium": "a deal like this can't be signed until noon ET on "
            f"{_day(check['first_day']) if check['first_day'] else ''}",
            "on waivers": f"{name} is on waivers, so other teams can only claim him. "
            f"The first day he could sign is {_day(check['first_day']) if check['first_day'] else ''}",
        }[why]
        return [f"NOT LEGAL: {said} {rule}."]
    money = _money(int(check["limit"]))
    by = _money(int(check["by"])) if check["by"] else ""
    said = {
        "under his minimum": f"{name}'s minimum for the rest of this season is {money}, so this is {by} too little",
        "over his maximum": f"the most {name} can be paid is {money}, so this is {by} too much",
        "too many seasons": f"{check['limit']} seasons is the most, unless a team has his full Bird rights",
        "raises too big": f"pay can only change by {check['limit']}% of the first year's pay each year",
        "bonuses too big": f"his unlikely bonuses can be {money} at most, 15% of his salary",
    }[why]
    return [f"NOT LEGAL: {said} {rule}."]


NOTES = {
    "last day": "This is the last day to sign, and only until the team's last game starts",
    "from noon": "This is the day the July freeze ends, so it has to be after noon ET",
    "clears waivers": "He can only sign once he has cleared waivers that day, at 5 p.m. ET",
    "no playoffs": "He was waived after {day}, so he can't play for a new team in the playoffs",
}


def _fix(fix: dict | None, seasons: int) -> list[str]:
    if not fix:
        return []
    shorter = f"{_seasons(fix['seasons'])} instead of {seasons}" if fix["seasons"] < seasons else ""
    change = " and ".join(filter(None, [shorter, f"{_money(fix['less'])} less" if fix["less"] else ""]))
    return [
        f"To make it work, offer {change}. The most the team can pay him for "
        f"{_seasons(fix['seasons'])} is {_money(fix['most'])}, with {TOOLS[fix['rule']]} (rule {fix['rule']})."
    ]


def _legal_if(conditions: list[dict]) -> str:
    for one in conditions:
        return f", if the {one['name']} first waive a player (rule {one['rule']})"
    return ""


def signing(move: dict) -> list[str]:
    legal, way = _is_legal(move["verdict"]), move["way"]
    said = [
        f"{move['verdict'].upper()}{_legal_if(move['conditions']) if legal else ''}, checked as of {_day(move['day'])}"
    ]
    if move["assumes_todays_rosters"]:
        said.append("  This assumes today's rosters and contracts stay as they are until then.")
    said += [f"  {_doubt(doubt)}" for doubt in move["unclear"]]
    said += [f"  {line}" for line in [*map(_basis, move["rests_on"]), *_our_calls(move)]] + [""]
    if not move["deal"]:
        return said
    checks = {check["about"]: check for check in move["checks"]}
    broken = any(check["result"] == "broken" for check in move["checks"])
    lines = [line for check in move["checks"] for line in _check(check, move)]
    for note in move["notes"]:
        said_of = NOTES[note["note"]].format(day=_day(note["day"]) if note.get("day") else "")
        lines.append(f"{said_of} (rule {note['rule']}).")
    if way and not broken:
        lines.append(f"{'It works' if legal else 'The money works'} {_way(way)}.")
        lines += [_lock(way, move["lock"]["may_be_avoided_by"], move["lock"]["depends_on"])] if move["lock"] else []
        for other in move["other_ways"]:
            lines.append(f"Another way: {_way(other)}.")
            lines += [f"  {_lock(other)}"] if other["new_lock"] else []
        if move["more_ways"]:
            more = move["more_ways"]
            lines.append(
                f"{more} more way{'s' * (more > 1)} would work. --all-ways shows {'them' if more > 1 else 'it'}."
            )
    elif not way:
        no_way = move["verdict"].upper()
        lines.append(f"{no_way}: the team has no way to pay this." if "NOT" in no_way else "No way surely works.")
        lines += map(_tried, move["tried"])
    lines += _fix(move["fix"], move["deal"]["seasons"])
    if first := move["first_day"]:
        then = {"legal": "it would be legal", "not legal": "it still wouldn't be legal"}
        then |= {"likely legal": "it would likely be legal", "likely not legal": "it still likely wouldn't be legal"}
        then |= {"we say legal": "we say it would be legal", "we say not legal": "we say it still wouldn't be legal"}
        said_then = then.get(first["verdict"], "we can't tell if it would be legal")
        waive = _legal_if(first["conditions"]) if _is_legal(first["verdict"]) else ""
        lines.append(f"On {_day(first['day'])} {said_then}{waive}.")
    if move["after"]:
        lines.append(_after(move["after"], checks["roster"]))
    said += [*_offer(move), *(f"  {line}" for line in lines), ""]
    left_out = "; ".join(f"{part['what']} (rule {part['rule']})" for part in move["not_counted_yet"])
    return [*said, f"Not counted yet: {left_out}.", ""]
