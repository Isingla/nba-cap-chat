"""Turn an answer into words. Every number comes from the answer. Nothing is worked out here."""

from datetime import date

from .draft_rights import place
from .facts import SECOND, day_in_words
from .judge import MINIMUM, OURS, STORY
from .limits import LEGAL_VERDICTS
from .parcels import PICKED_UP, TURNED_DOWN
from .pick_trades import ROUNDS
from .sheet import FACT_NAMES, LINE_NAMES
from .trade_back import NEXT

MOST_CHOICES = 10
TOTAL_NAMES = {"team_salary": "Team salary", "tax_salary": "Tax salary", "apron_salary": "Apron salary"}
TOTAL_NOTES = {
    "team_salary": "players, dead money and holds, compared with the cap",
    "tax_salary": "without holds, plus top-ups for young minimum players, compared with the tax",
    "apron_salary": "tax salary plus unlikely bonuses and open offers, compared with both aprons",
}
LINE_WORDS = {"team_salary": "cap", "tax_salary": "tax", "apron_salary": "apron"}
WIDTH = 34
LESS_SURE_WITHOUT = "This could be different, because the data doesn't have this yet: "
NOT_IN_DATA = "Not in this data yet, so not counted: "  # a format change it doesn't have (docs/DATA-FORMAT.md)


def _day(text: str) -> str:
    return day_in_words(date.fromisoformat(text))


def _money(amount: int | None) -> str:
    return "missing" if amount is None else f"${amount:,}"


def _row(name: str, amount: str, note: str = "") -> str:
    return f"  {name:<{WIDTH}}{amount:>14}  {note}".rstrip()


def _pay(player: dict) -> str:
    if share := player.get("share_of_cap"):
        return f"{' to '.join(f'{part:g}%' for part in share)} of that season's cap"
    checked = player["being_checked"]
    return f"{'at least ' * bool(checked and checked['at_least'])}{_money(player['cap_hit'])}"


FROM = {STORY: "from a news story", OURS: "our own estimate", MINIMUM: "nobody has reported it"}


def _checking(player: dict) -> str:
    if not (checked := player["being_checked"]):
        return ""
    return f"still being checked, {FROM.get(checked['source'], 'from ' + checked['source'])}"


def _notes(*notes: str) -> str:
    return ", ".join(filter(None, notes))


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
    promised = []
    if hard_cap["by_promise"]:
        promised = [f"By our reading it is locked under the {LINE_NAMES[SECOND]} until {_day(hard_cap['until'])}, "]
        promised[0] += "because it promised cash in case a pick stays (rule M4). That isn't confirmed."
    if hard_cap["status"] == "unknown":
        return ["We don't know if this team is locked under an apron.", *promised]
    if promised:
        return promised
    if hard_cap["status"] == "not locked":
        return ["Not locked under an apron."]
    said = [f"Locked under the {LINE_NAMES[hard_cap['line']]} until {_day(hard_cap['until'])}. It can't go over it."]
    for cause in hard_cap["causes"]:
        rule = f"rule {cause['rule']}, {rules[cause['rule']]['name']}"
        said.append(f"  Why ({LINE_NAMES[cause['line']]}): {cause['cause']} on {_day(cause['date'])} ({rule})")
    return said


def _hold_note(hold: dict) -> str:
    offer = f", {_money(hold['offer'])} offer counts toward the aprons" if hold["offer"] else ""
    whole = hold["if_not_smaller"]
    less = f", likely smaller each day since January 10. If not, {_money(whole)} (rule M6)" if whole is not None else ""
    return f"unsigned, {hold['kind']}{offer}{less}"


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
        return f"Cap room: {_money(room['amount'])}.{lost}"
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
    shrunk = "  Some have shrunk since January 10 (rule S12). These are the amounts left."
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
    facts = dict.fromkeys(f"{m['name']}'s {FACT_NAMES[m['fact']]}" for total in totals for m in total["missing"])
    return (
        [f"Missing: {', '.join(facts)}. Nothing is counted for it above, so the real total can be higher."]
        if facts
        else []
    )


def _unconfirmed(checked: list[dict]) -> list[str]:
    if not checked:
        return []
    names = [f"{player['name']}'s" for player in checked]
    who = " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
    more = " Some are only the least it can be, so the real totals can be higher." * any(p["at_least"] for p in checked)
    return [f"Still being checked: {who} pay. The totals use the numbers shown above.{more}"]


def _sheet(sheet: dict, rules: dict) -> list[str]:
    dead = sheet["dead_money_total"]
    totals = {name: sheet[name] for name in TOTAL_NAMES}
    said = [f"{sheet['team']['name']}, {sheet['season']}", ""]
    said += [f"WARNING: {warning}" for warning in sheet["warnings"]] + [""] * bool(sheet["warnings"])
    said += ["Players"]
    for p in sheet["players"]:
        said.append(_row(p["name"], _pay(p), _notes(_checking(p), _terms(p), _extras(p))))
    said += [""]
    said += [_total("Dead money", dead, "waived players who still count").strip()]
    said += [_row(p["name"], _pay(p), _notes(_checking(p), _extras(p))) for p in sheet["dead_money"]] + [""]
    said += _holds(sheet)
    if sheet["two_way"]:
        said += [f"Two-way players, who don't count: {', '.join(p['name'] for p in sheet['two_way'])}", ""]
    said += ["Totals", *(_total(TOTAL_NAMES[n], totals[n], TOTAL_NOTES[n]) for n in totals)]
    said += [*_missing(list(totals.values())), *_unconfirmed(sheet["being_checked"]), ""]
    if sheet["lines"]:
        said += ["Distance to each line"]
        for line in sheet["lines"]:
            distance = _distance(line, totals[line["compared_with"]])
            said.append(_row(line["name"].capitalize(), _money(line["amount"]), distance))
        said += [""]
    said += [_cap_room(sheet["cap_room"]), *_tax_bill(sheet["tax_bill"])]
    said += [*_hard_cap(sheet["hard_cap"], rules), ""]
    said += _exceptions(sheet["exceptions"]) + _picks(sheet["picks"], sheet["team"]["id"])
    said += _draft_rights(sheet["draft_rights"])
    for later in sheet["later_seasons"]:
        said += [f"Contracts for {later['season']}"]
        said += [_row(p["name"], _pay(p), _notes(_checking(p), _terms(p))) for p in later["players"]]
        said += [_row(p["name"], _pay(p), _notes("dead money", _checking(p))) for p in later["dead_money"]] + [""]
    said += ["Not counted yet"]
    for part in sheet["not_counted_yet"]:
        totals_changed = " and ".join(LINE_WORDS[total] for total in part["changes"])
        plural = "totals" if len(part["changes"]) > 1 else "total"
        said.append(f"  {part['what']} (rule {part['rule']}): could change the {totals_changed} {plural}")
    return [*said, ""]


