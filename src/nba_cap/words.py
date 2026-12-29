"""Turn an answer into words. Every number comes from the answer. Nothing is worked out here."""

from datetime import date

from .sheet import LINE_NAMES

MOST_CHOICES = 10
TOTAL_NAMES = {"team_salary": "Team salary", "tax_salary": "Tax salary", "apron_salary": "Apron salary"}
TOTAL_NOTES = {
    "team_salary": "players and dead money, compared with the cap",
    "tax_salary": "plus top-ups for young minimum players, compared with the tax",
    "apron_salary": "plus bonuses they aren't expected to earn, compared with both aprons",
}
LINE_WORDS = {"team_salary": "cap", "tax_salary": "tax", "apron_salary": "apron"}
FACTS = {"cap_hit": "salary", "unlikely_bonus": "unlikely bonuses", "min_top_up": "minimum top-up"}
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
    said += [*_hard_cap(sheet["hard_cap"], rules), ""]
    for later in sheet["later_seasons"]:
        said += [f"Contracts for {later['season']}"]
        said += [_row(p["name"], _money(p["cap_hit"]), _terms(p)) for p in later["players"]]
        said += [_row(p["name"], _money(p["cap_hit"]), "dead money") for p in later["dead_money"]] + [""]
    said += ["Not counted yet"]
    for part in sheet["not_counted_yet"]:
        totals_changed = " and ".join(LINE_WORDS[total] for total in part["changes"])
        plural = "totals" if len(part["changes"]) > 1 else "total"
        said.append(f"  {part['what']} (rule {part['rule']}): could change the {totals_changed} {plural}")
    said.append("The tax total is an estimate until the season ends, because tax is counted at the end.")
    return said + [f"Not shown yet: {', and '.join(sheet['not_shown_yet'])}.", ""]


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
        said += [f"  {r['id']} {r['name']} ({r['kind']}) {r['link']}" for r in answer["rules"].values()] + [""]
    data = answer["data"]
    if data["made_up"]:
        said.append(f"{data['name']}, not real teams.")
    said.append(f"Data from {_day(data['as_of'])}. Moves after that day aren't counted.")
    return "\n".join(said)
