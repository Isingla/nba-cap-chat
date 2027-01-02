"""Named changes to the data format. Data that doesn't have one yet still loads, and what it adds isn't known.

There are real facts to try it with: here the format is what it was before these were added, and each is a named change.
"""

import csv
import json
import os
import shlex
import shutil
import subprocess
import sys
from itertools import permutations
from pathlib import Path

import pytest
from conftest import LEAGUE

from nba_cap import assets, changes, daily, data, records, standings
from nba_cap.cli import main
from nba_cap.engine import SURE
from nba_cap.words import LESS_SURE_WITHOUT, NOT_IN_DATA

ROOT = LEAGUE.parent
WAIVE_AND_SIGN = "scenario waive Goats 9054 then sign Herons 9054 minimum 1 --on 2027-01-15".split()
GAMES = {
    "adds": "The season's finished games",
    "files": {"games.csv": standings.COLUMNS},
    "without_it": {
        "ask": ["claim", "Herons", "Quimby"],
        "says": "We don't have this season's results",
        "no_verdict": "It only says which team comes first",
    },
}
YEARS = {
    "adds": "A player's years in the league",
    "columns": {"trade_facts.csv": {"years": ""}},
    "without_it": {"ask": WAIVE_AND_SIGN, "says": "how long Horace Inkwell has been in the league"},
}
CASH_TRADE = ["trade", "Foxes", "$1,500,000", "Goats", "2028 second"]
CASH = {
    "adds": "Cash paid in trades",
    "files": {"cash.csv": assets.COLUMNS["cash.csv"]},
    "without_it": {"ask": CASH_TRADE, "says": "We don't know what cash they paid"},
}
NEW_MEANING = {"adds": "Pay without the likely bonuses", "both_halves": "cap_hit had the bonuses in it before"}
TWO_WAY = {"what": "x", "official": ["https://log.example/a"]}


@pytest.fixture(autouse=True)
def read_again():
    """The changes are only read once, and a test can write new ones."""
    changes._texts.cache_clear()
    yield
    changes._texts.cache_clear()


@pytest.fixture
def define(monkeypatch, tmp_path):
    """The format before these changes, with each of them as a named one.

    The real changes are there too, because the made-up league has them. These tests should hold whatever those are, so
    a ticket that adds one rarely has to touch this file. One that changes games.csv or cash.csv may have to.
    """
    folder, columns = tmp_path / "format-changes", dict(data.COLUMNS)
    shutil.copytree(changes.FOLDER, folder)
    monkeypatch.setattr(changes, "FOLDER", folder)

    def run(**named):
        for name, change in named.items():
            for file in change.get("files", {}):
                columns.pop(file, None)
            for file, added in change.get("columns", {}).items():
                if file in columns:
                    columns[file] = [column for column in columns[file] if column not in added]
            (folder / f"{name.replace('_', '-')}.json").write_text(json.dumps(change))
        monkeypatch.setattr(data, "COLUMNS", columns)
        changes._texts.cache_clear()

    return run


@pytest.fixture
def careless(monkeypatch):
    """What a ticket could do by mistake: read a file that isn't there as one without rows."""
    monkeypatch.setattr(data.Tables, "__missing__", lambda self, file: [])


def mark(folder: Path, *names: str) -> None:
    for name in names:
        (folder / f"format-{name}.txt").write_text("It has it\n")