def _drafted(rights: dict) -> str:
    drafted, only = rights["drafted"], f", only from {rights['going_by']}" if rights["going_by"] else ""
    return f"picked {place(drafted['pick'])} in {drafted['year']}{only}"


def _draft_rights(listed: list[dict]) -> list[str]:
    return ["Draft rights it holds", *(f"  {one['name']}, {_drafted(one)}" for one in listed), ""] if listed else []


def _player(player: dict) -> list[str]:
    said = [player["player"]["name"], ""]
    for c in player["contracts"]:
        status = {"waived": "waived, dead money", "two-way": "two-way, doesn't count"}.get(c["status"], "")
        amount = "" if c["status"] == "two-way" else _pay(c)
        said.append(_row(f"{c['season']}  {c['team']['name']}", amount, _notes(status, _checking(c), _terms(c))))
    if rights := player["draft_rights"]:
        said.append(f"He hasn't signed. The {rights['team']['name']} hold his draft rights: {_drafted(rights)}.")
    elif not player["contracts"]:
        said.append("No contract in the data.")
    return [*said, ""]


def question_in_words(question: dict) -> list[str]:
    asked, about, options = question["asked"], question["about"], question["options"]
    about = "player with draft rights" if about == "draft rights" else about
    if question["problem"] == "fits several":
        said = [f'"{asked}" fits more than one {about}. Which one?']
    elif about == "reported move":
        said = [f'"{asked}" {question["problem"]}.' + " The list:" * bool(options)]
        return said + [f"  {option['id']}: {option['name']}" for option in options]
    elif question["problem"] != "not found":
        where = options[0].get("team") if options else None
        return [
            f'"{asked}": {question["problem"]}.' + (f" {options[0]['name']} plays for the {where}." if where else "")
        ]
    else:
        said = [f'No {about} is called "{asked}".' + (" Did you mean:" if options else "")]
    none_likelier = len(options) > 1 and not question["likeliest"] and question["about"] in ("player", "team")
    none_likelier = none_likelier and question["problem"] in ("fits several", "not found")
    for option in options[:MOST_CHOICES]:
        team = f", {option['team']}" if option.get("team") else ""
        likeliest = ", the likeliest" * (option["id"] == question["likeliest"])
        said.append(f"  {option['name']}{team} ({option['id']}){likeliest}")
    if len(options) > MOST_CHOICES:
        said.append(f"  and {len(options) - MOST_CHOICES} more. Type more of the name.")
    elif options:
        said.append("None is likelier than the others. " * none_likelier + "Type the full name, or the id in brackets.")
    if question["about"] == "draft rights" and options and question["problem"] == "not found":
        said.append("If you mean someone else, he isn't on our list, so we can't tell who holds his draft rights.")
    return said


WAYS = {
    "T1": "the bigger matching rule",
    "T2": "plain matching",
    "T4": "combining salaries",
    "T3": "a saved trade exception",
    "T5": "splitting the trade",
    "T6": "cap room",
    "T7": "taking players on minimum deals, who need no matching",
    "T8": "an exception",
    "L15": "an injured player exception",
}


def _tried(way: dict) -> str:
    """Why one way of matching doesn't work."""
    name = f"{WAYS[way['rule']].capitalize()} (rule {way['rule']})"
    if way["barred_by"]:
        return f"{name}: not allowed after using the taxpayer mid-level (rule {way['barred_by']})."
    if way["rule"] == "T5":
        return f"{name}: no split works either."
    if way["most_it_can_take"] is None:
        return f"{name}: no single outgoing player covers each incoming one."
    said = []
    if way["rule"] in ("T3", "T8"):
        bonuses = ", counting their unlikely bonuses" * (way["rule"] == "T8")
        said.append(f"the biggest one can take players paid {_money(way['most_it_can_take'])} in all{bonuses}")
    if way["rule"] == "L15":
        said.append(
            f"it can take one player, paid {_money(way['most_it_can_take'])} or less, whose deal ends this season"
        )
        if way["too_much_by"]:
            said.append(f"he is paid {_money(way['too_much_by'])} too much")
        if way["too_long"]:
            said.append("a player here has a deal that runs longer")
        return f"{name}: {', and '.join(said)}."
    if way["too_long"]:
        said.append("a player here has too many seasons left on his contract for it")
    if way["too_much_by"]:
        said.append(f"the most is {_money(way['most_it_can_take'])}, so this is {_money(way['too_much_by'])} too much")
    if way["not_combined"]:
        said.append("a player here can't be combined with others yet (rule T13)")
    if way["over_that_by"]:
        line = LINE_NAMES[way["needs_to_be_under"]]
        said.append(f"the team can't end up over the {line}, and it would be {_money(way['over_that_by'])} over")
    if way["over_next_season_by"]:
        line, over = LINE_NAMES[way["needs_to_be_under"]], _money(way["over_next_season_by"])
        said.append(f"the team can't end up over the {line} next season either, and it would be {over} over (rule L1)")
    return f"{name}: {', and '.join(said) or 'depends on what is unclear'}."


NOT_KNOWN = "an amount we don't know"


def _matching(check: dict, sends_one: bool) -> list[str]:
    sends, back = (NOT_KNOWN if check[key] is None else _money(check[key]) for key in ("sends", "takes_back"))
    sums = f"It sends {sends} and takes back {back}."
    if "broken" in check["result"]:
        wait = check["combine_wait"]
        waiting = [
            f"  {p['name']} can't be combined with other players until {_day(p['first_day'])} (rule {wait['rule']})."
            for p in (wait["players"] if wait else ())
        ]
        return [
            f"{_not_legal(check)}: the salaries don't match. {sums}",
            *waiting,
            *(f"  {_tried(w)}" for w in check["tried"]),
        ]
    if check["result"] == "unclear":
        return [f"Can't tell if the salaries match. {sums}"]
    if not check["way"]:
        return ["OK: it takes back no salary, so there is nothing to match.", *_left_over(check)]
    return [f"OK: the salaries match by {_rules(check['way'])}. {sums}", *_pieces(check, sends_one), *_left_over(check)]


