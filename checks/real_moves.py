"""Run the real command line and compare it with answers worked out by hand.

So far that is only cap sheets for the made-up league. What it can't check yet is printed, so a pass never looks like
more than it is. Take a line out of NOT_YET only when the check for it is in here. Real teams are in real_teams.py.
"""

import json
import subprocess
import sys
from pathlib import Path

from files import ROOT

MADE_UP_LEAGUE = ROOT / "made-up-league"

# Worked out by hand from made-up-league/ and the lines in rule M1. None is a total that has to stay unknown.
CAP_SHEETS = {
    "Harbor City Gulls": {
        "team_salary": 198_000_000,
        "apron_salary": 201_091_658,
        "room": {"cap": -33_039_000, "tax": 1_336_342, "first_apron": 7_923_342, "second_apron": 20_594_342},
        "locked_under": "first_apron",
        "cap_room": 0,
        "tax_bill": 0,
        "picks_owned": 3,
    },
    "Harbor City Miners": {
        "team_salary": None,
        "apron_salary": None,
        "room": {"cap": None, "tax": None, "first_apron": None, "second_apron": None},
        "locked_under": "second_apron",
    },
    "Lakeport Foxes": {
        "team_salary": 209_015_000,
        "apron_salary": 209_015_000,
        "room": {"cap": -44_054_000, "tax": -8_587_000, "first_apron": 0, "second_apron": 12_671_000},
        "locked_under": "first_apron",
        "cap_room": 0,
        "tax_bill": 9_217_750,
    },
    "Ridgemont Goats": {
        "team_salary": 221_686_001,
        "apron_salary": 221_686_001,
        "room": {"cap": -56_725_001, "tax": -21_258_001, "first_apron": -12_671_001, "second_apron": -1},
        "locked_under": None,
        "cap_room": 0,
        "tax_bill": 91_947_507,
        "exceptions_left": [2_000_000, 6_064_000],
        "picks_owned": 5,
    },
    "Pinewood Herons": {
        "team_salary": 160_961_000,
        "room": {"cap": 4_000_000, "tax": 39_467_000, "first_apron": 48_054_000, "second_apron": 60_725_000},
        "cap_room": 0,  # its exceptions add up to $1 more than the $4,000,000 it is under the cap
        "exceptions_left": [1_000_001, 3_000_000],
        "tax_bill": 0,
    },
}
NOT_YET = [
    "real trades and signings the NBA approved this season (#33)",
    "made-up illegal moves, which start with trades (#20)",
]


def cap_sheet(team: str, league: Path) -> dict:
    """The parts of a cap sheet that a person works out by hand."""
    command = ["uv", "run", "cap", "sheet", team, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    (sheet,) = json.loads(done.stdout)["cap_sheets"]
    return {
        "dead_money": sheet["dead_money_total"]["amount"],
        "team_salary": sheet["team_salary"]["amount"],
        "tax_salary": sheet["tax_salary"]["amount"],
        "apron_salary": sheet["apron_salary"]["amount"],
        "room": {line["line"]: line["room"] for line in sheet["lines"]},
        "locked_under": sheet["hard_cap"]["line"],
        "cap_room": sheet["cap_room"]["amount"],
        "tax_bill": sheet["tax_bill"]["amount"],
        "exceptions_left": sorted(e["amount"] for e in sheet["exceptions"]["list"] if e["status"] == "available"),
        "picks_owned": len(sheet["picks"]["owns"]),
    }


def compare(answers: dict[str, dict], league: Path) -> list[str]:
    """What's wrong, one line for each team. Only the parts worked out by hand are compared."""
    wrong = []
    for team, by_hand in answers.items():
        sheet = cap_sheet(team, league)
        got = {part: sheet[part] for part in by_hand}
        if got != by_hand:
            wrong.append(f"{team}: expected {by_hand}, got {got}")
    return wrong


if __name__ == "__main__":
    wrong = compare(CAP_SHEETS, MADE_UP_LEAGUE)
    print("\n".join(wrong + [f"NOT CHECKED YET: {part}" for part in NOT_YET]))
    sys.exit(1 if wrong else 0)