def drop(folder: Path, change: dict, name: str = "") -> None:
    """The league as it was before a change."""
    for file in change.get("files", {}):
        (folder / file).unlink()
    for file, added in change.get("columns", {}).items():
        with (folder / file).open(newline="") as lines:
            rows = list(csv.DictReader(lines))
            kept = [column for column in rows[0] if column not in added]
        with (folder / file).open("w", newline="") as lines:
            writer = csv.DictWriter(lines, kept, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    if name:
        (folder / f"format-{name}.txt").unlink()
    for path in changes.FOLDER.glob("*.json"):  # one that adds to its files can't be there without it either
        other = json.loads(path.read_text())
        if change.get("files", {}).keys() & other.get("columns", {}).keys():
            assert "both_halves" not in other
            (folder / f"format-{path.stem}.txt").unlink(missing_ok=True)


def texts(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text() for path in folder.iterdir()}


def problems(ask, folder):
    return ask("sheet", "Gulls", "--data", folder, code=1)["problems"]


# The league in this repo, and the changes that are in the format now


def test_the_made_up_league_has_every_change():
    league = data.load(LEAGUE)
    assert league.not_yet == {}
    assert {path.stem.removeprefix("format-") for path in LEAGUE.glob("format-*")} == {
        path.stem for path in changes.FOLDER.glob("*.json")
    }


def silent(words, full: Path, spare: Path) -> list[str]:
    """The changes whose without_it isn't true: the answer has to say it without them, and not with them."""
    found = []
    for path in changes.FOLDER.glob("*.json"):
        change = json.loads(path.read_text())
        if "both_halves" in change:
            continue
        folder, try_it = spare / path.stem, change["without_it"]
        shutil.copytree(full, folder)
        drop(folder, change, path.stem)
        without, having = (words(*try_it["ask"], "--data", data) for data in (folder, full))
        # the lines that every answer has on such data aren't enough
        every = (NOT_IN_DATA, LESS_SURE_WITHOUT)
        own_words = "\n".join(line for line in without.splitlines() if not line.startswith(every))
        if try_it["says"] not in own_words or try_it["says"] in having:
            found.append(path.stem)
    return found


def test_every_change_says_so_in_an_answer_when_the_data_does_not_have_it(words, tmp_path):
    assert silent(words, LEAGUE, tmp_path) == []


def test_a_change_that_no_answer_says_anything_about_is_found(words, careless, define, league, tmp_path):
    quiet = {
        "adds": "Two-way seasons",
        "files": {"two_way_seasons.csv": assets.COLUMNS["two_way_seasons.csv"]},
        "without_it": {"ask": ["sheet", "Gulls"], "says": "We don't know his two-way seasons"},
    }
    define(games=GAMES, years=YEARS, quiet=quiet)
    mark(league.folder, "games", "years", "quiet")
    assert "quiet" in silent(words, league.folder, tmp_path / "spare")


# A verdict that would be wrong because the data is behind


def verdicts(capsys, command: list[str], folder: Path) -> list[str]:
    code = main([*command, "--json", "--data", str(folder)])
    said = capsys.readouterr().out
    return [move["verdict"] for move in json.loads(said)["moves"]] if code == 0 else []


def in_readme() -> list[list[str]]:
    lines = [line for line in (ROOT / "README.md").read_text().splitlines() if line.startswith("    uv run cap ")]
    asked = [shlex.split(line, comments=True)[3:] for line in lines if "lakers" not in line]
    return [[word for word in command if word != "--json"] for command in asked]


def too_sure(capsys, full: Path, spare: Path) -> list[str]:
    """The changes without which some verdict is sure and another one than with them. Only no_verdict allows a sure one,
    so this is what finds one that isn't true."""
    found, every = [], {path.stem: json.loads(path.read_text()) for path in changes.FOLDER.glob("*.json")}
    behind = {name: change["without_it"] for name, change in every.items() if "without_it" in change}
    commands = in_readme() + [CASH_TRADE, WAIVE_AND_SIGN] + [without["ask"] for without in behind.values()]
    having = [verdicts(capsys, command, full) for command in commands] if behind else []
    for name in behind:
        shutil.copytree(full, spare / name)
        drop(spare / name, every[name], name)
        for command, sure in zip(commands, having, strict=True):
            pairs = list(zip(sure, verdicts(capsys, command, spare / name), strict=False))
            if any(now in SURE and now != was for was, now in pairs):
                found.append(f"{name}: {' '.join(command)}: {pairs}, with it and without it")
    return found


def test_no_verdict_is_too_sure_when_the_data_does_not_have_a_change(capsys, tmp_path):
    assert too_sure(capsys, LEAGUE, tmp_path) == []


@pytest.mark.parametrize(
    "command", [CASH_TRADE, WAIVE_AND_SIGN, ["sign", "Foxes", "Dovetail"], ["waive", "Gulls", "9006"]]
)
def test_no_verdict_is_sure_even_where_the_code_forgets_to_ask(ask, words, careless, define, league, command):
    """Here it takes the missing cash for none, so by itself it would say the trade is legal."""
    before = [move["verdict"] for move in ask(*command)["moves"]]
    define(cash=CASH)
    drop(league.folder, CASH)
    moves = ask(*command, "--data", league.folder)["moves"]
    assert moves and not [move for move in moves if move["verdict"] in SURE]
    assert '"verdict": "legal"' not in json.dumps([move | {"data_behind": None} for move in moves])
    assert all(move["data_behind"]["lacks"] == [CASH["adds"]] for move in moves)
    if command != CASH_TRADE:
        assert [move["data_behind"]["verdict"] for move in moves] == before
    said = words(*command, "--data", league.folder)
    assert "LIKELY " in said and f"{LESS_SURE_WITHOUT}{CASH['adds']}." in said


def test_a_change_that_wrongly_says_no_verdict_depends_on_it_is_found(capsys, careless, define, league, tmp_path):
    says_none = CASH["without_it"] | {"ask": ["sheet", "Gulls"], "no_verdict": "It's only money"}
    define(cash=CASH | {"without_it": says_none})
    mark(league.folder, "cash")
    assert too_sure(capsys, league.folder, tmp_path / "spare")


def test_a_file_the_data_does_not_have_is_never_read_as_an_empty_one(ask, define, league):
    define(cash=CASH)
    drop(league.folder, CASH)
    with pytest.raises(LookupError, match=r"doesn't have cash\.csv yet"):
        ask("sheet", "Gulls", "--data", league.folder)


def test_a_change_can_add_to_the_file_of_another_one(words, define, league, tmp_path):
    games = GAMES | {"files": {"games.csv": [column for column in standings.COLUMNS if column != "source"]}}
    sources = GAMES | {"files": {}, "columns": {"games.csv": {"source": "not known"}}}
    define(games=games, sources=sources)
    mark(league.folder, "games", "sources")
    found = silent(words, league.folder, tmp_path / "spare")
    assert "sources" in found and "games" not in found  # no answer shows a game's source


# Data that is one change behind


def test_every_answer_says_what_the_data_does_not_have_yet(ask, words, careless, define, league):
    assert "not_yet" not in ask("sheet", "Gulls")["data"] and NOT_IN_DATA not in words("sheet", "Gulls")
    define(cash=CASH)
    drop(league.folder, CASH)
    trade = (*CASH_TRADE, "--data", league.folder)
    assert ask(*trade)["data"]["not_yet"]["cash"] == "Cash paid in trades"
    assert f"{NOT_IN_DATA}Cash paid in trades." in words(*trade)


def test_a_column_the_data_does_not_have_yet_is_not_known(ask, define, league):
    assert ask(*WAIVE_AND_SIGN)["moves"][1]["verdict"] == "legal"
    define(years=YEARS)
    drop(league.folder, YEARS)
    move = ask(*WAIVE_AND_SIGN, "--data", league.folder)["moves"][1]
    assert move["verdict"] == "can't tell"
    assert "how long Horace Inkwell has been in the league" in str(move["unclear"])
    assert data.load(league.folder).not_yet["years"].adds == YEARS["adds"]


def test_a_file_the_data_does_not_have_yet_is_not_known(ask, words, define, league):
    assert ask("claim", "Herons", "Quimby")["moves"][0]["who_first"]["record"] == "2-6"
    define(games=GAMES)
    drop(league.folder, GAMES)
    without = ask("claim", "Herons", "Quimby", "--data", league.folder)["moves"][0]
    assert without["who_first"]["record"] is None
    assert GAMES["without_it"]["says"] in words("claim", "Herons", "Quimby", "--data", league.folder)
    assert data.load(league.folder).not_yet["games"].adds == GAMES["adds"]


def test_answers_that_do_not_need_the_change_stay_the_same(ask, define, league):
    asked = [("sheet", "Gulls"), ("trade", "Gulls", "9006", "Goats", "9053")]
    before = [ask(*one) for one in asked]
    define(games=GAMES, years=YEARS)
    drop(league.folder, GAMES)
    drop(league.folder, YEARS)
    after = [ask(*one, "--data", league.folder) for one in asked]
    (move,) = after[1]["moves"]  # all but how sure it is, because the code can't tell that it doesn't need them
    move["verdict"] = move.pop("data_behind")["verdict"]
    was = before[1]["moves"][0]
    assert move["reason"]["others"][0] | {"others": []} == was["reason"]
    move["reason"] = was["reason"]
    for team in move["teams"]:
        for part in (team["most_it_can_take_in"], *(player["combine"] for player in team["gets"])):
            assert part["sure"] is False
            part["sure"] = True
    for answer in after:
        assert set(answer["data"].pop("not_yet")) >= {"games", "years"}
    assert after == before


def test_the_order_in_which_the_data_gets_two_changes_makes_no_difference(ask, define, league):
    asked = [("sheet", "Gulls"), WAIVE_AND_SIGN, ("claim", "Herons", "Quimby")]
    before = [ask(*one) for one in asked]
    define(games=GAMES, years=YEARS)
    full = texts(league.folder)
    for order in permutations(["games", "years"]):
        drop(league.folder, GAMES)
        drop(league.folder, YEARS)
        for name in order:
            file = {"games": "games.csv", "years": "trade_facts.csv"}[name]
            (league.folder / file).write_text(full[file])
            mark(league.folder, name)
            data.load(league.folder)  # and it loads in between
        assert [ask(*one, "--data", league.folder) for one in asked] == before
        for name in order:
            (league.folder / f"format-{name}.txt").unlink()


# What stays an error


def test_a_change_the_code_does_not_know_is_refused_by_name(ask, league):
    mark(league.folder, "moon-landings")
    (said,) = problems(ask, league.folder)
    assert "format-moon-landings.txt" in said and "doesn't know the change moon-landings" in said


def test_a_change_both_halves_need_is_refused_without_it(ask, define, league):
    before = ask("sheet", "Gulls")
    define(made_up_pay=NEW_MEANING)
    (said,) = problems(ask, league.folder)
    assert "made-up-pay" in said and NEW_MEANING["both_halves"] in said
    mark(league.folder, "made-up-pay")
    assert ask("sheet", "Gulls", "--data", league.folder) == before


@pytest.mark.parametrize("behind", [False, True])
def test_a_wrong_column_is_still_an_error_with_its_line(ask, define, league, behind):
    define(years=YEARS)
    if behind:
        drop(league.folder, YEARS)
    else:
        mark(league.folder, "years")
    league("trade_facts.csv", "can_veto,", "can_vote,")
    (said,) = problems(ask, league.folder)
    assert said.startswith("trade_facts.csv line 1: needs the columns") and "can_vote" in said


def test_data_with_only_half_of_a_change_is_an_error(ask, define, league):
    define(games=GAMES, years=YEARS)
    said = problems(ask, league.folder)  # it has both, and says it has neither
    assert any(one.startswith("games.csv") and "format-games.txt" in one for one in said)
    assert any(one.startswith("trade_facts.csv line 1") and "format-years.txt" in one for one in said)
    drop(league.folder, GAMES)
    drop(league.folder, YEARS)
    mark(league.folder, "games", "years")
    said = problems(ask, league.folder)  # and the other way around
    assert "games.csv is missing" in said
    assert any(one.startswith("trade_facts.csv line 1: needs the columns") for one in said)


def test_a_change_to_a_file_from_another_change_needs_that_one_too(ask, define, league):
    venue = YEARS | {"columns": {"games.csv": {"winner": ""}}}
    games = GAMES | {"files": {"games.csv": [c for c in standings.COLUMNS if c != "winner"]}}
    define(games=games, winners=venue)
    drop(league.folder, GAMES)
    assert ask("sheet", "Gulls", "--data", league.folder)["cap_sheets"]
    mark(league.folder, "winners")
    (said,) = problems(ask, league.folder)
    assert "winners" in said and "games.csv" in said


@pytest.mark.parametrize("name", ["format-Years.txt", "format-years.json", "format-.txt"])
def test_a_mark_with_an_odd_name_is_refused(ask, league, name):
    (league.folder / name).write_text("")
    assert any(name in one for one in problems(ask, league.folder))


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ("{", "can't be read"),
        ({"adds": ""}, "adds"),
        ({"adds": "x"}, "without_it or both_halves"),
        (YEARS | {"both_halves": "x"}, "without_it or both_halves"),
        (YEARS | {"colums": {}}, "colums"),
        (YEARS | {"columns": {"trade_facts.csv": {"years": None}}}, "years"),
        (NEW_MEANING | {"columns": {"trade_facts.csv": {"years": ""}}}, "years"),
        (YEARS | {"columns": {"trade_facts.csv": {"can_veto": ""}}}, "can_veto"),
        (YEARS | {"columns": {"nothing.csv": {"years": ""}}}, "nothing.csv"),
        (YEARS | {"files": {"teams.csv": ["team"]}}, "teams.csv"),
        (YEARS | {"without_it": {"ask": ["sheet"]}}, "without_it"),
    ],
)
def test_a_change_that_is_written_down_wrong_stops_every_league(ask, monkeypatch, tmp_path, change, says):
    folder = tmp_path / "format-changes"
    folder.mkdir()
    monkeypatch.setattr(changes, "FOLDER", folder)
    (folder / "years.json").write_text(change if isinstance(change, str) else json.dumps(change))
    said = problems(ask, LEAGUE)
    assert any(one.startswith("format-changes/years.json") and says in one for one in said), said


