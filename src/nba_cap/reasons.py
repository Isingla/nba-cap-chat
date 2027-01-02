"""The reason for a trade's verdict in a few words, such as "Gulls take back $2.10M too much".

It reads the finished answer and works nothing out. The reason that matters most comes first, and every other one is
behind it. Money is short here: what someone is over by rounds up and what he has left rounds down, so that nobody goes
by a number that isn't enough. The exact dollars are in the checks.
"""

import re
from collections.abc import Callable
from datetime import date

from .facts import SECOND
from .limits import BROKEN, CANT_TELL, LIKELY_BROKEN, WE_SAY_BROKEN
from .pick_trades import and_

LINES = {"first_apron": "1st apron", "second_apron": "2nd apron"}
MILLION = 10**6
SURE = (BROKEN, LIKELY_BROKEN, WE_SAY_BROKEN)
# What matters most. A day nobody can trade on comes first, then a player who can't go at all, then money. A wait that
# ends by itself comes last.
NO_TRADES, CANT_GO, MONEY, THE_REST, HAS_TO_WAIT = range(5)
MONEY_CHECKS = ("salary matching", "hard cap", "next season")
NOT_SURE = {BROKEN: "", LIKELY_BROKEN: ", but that isn't confirmed", WE_SAY_BROKEN: ", by our own call on one rule"}
OUR_CALL = "It rests on our own call on one unclear rule"
TWO_CALLS = "It needs more than one of our own calls on unclear rules"
# After a team's name, which takes a plural
VERBS = {"doesn't": "don't", "gives": "give", "gets": "get", "deals": "deal", "sends": "send", "has": "have"}
VERBS |= {"isn't": "aren't", "holds": "hold", "used": "used", "is": "are"}
# What starts the part of a longer sentence that a few words can do without. Why he counts for less has to stay
EXTRA = "which |when |where |whichever |two drafts|and in a trade|(?<!counts for less, )because "
SENTENCE_ENDS = r"(?<=[a-z0-9)]{2})\."  # not the period in "P. J." or "Jr."
# On screen we never say "exception" (CONTEXT.md)
ON_SCREEN = (
    (r"(an )?injured player exception", "free agent money for an injured player"),
    (r"(the )?(full |room |taxpayer |disputed )?(mid-level|bi-annual)( exception)?", "free agent money"),
    (r"trade exception(s?)", "trade credit"),
    (r"exceptions?", "trade credit or free agent money"),
    (r"second apron", "2nd apron"),
    (r"first apron", "1st apron"),
)


def reason(move: dict, names: Callable[[str], str]) -> dict:
    """The one that matters most, with the rest in others. names gives a team's short name."""
    verdict = move["verdict"]
    if "not legal" in verdict:
        found = _broken(move, names)
    elif verdict == CANT_TELL:
        found = _open(move, names)
    else:
        found = [*_our_call(move), *_not_confirmed(move, names), *_conditions(move)] or [_works(move)]
    first, *others = list({one["text"]: one for one in found}.values())
    return first | {"others": others}


def if_data_is_behind(found: dict, verdict: str) -> dict:
    """The same when the data lacks something the verdict could depend on. verdict is what it was without that."""
    if verdict == "not legal":
        return found | {"text": found["text"] + NOT_SURE[LIKELY_BROKEN]}
    missing = _one("Not confirmed: our data doesn't have everything yet that could change this") | {"others": []}
    if verdict == "legal":
        return missing | {"others": [{k: v for k, v in found.items() if k != "others"}, *found["others"]]}
    return found


def _one(text: str, rule: str | None = None, team: dict | None = None, amount: int | None = None) -> dict:
    return {"text": text[0].upper() + text[1:], "rule": rule, "team": team and team["team"]["id"], "amount": amount}


def _over(amount: int) -> str:
    """Rounded up, so that fixing this much is always enough."""
    if amount >= MILLION - 1000:
        return f"${-(-amount // 10**4) / 100:.2f}M"
    return f"${-(-amount // 1000)}K" if amount >= 1000 else f"${amount}"


def _left(amount: int) -> str:
    """Rounded down, so that nobody is told they can spend more than they can."""
    if amount >= MILLION:
        return f"${amount // 10**4 / 100:.2f}M"
    return f"${amount // 1000}K" if amount >= 1000 else f"${amount}"


def _day(text: str, move: dict) -> str:
    day = date.fromisoformat(text)
    return f"{day:%B} {day.day}{f', {day.year}' * (day.year != int(move['day'][:4]))}"


