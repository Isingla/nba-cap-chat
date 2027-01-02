"""Turn a signing's answer into words. Every number comes from the answer. Nothing is worked out here."""

from .any_years import DEPENDS
from .sheet import LINE_NAMES
from .words import (
    _after,
    _also_unconfirmed,
    _barred,
    _basis,
    _by_the_cba,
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
    _too_many_seasons,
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
    pays = (
        _money(deal["pays"]) if deal["pays"] is not None else ""
    )  # not known if it's his minimum and his years aren't
    if deal["at_minimum"]:
        pays = f"his minimum, {pays}," if pays else "his minimum"
    does = f"move {name} from his two-way deal to a regular one" if move["from_two_way"] else f"sign {name}"
    said = f"The {move['team']['name']} {does} for {_seasons(deal['seasons'])}, paid {pays} this season"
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
    lines += _guaranteed(move)
    if None not in (deal["counts"], deal["pays"]) and deal["counts"] < deal["pays"]:
        lines.append(f"  He counts for {_money(deal['counts'])}. The league pays the rest (rule S8).")
    if deal["top_up"]:
        lines.append(f"  He counts for {_money(deal['top_up'])} more in the tax and apron totals (rule M3).")
    return _with_two_way(lines, move)


def _guaranteed(move: dict) -> list[str]:
    """What was typed about how much is guaranteed. It only matters once he is waived, or traded after the season."""
    if not (about := move["deal"]["guaranteed"]):
        return []
    how = {"yes": lambda part: "all", "no": lambda part: "none", "partly": lambda part: _money(part["amount"])}
    typed = [f"{how[part['guaranteed']](part)} of {part['season']}" for part in about["typed"]]
    said = f"  Guaranteed, as typed: {_list(typed)}."
    if about["not_said"]:
        said += f" Nothing was typed for {_list(about['not_said'])}, so this counts all of it as guaranteed."
    if about["all_counts_from"]:
        said += (
            f" From {_day(about['all_counts_from'])}, waiving him leaves all of this season's pay whatever was typed"
        )
        said += " (rule S17)."
    return [said]


def _maybe_top_up(move: dict) -> list[str]:
    if not move["deal"]["maybe_top_up"]:
        return []
    more = _money(move["deal"]["maybe_top_up"])
    return [
        f"  He may count for {more} more in the tax and apron totals. He does if he signed his two-way deal as a free "
        "agent, and not if he signed it as the team's own draft pick. We don't know which (rule M3)."
    ]


def _two_way_route(move: dict) -> list[str]:
    """Whether the team can move him to a regular deal alone, or he has to agree."""
    if not (his := move["from_two_way"]):
        return []
    alone = "Without his yes, the team can only give him the minimum for exactly what is left of his two-way deal."
    only = f" Only {his['one_source']} says when his two-way deal ends." if his["one_source"] else ""
    likely = "likely " * bool(only)
    said = {
        "option": f"The team can {likely}do this alone, with the option in his two-way deal. He doesn't have to agree.",
        "new deal": f"This is {likely}a new deal, so he has to agree to it. {alone}",
        "not known": f"{alone} We don't know when that ends, so we can't say if he has to agree to this one.",
    }[his["how"]]
    lines = [f"  {said}{only} He skips waivers either way (rule {his['rule']})."]
    if move["most_offer"] or (move.get("data_behind") or move)["verdict"] == "not legal":
        rights = "This counts on the team having no Bird rights to use while his two-way deal runs"
        lines.append(
            f"  {rights}. That is our reading of the CBA, and no source says it outright (rule {his['rule']})."
        )
    return lines


def _with_two_way(lines: list[str], move: dict) -> list[str]:
    """What only matters for a team's own two-way player, around the rest."""
    return [lines[0], *_two_way_route(move), *lines[1:], *_maybe_top_up(move)]


def _name_offer(offer: dict) -> str:
    return f"{_money(offer['salary'])} this season, on a deal of {_seasons(offer['seasons'])}"


def _at_the_very_most(move: dict) -> str:
    up_to = move["most_offer"]["up_to"]
    return f" At the very most it's {_name_offer(up_to)}." if up_to and up_to["salary"] else ""


def _most_offer(move: dict) -> list[str]:
    """What the answer is about when nobody typed a salary."""
    most, deal = move["most_offer"], move["deal"]
    club, name = move["team"]["name"], move["player"]["name"]
    long = f" on a deal of {_seasons(most['asked_seasons'])}" if most["asked_seasons"] else ""
    if most["salary"] is None and "not legal" in move["verdict"]:
        smallest = " Even the smallest offer isn't legal, a minimum deal"
        smallest += f" of {_seasons(deal['seasons'])}" if deal else ""
        smallest += f" at {_money(deal['pays'])}" if deal and deal["pays"] is not None else ""
        cant = {
            "not legal": f"The {club} can't",
            "likely not legal": f"The {club} likely can't",
            "we say not legal": f"We say the {club} can't",
        }[move["verdict"]]
        return [f"{cant} offer {name} anything{long}.{smallest}."]
    if most["salary"] is None:
        return [f"We can't tell what the most is that the {club} can offer {name}{long}.{_at_the_very_most(move)}"]
    sure = {"likely legal": "likely ", "we say legal": "we say "}.get(move["verdict"], "")
    lines = [f"The most the {club} can offer {name} is {sure}{_name_offer(most)}."]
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
            "over his maximum": "That is the most he can be paid",
            "over his old option": "The team turned down his rookie option, so it can't pay him more than that option",
            "offer sheet too big": "An offer sheet can't be bigger for a player with one or two years in the league",
            "over the line": f"A dollar more would put the team over the {line}",
        }[stop["why"]]
        lines.append(f"  {why} (rule {stop['rule']}).")
    return _with_two_way(lines, move)