def test_two_changes_can_not_add_the_same_column(ask, define, league):
    define(years=YEARS, seasons=YEARS)
    assert any("years" in one and "seasons" in one for one in problems(ask, league.folder))


# Records of moves and the daily job


def fact(**what):
    links = ["https://log.example/a", "https://news.example/b"]
    return {"file": "trade_facts.csv", "state": "confirmed", "sources": links, "checked": "2026-12-30"} | what


def test_records_are_added_to_data_that_is_one_change_behind(define, league):
    define(games=GAMES, years=YEARS)
    drop(league.folder, GAMES)
    drop(league.folder, YEARS)
    start = texts(league.folder)
    built = records.build(start, {})
    assert built == start
    change = {"change": {"player_id": "9001"}, "from": {"can_veto": "no"}, "to": {"can_veto": "yes"}}
    move = TWO_WAY | {"facts": [fact(**change)]}
    built = records.build(start, {"2026-12-27": json.dumps({"moves": [move]})})
    assert "years" not in built["trade_facts.csv"].splitlines()[0]
    change = {"change": {"player_id": "9001"}, "from": {"years": ""}, "to": {"years": "7"}}
    move = TWO_WAY | {"facts": [fact(**change)]}
    with pytest.raises(data.BadData) as error:
        records.build(start, {"2026-12-27": json.dumps({"moves": [move]})})
    assert "years comes with the change years, which this data doesn't have yet" in str(error.value)


