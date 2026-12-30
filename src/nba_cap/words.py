"""Turn an answer into words. Every number comes from the answer. Nothing is worked out here."""

from datetime import date

from .sheet import LINE_NAMES

MOST_CHOICES = 10
TOTAL_NAMES = {"team_salary": "Team salary", "tax_salary": "Tax salary", "apron_salary": "Apron salary"}
TOTAL_NOTES = {
    "team_salary": "players, dead money and holds, compared with the cap",
    "tax_salary": "without holds, plus top-ups for young minimum players, compared with the tax",
    "apron_salary": "tax salary plus unlikely bonuses and open offers, compared with both aprons",
}
LINE_WORDS = {"team_salary": "cap", "tax_salary": "tax", "apron_salary": "apron"}
FACTS = {
    "cap_hit": "salary",
    "unlikely_bonus": "unlikely bonuses",
    "min_top_up": "minimum top-up",
    "hold": "hold",
    "offer": "offer",
}
WIDTH = 34


def _day(text: str) -> str:
    day = date.fromisoformat(text)
    return f"{day:%B} {day.day}, {day.year}"


def _money(amount: int | None) -> str:
    return "missing" if amount is None else f"${amount:,}"


def _row(name: str, amount: str, note: str = "") -> str:
    return f"  {name:<{WIDTH}}{amount:>14}  {note}".rstrip()


def _terms(contract: dict) -> str:
    """The parts of a contract that mean he may not be paid it."""
    guaranteed = contract["guaranteed"]
    sure = {None: "", "yes": "", "no": "not guaranteed"}.get(guaranteed, f"guaranteed: {guaranteed}")
    return ", ".join(part for part in (contract["option"], sure) if part)


def _extras(player: dict) -> str:
    """What he adds to the tax or apron totals on top of his salary, so a reader can follow them."""
    bonus, top_up = player["unlikely_bonus"], player["min_top_up"]
    said = []
    if bonus != 0:
        said.append("unlikely bonuses missing" if bonus is None else f"{_money(bonus)} more in unlikely bonuses")
    if top_up != 0:
        said.append("top-up missing" if top_up is None else f"{_money(top_up)} top-up")
    return ", ".join(said)


def _total(name: str, total: dict, note: str) -> str:
    amount = _money(total["amount"]) if total["amount"] is not None else f"at least {_money(total['at_least'])}"
    return f"  {name:<{WIDTH - 9}}{amount:>23}  {note}".rstrip()


def _distance(line: dict, total: dict) -> str:
    if line["side"] == "unknown":
        return f"can't tell, {'a salary' if total['missing'][0]['fact'] == 'cap_hit' else 'an amount'} is missing"
    if line["side"] == "at":
        return "exactly on the line"
    at_least = "at least " if line["room"] is None else ""
    return f"{line['side']} by {at_least}{_money(abs(line['room_at_most']))}"


def _hard_cap(hard_cap: dict, rules: dict) -> list[str]:
    if hard_cap["status"] == "unknown":
        return ["We don't know if this team is locked under an apron."]
    if hard_cap["status"] == "not locked":
        return ["Not locked under an apron."]
    said = [f"Locked under the {LINE_NAMES[hard_cap['line']]} until {_day(hard_cap['until'])}. It can't go over it."]
    for cause in hard_cap["causes"]:
        rule = f"rule {cause['rule']}, {rules[cause['rule']]['name']}"
        said.append(f"  Why ({LINE_NAMES[cause['line']]}): {cause['cause']} on {_day(cause['date'])} ({rule})")
    return said


def _hold_note(hold: dict) -> str:
    offer = f", {_money(hold['offer'])} offer counts toward the aprons" if hold["offer"] else ""
    return f"unsigned, {hold['kind']}{offer}"


def _holds(sheet: dict) -> list[str]:
    listed, spots = sheet["holds"]["list"], sheet["empty_spots"]
    if not listed and not spots["count"]:
        return []
    said = ["Holds, which use up cap room"]
    said += [_row(h["name"], _money(h["amount"]), _hold_note(h)) for h in listed]
    if spots["count"]:
        said.append(_row("Empty roster spots", _money(spots["amount"]), f"{spots['count']} short of 12 players"))
    return [*said, ""]


ROOM_MISSING = {
    "holds": "whether it holds unsigned players",
    "exceptions": "which exceptions it has left",
    "disputed exceptions": "how big a disputed exception is",
}


def _cap_room(room: dict) -> str:
    if room["status"] == "unknown":
        missing = " or ".join(ROOM_MISSING.get(what, what) for what in room["missing"])
        return f"Cap room: can't tell. We don't know {missing}."
    if room["status"] == "room":
        lost = " That is as much as its unused exceptions or more, so it has lost those." * bool(
            room["exceptions_count"]
        )
        tie = " They add up to exactly the same, and our reading of that case isn't confirmed." * room["exact_tie"]
        return f"Cap room: {_money(room['amount'])}.{lost}{tie * bool(room['exceptions_count'])}"
    if room["if_given_up"]:
        return (
            f"Cap room: none. It is {_money(room['under_cap_by'])} under the cap, but its unused exceptions "
            f"add up to {_money(room['exceptions_count'])} and fill that. "
            f"Giving them up would open {_money(room['if_given_up'])}."
        )
    if room["under_cap_by"]:
        return "Cap room: none. It is under the cap, but its unused exceptions fill the gap."
    return "Cap room: none."