def _the_most(team: dict) -> list[str]:
    """The most it can take in for what it sends, by any rule."""
    if not (most := team["most_it_can_take_in"]):
        return []
    count = sum(not player["two_way"] for player in team["gets"])
    more = ", and maybe more" * most["at_least"]
    held = f", because of its {LINE_NAMES[most['held_by']]}" if most["held_by"] else ""
    sure = "" if most["sure"] else " That isn't confirmed."
    players = f"{count} players who make" if count > 1 else "one player who makes"
    said = [f"For what it sends it can take in {players} up to {_money(most['amount'])}{held}{more}.{sure}"]
    if len(most["pieces"]) > 1:  # each rule has its own limit, so the same pay split another way may not fit
        said.append(f"  One way to split that: {_list([_part(piece) for piece in most['pieces']])}.")
    return said


def _part(piece: dict) -> str:
    who = "one player" if piece["players"] == 1 else f"{piece['players']} players together"
    return f"{who} at {_money(piece['pay'])} by rule {piece['rule']}"


def _when_combined(gets: list[dict]) -> list[str]:
    """Rule T13 for each player it gets."""
    said = []
    for player, when in ((player, player["combine"]) for player in gets if player["combine"]):
        sure = "" if when["sure"] else " That isn't confirmed, because it depends on whether he comes with cap room."
        if when["first_day"]:
            how = f"can't be combined with other players in a trade until {_day(when['first_day'])}"
        else:
            how = "can be combined with other players in a trade at once, because he comes with cap room"
        said.append(f"{player['name']} {how} (rule {when['rule']}).{sure}")
    return said


def _rules(way: list[str]) -> str:
    said = [f"{WAYS[rule]} (rule {rule})" for rule in way]
    return " and ".join(filter(None, [", ".join(said[:-1]), said[-1]]))


def _pieces(way: dict, sends_one: bool) -> list[str]:
    """Who is matched with whom, when that isn't clear from the trade itself."""
    if len(way["pieces"]) == 1 and not way["pieces"][0]["exception"] and (sends_one or not way["pieces"][0]["sends"]):
        return []
    said = []
    for piece in way["pieces"]:
        sends, gets = (" and ".join(p["name"] for p in piece[side]) for side in ("sends", "gets"))
        most = "" if piece["most_it_can_take"] is None else f", which allows up to {_money(piece['most_it_can_take'])}"
        used = piece["exception"]
        if used and piece["rule"] == "L15":
            one = f"its {_money(used['had'])} injured player exception, rule L15, which allows one player paid up to "
            said.append(f"  {gets}: {one}{_money(piece['most_it_can_take'])}. After this nothing is left of it.")
            said.append(
                "  Our data can't show if the injured player has played again. If he has, the exception is gone."
            )
        elif used:
            name = "trade exception" if used["exception"] == "trade" else f"{used['exception']} exception"
            made = f" ({used['detail']})" if used["detail"] else ""
            left = f"{_money(used['left'])} of it is left" if used["left"] else "nothing is left of it"
            said.append(f"  {gets}: its {_money(used['had'])} {name}{made}, rule {piece['rule']}. After this {left}.")
            if used["not_sure_because_of"]:
                who = _list(used["not_sure_because_of"])
                said.append(
                    f"  We aren't sure how much is left. The CBA doesn't say if {who} uses up what he is paid or what "
                    "he had to fit at, so this is the lower amount (rule L12)."
                )
        elif sends:
            said.append(f"  {gets} for {sends}: {WAYS[piece['rule']]} (rule {piece['rule']}){most}.")
        else:
            said.append(f"  {gets}: {WAYS[piece['rule']]} (rule {piece['rule']}){most}.")
    return said


def _left_over(way: dict) -> list[str]:
    said = []
    if way["gives_up"]:
        lost = " and ".join(f"its {_money(e['amount'])} {e['exception']} exception" for e in way["gives_up"])
        said.append(f"To use cap room it has to give up {lost} (rule M7).")
    said += _injured(way["injured"])
    for doubt in way.get("depends_on", ()):
        said.append(f"We don't know {doubt['what']} (rule {doubt['rule']}). It could match another way, too.")
    for e in way["new_exceptions"]:
        about = "about " * (not e["sure"])
        amount = "of an amount we don't know" if e["amount"] is None else f"of {about}{_money(e['amount'])}"
        said.append(f"It gets a new trade exception {amount} for {e['name']}, until {_day(e['expires'])} (rule T3).")
        if e["not_sure_because_of"]:
            who = _list(e["not_sure_because_of"])
            said.append(
                f"We aren't sure how big it is. The CBA doesn't say if it goes by what {who} is paid or what he had to "
                "fit at, so this is the lower amount (rule L12)."
            )
    return said


def _injured(effects: dict) -> list[str]:
    """What sending a player does to an exception the team has for an injured one (rule L15)."""
    said = [
        f"It loses the {_money(lost['amount'])} exception it "
        f"{'asked the league for after' if lost['status'] == 'asked for' else 'has for'} {lost['name']}'s injury, "
        "because it trades him without using it (rule L15)."
        for lost in effects["loses"]
    ]
    for one in effects["no_exception_for"]:
        said.append(
            f"It gets no trade exception for {one['name']}, because it used the exception for his injury (rule L15)."
        )
    for one in effects["unknown"]:
        if one["player"]:
            said.append(
                f"It may have used the exception for {one['name']}'s injury already. If so, he leaves no trade "
                "exception, and if not, it loses that exception here (rule L15)."
            )
            continue
        then = "he leaves no trade exception" if one["status"] == "used up" else "it loses that exception"
        said.append(
            "It has an exception for an injured player, and our data doesn't say which player that is. If it sends him "
            f"here, {then} (rule L15)."
        )
    return said


def _other_ways(check: dict, sends_one: bool, season_over: bool) -> list[str]:
    said, how_long = [], " " + " ".join(_how_long({"next_season": True})) if season_over else ""
    for way in check["other_ways"]:
        lock = f". It locks the team under the {LINE_NAMES[way['locks_under']]}{how_long}" if way["new_lock"] else ""
        said.append(f"Another legal way: {_rules(way['way'])}{lock}.")
        said += [f"  {line}" for line in [*_pieces(way, sends_one), *_left_over(way)]]
    return said