def test_the_daily_job_runs_on_data_that_is_one_change_behind(careless, define, league):
    """It saves a move without what the data has no place for, and asks a person to add it later."""
    two_way = {
        "adds": "Two-way seasons",
        "files": {"two_way_seasons.csv": assets.COLUMNS["two_way_seasons.csv"]},
        "without_it": YEARS["without_it"],
    }
    day = "2027-01-07"
    evidence = daily.read_day(ROOT / "made-up-days" / f"{day}.json")
    known = records.read(ROOT / "made-up-records")
    old = {}  # these are from before the change too
    for when, text in known.items():
        moves = json.loads(text)["moves"]
        for one in [fact for move in moves for fact in move["facts"] if fact["file"] == "trade_facts.csv"]:
            one.get("add", {}).pop("years", None)
        old[when] = json.dumps({"moves": moves})
    full = daily.run(day, evidence, texts(league.folder), known)
    define(two_way=two_way, years=YEARS)
    drop(league.folder, two_way)
    drop(league.folder, YEARS)
    done = daily.run(day, evidence, texts(league.folder), old)
    assert not done.report["failed"]
    assert [one["what"] for one in done.report["changed"]] == [one["what"] for one in full.report["changed"]]
    assert "two_way_seasons.csv" not in "".join(done.records.values())
    asked = [one for one in done.report["to_check"] if "doesn't have" in one]
    assert any("two-way" in one and "two_way_seasons.csv" in one for one in asked)
    assert any("years" in one and "trade_facts.csv" in one for one in asked)
    # and once for each move, because it can't see a row there that the move would change or take out
    not_seen = [one for one in asked if "doesn't have two_way_seasons.csv yet" in one]
    assert len({one.split(":")[0] for one in not_seen}) == len(not_seen) > 1
    assert daily.run(day, evidence, texts(league.folder), done.records).records == done.records


