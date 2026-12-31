"""Turn a signing's answer into words. Every number comes from the answer. Nothing is worked out here."""

from .sheet import LINE_NAMES
from .words import (
    _after,
    _also_unconfirmed,
    _basis,
    _day,
    _doubt,
    _is_legal,
    _league_ban,
    _let_go,
    _list,
    _lock_if_off,
    _money,
    _not_legal,
    _our_calls,
)

TOOLS = {
    "S1": "cap room",
    "S3": "its rights to him",
    "S4": "its full mid-level exception",
    "S5": "its taxpayer mid-level exception",
    "S6": "its room mid-level exception",
    "S7": "its bi-annual exception",
    "S8": "the minimum exception",
    "L15": "an injured player exception",
}


RIGHTS = {"full bird": "full Bird rights", "early bird": "early Bird rights", "non-bird": "non-Bird rights"}


def _tool(way: dict) -> str:
    return f"its {RIGHTS[way['rights']]}" if way.get("rights") else TOOLS[way["rule"]]


def _seasons(count: int) -> str:
    return f"{count} season{'s' * (count > 1)}"


def _offer(move: dict) -> list[str]:
    deal, name = move["deal"], move["player"]["name"]
    pays = f"his minimum, {_money(deal['pays'])}," if deal["at_minimum"] else _money(deal["pays"])
    said = f"The {move['team']['name']} sign {name} for {_seasons(deal['seasons'])}, paid {pays} this season"
    if deal["unlikely_bonuses"]:
        said += f" plus {_money(deal['unlikely_bonuses'])} in unlikely bonuses, which have to fit too (rule S11)"
    lines = [f"{said}."]
    if deal["option"]:
        lines.append("  The last season is an option.")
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


def _name_offer(salary: int, seasons: int) -> str:
    return f"{_money(salary)} this season, on a deal of {_seasons(seasons)}"


def _most_offer(move: dict) -> list[str]:
    """What the answer is about when nobody typed a salary."""
    most, deal = move["most_offer"], move["deal"]
    club, name = f"The {move['team']['name']}", move["player"]["name"]
    long = f" on a deal of {_seasons(most['asked_seasons'])}" if most["asked_seasons"] else ""
    if most["salary"] is None and "not legal" in move["verdict"]:
        smallest = " Even the smallest offer fails, a minimum deal"
        smallest += f" of {_seasons(deal['seasons'])} at {_money(deal['pays'])}" if deal else ""
        sure = {"likely not legal": "likely ", "we say not legal": "we say "}.get(move["verdict"], "")
        cant = f"We say {club.lower()[:3]}{club[3:]}" if sure == "we say " else f"{club} {sure}"
        return [f"{cant} can't offer {name} anything{long}.{smallest}.".replace("  ", " ")]
    if most["salary"] is None:
        up_to = f" At the very most it's {_name_offer(deal['pays'], deal['seasons'])}." if deal else ""
        return [f"We can't tell what the most is that the {move['team']['name']} can offer {name}{long}.{up_to}"]
    likely = {"likely legal": "likely ", "we say legal": "we say "}.get(move["verdict"], "")
    lines = [f"The most the {move['team']['name']} can offer {name} is {likely}{_name_offer(*_size(most))}."]
    if deal["at_minimum"]:
        lines.append("  That is his minimum for the rest of the season (rule S8).")
    if most["raise_percent"]:
        lines.append(f"  After that his pay can go up by {most['raise_percent']}% of that each year (rule S10).")
    if deal["counts"] < deal["pays"]:
        lines.append(f"  He counts for {_money(deal['counts'])}. The league pays the rest (rule S8).")
    if deal["top_up"]:
        lines.append(f"  He counts for {_money(deal['top_up'])} more in the tax and apron totals (rule M3).")
    if stop := most["stopped_by"]:
        line = LINE_NAMES.get(stop["line"])
        why = {
            "over his maximum": "That is the most he can be paid by anyone in this spot",
            "over his old option": "The team turned down his rookie option, so it can't pay him more than that option",
            "offer sheet too big": "An offer sheet can't be bigger for a player with one or two years in the league",
            "over the line": f"A dollar more would put the team over the {line}",
        }[stop["why"]]
        lines.append(f"  {why} (rule {stop['rule']}).")
    return lines


