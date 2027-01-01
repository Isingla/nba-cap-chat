"""Turn several moves in a row into words: what each one builds on, where it stopped, and where every team started and
ended. Every number comes from the answer. Nothing is worked out here."""

from collections.abc import Callable

from .facts import SECOND
from .pick_trades import ROUNDS
from .sheet import LINE_NAMES
from .signing import MINIMUM
from .signing_words import RIGHTS, TOOLS, _seasons
from .words import TOTAL_NAMES, _day, _distance, _list, _money

LABEL, AMOUNT = 40, 24
NO_PAY = "The report doesn't say what he's paid"
CARRIED = {"T3": "its trade exception"}
CATEGORIES = ("owns", "owes", "depends", "unclear", "taken_away")


def summary(scenario: dict) -> list[str]:
    """How the whole line of moves came out, in one line."""
    count, stopped = scenario["moves"], scenario["stopped_at"]
    if not stopped:
        return [f"{count} moves in a row, each checked from where the one before it left the teams.", ""]
    at, last = stopped["move"], count
    why = "something in it has to be cleared up first" if stopped["why"] == "question" else f"it's {stopped['why']}"
    rest = {0: "", 1: f" Move {last} wasn't checked."}.get(last - at, f" Moves {at + 1} to {last} weren't checked.")
    return [f"{count} moves in a row. It stops at move {at}, because {why}.{rest}", ""]


def before_a_move(move: dict, answer: dict) -> list[str]:
    said = [f"MOVE {move['number']} OF {answer['scenario']['moves']}"]
    for on in move["builds_on"]:
        number, verdict = on["move"], on["verdict"]
        if on["left_out"]:
            said.append(
                f'  Move {number} isn\'t counted here. It came out as "{verdict}", with no way to say what it does.'
            )
            continue
        if on["pay_not_reported"]:
            name = answer["moves"][number - 1]["player"]["name"]
            said.append(
                f"  This builds on move {number}, which counts {name} at the most the team could pay him. "
                f"{NO_PAY}. If it's less, this answer can change."
            )
        if on["may_lock"]:
            line = LINE_NAMES[on["may_lock"]]
            said.append(
                f"  This builds on move {number}, which may have locked the team under the {line}. Whether it did can "
                "change this answer."
            )
        if verdict != "legal":
            said.append(f'  This builds on move {number}, which is only "{verdict}". If that changes, so can this.')
        elif on["if_pay_is_off"]:
            said.append(f"  This builds on move {number}. Pay that isn't confirmed could change what that one uses.")
    return said


def after_a_move(move: dict, count: int) -> list[str]:
    """What the next moves take from one we couldn't settle."""
    way = move.get("counted_as")
    if not way or move["number"] == count:
        return []
    name = f"its {RIGHTS[way['rights']]}" if way.get("rights") else {**TOOLS, **CARRIED}[way["rule"]]
    said = f"The next moves count {move['player']['name']} as paid with {name} (rule {way['rule']})."
    return [f"{said} Of the ways that may work, it limits the team least.", ""]


def start_and_end(answer: dict) -> list[str]:
    """Each team's cap sheet at the end, beside where it started."""
    before = {sheet["team"]["id"]: sheet for sheet in answer["started_from"]}
    waive = {one["team"]["id"]: one for one in answer["scenario"]["still_to_waive"]}
    said = []
    for sheet in answer["cap_sheets"]:
        if start := before.get(sheet["team"]["id"]):
            said += [_row(sheet["team"]["name"], "Start", "End").strip(), *_team(start, sheet)]
            said += _still_to_waive(waive.get(sheet["team"]["id"])) + [""]
    for move in answer["moves"]:
        if said and not move["left_out"] and (one := move.get("reported")) and one.get("salary", 0) is None:
            said.append(f"The end counts {one['player']['name']} at the most the team could pay him. {NO_PAY}.")
    first, last = answer["scenario"]["started_on"], answer["scenario"]["ended_on"]
    if said and first != last:
        said.append(f"Start is {_day(first)} and end is {_day(last)}, so an exception can have run out in between.")
    return [*said, "These moves are made up. The real rosters stay as they are.", ""] if said else []