def _exception(exception: dict) -> str:
    name = "trade exception" if exception["exception"] == "trade" else exception["exception"]
    about = [exception[part].rstrip(".") for part in ("detail", "unclear") if exception[part]]
    if exception["status"] in ("used up", "not available"):
        return _row(name.capitalize(), exception["status"].replace("not available", "none"), ". ".join(about))
    notes = [f"until {_day(exception['expires'])}"]
    if exception["status"] == "asked for":
        notes.append("asked for, not granted")
    if exception["lost"]:
        notes.append("lost, because the team has cap room")
    elif exception["blocked_by"]:
        notes.append(f"can't be used while over the {LINE_NAMES[exception['blocked_by']]}")
    elif exception["locks_under"]:
        notes.append(f"using it locks the team under the {LINE_NAMES[exception['locks_under']]}")
    return _row(name.capitalize(), _money(exception["amount"]), ". ".join([", ".join(notes), *about]))


def _exceptions(exceptions: dict) -> list[str]:
    if exceptions["status"] == "unknown":
        return ["We don't know which exceptions this team has left.", ""]
    if not exceptions["list"]:
        return ["No exceptions left.", ""]
    shrunk = "  All but trade and disabled player exceptions have shrunk since January 10 (rule S12). Less is left."
    return ["Exceptions", *map(_exception, exceptions["list"]), *[shrunk] * exceptions["shrunk"], ""]


def _tax_bill(bill: dict | None) -> list[str]:
    if not bill:
        return []
    if bill["amount"] == 0:
        return ["Luxury tax: none as things stand. This is an estimate until the season ends."]
    unknown = ", ".join(bill["seasons_unknown"])
    count = f"{'at least ' if unknown else ''}{len(bill['seasons_over'])} of the last 4 seasons"
    why = f"over the tax in {count}" + (f", and we don't know about {unknown}" if unknown else "")
    if bill["amount"] is None:
        parts = []
        if bill["over_by"] is None:
            parts.append(f"at least {_money(bill['at_least'])}" if bill["at_least"] else "can't tell")
            parts.append("an amount is missing")
        if bill["rate"] == "unknown" and bill["at_least"]:
            parts.append(
                f"{_money(bill['if_normal'])} at the normal rate or {_money(bill['if_repeat'])} at the repeat rate, "
                f"because we don't know if it was over the tax in {unknown}"
            )
        return [f"Luxury tax: {', '.join(parts)}. This is an estimate until the season ends."]
    return [
        f"Luxury tax: about {_money(bill['amount'])}, an estimate until the season ends. "
        f"It is {_money(bill['over_by'])} over the line and pays the {bill['rate']} rate ({why})."
    ]


ROUNDS = {1: "first", 2: "second"}


def _pick(pick: dict, team: str) -> str:
    whose = "own" if pick["from"]["id"] == team else f"{pick['from']['name']}"
    return f"{whose} {ROUNDS[pick['round']]}{' (frozen, so it can be used but not traded)' * pick['frozen']}"


def _by_year(picks: list[dict], say) -> list[str]:
    years: dict[int, list[str]] = {}
    for pick in picks:
        years.setdefault(pick["year"], []).append(say(pick))
    return [f"  {year}  {', '.join(said)}" for year, said in years.items()]


def _picks(picks: dict, team: str) -> list[str]:
    def owed(pick: dict) -> str:
        to = pick["owner"]["name"] if pick["owner"] else " or ".join(t["name"] for t in pick["could_go_to"])
        unclear = f" (unclear which: {pick['why_unclear'].rstrip('.')})" if pick["why_unclear"] else ""
        return f"{ROUNDS[pick['round']]} to the {to}{unclear}"

    if picks["status"] == "unknown":
        return ["We don't know which draft picks this team has.", ""]
    said = []
    for part, title, say in (
        ("owns", "Draft picks it owns", lambda pick: _pick(pick, team)),
        ("owes", "Picks it owes", owed),
        ("taken_away", "Picks the league took away", lambda pick: _pick(pick, team)),
    ):
        if picks[part]:
            said += [title, *_by_year(picks[part], say), ""]
    for part, title in (
        ("depends", "Picks that depend on where they land"),
        ("unclear", "Picks with an unclear owner"),
    ):
        if not picks[part]:
            continue
        said.append(title)
        together: dict[tuple, list[dict]] = {}  # picks in one deal share their terms, so say those once
        for pick in picks[part]:
            together.setdefault((pick["year"], pick["terms"], pick["why_unclear"]), []).append(pick)
        for (year, terms, why), deal in together.items():
            said.append(f"  {year}  {', '.join(_pick(pick, team) for pick in deal)}: {terms}")
            said += [f"        Why it's unclear: {why}"] if why else []
        said.append("")
    return said


