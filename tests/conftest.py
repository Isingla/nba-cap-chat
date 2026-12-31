"""Every test goes through the command line, the way a person or the chatbot would use it."""

import json
import shutil
from pathlib import Path

import pytest

from nba_cap.cli import main

LEAGUE = Path(__file__).resolve().parent.parent / "made-up-league"


@pytest.fixture(autouse=True)
def no_data_setting(monkeypatch):
    """Tests use the made-up league, even on a computer that is set up for the real one."""
    monkeypatch.delenv("NBA_CAP_DATA", raising=False)


@pytest.fixture
def words(capsys):
    def run(*args, code=0):
        assert main([str(a) for a in args]) == code
        return capsys.readouterr().out

    return run


@pytest.fixture
def ask(words):
    return lambda *args, code=0: json.loads(words(*args, "--json", code=code))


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