def _row(name: str, start: str, end: str) -> str:
    return f"  {name:<{LABEL}}{start:>{AMOUNT}}{end:>{AMOUNT}}"


def _team(start: dict, end: dict) -> list[str]:
    def row(name: str, say: Callable[[dict], str]) -> str:
        return _row(name, say(start), say(end))

    said = [
        row("Players", lambda s: str(len(s["players"]))),
        row("Two-way players", lambda s: str(len(s["two_way"]))),
        row("Dead money", lambda s: _total(s["dead_money_total"])),
        *(row(name, lambda s, key=key: _total(s[key])) for key, name in TOTAL_NAMES.items()),
    ]
    for i, line in enumerate(end["lines"]):
        said.append(row(line["name"].capitalize(), lambda s, i=i: _to_line(s, i)))
    said += [row("Luxury tax bill", _bill), row("Locked under", _locked), row("Cap room", _room)]
    return said + _exceptions(start, end) + _picks(start, end) + _came_and_left(start, end)


def _total(total: dict) -> str:
    return _money(total["amount"]) if total["amount"] is not None else f"at least {_money(total['at_least'])}"


def _to_line(sheet: dict, i: int) -> str:
    line = sheet["lines"][i]
    return "can't tell" if line["side"] == "unknown" else _distance(line, sheet[line["compared_with"]])


def _bill(sheet: dict) -> str:
    bill = sheet["tax_bill"]
    if not bill or bill["amount"] is None:
        return "can't tell"
    return "none" if bill["amount"] == 0 else f"about {_money(bill['amount'])}"


def _locked(sheet: dict) -> str:
    lock = sheet["hard_cap"]
    if lock["by_promise"]:
        return "we say second, or first" if lock["status"] == "unknown" else f"we say {LINE_NAMES[SECOND]}"
    return {"unknown": "we don't know", "not locked": "no line"}.get(lock["status"]) or LINE_NAMES[lock["line"]]


def _room(sheet: dict) -> str:
    room = sheet["cap_room"]
    return {"room": _money(room.get("amount")), "unknown": "can't tell"}.get(room["status"], "none")


def _exceptions(start: dict, end: dict) -> list[str]:
    """The ones the team had at the start or has at the end. A team has one of each kind, but several trade ones."""
    if "unknown" in (start["exceptions"]["status"], end["exceptions"]["status"]):
        return ["  We don't know which exceptions it has left."]

    def listed(sheet: dict) -> dict[tuple[str, str, str | None], str]:
        found = {}
        for one in sheet["exceptions"]["list"]:
            is_trade, gone = one["exception"] == "trade", one["status"] == "not available"
            amount = {"used up": "used up", "not available": "none"}.get(one["status"]) or _money(one["amount"])
            if one["unclear"] and amount != "none":  # the amount, or if it's there at all
                amount = f"{amount}, not sure"
            if one["lost"]:
                amount = "none"
            if not (is_trade and gone):
                key = (one["exception"], one["detail"], one["expires"]) if is_trade else (one["exception"], "", None)
                found[key] = amount
        return found

    had, has = listed(start), listed(end)
    said = []
    for key in dict.fromkeys([*had, *has]):
        before, after = had.get(key, "none"), has.get(key, "none")
        if {before, after} <= {"none", "used up"} and before == after:
            continue
        kind, detail, _ = key
        name = f"Trade exception{f' ({detail})' if detail else ''}" if kind == "trade" else kind.capitalize()
        if len(name) >= LABEL:
            said.append(f"  {name}")
            name = ""
        said.append(_row(name, before, after))
    return said