def _held_up_on(part: dict) -> list[str]:
    return [*map(_doubt, part["unclear"]), *map(_basis, part["rests_on"]), *_our_calls(part)]


def _around_the_most(move: dict) -> list[str]:
    """The most without a new lock, on a later day, and what a bigger offer would depend on."""
    most, lines = move["most_offer"], []
    if without := most["without_lock"]:
        about = {"salary": without["deal"]["pays"], "seasons": without["deal"]["seasons"]}
        how = f"{_way(without['way'])}.{_unsure(without)}"
        lines.append(f"The most it can offer without that lock is {_name_offer(about)}, {how}")
        if any(without[part] != move[part] for part in ("rests_on", "leans")):
            lines += [f"  {line}" for line in _held_up_on(without)]
        lines += [f"  {line}" for line in _lock_if_off(without["lock_if_off"])]
    elif move["lock"] and most["salary"]:
        lines.append("We found no offer that surely avoids that lock, not even a smaller one.")
    if later := most["later"]:
        lines += _later(later)
    if above := most["above"] or most["up_to"]:
        lines += _bigger(above, move)
    return lines


def _unsure(move: dict) -> str:
    return "" if move["verdict"] == "legal" else f" That is {move['verdict']}."


def _later(later: dict) -> list[str]:
    """The same answer for a later day, in short."""
    day, most = _day(later["day"]), later["most_offer"]
    if most["salary"]:
        legal = _legal_if(later["conditions"])
        lines = [f"From {day} the most is {_name_offer(most)}, {_way(later['way'])}{legal}.{_unsure(later)}"]
        lines += [_lock(later["way"], **_how_sure(later["lock"]))] if later["lock"] else []
    else:
        lines = [f"From {day} we can't tell what the most is.{_at_the_very_most(later)}"]
    return [lines[0], *(f"  {line}" for line in [*lines[1:], *_held_up_on(later), *_around_the_most(later)])]


def _how_sure(lock: dict) -> dict:
    return {"avoided_by": lock["may_be_avoided_by"], "depends_on": lock["depends_on"]}