def _missing(totals: list[dict]) -> list[str]:
    facts = dict.fromkeys(f"{m['name']}'s {FACTS[m['fact']]}" for total in totals for m in total["missing"])
    return (
        [f"Missing: {', '.join(facts)}. Nothing is counted for it above, so the real total can be higher."]
        if facts
        else []
    )


def _sheet(sheet: dict, rules: dict) -> list[str]:
    dead = sheet["dead_money_total"]
    totals = {name: sheet[name] for name in TOTAL_NAMES}
    said = [f"{sheet['team']['name']}, {sheet['season']}", ""]
    said += [f"WARNING: {warning}" for warning in sheet["warnings"]] + [""] * bool(sheet["warnings"])
    said += ["Players"]
    for p in sheet["players"]:
        said.append(_row(p["name"], _money(p["cap_hit"]), ", ".join(filter(None, (_terms(p), _extras(p))))))
    said += [""]
    said += [_total("Dead money", dead, "waived players who still count").strip()]
    said += [_row(p["name"], _money(p["cap_hit"]), _extras(p)) for p in sheet["dead_money"]] + [""]
    said += _holds(sheet)
    if sheet["two_way"]:
        said += [f"Two-way players, who don't count: {', '.join(p['name'] for p in sheet['two_way'])}", ""]
    said += ["Totals", *(_total(TOTAL_NAMES[n], totals[n], TOTAL_NOTES[n]) for n in totals)]
    said += [*_missing(list(totals.values())), ""]
    if sheet["lines"]:
        said += ["Distance to each line"]
        for line in sheet["lines"]:
            distance = _distance(line, totals[line["compared_with"]])
            said.append(_row(line["name"].capitalize(), _money(line["amount"]), distance))
        said += [""]
    said += [_cap_room(sheet["cap_room"]), *_tax_bill(sheet["tax_bill"])]
    said += [*_hard_cap(sheet["hard_cap"], rules), ""]
    said += _exceptions(sheet["exceptions"]) + _picks(sheet["picks"], sheet["team"]["id"])
    for later in sheet["later_seasons"]:
        said += [f"Contracts for {later['season']}"]
        said += [_row(p["name"], _money(p["cap_hit"]), _terms(p)) for p in later["players"]]
        said += [_row(p["name"], _money(p["cap_hit"]), "dead money") for p in later["dead_money"]] + [""]
    said += ["Not counted yet"]
    for part in sheet["not_counted_yet"]:
        totals_changed = " and ".join(LINE_WORDS[total] for total in part["changes"])
        plural = "totals" if len(part["changes"]) > 1 else "total"
        said.append(f"  {part['what']} (rule {part['rule']}): could change the {totals_changed} {plural}")
    return [*said, ""]


def _player(player: dict) -> list[str]:
    said = [player["player"]["name"], ""]
    for c in player["contracts"]:
        status = {"waived": "waived, dead money", "two-way": "two-way, doesn't count"}.get(c["status"], "")
        amount = "" if c["status"] == "two-way" else _money(c["cap_hit"])
        note = ", ".join(part for part in (status, _terms(c)) if part)
        said.append(_row(f"{c['season']}  {c['team']['name']}", amount, note))
    return said + ([] if player["contracts"] else ["No contract in the data."]) + [""]


def _question(question: dict) -> list[str]:
    asked, about, options = question["asked"], question["about"], question["options"]
    if question["problem"] == "fits several":
        said = [f'"{asked}" fits more than one {about}. Which one?']
    else:
        said = [f'No {about} is called "{asked}".' + (" Did you mean:" if options else "")]
    for option in options[:MOST_CHOICES]:
        team = f", {option['team']}" if option.get("team") else ""
        said.append(f"  {option['name']}{team} ({option['id']})")
    if len(options) > MOST_CHOICES:
        said.append(f"  and {len(options) - MOST_CHOICES} more. Type more of the name.")
    elif options:
        said.append("Type the full name, or the id in brackets.")
    return said


def in_words(answer: dict) -> str:
    said = [line for question in answer["questions"] for line in [*_question(question), ""]]
    for sheet in answer["cap_sheets"]:
        said += _sheet(sheet, answer["rules"])
    for player in answer["players"]:
        said += _player(player)
    if answer["rules"]:
        said += ["Rules used"]
        said += [
            f"  {r['id']} {r['name']} ({r['kind']}{', not fully confirmed' * bool(r['not_confirmed'])}) {r['link']}"
            for r in answer["rules"].values()
        ]
        said += [""]
    data = answer["data"]
    if data["made_up"]:
        said.append(f"{data['name']}, not real teams.")
    said.append(f"Data from {_day(data['as_of'])}. Moves after that day aren't counted.")
    return "\n".join(said)