def _picks(start: dict, end: dict) -> list[str]:
    """Only the picks that changed hands, or whose owner now depends on something."""
    if "unknown" in (start["picks"]["status"], end["picks"]["status"]):
        return ["  We don't know which draft picks it has."]
    team = end["team"]["id"]

    def listed(sheet: dict) -> dict[tuple, str]:
        words = {"owns": "has it", "owes": "owes it", "depends": "depends on the draft", "unclear": "unclear"}
        return {
            (pick["year"], pick["round"], pick["from"]["id"], pick["from"]["name"]): words.get(part, "taken away")
            for part in CATEGORIES
            for pick in sheet["picks"][part]
        }

    had, has = listed(start), listed(end)
    said = []
    for key in sorted({*had, *has}):
        before, after = had.get(key, "doesn't have it"), has.get(key, "doesn't have it")
        if before != after:
            year, round_, id_, whose = key
            name = f"{year} {ROUNDS[round_]}, {'its own' if id_ == team else whose}"
            said.append(_row(name, before, after))
    return said


def _came_and_left(start: dict, end: dict) -> list[str]:
    def everyone(sheet: dict) -> dict[str, str]:
        return {p["player"]: p["name"] for p in (*sheet["players"], *sheet["two_way"])}

    had, has = everyone(start), everyone(end)
    came = [name for id_, name in has.items() if id_ not in had]
    left = [name for id_, name in had.items() if id_ not in has]
    return [f"  {word}: {_list(names)}" for word, names in (("Came", came), ("Left", left)) if names]


def _still_to_waive(one: dict | None) -> list[str]:
    if not one:
        return []
    kinds = ("players", "player"), ("two_way", "two-way player")
    many = [f"{one[key]} {word}{'s' * (one[key] > 1)}" for key, word in kinds if one[key]]
    return [f"  Still has to waive {_list(many)} (rule {one['rule']}). The numbers above count them until then."]


# Trades and signings that were reported


def reported_move(move: dict) -> list[str]:
    if not (one := move.get("reported")):
        return []
    said = [f"Reported by {one['reporter']} on {_day(one['reported_on'])}: {one['link']}", f"  {one['note']}."]
    if one["kind"] == "sign" and one["salary"] is None:
        said.append(f"  {NO_PAY}. So this checks the most the team could offer him, not what he agreed to.")
    elif one["kind"] == "sign":
        said.append("  Our list doesn't have raises, bonuses or options, so this is checked without them.")
    return [*said, ""]


def _reported_signing(one: dict) -> list[str]:
    name, day = one["player"]["name"], _day(one["reported_on"])
    pay = ""
    if one["salary"] is not None:
        amount = "his minimum" if one["salary"] == MINIMUM else _money(one["salary"])
        pay = f", at {amount} this season,"
    now = "is on a two-way deal with them" if one["two_way"] else "has no team"
    return [
        f"On the real rosters {name} {now}. A deal of {_seasons(one['seasons'])} with the {one['team']['name']}"
        f"{pay} was reported on {day}. It isn't official yet, so the details could change.",
        f"  From {one['reporter']}: {one['link']}",
        *([f"  {NO_PAY}."] if one["salary"] is None else []),
        f"  To add it as a made-up move: cap reported {one['id']}",
        "",
    ]


def reported_notes(answer: dict) -> list[str]:
    """For people who asked about someone in one. The answer itself goes by the real rosters."""
    said = []
    for one in answer["reported"]:
        if one["kind"] == "sign":
            said += _reported_signing(one)
            continue
        moves = [f"{p['name']} to the {p['to']['name']}" for p in one["players"]]
        said.append(f"Reported, not official yet: a trade with {_list(moves)}.")
        said.append(f"  From {one['reporter']} on {_day(one['reported_on'])}: {one['link']}")
        said.append(f"  Everything here starts from the teams they are on now. {one['note']}.")
        said += [f"  To add it as a made-up move: cap reported {one['id']}", ""]
    return said