def _size(offer: dict) -> tuple[int, int]:
    return offer["salary"], offer["seasons"]


def _held_up_on(part: dict) -> list[str]:
    return [*map(_doubt, part["unclear"]), *map(_basis, part["rests_on"]), *_our_calls(part)]


def _around_the_most(move: dict) -> list[str]:
    """The most without a new lock, on a later day, and what a bigger offer would depend on."""
    most, lines = move["most_offer"], []
    if without := most["without_lock"]:
        found = _name_offer(without["deal"]["pays"], without["deal"]["seasons"])
        sure = "" if without["verdict"] == "legal" else f" That is {without['verdict']}."
        lines.append(f"The most it can offer without that lock is {found}, {_way(without['way'])}.{sure}")
        if without["verdict"] != move["verdict"] or without["rests_on"] != move["rests_on"]:
            lines += [f"  {line}" for line in _held_up_on(without)]
        lines += [f"  {line}" for line in _lock_if_off(without["lock_if_off"])]
    elif move["lock"] and most["salary"] is not None:
        lines.append("We found no offer that surely avoids that lock, not even a smaller one.")
    if later := most["later"]:
        legal = _legal_if(later["conditions"])
        sure = "" if later["verdict"] == "legal" else f" That is {later['verdict']}."
        lines.append(f"From {_day(later['day'])} the most is {_name_offer(*_size(later))}{legal}.{sure}")
    if above := most["above"]:
        if above["verdict"] == "can't tell":
            lines.append(f"It may be able to offer more, up to {_name_offer(*_size(above))}, but we can't tell:")
        elif all(above[part] == move[part] for part in ("rests_on", "leans")):
            lines.append(
                f"A dollar more is {above['verdict']}, for the same reason, so the real limit could be higher."
            )
            return lines
        else:
            lines.append(f"A dollar more is {above['verdict']}, so the real limit could be higher:")
        lines += [f"  {line}" for line in _held_up_on(above)]
    return lines


def _most(way: dict) -> str:
    return _money(way["most"]) + ", counting what it has lost since January 10 (rule S12)" * way["shrunk"]


def _way(way: dict) -> str:
    """How the team can do it, such as "With its bi-annual exception (rule S7). $1 of it is left"."""
    said = f"with {_tool(way)} (rule {way['rule']})"
    if way["steps_down"]:
        said += ". First it has to give up its early Bird rights, which don't fit this deal"
    if way["rule"] == "S3":
        said += f". The most they allow is {_most(way)}" if way["most"] is not None else ""
    elif way["most"] is not None:
        said += f". {'There' if way['rule'] == 'S1' else 'That'} is {_most(way)}"
        said += f", and after this {_money(way['left']) if way['left'] else 'none'} of it is left"
    if way["gives_up"]:
        lost = _list([f"its {_money(e['amount'])} {e['exception']} exception" for e in way["gives_up"]])
        said += f". First it has to give up {lost} (rule M7)"
    if way["renounces"]:
        said += f". First it has to give up its rights to {_list([p['name'] for p in way['renounces']])} (rule M5)"
    return said


def _way_if_off(way: dict | None) -> list[str]:
    if not way:
        return []
    # What it has left there depends on that pay, so leave the amounts out
    return [f"If pay that isn't confirmed is a little off, it may take another way: {_way(way | {'most': None})}."]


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
        "too short": lambda: f"it needs at least {_seasons(way['fewest_seasons'])}, not counting an option",
        "raises too big": lambda: f"pay can only change by {way['most_raise']}% of the first year's pay each year",
        "too long": lambda: f"it allows {_seasons(way['most_seasons'])} at most",
        "not the minimum": lambda: "this isn't a plain minimum deal",
        "barred": lambda: f"not allowed (rule {way['barred_by']})",
        "over the line": lambda: f"the team can't end up over the {line}, and it would be {_money(why['by'])} over",
        "not over the line": lambda: f"it is only for a team over the {line} after the signing",
    }[kind]()


def _tried(way: dict) -> str:
    name = _tool(way).removeprefix("its ").removeprefix("the ").removeprefix("an ")
    name = name[0].upper() + name[1:]
    why = [_why(one, way) for one in way["why_not"]]
    if not why:
        why = ["depends on what is unclear"]
        if way["new_lock"]:
            why.append(f"it would lock the team under the {LINE_NAMES[way['locks_under']]} (rule {way['lock_rule']})")
    return f"  {name} (rule {way['rule']}): {', and '.join(why)}."


