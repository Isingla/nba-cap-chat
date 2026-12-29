"""The checks that need the private data: they say so where it isn't, and catch mistakes where it is."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

CHECKS = Path(__file__).resolve().parent.parent / "checks"
# Worked out by hand from made-up-league/, the same way as in checks/real_moves.py.
GULLS = {
    "dead_money": 4_000_000,
    "team_salary": 198_000_000,
    "tax_salary": 199_091_658,
    "apron_salary": 201_091_658,
    "room": {"cap": -33_039_000, "tax": 1_336_342, "first_apron": 7_923_342, "second_apron": 20_594_342},
    "locked_under": "first_apron",
}


@pytest.fixture
def check(monkeypatch):
    def run(name, folder=None):
        if folder:
            monkeypatch.setenv("NBA_CAP_DATA", str(folder))
        done = subprocess.run([sys.executable, CHECKS / name], capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    return run


def test_without_the_private_data_they_say_not_run_here(check):
    for name in ("data.py", "real_teams.py"):
        code, said = check(name)
        assert code == 0 and said.startswith("NOT RUN HERE:") and len(said.splitlines()) == 1


def test_the_data_check_refuses_what_is_not_the_private_data(check, league, tmp_path):
    code, said = check("data.py", tmp_path / "nowhere")
    assert code == 1 and "there is no folder" in said
    code, said = check("data.py", CHECKS.parent / "made-up-league")
    assert code == 1 and "inside this public repo" in said
    code, said = check("data.py", league.folder)
    assert code == 1 and "made-up league" in said and "4 teams, not 30" in said and "no check.py" in said


def test_the_data_check_fails_when_the_datas_own_check_does(check, league):
    (league.folder / "check.py").write_text("raise SystemExit('a total is off')")
    code, said = check("data.py", league.folder)
    assert code == 1 and "a total is off" in said


def test_real_cap_sheets_are_compared_with_the_hand_checked_ones(check, league, tmp_path):
    hand_checked = league.folder.rename(tmp_path / "hand-checked")
    path = hand_checked / "cap-sheets.json"
    assert "no hand-checked answers" in check("real_teams.py", tmp_path)[1]
    path.write_text(json.dumps({"Gulls": GULLS}))
    assert "1 teams, not 3" in check("real_teams.py")[1]
    path.write_text(json.dumps(dict.fromkeys(["Gulls", "gulls", "Harbor City Gulls"], GULLS)))
    assert check("real_teams.py")[0] == 0
    path.write_text(json.dumps(dict.fromkeys(["Gulls", "gulls"], GULLS) | {"GULLS": GULLS | {"tax_salary": 1}}))
    code, said = check("real_teams.py")
    assert code == 1 and "GULLS: expected" in said