def _bigger(above: dict, move: dict) -> list[str]:
    """What a bigger offer depends on, without what the answer already says it depends on."""
    parts = ("unclear", "rests_on", "leans")
    said = {one.get("what") for one in move["unclear"]}
    new = {part: [one for one in above[part] if one not in move[part]] for part in parts}
    new["unclear"] = [one for one in new["unclear"] if one["what"] not in said]
    why = [f"  {line}" for line in _held_up_on(new)]
    if not move["most_offer"]["salary"]:
        return ["How high it could go also depends on this:", *why] if why else []
    if above["verdict"] == "can't tell":
        up_to = f", up to {_name_offer(above)}" if above["salary"] else ""
        return [f"It may be able to offer more{up_to}, but we can't tell:", *why]
    if not why:
        return [f"A dollar more is {above['verdict']}, for the same reason, so the real limit could be higher."]
    return [f"A dollar more is {above['verdict']}, so the real limit could be higher:", *why]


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
    least = ""
    if way.get("any_years"):
        most, least = "however long he has been in the league, it can't be more than", "at least "
    return {
        DEPENDS: lambda: "it can't pay this, however long he has been in the league",
        "too much": lambda: f"{most} {_most(way)}, so this is {least}{_money(why['by'])} too much",
        "too short": lambda: f"it needs at least {_seasons(way['fewest_seasons'])}, not counting an option",
        "raises too big": lambda: f"pay can only change by {way['most_raise']}% of the first year's pay each year",
        "too long": lambda: f"it allows {_seasons(way['most_seasons'])} at most",
        "not the minimum": lambda: "this isn't a plain minimum deal",
        "barred": lambda: f"not allowed (rule {way['barred_by']})",
        "over the line": lambda: (
            f"the team can't end up over the {line}, and it would be {least}{_money(why['by'])} over"
        ),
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
    if check["about"] == "two-way deal":
        return [_two_way_check(check, move)]
    if check["about"] == "two-way":
        theirs = check["team"]["name"]
        only = f"{name} is on a two-way deal with the {theirs}, so only they can sign him to a regular one"
        return [f"NOT LEGAL: {only} {rule}."]
    if check["about"] == "date":
        if check["rule"] == "L18":
            return [_league_ban(check)]
        if check["rule"] == "L19":
            return [_too_many_seasons(check)]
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
    if check["about"] == "years":
        rules = f"rule{'s' * (len(check['rules']) > 1)} {_list(check['rules'])}"
        return [
            f"NOT LEGAL: which rule stops it depends on how long {name} has been in the league. For some it's {rules}."
        ]
    money = _money(int(check["limit"]))
    by = _money(int(check["by"])) if check["by"] else ""
    said = {
        "under his minimum": f"{name}'s minimum for the rest of this season is {money}, so this is {by} too little",
        "over his maximum": f"the most {name} can be paid is {money}, so this is {by} too much" + _no_help(check),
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
    }
    if check.get("any_years"):
        said |= {
            "under his minimum": f"however long he has been in the league, {name}'s minimum for the rest of this "
            f"season is at least {money}, so this is at least {by} too little",
            "over his maximum": f"however long he has been in the league, {name} can't be paid more than {money}, "
            f"so this is at least {by} too much",
        }
    said = said[why]
    return [f"NOT LEGAL: {said} {rule}."]


NO_HELP = {
    "not his own team": "only the team that has his rights from his last deal can pay him that",
    "needs four seasons": "only on a deal of at least four seasons, not counting an option",
    "needs five seasons": "only on a deal of exactly five seasons from a team with his full Bird rights",
    "changed teams": "not for a player who changed teams after his first four seasons, or in them without a trade",
}


def _won(given: list[dict]) -> str:
    """The awards and their seasons, in the order he won them."""
    return _list([f"{one['award']} in {one['season']}" for one in sorted(given, key=lambda one: one["season"])])


def _no_help(check: dict) -> str:
    """Why awards that are good enough don't give him a higher maximum here."""
    if not (awards := check.get("awards")):
        return ""
    higher = f". His awards ({_won(awards['given'])}) could raise it to {_money(awards['most'])}"
    return f"{higher}, but {NO_HELP[awards['because']]}"


def _by_awards(note: dict, name: str) -> str:
    return (
        f"The most {name} could usually be paid is {_money(note['usual'])}. His own team can go up to "
        f"{_money(note['most'])}, because he has {note['years']} years in the league and was {_won(note['given'])}"
    )


NOTES = {
    "last day": "This is the last day to sign, and only until the team's last game starts",
    "from noon": "This is the day the July freeze ends, so it has to be after noon ET",
    "clears waivers": "He can only sign once he has cleared waivers that day, at 5 p.m. ET",
    "no playoffs": "He was waived after {day}, so he can't play for a new team in the playoffs",
    "ban on two-way": "That this also stops a two-way deal is our reading of the CBA. No source says it outright",
    "written guarantee": "He is still owed more than the limit for a two-way deal, but his contract guaranteed no more "
    "than that. That only a written guarantee counts is our reading, from one real case",
    "any years": "We don't know how long {name} has been in the league, but no number of years changes this answer",
}


def _fix(fix: dict | None, seasons: int) -> list[str]:
    if not fix:
        return []
    shorter = f"{_seasons(fix['seasons'])} instead of {seasons}" if fix["seasons"] < seasons else ""
    change = " and ".join(filter(None, [shorter, f"{_money(fix['less'])} less" if fix["less"] else ""]))
    return [
        f"To make it work, offer {change}. The most the team can pay him for "
        f"{_seasons(fix['seasons'])} is {_money(fix['most'])}, with {_tool(fix)} (rule {fix['rule']})."
        + " First it has to give up its early Bird rights." * fix["steps_down"]
        + "".join(
            f" That would only likely be legal, because it isn't confirmed {fact['what']} (rule {fact['rule']})."
            for fact in fix.get("rests_on", [])
        )
    ]


def _legal_if(conditions: list[dict]) -> str:
    does = {"T15": "first waive a player", "S14": "don't match it"}

    def what(one: dict) -> str:
        only_two_way = one["rule"] == "T15" and one.get("two_way") and not one.get("players")
        if not only_two_way:
            return does[one["rule"]]
        return (
            "first waive a two-way player" if one["two_way"] == 1 else f"first waive {one['two_way']} two-way players"
        )

    said = [f"the {one['name']} {what(one)} (rule {one['rule']})" for one in conditions]
    return f", if {' and '.join(said)}" if said else ""


def _more_on_ban(ban: dict) -> list[str]:
    return [
        f'  The league\'s words: "{ban["words"]}" {ban["link"]}',
        f"  That a ban covers matching is our reading, not confirmed (rule {ban['rule']}).",
    ]


def _match(match: dict) -> list[str]:
    """What his old team can do about an offer sheet, and by when."""
    until, them = {when: _day(day) for when, day in match["until"].items()}, match["team"]["name"]
    ban, sheet = match["ban"], "He is a restricted free agent, so this is an offer sheet"
    if ban and ban["blocks_match"]:
        late = f" That is too late, because they have until {list(until.values())[-1]} at most to match."
        return [
            f"{sheet} (rule {match['rule']}). The {them} can't match it, because {_barred(ban, 'them', 'him')}"
            + late * bool(ban["last_day"]),
            *_more_on_ban(ban),
        ]
    if "in the freeze" in until:
        by = f"until 11:59 p.m. ET on {until['in the freeze']}"
    elif ban and "before noon" in ban["too_late_for"]:
        by = "but only if they get it from noon ET on. Then they have until 11:59 p.m. ET on " + until["from noon"]
    else:
        by = f"until 11:59 p.m. ET on {until['before noon']} if they get it before noon ET"
        by += f", or {until['from noon']} if later"
    said = f"{sheet}. The {them} can keep him by matching it, {by}"
    likely = "likely " * bool(match["rests_on"])
    can = {
        "yes": lambda: f"They could {likely}match it {_way(match['way'])}.",
        "no": lambda: f"As things stand they {likely}can't, because they have no legal way to pay it.",
        "not sure": lambda: " ".join(["We can't tell if they have a way to pay it.", *map(_doubt, match["unclear"])]),
    }[match["can"]]()
    lines = [f"{said} (rule {match['rule']})."]
    if ban:
        starts = f"They can't match it before {_day(ban['first_day'])}"
        lines += [f"  {starts}, because {_barred(ban, 'them', 'him')}", *_more_on_ban(ban)]
    lines += [f"  {can}", *(f"  {_basis(fact)}" for fact in match["rests_on"])]
    lines += [f"  {line}" for line in _also_unconfirmed(match["also_unconfirmed"], "that")]
    lines += [f"  {line}" for line in _by_the_cba(match["by_the_cba"])]
    if match["way"] and match["way"]["new_lock"]:
        lines.append(f"  {_lock(match['way'])}")
    more = _way_if_off(match["way_if_off"]) + _lock_if_off(match["lock_if_off"])
    lines += [f"  {line}" for line in more]
    if match["waives_first"]:
        lines.append("  They would first have to waive a player (rule T15).")
    if match["not_shrunk"]:
        lines.append("  What they match with hasn't shrunk since January 10, unlike for a signing (rule S12).")
    return lines


def _first_day(move: dict) -> list[str]:
    if not (first := move["first_day"]):
        return []
    then = {"legal": "it would be legal", "not legal": "it still wouldn't be legal"}
    then |= {"likely legal": "it would likely be legal", "likely not legal": "it still likely wouldn't be legal"}
    then |= {"we say legal": "we say it would be legal", "we say not legal": "we say it still wouldn't be legal"}
    said = then.get(first["verdict"], "we can't tell if it would be legal")
    waive = _legal_if(first["conditions"]) if _is_legal(first["verdict"]) else ""
    return [f"On {_day(first['day'])} {said}{waive}."]


def _verdict(move: dict) -> list[str]:
    legal = _is_legal(move["verdict"])
    said = [
        f"{move['verdict'].upper()}{_legal_if(move['conditions']) if legal else ''}, checked as of {_day(move['day'])}"
    ]
    if move["assumes_todays_rosters"]:
        said.append("  This assumes today's rosters and contracts stay as they are until then.")
    said += [f"  {_doubt(doubt)}" for doubt in move["unclear"]]
    said += [f"  {_basis(fact)}" for fact in move["rests_on"]]
    said += [f"  {line}" for line in _by_the_cba(move["by_the_cba"])]
    said += [f"  {line}" for line in [*_also_unconfirmed(move["also_unconfirmed"]), *_our_calls(move)]] + [""]
    return said


def _notes(move: dict) -> list[str]:
    said = []
    for note in move["notes"]:
        about = {"day": _day(note["day"]) if note.get("day") else "", "name": move["player"]["name"]}
        what = _by_awards(note, about["name"]) if note["note"] == "awards" else NOTES[note["note"]].format(**about)
        said.append(f"{what} (rule {note['rule']}).")
    return said


def _two_way_deal(move: dict) -> list[str]:
    """Signing him to a two-way deal, which nothing has to pay for."""
    deal, name, club = move["deal"], move["player"]["name"], move["team"]["name"]
    said = [
        f"The {club} sign {name} to a two-way deal for {_seasons(deal['seasons'])}"
        + ", the last one an option" * deal["option"]
        + "."
    ]
    lines = [line for check in move["checks"] for line in _check(check, move)] + _notes(move) + _first_day(move)
    if after := move["after"]:
        lock = move["lock"]
        lines.append(
            "It takes no cap room and no exception" + " and brings no new lock" * (not lock) + ", because his pay "
            "doesn't count for the cap, the tax or the aprons (rule L14)."
        )
        if lock:
            by_s13 = {"locks_under": lock["line"], "lock_rule": lock["rule"]}
            lines.append(_lock(by_s13, depends_on=lock["depends_on"]))
        if not move["conditions"]:
            lines.append(f"The team has an open two-way spot. After this it has {after['two_way']} of 3 (rule T15).")
        when = "this season" if deal["whole_season"] else "the rest of this season"
        lines.append(f"He is paid {_money(deal['pays'])} for {when} (rule L14).")
        lines.append(_when_traded(deal))
        lines.append(_after(after, next(check for check in move["checks"] if check["about"] == "roster")))
    return [*said, *(f"  {line}" for line in lines), ""]


def _when_traded(deal: dict) -> str:
    """Rule T11, and T10 if the trade deadline comes first."""
    if not (deadline := deal["after_deadline"]):
        return f"He can be traded from {_day(deal['tradeable_from'])} (rule T11)."
    until = "this season" if deal["seasons"] == 1 else "until the team's season is over"
    return f"He can't be traded {until}, because his 30 days end after the {_day(deadline)} deadline (rules T10, T11)."


def _two_way_check(check: dict, move: dict) -> str:
    name, club = move["player"]["name"], move["team"]["name"]
    said = {
        "too long": lambda: f"a two-way deal can cover {_seasons(check['most'])} at most",
        "option": lambda: "a two-way deal can't have an option",
        "too late": lambda: f"nobody can sign a two-way deal after {_day(check['last_day'])}",
        "on waivers": lambda: (
            f"{name} is on waivers, so other teams can only claim him. The first day he could sign is "
            f"{_day(check['first_day'])}"
        ),
        "too many years": lambda: (
            f"a player needs fewer than four years in the league for the whole of a two-way deal, and {name} has "
            f"{check['years']} now"
        ),
        "draft rights": lambda: f"the {check['holder']} hold {name}'s draft rights, so only they can sign him",
        "offer sheet": lambda: (
            f"{name} is a restricted free agent of the {check['holder']}. Another team can only sign him with an offer "
            "sheet, and that can't be a two-way deal"
        ),
        "too much guaranteed": lambda: (
            f"the {club} {'waived ' + name if check['did'] == 'waived' else 'traded ' + name + ' away'} this season "
            f"with {_money(check['guaranteed'])} of his pay guaranteed. Over about {_money(check['printed'])} they "
            f"can't give him a two-way deal until {_day(check['first_day'])}"
        ),
        "required offer": lambda: (
            f"{name} is a second-round pick who signed the one-season offer the {check['holder']} had to make him, and "
            f"they waived him. Only they can give him a two-way deal until {_day(check['first_day'])}"
        ),
        "big deal": lambda: (
            f"{name} was let go this season from a deal bigger than the full mid-level exception, so a team over the "
            "first apron, or one that used the taxpayer mid-level, can't sign him"
        ),
    }[check["why"]]()
    return f"{_not_legal(check)}: {said} (rule {check['rule']})."


def signing(move: dict) -> list[str]:
    said, legal, way = _verdict(move), _is_legal(move["verdict"]), move["way"]
    if move["deal"] and move["deal"]["two_way"]:
        return said + _two_way_deal(move)
    if not move["deal"]:
        said += [*_most_offer(move), *_around_the_most(move), ""] if move["most_offer"] else []
        barred = [f"  {line}" for check in move["checks"] for line in _check(check, move)]
        return [*said, *barred, *[""] * bool(barred)]
    checks = {check["about"]: check for check in move["checks"]}
    broken = any("broken" in check["result"] for check in move["checks"])
    lines = [line for check in move["checks"] for line in _check(check, move)]
    lines += _notes(move)
    if way and not broken:
        lines.append(f"{'It works' if legal else 'The money works'} {_way(way)}.")
        lines += [_lock(way, **_how_sure(move["lock"]))] if move["lock"] else []
        lines += _way_if_off(move["way_if_off"]) + _lock_if_off(move["lock_if_off"])
        for other in move["other_ways"]:
            lines.append(f"Another way: {_way(other)}.")
            lines += [f"  {_lock(other)}"] if other["new_lock"] else []
        if move["more_ways"]:
            more = move["more_ways"]
            lines.append(
                f"{more} more way{'s' * (more > 1)} would work. --all-ways shows {'them' if more > 1 else 'it'}."
            )
    elif move["tried"] and not way:
        no_way = "not legal" in move["verdict"] and all(way["result"] == "broken" for way in move["tried"])
        nothing = f"{move['verdict'].upper()}: the team has no way to pay this."
        if any(check["about"] == "years" for check in move["checks"]):
            nothing = "For the rest, the team has no way to pay this."
        lines.append(nothing if no_way else "No way surely works.")
        lines += map(_tried, move["tried"])
    if move["match"] and not broken:
        lines += _match(move["match"])
    lines += _fix(move["fix"], move["deal"]["seasons"])
    lines += _first_day(move) if not move["most_offer"] else []
    if move["after"]:
        lines.append(_after(move["after"], checks["roster"]))
    lines += _around_the_most(move) if move["most_offer"] else []
    said += [*(_most_offer(move) if move["most_offer"] else _offer(move)), *(f"  {line}" for line in lines), ""]
    left_out = "; ".join(f"{part['what']} (rule {part['rule']})" for part in move["not_counted_yet"])
    return [*said, f"Not counted yet: {left_out}.", ""]
