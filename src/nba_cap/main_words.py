"""What a person reads before saying yes to a day's moves: each move in plain words, its links and what isn't sure."""

from collections.abc import Iterable
from datetime import date

from .data import League
from .main_moves import GONE, NEW, Change

FILES = {"departures.csv": "what his deal guaranteed", "let_go.csv": "how he was let go", "salaries.csv": "pay"}
ROUNDS = {"1": "first-round", "2": "second-round"}
UNDONE = "The practice copy doesn't have it any more"
CHECKING = "still being checked"


def day_in_words(day: str) -> str:
    shown = date.fromisoformat(day)
    return f"{shown:%B} {shown.day}"


def links(move: dict) -> str:
    every = [*move["official"], *(link for fact in move["facts"] for link in fact["sources"])]
    return ", ".join(dict.fromkeys(every))


def offered(change: Change, league: League) -> list[str]:
    """The move, and under it what it changes."""
    sure, unsure = details(change.move, league)
    lines = [f"- {day_in_words(change.day)}: {change.move['what']}"]
    if change.kind == GONE:
        return [*lines, f"  - {UNDONE}"]
    if change.kind != NEW:
        before = [details(move, league) for _, move in change.old]
        was, doubted = ([line for one in before for line in one[part]] for part in (0, 1))
        gone = [line for line in was + doubted if line not in sure + unsure]
        sure = [line for line in sure if line not in was] + [f"No longer: {line}" for line in gone]
        unsure = [line for line in unsure if line not in doubted]
        if not sure and not unsure:
            differ = _differ(change, league)
            sure = [f"{about}: {theirs}, and it was {ours}" for about, ours, theirs in differ]
            sure = sure or ["Only its links, days or notes are new"]
    lines += [f"  - {line}" for line in sure]
    lines += [f"  - {CHECKING[0].upper()}{CHECKING[1:]}: {line}" for line in unsure]
    return [*lines, f"  - Sources: {links(change.move)}"]


def by_hand(change: Change, league: League) -> list[str]:
    """Where a person's version and the practice copy's differ. Nothing if only the links or notes do."""
    about = f"- {day_in_words(change.day)}: {change.move['what']}"
    if change.kind == GONE:
        return [f"{about}. {UNDONE}"]
    if not change.old:
        return [f"{about}. A person took it out of the main data, and the practice copy has a new version"]
    days = ", ".join(day_in_words(day) for day, _ in change.old if day != change.day)
    differ = [f"  - The day: main data {days}, practice copy {day_in_words(change.day)}"] if days else []
    differ += [
        f"  - {what}: main data {ours}, practice copy {theirs}" for what, ours, theirs in _differ(change, league)
    ]
    return [about, *differ] if differ else []


def players(move: dict, league: League) -> set[str]:
    return {_player(_cells(fact), league) for fact in move["facts"] if "player_id" in _cells(fact)}


def details(move: dict, league: League) -> tuple[list[str], list[str]]:
    """What a move changes, for a person: what is confirmed, and what isn't."""
    lines: tuple[list[str], list[str]] = ([], [])
    picks = 0
    for fact in move["facts"]:
        unsure = fact["state"] != "confirmed"
        if unsure and fact["file"] == "picks.csv" and not _new(fact).get("owner"):
            picks += 1
        elif fact["file"] == "linked_firsts.csv":  # it follows from the picks
            continue
        elif said := _said(fact, league) or (unsure and _whose(fact, league)):
            lines[unsure].append(". ".join(filter(None, [said, fact.get("note") if unsure else ""])))
    if picks:
        lines[True].append(f"{picks} {'pick' if picks == 1 else 'picks'}. We don't know yet which ones moved")
    return lines


def _said(fact: dict, league: League) -> str:
    """The facts a person would ask about. The rest, such as trade dates, follow from the move."""
    file, cells, new = fact["file"], _cells(fact), _new(fact)
    if "remove" in fact:
        return ""
    if file == "salaries.csv" and "cap_hit" in new and cells.get("status") != "two-way":
        pay = _amount(new["cap_hit"])
        whose = f", from {new['checking']}" if new.get("checking") else ""
        kind = "what he is still owed" if cells.get("status") == "waived" else "pay"
        return f"{_player(cells, league)}'s {cells.get('season')} {kind} from the {_team(cells, league)}: {pay}{whose}"
    if file == "hard_caps.csv" and new.get("hard_cap", "none") != "none":
        return f"The {_team(cells, league)} are locked under the {new['hard_cap']} (rule {cells.get('rule_id')})"
    if file == "exceptions.csv" and ("amount" in new or "status" in new):
        left = new.get("status") if new.get("status") == "used up" else _amount(new.get("amount", ""))
        about = f". {cells['detail']}" if cells.get("detail") else ""
        kind = f"{cells['exception']} exception" if cells.get("exception") else "exception"
        return f"The {_team(cells, league)}' {kind}: {left}{about}"
    if file == "picks.csv" and new.get("owner"):
        owner = "nobody" if new["owner"] == "none" else f"the {_team({'team': new['owner']}, league)}"
        return f"{_whose(fact, league)} goes to {owner}"
    if file == "cash.csv" and "amount" in new:
        sent, got = (_team({"team": cells.get(side, "")}, league) for side in ("from_team", "to_team"))
        return f"The {sent} paid the {got}: {_amount(new['amount'])}"
    return ""


def _differ(change: Change, league: League) -> list[tuple[str, str, str]]:
    """Each value that isn't the same: what it is, in the main data, and in the practice copy."""
    ours, theirs = _values((move for _, move in change.old), league), _values([change.move], league)
    return [
        (about, ours.get(about, "nothing"), theirs.get(about, "nothing"))
        for about in {**ours, **theirs}
        if ours.get(about) != theirs.get(about)
    ]


def _values(moves: Iterable[dict], league: League) -> dict[str, str]:
    found = {}
    for fact in (fact for move in moves for fact in move["facts"]):
        whose = _whose(fact, league)
        if "remove" in fact:
            found[f"{whose}, {' '.join(str(value) for value in fact['remove'].values())}"] = "taken out"
        else:
            found |= {f"{whose}, {name.replace('_', ' ')}": str(value) or "empty" for name, value in _new(fact).items()}
        if fact["state"] != "confirmed":
            found[f"{whose}, how sure"] = CHECKING
    return found


def _whose(fact: dict, league: League) -> str:
    cells = _cells(fact)
    team = f"The {_team(cells, league)}" if "team" in cells else ""
    if fact["file"] == "picks.csv":
        return f"{team}' {cells.get('year')} {ROUNDS.get(str(cells.get('round')), '')} pick"
    who = _player(cells, league) if "player_id" in cells else team
    what = FILES.get(fact["file"], fact["file"].removesuffix(".csv").replace("_", " "))
    more = [str(cells[name]) for name in ("season", "exception", "detail", "picks") if cells.get(name)]
    return ", ".join(filter(None, [who, what, *more]))


def _cells(fact: dict) -> dict:
    return fact.get("add") or fact.get("remove") or fact["change"] | fact["to"]


def _new(fact: dict) -> dict:
    return fact.get("add") or fact.get("to") or {}


def _amount(value: object) -> str:
    text = str(value)
    return f"${int(text):,}" if text.isdigit() else text or "not known yet"


def _team(cells: dict, league: League) -> str:
    team = league.teams.get(str(cells.get("team", "")))
    return team.name if team else str(cells.get("team", "team"))


def _player(cells: dict, league: League) -> str:
    player = league.players.get(str(cells.get("player_id", "")))
    return player.name if player else f"Player {cells.get('player_id')}"