# Not legal


def _broken(move: dict, names: Callable[[str], str]) -> list[dict]:
    found = []
    for check in move["checks"]:
        if check["about"] == "trade deadline":
            said = "The trade deadline has passed"
        else:
            said = f"Nobody can make a trade until {_day(check['first_day'], move)}"
        found.append(((0, NO_TRADES, 0), _one(said, check["rule"])))
    for team in move["teams"]:
        for check in team["checks"]:
            if (sure := check["result"]) not in SURE:
                continue
            kind, one = _check(check, team, names(team["team"]["id"]), move)
            one["text"] += NOT_SURE[sure]
            found.append(((SURE.index(sure), kind, -(one["amount"] or 0)), one))
    return [one for _, one in sorted(found, key=lambda pair: pair[0])]


def _check(check: dict, team: dict, name: str, move: dict) -> tuple[int, dict]:
    about, rule = check["about"], check.get("rule")
    if about in MONEY_CHECKS:
        return _money(check, team, name, move)
    if about == "trade date":
        kind = HAS_TO_WAIT if check["first_day"] else CANT_GO
        return kind, _one(_cant_go(check, move), rule, team)
    if about == "option":
        return CANT_GO, _one(f"{check['name']}'s option can't be picked up in this trade", rule, team)
    if about == "roster":
        extra = check["too_many"] + check["too_many_two_way"]
        return THE_REST, _one(f"{name} would have {extra} player{'s' * (extra > 1)} too many", rule, team)
    if about == "cash":
        said = f"{name} can only {check['way']} {_left(check['left'])} more in cash this season"
        return THE_REST, _one(said if check["left"] else f"{name} can't {check['way']} any more cash", rule, team)
    if years := check.get("years"):
        first, second = years[0]
        return THE_REST, _one(f"{name} could have no first-round pick in {first} or {second}", rule, team)
    return THE_REST, _one(_short(check["what"], name), rule, team)


def _money(check: dict, team: dict, name: str, move: dict) -> tuple[int, dict]:
    if check["about"] != "salary matching":
        least, later = "at least " * check["at_least"], " next season" * (check["about"] == "next season")
        said = f"{name} would be {least}{_over(check['over_by'])} over the {LINES[check['line']]}{later}"
        return MONEY, _one(said, check["rule"], team, check["over_by"])
    if wait := check["combine_wait"]:
        last = next(player for player in wait["players"] if player["first_day"] == wait["first_day"])
        said = f"{last['name']} can't be combined with another player until {_day(wait['first_day'], move)}"
        return HAS_TO_WAIT, _one(said, wait["rule"], team)
    together = next((way for way in check["tried"] if way["rule"] == "T4"), None)
    if together and together["over_that_by"] and together["too_much_by"] == 0:
        said = f"{name} can't combine salaries while over the {LINES[SECOND]}"
        return MONEY, _one(said, "T4", team)
    averaged = any(player["fits_at"] for player in team["counts"])  # then one number can't say how much less
    rule = next((way["rule"] for way in check["tried"]), "T2")
    if not check["take_back_less"] or averaged:
        return MONEY, _one(f"{name} take back too much salary", rule, team)
    least = "at least " * check["at_least"]
    said = f"{name} take back {least}{_over(check['take_back_less'])} too much"
    return MONEY, _one(said, rule, team, check["take_back_less"])


def _cant_go(check: dict, move: dict) -> str:
    """Why this player can't be in the trade."""
    name, by, why = check["name"], check.get("by"), check["why"]
    until = f" until {_day(check['first_day'], move)}" if check["first_day"] else ""
    if why == "deal could end":
        return f"{name}'s deal could end this season"
    if why == "offer sheet":
        return f"{name} can't go to the {check['offer_from']} for a year"
    if why == "still in the playoffs":
        return f"{name}'s team is still in the playoffs"
    if why == "too many two-way seasons":
        return f"{name} can't have another two-way season with the {by}"
    if why == "barred by the league":
        return f"The league barred the {by} from getting {name}"
    return f"The {by} can't get {name} back{until or ' yet'}" if by else f"{name} can't be traded{until}"


# Can't tell