# Two branches


def git(where, *args):
    me = ("-c", "user.name=Me", "-c", "user.email=me@example.com", "-c", "init.defaultBranch=main")
    subprocess.run(["git", *me, *args], cwd=where, check=True, capture_output=True)


@pytest.mark.parametrize("order", [("games", "years"), ("years", "games")])
def test_two_changes_on_two_branches_merge_in_both_orders(define, monkeypatch, tmp_path, league, order):
    """Each branch has both halves here. In the private repo it's the same with the marks alone."""
    named = {"games": GAMES, "years": YEARS}
    define(**named)
    full = texts(league.folder)
    repo = tmp_path / "repo"
    real = shutil.ignore_patterns(*(f"{name}.json" for name in named))
    shutil.copytree(changes.FOLDER, repo / "format-changes", ignore=real)
    shutil.copytree(league.folder, repo / "league")
    for change in named.values():
        drop(repo / "league", change)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Start")
    for name, change in named.items():
        git(repo, "checkout", "-qb", name, "main")
        (repo / "format-changes" / f"{name}.json").write_text(json.dumps(change))
        mark(repo / "league", name)
        file = next(iter(change.get("files", change.get("columns"))))
        (repo / "league" / file).write_text(full[file])
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", name)
    git(repo, "checkout", "-q", "main")
    for name in order:
        git(repo, "merge", "--no-ff", "-qm", f"Merge {name}", name)  # a conflict fails here
        assert set(data.load(repo / "league").not_yet) == {"games", "years"} - {*order[: order.index(name) + 1]}
    monkeypatch.setattr(changes, "FOLDER", repo / "format-changes")
    changes._texts.cache_clear()
    assert data.load(repo / "league").not_yet == {}