def _next_season(part: dict | None, checks: dict) -> list[str]:
    """Next season's apron total, the line it goes with and what was assumed (rule L1). Nothing if no line matters."""
    over = any(way["over_next_season_by"] for way in checks["salary matching"]["tried"])
    if not part or not (part["line"] or over):
        return []
    said, check = [], checks.get("next season")
    if check and "broken" in check["result"]:
        by, line = f"{'at least ' * check['at_least']}{_money(check['over_by'])}", LINE_NAMES[check["line"]]
        cash = "sends cash" if check["because_of_cash"] else "promised cash" if check["by_promise"] else ""
        why = f"{cash}, so it has to be under" if cash else "is already locked under"
        said.append(f"{_not_legal(check)}: it {why} the {line} next season too, and would be {by} over it (rule L1).")
    return said + next_season_total(part, over)


def next_season_total(part: dict | None, over: bool = False) -> list[str]:
    if not part or not (part["line"] or over):
        return []
    said, total = [], part["apron_salary"]
    amount = f"{'at least ' * (total['amount'] is None)}{_money(total['at_least'])}"
    line = ""
    if part["line"]:
        line = f", and the {LINE_NAMES[part['line']]} it can't go over is {_money(part['line_amount'])}"
        line += ", by our reading that promised cash locks a team (rule M4)" * part["by_promise"]
    said.append(
        f"Next season ({part['season']}) its apron salary would be {amount}{line}. Until July 1 that goes by this "
        "season's cap and aprons (rule L1)."
    )
    if options := part["options_counted"]:
        names = _list([f"{one['name']} ({one['option']})" for one in options])
        said.append(
            f"That counts every open option as picked up: {names}. The CBA says to, even if one may be turned down."
        )
    return said


def _limits(check: dict) -> list[str]:
    """The hard cap and roster checks. One that passes with nothing to add isn't worth a line."""
    if check["about"] == "hard cap":
        if "broken" not in check["result"]:
            return []
        over = f"{'at least ' * check['at_least']}{_money(check['over_by'])}"
        line = LINE_NAMES[check["line"]]
        cash = "sends cash" if check["because_of_cash"] else "promised cash" if check["by_promise"] else ""
        why = f"it {cash}, so it has to be under the {line}," if cash else ""
        why = why or f"it is locked under the {line}"
        return [f"{_not_legal(check)}: {why} and would be {over} over it (rule {check['rule']})."]
    if check["result"] in ("waive first", "broken"):
        kinds = (("too_many", "player"), ("too_many_two_way", "two-way player"))
        extra = " and ".join(f"{check[key]} {kind}{'s' * (check[key] > 1)}" for key, kind in kinds if check[key])
        if check["result"] == "broken":
            return [
                f"NOT LEGAL: it would have {extra} too many, and not enough others to waive (rule {check['rule']})."
            ]
        who = "one" if check["too_many"] + check["too_many_two_way"] == 1 else "that many"
        return [
            f"It would have {extra} too many, so it first has to waive {who} it isn't trading (rule {check['rule']})."
        ]
    return [f"Note: {check['note']} (rule {check['rule']})."] if check["note"] else []


def _fix(fix: dict | None, season_over: bool) -> list[str]:
    if not fix or fix["take_back_less"] is None and fix["or_send_more"] is None:
        return []
    least, who = "at least " * fix["at_least"], "who counts as" if season_over else "paid"  # rule T20
    ways = []
    if fix["take_back_less"] is not None:
        ways.append(f"take back {least}{_money(fix['take_back_less'])} less")
    if fix["or_send_more"] is not None:
        ways.append(f"add a player {who} {least}{_money(fix['or_send_more'])}")
    said = f"To fix the money, {', or '.join(ways)}."
    if rules := fix["smaller_change_by"]:
        said += f" A smaller change might do, but we can't be sure (rules: {', '.join(rules)})."
    return [said]


def _how_long(lock: dict) -> tuple[str, str]:
    """How long a new lock lasts, and the rules that say so."""
    if lock["next_season"]:
        return "for the rest of this season and all of the next", "(rules M4 and L1)"
    return "for the rest of the season", "(rule M4)"


def _lock(locks: dict | None) -> list[str]:
    if not locks or not locks["new"]:
        return []
    said = f"This trade locks the team under the {LINE_NAMES[locks['line']]} {' '.join(_how_long(locks))}."
    if locks["may_be_avoided_by"]:
        rules = ", ".join(locks["may_be_avoided_by"])
        said += f" There may be a way that avoids it, but we can't be sure (rules: {rules})."
    else:
        said += " Every legal way to match the salaries does."
    return [said]


def _basis(fact: dict) -> str:
    """An unconfirmed fact that the answer rests on, with our number and whose it is."""
    figure = fact["figure"]
    said = f"This rests on a fact that isn't confirmed: {fact['what']} (rule {fact['rule']})."
    links = f" ({' '.join(figure['links'])})" if figure["links"] else ""
    if both := fact.get("both_sides"):
        return _both_sides(fact, both)
    if why := fact.get("why"):
        return f"{said} {why}{links}."
    if figure["amount"] is None:
        return f"{said} That is only from {figure['source']}{links}."
    source = "the league's minimum, because nobody has reported it" if figure["source"] == MINIMUM else figure["source"]
    return f"{said} We have {_money(figure['amount'])}, from {source}{links}."


def _both_sides(fact: dict, both: dict) -> str:
    said = [f"This rests on something that isn't confirmed: {fact['what']} (rule {fact['rule']})."]
    said += [f"  {side.capitalize()}: {_reasons(both[side])}." for side in ("for", "against")]
    said += [f"  What would settle it: {both['would_settle']}.", f"  The sure way: {both['sure_way']}."]
    return "\n  ".join(said)


def _by_the_cba(points: list[dict]) -> list[str]:
    """What only the official CBA settles, with the article. That is enough, because it says it outright."""
    return [
        f"The CBA itself settles this: {one['says']} (rule {one['rule']}, CBA {one['article']}). {one['url']}"
        for one in points
    ]


def _reasons(side: list[dict]) -> str:
    return "; ".join(f"{one['text']}{f' ({url})' if (url := one.get('url')) else ''}" for one in side)


def _also_unconfirmed(facts: list[dict], what: str = "the verdict") -> list[str]:
    """The unconfirmed pay that was tried and can't change the answer, unless it is further off than we allow for."""
    said = []
    for fact in facts:
        figure = fact["figure"]
        if figure["amount"] is None:  # his years in the league
            said.append(
                f"It isn't confirmed {fact['what']}: that is only from {figure['source']}. Another number can't change "
                f"{what}, but it can change what a minimum deal pays (rule {fact['rule']})."
            )
            continue
        links = f" {' '.join(figure['links'])}" if figure["links"] else ""
        said.append(
            f"{fact['what']}, {_money(figure['amount'])} from {figure['source']}{links}, isn't confirmed, but it would "
            f"have to be off by more than {_money(figure['off_by'])} to change {what} (rule {fact['rule']})."
        )
    return said


