"""Build a league's files from a starting point and the moves since then. docs/DATA-FORMAT.md describes a record.

Nothing is changed in place: the same starting point and records always give the same files, so taking out a day's
record gives back the league without it.
"""

import csv
import io
import json
import tempfile
from datetime import date
from pathlib import Path

from .assets import CLEARED
from .changes import Layout
from .data import BadData, League, layout, load
from .facts import is_rule
from .judge import site
from .standings import FILE as GAMES

STATES = ("confirmed", "being checked")
# What a row's source is about. A new value here replaces the row's links. Any other change adds its links to them.
MAIN = {
    "salaries.csv": "cap_hit",
    "exceptions.csv": "amount",
    "hard_caps.csv": "hard_cap",
    "holds.csv": "hold",
    "picks.csv": "owner",
    "tax_history.csv": "over_tax",
    "postseason.csv": "status",
    "cash.csv": "amount",
    "draft_rights.csv": "team",
    "departures.csv": "guaranteed",
    "rookie_extensions.csv": "total",
    "required_offers.csv": "team",
}
GOING_BY = (
    "departures.csv",
    "let_go.csv",
    "draft_rights.csv",
    "two_way_seasons.csv",
    "rookie_extensions.csv",
    "required_offers.csv",
)
ABOUT_THE_AMOUNT = {
    "rookie_extensions.csv": {"going_by", "first_pay", "total"},
    "departures.csv": {"going_by", "guaranteed", "at_least", "at_most"},
}
ACTIONS = ("add", "change", "remove")
TWICE = "Is the move in twice, in the starting point too, or resting on a day that was taken out?"
Tables = dict[str, list[dict[str, str]]]


class _Wrong(Exception):
    """One thing that's wrong with a record."""


def read(folder: Path) -> dict[str, str]:
    """Each day's record in the folder, by day. A file with another kind of name could be a day left out by mistake."""
    if not folder.is_dir():
        raise BadData([f"there is no folder {folder}"])
    paths = sorted(path for path in folder.iterdir() if not path.name.startswith("."))
    if odd := [f"{path.name}: isn't a record, which is a day and .json" for path in paths if path.suffix != ".json"]:
        raise BadData(odd)
    return {path.stem: path.read_text(encoding="utf-8") for path in paths}


def build(start: dict[str, str], records: dict[str, str]) -> dict[str, str]:
    """The league's files, by name, after every day's record. Raises BadData if a record or the result is wrong."""
    days = sorted(records)
    files, problems = _apply(start, {day: records[day] for day in days})
    if problems:
        raise BadData(problems)
    if found := _load_problems(files):
        raise BadData(_blame(start, records, days) or found)
    return files


def _blame(start: dict[str, str], records: dict[str, str], days: list[str]) -> list[str]:
    """The same problems, with the first day they are there."""
    for count in range(len(days) + 1):
        if found := _load_problems(_apply(start, {day: records[day] for day in days[:count]})[0]):
            where = f"After {days[count - 1]}.json" if count else "The starting point"
            return [f"{where}: {problem}" for problem in found]
    return []


def league_of(files: dict[str, str]) -> League:
    """The league that these files hold. Raises BadData."""
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="")
        return load(Path(folder))


def _load_problems(files: dict[str, str]) -> list[str]:
    try:
        league_of(files)
    except BadData as error:
        return error.problems
    return []