# The checks that need the private data


def check(tmp_path, body: str, *marks: str) -> tuple[int, str]:
    """What run.py says about one check on data with these changes. The code knows games and years."""
    code, league = tmp_path / "code", tmp_path / "league"
    shutil.copytree(LEAGUE, league)
    mark(league, *marks)
    (code / "checks").mkdir(parents=True)
    (code / "format-changes").mkdir()
    for name, change in {"games": GAMES, "years": YEARS}.items():
        (code / "format-changes" / f"{name}.json").write_text(json.dumps(change))
    for name in ("files.py", "passed.py", "private.py", "run.py", "status.py"):
        shutil.copy(ROOT / "checks" / name, code / "checks")
    (code / "STATUS.md").write_text("**Current step: 9**\n")
    (code / "checks" / "one.py").write_text(f"from private import copy_league, folder_or_stop\n{body}")
    about = {"id": "one", "step": 3, "what": "x", "starts_with": [], "commands": [[sys.executable, "checks/one.py"]]}
    (code / "checks" / "checks.json").write_text(json.dumps({"checks": [about]}))
    done = subprocess.run(
        [sys.executable, "checks/run.py"],
        cwd=code,
        env=os.environ | {"NBA_CAP_DATA": str(league)},
        capture_output=True,
        text=True,
    )
    return done.returncode, done.stdout


NEEDS_BOTH = "folder_or_stop('real claims', 'games', 'years')\nprint('All right')"


@pytest.mark.parametrize(("marks", "waits_for"), [((), "games or years"), (("games",), "years"), (("years",), "games")])
def test_a_check_waits_for_the_change_it_needs_and_never_passes(tmp_path, marks, waits_for):
    code, said = check(tmp_path, NEEDS_BOTH, *marks)
    assert code == 0 and "PASS" not in said
    assert said.startswith("WAITING FOR THE DATA  one")
    assert f"real claims, because the data doesn't have the change {waits_for} yet" in said
    assert "1 waiting for the private data to get a format change" in said


def test_a_check_runs_once_the_data_has_the_change(tmp_path):
    code, said = check(tmp_path, NEEDS_BOTH, "games", "years")
    assert (code, said.split()[0]) == (0, "PASS") and "waiting" not in said


def test_a_check_on_a_league_inside_the_data_goes_by_that_one(tmp_path):
    body = """
from pathlib import Path
import os, shutil
top = Path(os.environ["NBA_CAP_DATA"])
shutil.copytree(top, top / "hand-checked")
(top / "hand-checked" / "format-years.txt").unlink()
folder_or_stop("one day", "games", "years", inside="hand-checked")
"""
    code, said = check(tmp_path, body, "games", "years")
    assert code == 0 and said.startswith("WAITING FOR THE DATA  one") and "doesn't have the change years yet" in said


def test_a_check_that_waits_for_one_part_and_fails_another_fails(tmp_path):
    body = "import sys\nprint('WAITING FOR THE DATA: x')\nsys.exit(1)"
    assert check(tmp_path, body)[0] == 1


def test_a_check_that_names_a_change_that_is_not_there_fails(tmp_path):
    code, said = check(tmp_path, "folder_or_stop('real claims', 'gmaes')")
    assert code == 1 and "gmaes" in said


def test_a_copy_of_the_league_has_its_marks(tmp_path):
    body = """
from pathlib import Path
Path("copy").mkdir()
copy_league(folder_or_stop("x"), Path("copy"))
print("NOT CHECKED YET:", *sorted(path.name for path in Path("copy").iterdir() if path.suffix != ".csv"))
"""
    said = check(tmp_path, body, "games")[1].split()
    assert {"format-games.txt", "league.json"} <= set(said)