def _lock_if_off(lock: dict | None) -> list[str]:
    if not lock:
        return []
    line = LINE_NAMES[lock["line"]]
    return [
        f"If pay that isn't confirmed is a little off, it could lock the team under the {line} (rule {lock['rule']})."
    ]


def _way_if_off(way: dict | None) -> list[str]:
    if not way:
        return []
    lost = [f"its {_money(e['amount'])} {e['exception']} exception" for e in way["gives_up"]]
    lost = f" It would first have to give up {_list(lost)} (rule M7)." if lost else ""
    return [f"If pay that isn't confirmed is a little off, it may take another way: {_rules(way['way'])}.{lost}"]


def _gives_up_if_off(cut: dict | None) -> list[str]:
    if not cut:
        return []
    pay = _list([f"{fact['figure']['source']}'s {_money(fact['figure']['amount'])}" for fact in cut["pay"]])
    who = _list([f"{one['name']} could give up as much as {_money(one['amount'])}" for one in cut["at_most"]])
    return [f"If {pay} is off by less than that, {who} of a trade bonus instead (rule {cut['rule']})."]


def _our_calls(move: dict) -> list[str]:
    """The unclear rules we made a call on ourselves, with both sides. With two, neither can carry the answer."""
    said, calls = [], move["leans"]
    if len(calls) > 1:
        said.append(
            "This needs more than one of our own calls on unclear rules. Together they are too unsure to go by."
        )
    for call in calls:
        said.append(f"Our own call, not confirmed: {call['question']} We say {call['leans']} (rule {call['rule']}).")
        for side in ("for", "against"):
            said.append(f"  {side.capitalize()}: {_reasons(call[side])}.")
        said.append(f"  Second check, {_day(call['second_check']['date'])}: {call['second_check']['note']}.")
        said.append(f"  What would settle it: {call['would_settle']}.")
    return said


def _doubt(doubt: dict) -> str:
    where = f" (rule {doubt['rule']})" if doubt["rule"] else f" {doubt['link']}" if doubt["link"] else ""
    if doubt["missing_fact"]:
        return f"We don't know {doubt['what']}{where}."
    return f"Not checked yet: {doubt['what']}{where}."


def _sent(players: list[dict], assets: list[dict]) -> str:
    said = [f"{p['name']} {'(two-way)' if p['two_way'] else _money(p['salary'])}" for p in players]
    return ", ".join([*said, *(asset["name"] for asset in assets)]) or "no players"


def _sends_and_gets(team: dict) -> list[str]:
    """What it sends and gets. With several other teams, one line for each of them."""
    said = []
    for verb, way, side in (("Sends", "sends", "to_team"), ("Gets", "gets", "from_team")):
        players, assets = team[way], team[f"{way}_assets"]
        others = dict.fromkeys(item[side]["name"] for item in (*players, *assets))
        if not team["other_teams"] > 1 or not others:
            said.append(f"{verb} {_sent(players, assets)}")
            continue
        for other in others:
            what = ([item for item in items if item[side]["name"] == other] for items in (players, assets))
            said.append(f"{verb} {side.split('_')[0]} the {other}: {_sent(*what)}")
    return said


def _not_legal(check: dict) -> str:
    """How sure we are that a check fails, such as "LIKELY NOT LEGAL"."""
    return check["result"].replace("broken", "not legal").upper()


def _touch(check: dict | None) -> list[str]:
    """How dealing with two others, or sending and getting something, comes out. Nothing if it's fine."""
    if not check:
        return []
    if not check["what"]:
        return [f"Note: {check['note']} (rule {check['rule']})."] if check.get("note") else []
    why = "".join(f" {doubt['what']}." for doubt in check["rests_on"])
    return [f"{_not_legal(check)}: {check['what']} (rule {check['rule']}).{why}"]


def _with_fallbacks(assets: list[dict]) -> list[dict]:
    """Each thing it sends, and after a protected pick its fallbacks."""
    return [step for asset in assets for step in (asset, *_with_fallbacks(asset.get("then", [])))]


def _picks_and_cash(team: dict) -> list[str]:
    """The terms on what it sends, the pick rules it breaks, and what sending cash does."""
    said = []
    for asset in _with_fallbacks(team["sends_assets"]):
        said += [
            f"Its {asset['year']} {ROUNDS[asset['round']]} depends on where it lands: {terms}"
            for terms in asset.get("terms", ())
        ]
        if asset.get("swaps_for"):
            whose = _list([team["name"] for team in asset["swaps_for"]]).replace(" and ", " or ")
            said.append(f"The swap is for the {asset['year']} {ROUNDS[asset['round']]} from the {whose}.")
        if asset.get("protected"):
            low, high = asset["protected"]
            what = "If the pick lands there, nothing moves" if asset["kind"] == "swap" else "Then nothing else is owed"
            name = f"{asset['year']} {ROUNDS[asset['round']]}"
            if asset["then"]:
                later = [one["name"] if one["kind"] == "cash" else f"the {one['pick']}" for one in asset["then"]]
                name, later = asset["pick"], _list(later)
                what = f"Then {later} {'go' if len(asset['then']) > 1 else 'goes'} instead"
                what += ", unless it stays too" if asset["then"][0].get("protected") else ""
            said.append(f"The {name} stays if it lands {low}-{high}. {what}.")
    if any(asset.get("then") for asset in team["sends_assets"]):
        always = [a["pick"] for a in team["sends_assets"] if a["kind"] == "pick" and not a["protected"]]
        said += [f"The {pick} isn't part of that, so it goes either way." for pick in always]
        said.append("This doesn't cover a team choosing to put a pick off to a later year.")
    for check in sorted(team["checks"], key=lambda check: check["result"] != "broken"):
        if check["about"] in ("draft pick", "draft rights") and "broken" in check["result"]:
            why = "".join(f" {doubt['what']}." for doubt in check["rests_on"])
            said.append(f"{_not_legal(check)}: {check['what']} (rule {check['rule']}).{why}")
    said += [line for check in team["checks"] if check["about"] == "cash" for line in _cash_limit(check)]
    if lock := team["cash_lock"]:
        season = " this season" * lock["next_season"]
        already = f". It is already locked under an apron{season}" if lock["new"] is False else ""
        long, rules = _how_long(lock)
        how = "By our reading, promising cash like that locks" if lock["by_promise"] else "Sending cash locks"
        said.append(f"{how} a team under the {LINE_NAMES[lock['line']]} {long}{already} {rules}.")
        if lock["by_promise"] and lock["new"] is not False:
            said.append("That isn't confirmed. The CBA says a team that pays cash is locked, and nothing on promises.")
    return said


