"""Every test goes through the command line, the way a person or the chatbot would use it."""

import json
import os
import shutil
from pathlib import Path

import pytest

from nba_cap import facts
from nba_cap.cli import main
from nba_cap.shapes import Shapes

SHAPES = Shapes()
SEEN = "ANSWER_SHAPES_SEEN"  # a folder. checks/answer_shapes.py sets it, to know what the answers in each test show
LEAGUE = Path(__file__).resolve().parent.parent / "made-up-league"
M = 1_000_000
DAY_AFTER = "2027-04-12"  # the regular season ends on April 11
SWAP = ("Gulls", "9006", "Goats", "9053")  # Fairweather for Whitlock
NOBODY_IN = "".join(f"{id_},2026-27,missed,,,,made up\n" for id_ in ("HCG", "HCM", "LKF", "RDG", "PNH"))
CASH_DAYS = ("2026-08-15", "2026-09-10")  # for a test that puts the league on a day before these payments
NO_CASH_YET = [("cash.csv", day, f"2026-06-0{i}") for i, day in enumerate(CASH_DAYS, 1)]


@pytest.fixture(autouse=True)
def no_data_setting(monkeypatch):
    """Tests use the made-up league, even on a computer that is set up for the real one."""
    monkeypatch.delenv("NBA_CAP_DATA", raising=False)


@pytest.fixture
def fits_shape(request):
    """Every answer in the tests has to be one the page can read (answer-shapes/README.md)."""
    shown = set()

    def run(answer):
        if "moves" in answer or "answers" in answer:
            # A kind with no shape yet, such as a waiver, isn't part of the first version of the page.
            known = [move for move in answer.get("moves", ()) if move["kind"] in SHAPES.kinds]
            part = answer | ({"moves": known} if "moves" in answer else {})
            wrong = SHAPES.problems(part, lambda where, value: shown.update(SHAPES.marks(where, value)))
            assert not wrong, "answer-shapes/ doesn't fit this answer. Its README says what to do"
        return answer

    yield run
    if shown and os.environ.get(SEEN):
        with (Path(os.environ[SEEN]) / f"{os.getpid()}.jsonl").open("a") as file:
            name = request.node.nodeid.partition("[")[0]
            file.write(json.dumps([name, sorted(shown)]) + "\n")


@pytest.fixture
def words(capsys, fits_shape):
    def run(*args, code=0):
        assert main([str(a) for a in args]) == code
        said = capsys.readouterr().out
        if "--json" in args:
            fits_shape(json.loads(said))
        return said

    return run


@pytest.fixture
def ask(words):
    """The answer as data. Every rule any test's answer names has to have its plain explanation."""

    def run(*args, code=0):
        answer = json.loads(words(*args, "--json", code=code))
        rules = answer.get("rules", {})
        assert not [rule for rule in rules if not facts._rules()[rule].get("explanation")]
        assert {rule for move in answer.get("moves", []) for rule in move["rules"]} <= set(rules)
        return answer

    return run


@pytest.fixture
def league(tmp_path):
    """A copy of the made-up league that a test can change. edit() swaps one piece of text for another."""
    folder = tmp_path / "league"
    shutil.copytree(LEAGUE, folder)

    def edit(name, old, new):
        text = (folder / name).read_text()
        assert text.count(old) == 1, f"{old!r} is in {name} {text.count(old)} times"
        (folder / name).write_text(text.replace(old, new))
        return folder

    edit.folder = folder
    return edit


@pytest.fixture
def sign(ask, league):
    """Check a signing in the made-up league after some changes to it."""

    def run(*typed, edits=(), code=0):
        for edit in edits:
            league(*edit)
        answer = ask("sign", *typed, "--data", league.folder, code=code)
        return answer["moves"][0] if answer["moves"] else answer["questions"]

    return run


@pytest.fixture
def trade(ask, league):
    """Check a trade in the made-up league after some changes to it."""

    def run(*sides, edits=()):
        for edit in edits:
            league(*edit)
        (move,) = ask("trade", *sides, "--data", league.folder)["moves"]
        return move

    return run


