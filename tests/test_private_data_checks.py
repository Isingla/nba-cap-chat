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
    "cap_room": 0,
    "tax_bill": 0,
    "exceptions_left": [1_200_000, 5_477_000, 6_500_000],
    "picks_owned": 3,
}
# Two more, so that one is under the cap and one pays tax, as the check asks for.
HERONS = {
    "dead_money": 0,
    "team_salary": 160_961_000,
    "tax_salary": 160_961_000,
    "apron_salary": 160_961_000,
    "room": {"cap": 4_000_000, "tax": 39_467_000, "first_apron": 48_054_000, "second_apron": 60_725_000},
    "locked_under": None,
    "cap_room": 0,
    "tax_bill": 0,
    "exceptions_left": [1_000_001, 3_000_000],
    "picks_owned": 3,
}
GOATS = {
    "dead_money": 1_500_000,
    "team_salary": 221_686_001,
    "tax_salary": 221_686_001,
    "apron_salary": 221_686_001,
    "room": {"cap": -56_725_001, "tax": -21_258_001, "first_apron": -12_671_001, "second_apron": -1},
    "locked_under": None,
    "cap_room": 0,
    "tax_bill": 91_947_507,
    "exceptions_left": [2_000_000, 6_064_000],
    "picks_owned": 5,
}
TEAMS = {"Gulls": GULLS, "Herons": HERONS, "Goats": GOATS}


@pytest.fixture
def check(monkeypatch):
    def run(name, folder=None):
        if folder:
            monkeypatch.setenv("NBA_CAP_DATA", str(folder))
        done = subprocess.run([sys.executable, CHECKS / name], capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    return run


def test_without_the_private_data_they_say_not_run_here(check):
    real = (
        "real_teams.py",
        "real_fallbacks.py",
        "real_july_trades.py",
        "real_next_season.py",
        "real_bans.py",
        "real_most.py",
        "real_years.py",
        "real_two_way.py",
    )
    for name in ("data.py", *real):
        code, said = check(name)
        assert code == 0 and said.startswith("NOT RUN HERE:") and len(said.splitlines()) == 1


def test_the_data_check_refuses_what_is_not_the_private_data(check, league, tmp_path):
    code, said = check("data.py", tmp_path / "nowhere")
    assert code == 1 and "there is no folder" in said
    code, said = check("data.py", CHECKS.parent / "made-up-league")
    assert code == 1 and "inside this public repo" in said
    code, said = check("data.py", league.folder)
    assert code == 1 and "made-up league" in said and "5 teams, not 30" in said and "no check.py" in said


def test_the_data_check_fails_when_the_datas_own_check_does(check, league):
    (league.folder / "check.py").write_text("raise SystemExit('a total is off')")
    code, said = check("data.py", league.folder)
    assert code == 1 and "a total is off" in said


def test_the_datas_own_check_uses_this_folders_code(check, league):
    (league.folder / "check.py").write_text("import os; raise SystemExit('with ' + os.environ['NBA_CAP_CODE'])")
    assert f"with {CHECKS.parent}" in check("data.py", league.folder)[1]


def test_a_player_whose_years_arent_known_fails_the_years_check(check, league):
    # The Miners' own salaries aren't all known, so they can't sign anyone. The Gulls can, while they know his years
    code, said = check("real_years.py", league.folder)
    assert code == 1 and [line.split(",")[0] for line in said.splitlines()] == ["9001"]
    his = "9067,no,0,0,no,none,,none,no,none,none,,,,"
    league("trade_facts.csv", f"{his}7,", f"{his},")
    assert "9067, let go by PNH and signed by HCG: can't tell" in check("real_years.py")[1]


def test_real_cap_sheets_are_compared_with_the_hand_checked_ones(check, league, tmp_path):
    hand_checked = league.folder.rename(tmp_path / "hand-checked")
    path = hand_checked / "cap-sheets.json"
    assert "no hand-checked answers" in check("real_teams.py", tmp_path)[1]
    path.write_text(json.dumps({"Gulls": GULLS}))
    said = check("real_teams.py")[1]
    assert "1 teams, not 3" in said and "no hand-checked team pays tax" in said
    assert "no hand-checked team is under the cap" in said
    path.write_text(json.dumps(TEAMS))
    assert check("real_teams.py")[0] == 0
    path.write_text(json.dumps(TEAMS | {"Gulls": GULLS | {"tax_bill": 1}}))
    code, said = check("real_teams.py")
    assert code == 1 and "Gulls: expected" in said
    path.write_text(json.dumps(TEAMS | {"Gulls": {"tax_bill": 0}}))
    assert "Gulls: needs exactly" in check("real_teams.py")[1]