def _cash_limit(check: dict) -> list[str]:
    """Rule L11. What isn't settled is said with the team's other doubts."""
    said = []
    if promised := check["only_if_a_pick_stays"]:
        cash = "cash" if promised["amount"] is None else _money(promised["amount"])
        when = "goes in full if each of those picks stays" if promised["several"] else "goes if the pick stays"
        said = [f"The {cash} only {when}, but it counts in full now, even if it's never paid (rule L11)."]
    if check["result"] == "unclear":
        return said
    if check["result"] != "pass":
        return [*said, f"{_not_legal(check)}: {check['what']} (rule {check['rule']})."]
    left = _money(check["left_after"])
    return [*said, f"After this it can {check['way']} {left} more in cash this season (rule {check['rule']})."]


def _after(after: dict, roster: dict) -> str:
    spare = [
        f"{line['name'].capitalize()}: {_distance(line, after['apron_salary'])}"
        for line in after["lines"]
        if line["compared_with"] == "apron_salary"
    ]
    waive = roster["too_many"] + roster["too_many_two_way"] if roster["result"] == "waive first" else 0
    counted = f", counting the {'one' if waive == 1 else waive} it has to waive" * bool(waive)
    if waive and roster["too_many"]:  # a two-way player's pay never counts
        spare.append("These still count the pay of anyone it waives")
    return f"That leaves {after['players']} players and {after['two_way']} two-way{counted}. {'. '.join(spare)}."