@pytest.fixture
def one_side(ask, league):
    """The Goats' result when they start at a set apron salary and swap players paid these amounts with the Herons.

    checking has the players whose pay isn't confirmed, and source is whose number that is. The Goats' are 9048 and up,
    and the Herons' 9063 and up.
    no_combining has players who came too recently to be combined.
    injured is the player an injured player exception is for.
    others is what the rest of the Herons are paid. The whole answer is in one_side.move.
    """

    def run(
        before,
        sends,
        gets,
        *,
        players=14,
        lock="none,,,",
        extra_players=0,
        checking=(),
        source="Capsheets",
        no_combining=(),
        exception=None,
        injured="",
        others=100_000_000,
    ):
        def rows(team, first, pays):
            return [
                f"{team},2026-27,{first + i},active,{pay},0,0,,yes,{source * (first + i in checking)},,made up\n"
                for i, pay in enumerate([*pays, *[0] * extra_players * (team == "PNH")])
            ]

        rest = players - len(sends) - 1
        goats = rows("RDG", 9048, [*sends, before - sum(sends), *[0] * rest])
        herons = rows("PNH", 9063, [*gets, others])
        path = league.folder / "salaries.csv"
        kept = [row for row in path.open() if not row.startswith(("RDG", "PNH"))]
        path.write_text("".join([*kept, *goats, *herons]))
        facts = league.folder / "trade_facts.csv"
        lines = [row for row in facts.open() if not "9048" <= row[:4] <= "9074"]
        later = {id_: "2027-02-20" for id_ in no_combining}
        lines += [
            f"{id_},no,0,0,no,none,,{later.get(id_, 'none')},no,none,none,,,,,,made up\n" for id_ in range(9048, 9075)
        ]
        facts.write_text("".join(lines))
        spent = league.folder / "exceptions.csv"
        spent.write_text("".join(row for row in spent.open() if not row.startswith("RDG")))
        with spent.open("a") as file:
            file.write("RDG,2026-27,bi-annual,not available,,,,Used last season,,made up,\n")
            file.write(f"RDG,2026-27,{exception},,,,made up,{injured}\n" if exception else "")
        caps = league.folder / "hard_caps.csv"
        caps.write_text(caps.read_text().replace("RDG,2026-27,none,,,", f"RDG,2026-27,{lock}"))
        out = ",".join(str(9048 + i) for i in range(len(sends)))
        into = ",".join(str(9063 + i) for i in range(len(gets)))
        if extra_players:
            into += "," + ",".join(str(9063 + len(gets) + 1 + i) for i in range(extra_players))
        run.sides = "Goats", out, "Herons", into
        (move,) = ask("trade", *run.sides, "--data", league.folder)["moves"]
        run.move = move
        return next(team for team in move["teams"] if team["team"]["id"] == "RDG")

    return run


@pytest.fixture
def change_leans(monkeypatch, tmp_path):
    """Change our own calls in a copy of the rules list."""

    def run(change):
        copy = tmp_path / "rules"
        shutil.copytree(facts.RULES, copy)
        listed = json.loads((copy / "rules.json").read_text())
        for rule in listed["rules"]:
            for lean in rule.get("leans", []):
                change(lean)
        (copy / "rules.json").write_text(json.dumps(listed))
        monkeypatch.setattr(facts, "RULES", copy)
        forget()

    def forget():
        facts._rules.cache_clear()
        facts.questions.cache_clear()

    yield run
    monkeypatch.undo()
    forget()


@pytest.fixture
def plan(ask, league):
    """Line up moves, each typed the way it would be on its own."""

    def run(*moves, edits=(), code=0):
        for edit in edits:
            league(*edit)
        typed = [word for i, move in enumerate(moves) for word in (["then"] * bool(i) + [*move])]
        return ask("scenario", *typed, "--data", league.folder, code=code)

    return run


@pytest.fixture
def pay(league):
    """Set what a player is paid this season and next, and how much of next season is guaranteed."""

    def change(player, now, later, guaranteed="yes", option=""):
        path, rows = league.folder / "salaries.csv", []
        kind = f'"{option}"' if "," in option else option
        for row in path.open():
            cells = row.split(",")
            if cells[2] != player:
                rows.append(row)
            elif cells[1] == "2026-27":
                cells[4] = str(now)
                rows.append(",".join(cells))
                if later is not None:
                    quoted = f'"{guaranteed}"' if "," in guaranteed else guaranteed
                    rows.append(f"{cells[0]},2027-28,{player},active,{later},0,0,{kind},{quoted},,,made up\n")
        path.write_text("".join(rows))

    return change


@pytest.fixture
def after(ask, league, pay):
    """Check a trade once the season is over. Nobody is in the playoffs, unless a test says so.

    Fairweather and Whitlock are both paid $12,000,000, this season and next. The data is from the day of the trade.
    """
    pay("9006", 12 * M, 12 * M)
    pay("9053", 12 * M, 12 * M)

    def run(*sides, on=DAY_AFTER, as_of=None, playoffs=NOBODY_IN, edits=()):
        league("league.json", '"2026-12-26"', f'"{as_of or on}"')
        league.folder.joinpath("postseason.csv").write_text(
            "team,season,status,out_on,checked_on,roster,source\n" + playoffs
        )
        for edit in edits:
            league(*edit)
        args = ("trade", *(sides or SWAP), "--on", on, "--data", league.folder)
        (move,) = ask(*args)["moves"]
        run.args = args
        return move

    return run