def _open(move: dict, names: Callable[[str], str]) -> list[dict]:
    if len(move["leans"]) > 1:
        return [_one(TWO_CALLS, move["leans"][0]["rule"])]
    found = [((NO_TRADES, 0), _one(_unknown(doubt, "the league"), doubt["rule"])) for doubt in move["unclear"]]
    for place, team in enumerate(move["teams"]):
        name, in_checks = names(team["team"]["id"]), []
        for check in team["checks"]:
            kind = MONEY if check["about"] in MONEY_CHECKS else THE_REST
            in_checks += [(kind, doubt) for doubt in check.get("unclear", ())]
        seen = [doubt for _, doubt in in_checks]
        others = [(CANT_GO, doubt) for doubt in team["unclear"] if doubt not in seen]
        for kind, doubt in (*in_checks, *others):
            found.append(((kind, place), _one(_unknown(doubt, name), doubt["rule"], team)))
    return [one for _, one in sorted(found, key=lambda pair: pair[0])]


def _unknown(doubt: dict, name: str) -> str:
    what = _short(doubt["what"], name)
    asks = doubt["missing_fact"] or what.lower().startswith("whether ")
    return f"We don't know {what[0].lower() + what[1:] if what.startswith('Whether') else what}" if asks else what


# Legal, likely legal and we say legal


def _our_call(move: dict) -> list[dict]:
    return [_one(OUR_CALL, lean["rule"]) for lean in move["leans"]] if "we say" in move["verdict"] else []


def _not_confirmed(move: dict, names: Callable[[str], str]) -> list[dict]:
    facts = [(team, fact) for team in move["teams"] for fact in team["rests_on"]] if move["verdict"] != "legal" else []
    found = []
    for team, fact in facts:
        what = _short(re.sub(r"^(whether|that|if) | is right$", "", fact["what"]), names(team["team"]["id"]))
        found.append(_one(f"Not confirmed: {what}", fact["rule"], team))
    return found


def _conditions(move: dict) -> list[dict]:
    said = []
    for one in move["conditions"]:
        what, name = one["what"], one["name"]
        if what == "gives up some of his trade bonus":
            much = "all" if one["whole"] else _over(one["amount"])
            text = f"{name} gives up {much} of his trade bonus"
        elif what in ("picks up", "turns down"):
            text = f"{name}'s {one['option']} is {'picked up' if what == 'picks up' else 'turned down'}"
        elif "team" in one:
            count = one["players"] + one["two_way"]
            text = f"the {name} first waive {'a player' if count == 1 else f'{count} players'}"
        else:
            text = f"{name} agrees to it"
        said.append({"text": f"Only if {text}", "rule": one["rule"], "team": one.get("team"), "amount": None})
    return said


def _works(move: dict) -> dict:
    teams = move["teams"]
    paid = any(not player["two_way"] for team in teams for player in team["sends"])
    kinds = {asset["kind"] for team in teams for asset in team["sends_assets"]}
    parts = ["salaries"] * paid + ["picks"] * bool(kinds & {"pick", "swap"}) + ["cash"] * ("cash" in kinds)
    who = "both teams" if len(teams) == 2 else f"all {len(teams)} teams"
    fits = "fits" if parts == ["cash"] else "fit"
    return _one(f"The {and_(parts)} {fits} the rules for {who}" if parts else f"It breaks no rule for {who}")


def _short(what: str, name: str) -> str:
    """The first part of a longer sentence about "it", with the team's name in place of that."""
    said = re.split(rf"{SENTENCE_ENDS} |: |, (?:{EXTRA})| \(", what)[0]
    said = re.sub(rf"{SENTENCE_ENDS}$", "", said).replace(" to swap for it", " to swap")
    said = re.sub(r"(up its rights to) .+(?:,| and ).+", r"\1 several players", said)
    said = re.sub(r"\bit has$", f"the {name} have", said)
    for old, new in ON_SCREEN:
        said = re.sub(rf"\b{old}\b", new, said)
    its = re.search(r"^(?:(?:whether|how much cash|how much is left of|that|if|which \w+) )?\b(it|its)\b", said)
    if not its:
        return said
    lead, rest = said[: its.start(1)], said[its.end() + 1 :]
    team = f"the {name}" if lead or its[1] == "its" else name
    if its[1] == "its":
        return f"{lead}{team}'{'s' * (not name.endswith('s'))} {rest}"
    rest = re.sub(r"\b(and |only )?(\S+)", lambda verb: (verb[1] or "") + VERBS.get(verb[2], verb[2]), rest, count=1)
    rest = re.sub(r"\band (only )?(\S+)", lambda verb: f"and {verb[1] or ''}{VERBS.get(verb[2], verb[2])}", rest)
    return f"{lead}{team} {rest.replace(', and it has ', ', and they have ').replace(' its ', ' their ')}"