def _apply(start: dict[str, str], records: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    has = layout(start)
    tables = {name: list(csv.DictReader(io.StringIO(start[name], newline=""))) for name in has.columns}
    about = json.loads(start["league.json"])
    changed, problems = set(), []
    in_log: dict[str, str] = {}
    for day, text in records.items():
        try:
            moves = _moves(day, text, about["as_of"])
        except _Wrong as wrong:
            problems.append(f"{day}.json: {wrong}")
            continue
        for number, move in enumerate(moves, 1):
            place = f"{day}.json move {number}"
            before = len(problems)
            try:
                _check_move(move)
                for line in move.get("log", []):
                    if in_log.setdefault(line, place) != place:
                        raise _Wrong(f"{line} is already in {in_log[line]}")
            except _Wrong as wrong:
                problems.append(f"{place}: {wrong}")
                continue
            for index, fact in enumerate(move["facts"], 1):
                try:
                    changed.add(_apply_fact(tables, fact, day, has))
                except _Wrong as wrong:
                    problems.append(f"{place} fact {index}: {wrong}")
            if len(problems) == before:
                problems += [f"{place}: {double}" for double in _on_two_teams(tables, move["facts"])]
    files = start | {name: _text(start[name], tables[name]) for name in changed}
    if records and not problems:
        files["league.json"] = json.dumps(about | {"as_of": max(records)}, indent=2, ensure_ascii=False) + "\n"
    return files, problems


def _text(before: str, rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, next(csv.reader(io.StringIO(before))), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _moves(day: str, text: str, starts: str) -> list:
    if not _is_day(day):
        raise _Wrong("the name has to be a day like 2026-12-26")
    if day < starts:
        raise _Wrong(f"is before the starting point, {starts}")
    try:
        record = json.loads(text, object_pairs_hook=_no_doubles)
    except ValueError as error:
        raise _Wrong(f"can't be read. {error}") from None
    if not isinstance(record, dict) or list(record) != ["moves"] or not isinstance(record["moves"], list):
        raise _Wrong('has to be {"moves": [...]}')
    return record["moves"]


def _no_doubles(pairs: list[tuple[str, object]]) -> dict:
    """JSON keeps the last of two values with one name, and the first would be gone without a word."""
    names = [name for name, _ in pairs]
    if twice := sorted({name for name in names if names.count(name) > 1}):
        raise ValueError(f"{', '.join(twice)} is there twice")
    return dict(pairs)


def _check_move(move: object) -> None:
    _only(move, {"what", "official", "facts"}, {"log", "note"})
    if not isinstance(move["what"], str) or not move["what"].strip():
        raise _Wrong("what is empty. Say what happened")
    _links(move, "official")
    log = move.get("log", [])
    if not isinstance(log, list) or not all(isinstance(line, str) and line for line in log):
        raise _Wrong("log has to be a list of the NBA's own names for its lines, such as Waive 9")
    if not isinstance(move["facts"], list):
        raise _Wrong("facts has to be a list")


def _only(thing: object, needed: set[str], optional: set[str]) -> None:
    if not isinstance(thing, dict):
        raise _Wrong("has to be a set of names and values in { }")
    if missing := sorted(needed - set(thing)):
        raise _Wrong(f"needs {', '.join(missing)}")
    if unknown := sorted(set(thing) - needed - optional):
        raise _Wrong(f"doesn't know {', '.join(unknown)}")


def _is_day(value: object) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _links(thing: dict, name: str) -> None:
    links = thing[name]
    if not isinstance(links, list) or not links or not all(isinstance(link, str) and site(link) for link in links):
        raise _Wrong(f"{name} has to be a list of links that start with https://")


def _apply_fact(tables: Tables, fact: object, day: str, has: Layout) -> str:
    """Make the change and return the file it's in."""
    action = _check_fact(fact, day, has)
    name, rows, links = fact["file"], tables[fact["file"]], fact["sources"]
    asked = _cells(tables, fact, action, has)
    if action == "add":
        if missing := [column for column in has.columns[name] if column not in asked and column != "source"]:
            raise _Wrong(f"add needs {', '.join(missing)} too. Leave it empty if it isn't known")
        if any(asked.items() <= row.items() for row in rows):
            raise _Wrong(f"{name} already has that row. {TWICE}")
        row = asked | ({"source": " ".join(links)} if "source" in has.columns[name] else {})
        _insert(rows, row)
    else:
        fits = [row for row in rows if asked.items() <= row.items()]
        if len(fits) != 1:
            found = f"{len(fits)} rows in {name} fit" if fits else f"no row in {name} fits"
            raise _Wrong(f"{found} {_shown(asked)}. It has to be exactly one")
        row = fits[0]
        if action == "remove":
            rows.remove(row)
            return name
        _change(name, row, _cells(tables, fact, "from", has), _cells(tables, fact, "to", has), links)
    if fact["state"] == "being checked" and row.get("unclear") == "":
        raise _Wrong("is being checked, so unclear has to say why")
    amount = "amount" if name == "cash.csv" else "cap_hit"
    says_pay = amount in fact.get("to", asked)
    if fact["state"] == "being checked" and says_pay and row.get(amount) and row.get("checking") == "":
        raise _Wrong("is being checked, so checking has to say where the amount comes from")
    # Any other change to an extension, such as a used trade bonus, says nothing about what it pays.
    # And that another team claimed him says nothing about what his contract guaranteed.
    about_pay = action == "add" or name not in ABOUT_THE_AMOUNT or ABOUT_THE_AMOUNT[name] & fact["to"].keys()
    # How a deal ended can be open only because nobody knows the day. Then there is no word to go by.
    only_the_day = (
        name == "let_go.csv" and fact["state"] == "being checked" and "yes" not in (row["stretched"], row["bought_out"])
    )
    if (
        name in GOING_BY
        and about_pay
        and not (only_the_day and not row["going_by"])
        and (fact["state"] == "being checked") != bool(row["going_by"])
    ):
        raise _Wrong(
            "is being checked, so going_by has to say whose word it is, and has to be empty once it's confirmed"
        )
    clears = action == "add" or "cleared" in fact.get("to", {})
    if (
        name == "free_agents.csv"
        and clears
        and fact["state"] == "confirmed"
        and "cleared" in row
        and row["cleared"] != (CLEARED if row["waived"] not in ("", "none") else "")
    ):
        raise _Wrong(f"is confirmed, so cleared has to be {CLEARED} if he was waived, and empty if he wasn't")
    if fact["state"] == "confirmed" and says_pay and row.get("checking"):
        raise _Wrong("is confirmed, so checking has to be empty")
    return name


def _check_fact(fact: object, day: str, has: Layout) -> str:
    """Check everything but the rows, and return what to do."""
    _only(fact, {"file", "state", "sources", "checked"}, {*ACTIONS, "from", "to", "rule", "note"})
    if isinstance(fact["file"], str) and (why := has.why_not(fact["file"])):
        raise _Wrong(why)
    if fact["file"] not in list(has.columns):
        raise _Wrong(f"file is {fact['file']!r}. It has to be one of: {', '.join(has.columns)}")
    if fact["file"] == GAMES:
        raise _Wrong(f"{GAMES} isn't changed by moves. The daily job keeps it")
    if fact["state"] not in STATES:
        raise _Wrong(f"state is {fact['state']!r}. It has to be one of: {', '.join(STATES)}")
    _links(fact, "sources")
    if "rule" in fact and not is_rule(fact["rule"]):
        raise _Wrong(f"rule {fact['rule']} isn't on the list in rules/rules.json")
    if fact["state"] == "confirmed" and "rule" not in fact and len({site(link) for link in fact["sources"]}) < 2:
        raise _Wrong(
            "confirmed needs links to two different sites. With one, it's being checked, unless a rule "
            "allows nothing else"
        )
    if not _is_day(fact["checked"]):
        raise _Wrong(f"checked is {fact['checked']!r}. Write days like 2026-12-26")
    if fact["checked"] < day:
        raise _Wrong("checked is before the move")
    actions = [action for action in ACTIONS if action in fact]
    changing = actions == ["change"]
    if len(actions) != 1 or ("to" in fact) != changing or ("from" in fact) != changing:
        raise _Wrong(
            "needs one of add, change or remove. A change also needs from and to, and the others can't have them"
        )
    return actions[0]


def _change(name: str, row: dict[str, str], old: dict[str, str], new: dict[str, str], links: list[str]) -> None:
    """The old values stop a move that's in twice, or that rests on a day taken out since."""
    if set(old) != set(new):
        raise _Wrong("from and to need the same columns")
    if same := [column for column in new if old[column] == new[column]]:
        raise _Wrong(f"from and to are the same for {', '.join(same)}")
    if wrong := {column: row[column] for column in old if row[column] != old[column]}:
        raise _Wrong(f"from doesn't match {name}, which has {_shown(wrong)}. {TWICE}")
    row.update(new)
    if "source" in row:
        kept = [] if MAIN.get(name) in new else [link for link in row["source"].split(" ") if link not in links]
        row["source"] = " ".join([*links, *kept])


def _shown(cells: dict[str, str]) -> str:
    return ", ".join(f"{column} {value or 'empty'}" for column, value in cells.items())


def _cells(tables: Tables, fact: dict, part: str, has: Layout) -> dict[str, str]:
    """Some columns and their values, as text. A team or player nobody knows is refused here, where it can be named."""
    name, cells = fact["file"], fact[part]
    if not isinstance(cells, dict) or not cells:
        raise _Wrong(f"{part} has to be a set of columns and values")
    if unknown := [column for column in cells if column not in has.columns[name]]:
        raise _Wrong(has.why_not(name, unknown) or f"{name} has no column {', '.join(unknown)}")
    if "source" in cells:
        raise _Wrong("source is filled in from sources")
    for column, value in cells.items():
        if not isinstance(value, str | int) or isinstance(value, bool):
            raise _Wrong(f"{column} has to be text or a whole number")
    cells = {column: str(value).strip() for column, value in cells.items()}
    for column, file, key in (
        ("player_id", "players.csv", "player_id"),
        ("team", "teams.csv", "team"),
        ("from_team", "teams.csv", "team"),
        ("to_team", "teams.csv", "team"),
        ("owner", "teams.csv", "team"),
    ):
        value = cells.get(column)
        if value and file != name and value != "none" and value not in {row[key] for row in tables[file]}:
            raise _Wrong(f"{column} {value} isn't in {file}")
    return cells


def _insert(rows: list[dict[str, str]], row: dict[str, str]) -> None:
    """Put it after the team's other rows, so that the difference between two days is easy to read."""
    same = [index for index, other in enumerate(rows) if "team" in row and other["team"] == row["team"]]
    rows.insert(same[-1] + 1 if same else len(rows), row)


def _on_two_teams(tables: Tables, facts: list[dict]) -> list[str]:
    """A move is one thing, so nobody can be between teams once all of it is in."""
    if not any(fact["file"] == "salaries.csv" for fact in facts):
        return []
    names = {row["player_id"]: row["name"] for row in tables["players.csv"]}
    teams: dict[tuple[str, str], set[str]] = {}
    for row in tables["salaries.csv"]:
        if row["status"] != "waived":
            teams.setdefault((row["player_id"], row["season"]), set()).add(row["team"])
    return [
        f"leaves {names.get(player, player)} on two teams in {season}, {' and '.join(sorted(on))}"
        for (player, season), on in teams.items()
        if len(on) > 1
    ]