def no_return(check: dict) -> str:
    """Why a team can't sign or claim a player it let go, and until when."""
    more = ", and maybe later. We don't know the last season of that deal" * check["at_least"]
    return f"{_let_go(check)} They can't sign or claim him before {_day(check['first_day'])}{more}"


def _check(check: dict, move: dict) -> list[str]:
    name, rule, why = move["player"]["name"], f"(rule {check['rule']})", check.get("why")
    if check["about"] == "roster":
        if check["result"] == "broken":
            return [f"NOT LEGAL: the team would have too many players, and not enough others to waive {rule}."]
        return [f"Note: {check['note']} {rule}."] if check["note"] and check["result"] == "pass" else []
    if check["about"] == "date":
        if check["rule"] == "L18":
            return [_league_ban(check)]
        day = check.get("last_day") or check["first_day"]
        when = _day(day) if day else ""
        if check["rule"] == "L9":
            return [f"{_not_legal(check)}: {no_return(check)} {rule}."]
        said = {
            "season over": "nobody can sign from the team's last game of the regular season until June 30",
            "moratorium": f"a deal like this can't be signed until noon ET on {when}",
            "on waivers": f"{name} is on waivers, so other teams can only claim him. "
            f"The first day he could sign is {when}",
            "traded him away": f"the {move['team']['name']} traded {name} to the {check.get('waived_by')}, who waived "
            f"him, so they can't get him back before {when}",
            "too late for an offer sheet": f"a restricted free agent can't sign an offer sheet after {when}",
        }[why]
        return [f"NOT LEGAL: {said} {rule}."]
    money = _money(int(check["limit"]))
    by = _money(int(check["by"])) if check["by"] else ""
    said = {
        "under his minimum": f"{name}'s minimum for the rest of this season is {money}, so this is {by} too little",
        "over his maximum": f"the most {name} can be paid is {money}, so this is {by} too much",
        "too many seasons": f"{check['limit']} seasons is the most"
        + ", unless a team has his full Bird rights" * (check["limit"] < 5),
        "over his old option": f"the team turned down a rookie option worth {money}, so it can't pay him more. "
        f"This is {by} too much",
        "offer sheet too short": f"{name} is a restricted free agent, and an offer sheet needs at least "
        f"{check['limit']} seasons, not counting an option",
        "offer sheet too big": f"with one or two years in the league, {name} can be offered {money} at most, "
        f"so this is {by} too much",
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
        f"{_seasons(fix['seasons'])} is {_money(fix['most'])}, with {_tool(fix)} (rule {fix['rule']})."
        + " First it has to give up its early Bird rights."
        * fix["steps_down"]
    ]


def _legal_if(conditions: list[dict]) -> str:
    does = {"T15": "first waive a player", "S14": "don't match it"}
    said = [f"the {one['name']} {does[one['rule']]} (rule {one['rule']})" for one in conditions]
    return f", if {' and '.join(said)}" if said else ""


def _match(match: dict) -> list[str]:
    """What his old team can do about an offer sheet, and by when."""
    until, them = {when: _day(day) for when, day in match["until"].items()}, match["team"]["name"]
    if "in the freeze" in until:
        by = f"until 11:59 p.m. ET on {until['in the freeze']}"
    else:
        by = f"until 11:59 p.m. ET on {until['before noon']} if they get it before noon ET"
        by += f", or {until['from noon']} if later"
    said = f"He is a restricted free agent, so this is an offer sheet. The {them} can keep him by matching it, {by}"
    likely = "likely " * bool(match["rests_on"] or match["one_source"])
    can = {
        "yes": lambda: f"They could {likely}match it {_way(match['way'])}.",
        "no": lambda: f"As things stand they {likely}can't, because they have no legal way to pay it.",
        "not sure": lambda: " ".join(["We can't tell if they have a way to pay it.", *map(_doubt, match["unclear"])]),
    }[match["can"]]()
    lines = [f"{said} (rule {match['rule']}).", f"  {can}", *(f"  {_basis(fact)}" for fact in match["rests_on"])]
    lines += [f"  {line}" for line in _also_unconfirmed(match["also_unconfirmed"], "that")]
    if match["one_source"]:
        lines.append("  Only the CBA's own text says a bi-annual exception can be used to match (rule S14).")
    if match["way"] and match["way"]["new_lock"]:
        lines.append(f"  {_lock(match['way'])}")
    more = _way_if_off(match["way_if_off"]) + _lock_if_off(match["lock_if_off"])
    lines += [f"  {line}" for line in more]
    if match["waives_first"]:
        lines.append("  They would first have to waive a player (rule T15).")
    if match["not_shrunk"]:
        lines.append("  What they match with hasn't shrunk since January 10, unlike for a signing (rule S12).")
    return lines