def _list(names: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _agrees(conditions: list[dict]) -> list[dict]:
    """The players who have to agree to the trade."""
    return [condition for condition in conditions if condition["rule"] == "T14"]


def _lose_bonus(conditions: list[dict]) -> str:
    """Who has to give up some of a trade bonus, such as "Ann gives up at least $1 of his trade bonus (rule T9)"."""
    said = []
    for one in (condition for condition in conditions if condition["rule"] == "T9"):
        some = "his whole trade bonus" if one["whole"] else f"at least {_money(one['amount'])} of his trade bonus"
        others = f", or shares that with {_list(one['or_shared_with'])}" if one["or_shared_with"] else ""
        ours = ", needed only by our reading that promised cash locks a team (rule M4)" * one["by_promise"]
        said.append(f"{one['name']} gives up {some}{others} (rule T9){ours}")
    return _list(said) if said else ""


def _use_options(conditions: list[dict]) -> str:
    """Who has to agree to pick up or turn down an option, and how fast the trade has to follow."""
    using, said = [condition for condition in conditions if condition["rule"] == "T10"], []
    for one in using:
        does = {PICKED_UP: "pick up", TURNED_DOWN: "turn down"}[one["what"]]
        said.append(f"{one['name']} agrees to {does} his {one['season']} {one['option']} as part of the trade")
    if using:
        said.append(f"the trade follows within {using[0]['within_hours']} hours of that (rule T10)")
    return _list(said) if said else ""


def _waives(conditions: list[dict]) -> list[dict]:
    """The teams that first have to waive someone."""
    return [condition for condition in conditions if "team" in condition]


def _condition(conditions: list[dict]) -> str:
    """What has to happen, such as "Ann and Bob agree to it (rule T14)"."""
    said, agree = [], _agrees(conditions)
    if agree:
        verb = "agree" if len(agree) > 1 else "agrees"
        said.append(f"{_list([one['name'] for one in agree])} {verb} to it (rule {agree[0]['rule']})")
    said += filter(None, [_lose_bonus(conditions), _use_options(conditions)])
    for team in _waives(conditions):
        kinds = ((team["players"], "player"), (team["two_way"], "two-way player"))
        who = _list([f"{'a' if n == 1 else n} {kind}{'s' * (n > 1)}" for n, kind in kinds if n])
        said.append(f"the {team['name']} first waive {who} they aren't trading (rule {team['rule']})")
    return _list(said)


def _hour(text: str) -> str:
    hour, minutes = map(int, text.split(":"))
    return f"{hour % 12 or 12}{f':{minutes:02d}' * bool(minutes)} {'p.m.' if hour >= 12 else 'a.m.'} ET"


NO_TRADES = {
    "T10": "the trade deadline has passed, and trades open again on {day}",
    "L17": "teams can't complete a trade until noon ET on {day}",
}


def _when(move: dict) -> list[str]:
    """The day it was checked on, and the first day it could happen."""
    said = []
    if move["assumes_todays_rosters"]:
        said.append("This assumes today's rosters and contracts stay as they are until then.")
    if move["closes_at"]:
        said.append(f"Trades close at {_hour(move['closes_at'])} that day (rule T10).")
    for check in move["checks"]:
        why = NO_TRADES[check["rule"]].format(day=_day(check["first_day"]))
        said.append(f"NOT LEGAL: {why} (rule {check['rule']}).")
    if not _is_legal(move["verdict"]):
        if agree := _agrees(move["conditions"]):
            names = _list([condition["name"] for condition in agree])
            said.append(f"{names} would also have to agree to it (rule {agree[0]['rule']}).")
        if lose := _lose_bonus(move["conditions"]):
            said.append(f"The money only works if {lose}.")
        if use := _use_options(move["conditions"]):
            said.append(f"It would also need this: {use}.")
    if not (first := move["first_day"]):
        return said
    if first["rule"] == "T21":
        teams = _list([f"the {team['name']}" for team in first["because"]])
        said.append(f"It has to wait until {teams} are knocked out, and nobody can say when that is (rule T21).")
    elif first["rule"] == "L13":
        said.append(
            "It can't happen before the day after the season's last Finals game, which isn't known yet (rule L13)."
        )
    elif first["because"]:
        names = _list([f"{p['name']}'s" for p in first["because"]])
        deals = "deals could end" if len(first["because"]) > 1 else "deal could end"
        cannot = "likely can't" if first.get("likely") or _rests_on_one_source(move) else "can't"
        unless = (
            f" unless {'those options are' if len(first['because']) > 1 else 'his option is'} picked up"
            if all(p["can_use_option"] for p in first["because"])
            else ""
        )
        because = f"{names} {deals} with it{unless}"
        said.append(f"It {cannot} happen this season, because {because} (rule {first['rule']}).")
    elif not first["day"]:
        said.append(f"{'Likely no' if _rests_on_one_source(move) else 'No'} day this season would do.")
    elif _is_legal(first["verdict"]):
        needs = [condition for condition in first["conditions"] if condition["rule"] != "T14"]
        legal_if = f", if {_condition(needs)}" if needs else ""
        first_day = {"likely legal": "is likely", "we say legal": "is, by our own call on an unclear rule,"}
        is_ = first_day.get(first["verdict"], "is")
        said.append(f"The first day this trade could happen {is_} {_day(first['day'])}{legal_if}.")
    else:
        still = {"not legal": "it still wouldn't be", "likely not legal": "it still likely wouldn't be"}
        still |= {"we say not legal": "we say it still wouldn't be"}
        but = still.get(first["verdict"], "we can't tell if it would be")
        closed = f" Trades are closed from the deadline until then (rule {first['rule']})." if first["rule"] else ""
        said.append(f"The dates allow it from {_day(first['day'])}, but {but} legal then.{closed}")
    return said


def _rests_on_one_source(move: dict) -> bool:
    """Whether the longest wait comes from a date rule that a fact which isn't confirmed breaks (rule L9)."""
    checks = [check for team in move["teams"] for check in team["checks"] if "first_day" in check]
    waits = {
        result: [c["first_day"] or "never" for c in checks if c["result"] == result]
        for result in ("broken", "likely broken")
    }
    return max(waits["likely broken"], default="") > max(waits["broken"], default="")


def _let_go(check: dict) -> str:
    """How the team let him go, such as "the Gulls bought Ann out, and that deal ended on July 1, 2026."."""
    name, ended = check["name"], _day(check["ended"])
    did = f"bought {name} out" if check["why"] == "bought him out" else f"stretched what they owe {name}"
    return f"the {check['by']} {did}, and that deal ended when he cleared waivers on {ended}."


def _barred(check: dict, team: str, player: str) -> str:
    """The league's own ban, such as "the league barred the Gulls from getting Ann ..."."""
    said = f"the league barred {team} from getting {player}, in penalties it announced on {_day(check['announced'])}"
    ends = f"The ban's last day is {_day(check['last_day'])}" if check["last_day"] else "The ban has no end date"
    return f"{said}. {ends} (rule {check['rule']})."


def _league_ban(check: dict) -> str:
    return f"NOT LEGAL: {_barred(check, 'the ' + check['by'], check['name'])} {check['link']}"


def _too_many_seasons(check: dict) -> str:
    """Such as "NOT LEGAL: Ann can't go to the Gulls on a two-way deal ..."."""
    return (
        f"{_not_legal(check)}: {check['name']} can't go to the {check['by']} on a two-way deal. That would make "
        f"{len(check['seasons'])} seasons on two-way deals with them, {_list(check['seasons'])}, and the most is "
        f"three (rule {check['rule']})."
    )


def _trade_date(check: dict) -> str:
    name, rule = check["name"], f"(rule {check['rule']})"
    if check["rule"] == "L19":
        return _too_many_seasons(check)
    if check["rule"] == "L18":
        return _league_ban(check)
    if check["rule"] == "L9":
        return (
            f"{_not_legal(check)}: {_let_go(check)} They can't trade for him before {_day(check['first_day'])} {rule}."
        )
    if check["rule"] == "L13":
        when = f"on {_day(check['traded_on'])}" if check["traded_on"] else "earlier this season"
        whose = "next season's" if check["until"] == NEXT else "the season's"
        until = _day(check["first_day"]) if check["first_day"] else f"the day after {whose} last Finals game"
        return f"NOT LEGAL: The {check['by']} traded {name} away {when}. They can't get him back until {until} {rule}."
    if check["why"] == "has to wait":
        return f"{_not_legal(check)}: {name} can't be traded until {_day(check['first_day'])} {rule}."
    if check["why"] == "still in the playoffs":
        return f"NOT LEGAL: {name} can't be traded while the {check['team_name']} are still in the playoffs {rule}."
    if check["why"] == "deal could end":
        ends = f"{name}'s deal ends this season or could"
        said = f"{_not_legal(check)}: {ends}, so he can't be traded after the deadline {rule}."
        if check["turned_down"]:
            return f"{said} Turning down his option in the trade doesn't help, because his deal then ends."
        if check["can_use_option"]:
            said += (
                f" Two ways to fix it: pick up his {check['option']} first, then trade him. Or, likely legal, pick it "
            )
            said += f'up as part of the trade: type "{name} with his option picked up".'
        elif check["option"]:
            said += f" His {check['option']} had to be picked up by {_day(check['use_option_by'])}."
        return said
    offer = f"his team matched an offer the {check['offer_from']} made him"
    return f"NOT LEGAL: {name} can't go there for a year, because {offer} {rule}."


def _is_legal(verdict: str) -> bool:
    return verdict in LEGAL_VERDICTS


def _counts(team: dict) -> list[str]:
    """Why a player counts for a different amount here than on his old team."""
    said, given_up = [], {player["player"] for player in team["without_trade_bonuses"]}
    for player in team["counts"]:
        name, here = player["name"], player["new_team"]
        if fits := player["fits_at"]:
            said.append(
                f"{name} counts as {_money(player['on_old_team'])} for the {player['old_team']} and "
                f"{_money(fits['amount'])} for the {here}, because his new extension is averaged in "
                f"(rule {fits['rule']}). Every total after the trade uses what he is paid this season."
            )
        if bonus := player["trade_bonus"]:
            most, uncut = bonus["adds"] + bonus["gives_up"], _money(bonus["before_maximum"])
            if not most and not bonus["size_known"] and bonus["unclear"]:
                line = f"We don't know what {name}'s trade bonus adds this season"
            elif not most and not bonus["size_known"] and not bonus["at_maximum"]:
                line = f"{name} has a trade bonus, and none of it counts this season"
            elif not most and not bonus["size_known"]:
                line = f"{name}'s trade bonus adds nothing, because he is already at his maximum salary"
            elif not most:
                line = (
                    f"{name}'s trade bonus would be {uncut} this season, but he is at his maximum, so it adds nothing"
                )
            elif player["player"] in given_up:
                line = f"{name}'s trade bonus would add {_money(most)} on the {here}. The amounts below leave it out, "
                line += "because the trade doesn't work even if he gives it up"
            else:
                adds = _money(bonus["adds"]) if bonus["adds"] else "nothing"
                line = f"{name}'s trade bonus adds {adds} to his salary this season, only on the {here}"
                if most < bonus["before_maximum"] and not bonus["size_known"]:
                    line += ". It would be more without his maximum salary"
                elif most < bonus["before_maximum"]:
                    line += f". It is cut from {uncut} to {_money(most)} by his maximum salary"
                if bonus["gives_up"]:
                    line += f". This is after giving up {_money(bonus['gives_up'])}"
            said.append(f"{line} (rule T9).")
            if bonus["unclear"] and (most or not bonus["size_known"]):
                best = "The size of that bonus is our best figure. " if most else ""
                said.append(f"{best}{' '.join(map(_doubt, bonus['unclear']))}")
        for part in player["bonuses"]:
            would, does = ("would", "counts") if part["counts"] else ("wouldn't", "doesn't count")
            said.append(
                f"{name}'s {_money(part['amount'])} bonus {does} in his salary on the {here}, because it {would} have "
                f"been earned by their last season (rule M9)."
                + (f" What it's for: {part['condition'].rstrip('.')}." if part["condition"] else "")
            )
    return said


def _after_season(counted: dict | None) -> list[str]:
    """Why a player counts for one amount for the team sending him and another for the team getting him (rule T20)."""
    said = []
    for player in counted["sends"] if counted else ():
        name, counts, now = player["name"], player["counts"], player["this_season"]
        if counts is not None and counts != now:
            why = "all of his pay next season that is guaranteed"
            if bonus := player["bonus_next_season"]:
                why = (
                    f"the guaranteed part of his pay next season plus {_money(bonus)} in bonuses he is expected to earn"
                )
            said.append(
                f"{name} counts as {_money(counts)} for the team sending him, not {_money(now)}, because that is {why} "
                f"(rule {player['rule']})."
            )
    for player in counted["gets"] if counted else ():
        name, here, there = player["name"], player["counts"], player["on_old_team"]
        if None not in (here, there) and there != player["this_season"]:
            said.append(
                f"{name} counts at his full {_money(here)} here, not the {_money(there)} he counts as for the "
                f"{player['from_team']} (rule {player['rule']})."
            )
    return said


def _move(move: dict) -> list[str]:
    legal_if = f", if {_condition(move['conditions'])}" if _is_legal(move["verdict"]) and move["conditions"] else ""
    said = [f"{move['verdict'].upper()}{legal_if}, checked as of {_day(move['day'])}"]
    said += (
        [f"  In short: {move['reason']['text'].removesuffix('.')}."] if "reason" in move else []
    )  # not for a kind we don't check yet
    said += [f"  {line}" for line in _when(move)]
    said += [f"  {_doubt(doubt)}" for doubt in move["unclear"]]
    said += [f"  {line}" for line in _our_calls(move)]
    said += [f"  Note: {note['what']} (rule {note['rule']})." for note in move["notes"]] + [""]
    for team in move["teams"]:
        checks, season_over = {check["about"]: check for check in team["checks"]}, team["after_season"] is not None
        lines = _sends_and_gets(team) + _touch(checks.get("touch")) + _touch(checks.get("send and get"))
        lines += _picks_and_cash(team)
        lines += _counts(team) + _after_season(team["after_season"])
        lines += _matching(checks["salary matching"], len(team["sends"]) < 2)
        lines += _the_most(team) + _when_combined(team["gets"])
        lines += [_basis(fact) for fact in team["rests_on"] if fact["figure"]] + _by_the_cba(team["by_the_cba"])
        lines += _also_unconfirmed(team["also_unconfirmed"]) + _gives_up_if_off(team["gives_up_if_off"])
        lines += [_trade_date(check) for check in team["checks"] if check["about"] == "trade date"]
        lines += [line for about in ("hard cap", "roster") if about in checks for line in _limits(checks[about])]
        lines += _next_season(team["next_season"], checks)
        lines += _other_ways(checks["salary matching"], len(team["sends"]) < 2, season_over)
        lines += _fix(team["fix"], season_over) + _lock(team["locks"])
        lines += _way_if_off(team["way_if_off"]) + _lock_if_off(team["lock_if_off"])
        lines += [*map(_doubt, team["unclear"]), _after(team["after"], checks["roster"])]
        said += [team["team"]["name"], *(f"  {line}" for line in lines), ""]
    if move["teams"]:
        left_out = "; ".join(f"{part['what']} (rule {part['rule']})" for part in move["not_counted_yet"])
        said += [f"Not counted yet: {left_out}.", ""]
    return said


def in_words(answer: dict) -> str:
    from . import scenario_words  # these use the helpers above, so they can't be loaded before them
    from .signing_words import signing
    from .waiver_words import claiming, waiving

    by_kind = {"sign": signing, "waive": waiving, "claim": claiming}

    questions = [line for question in answer["questions"] for line in [*question_in_words(question), ""]]
    count = answer["scenario"]["moves"]
    in_a_row = count > 1
    said = scenario_words.summary(answer["scenario"]) if in_a_row else questions
    for move in answer["moves"]:
        said += scenario_words.before_a_move(move, answer) if in_a_row else []
        said += scenario_words.reported_move(move)
        said += by_kind.get(move["kind"], _move)(move)
        if behind := move.get("data_behind"):
            said += [f"{LESS_SURE_WITHOUT}{'. '.join(behind['lacks'])}.", ""]
        said += scenario_words.after_a_move(move, count)
    if in_a_row:
        said += questions + scenario_words.start_and_end(answer)
    for sheet in answer["cap_sheets"] if not answer["moves"] else []:  # a move already says where its teams end up
        said += _sheet(sheet, answer["rules"])
    for player in answer["players"]:
        said += _player(player)
    said += scenario_words.reported_notes(answer)
    used = {rule for move in answer["moves"] for rule in move["rules"]} if answer["moves"] else set(answer["rules"])
    if used:
        said += ["Rules used"]
        said += [
            f"  {r['id']} {r['name']} ({r['kind']}{', not fully confirmed' * bool(r['not_confirmed'])}) {r['link']}"
            for r in answer["rules"].values()
            if r["id"] in used
        ]
        said += [""]
    data = answer["data"]
    if data["made_up"]:
        said.append(f"{data['name']}, not real teams.")
    said.append(f"Data from {_day(data['as_of'])}. Moves after that day aren't counted.")
    said += [f"{NOT_IN_DATA}{adds}." for adds in data.get("not_yet", {}).values()]
    return "\n".join(said)