def signing(move: dict) -> list[str]:
    legal, way = _is_legal(move["verdict"]), move["way"]
    said = [
        f"{move['verdict'].upper()}{_legal_if(move['conditions']) if legal else ''}, checked as of {_day(move['day'])}"
    ]
    if move["assumes_todays_rosters"]:
        said.append("  This assumes today's rosters and contracts stay as they are until then.")
    said += [f"  {_doubt(doubt)}" for doubt in move["unclear"]]
    said += [f"  {_basis(fact)}" for fact in move["rests_on"]]
    said += [f"  {line}" for line in [*_also_unconfirmed(move["also_unconfirmed"]), *_our_calls(move)]] + [""]
    if not move["deal"]:
        said += _most_offer(move) if move["most_offer"] else []
        barred = [f"  {line}" for check in move["checks"] for line in _check(check, move)]
        return [*said, *barred, *[""] * bool(barred)]
    checks = {check["about"]: check for check in move["checks"]}
    broken = any("broken" in check["result"] for check in move["checks"])
    lines = [line for check in move["checks"] for line in _check(check, move)]
    for note in move["notes"]:
        said_of = NOTES[note["note"]].format(day=_day(note["day"]) if note.get("day") else "")
        lines.append(f"{said_of} (rule {note['rule']}).")
    if way and not broken:
        lines.append(f"{'It works' if legal else 'The money works'} {_way(way)}.")
        lines += [_lock(way, move["lock"]["may_be_avoided_by"], move["lock"]["depends_on"])] if move["lock"] else []
        lines += _way_if_off(move["way_if_off"]) + _lock_if_off(move["lock_if_off"])
        for other in move["other_ways"]:
            lines.append(f"Another way: {_way(other)}.")
            lines += [f"  {_lock(other)}"] if other["new_lock"] else []
        if move["more_ways"]:
            more = move["more_ways"]
            lines.append(
                f"{more} more way{'s' * (more > 1)} would work. --all-ways shows {'them' if more > 1 else 'it'}."
            )
    elif not way:
        no_way = "not legal" in move["verdict"] and all(way["result"] == "broken" for way in move["tried"])
        nothing = f"{move['verdict'].upper()}: the team has no way to pay this."
        lines.append(nothing if no_way else "No way surely works.")
        lines += map(_tried, move["tried"])
    if move["match"] and not broken:
        lines += _match(move["match"])
    lines += _fix(move["fix"], move["deal"]["seasons"])
    if (first := move["first_day"]) and not move["most_offer"]:
        then = {"legal": "it would be legal", "not legal": "it still wouldn't be legal"}
        then |= {"likely legal": "it would likely be legal", "likely not legal": "it still likely wouldn't be legal"}
        then |= {"we say legal": "we say it would be legal", "we say not legal": "we say it still wouldn't be legal"}
        said_then = then.get(first["verdict"], "we can't tell if it would be legal")
        waive = _legal_if(first["conditions"]) if _is_legal(first["verdict"]) else ""
        lines.append(f"On {_day(first['day'])} {said_then}{waive}.")
    if move["after"]:
        lines.append(_after(move["after"], checks["roster"]))
    lines += _around_the_most(move) if move["most_offer"] else []
    said += [*(_most_offer(move) if move["most_offer"] else _offer(move)), *(f"  {line}" for line in lines), ""]
    left_out = "; ".join(f"{part['what']} (rule {part['rule']})" for part in move["not_counted_yet"])
    return [*said, f"Not counted yet: {left_out}.", ""]
