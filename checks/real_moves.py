"""Run the real command line and compare it with answers worked out by hand.

So far that is only cap sheets for the made-up league. What it can't check yet is printed, so a pass never looks like
more than it is. Take a line out of NOT_YET only when the check for it is in here.
"""

import json
import subprocess
import sys

from files import ROOT

# Worked out by hand from made-up-league/ and the lines in rule M1. None is a total that has to stay unknown.
CAP_SHEETS = {
    "Harbor City Gulls": {
        "team_salary": 198_000_000,
        "apron_salary": 201_091_658,
        "room": {"cap": -33_039_000, "tax": 1_336_342, "first_apron": 7_923_342, "second_apron": 20_594_342},
        "locked_under": "first_apron",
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
    },
    "Ridgemont Goats": {
        "team_salary": 221_686_001,
        "apron_salary": 221_686_001,
        "room": {"cap": -56_725_001, "tax": -21_258_001, "first_apron": -12_671_001, "second_apron": -1},
        "locked_under": None,
    },
}
NOT_YET = [
    "three real teams' cap sheets against hand-checked answers (#18)",
    "real trades and signings the NBA approved this season (#33)",
    "made-up illegal moves, which start with trades (#20)",
]


def cap_sheet(team: str) -> dict:
    command = ["uv", "run", "cap", "sheet", team, "--json"]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    (sheet,) = json.loads(done.stdout)["cap_sheets"]
    return {
        "team_salary": sheet["team_salary"]["amount"],
        "apron_salary": sheet["apron_salary"]["amount"],
        "room": {line["line"]: line["room"] for line in sheet["lines"]},
        "locked_under": sheet["hard_cap"]["line"],
    }


if __name__ == "__main__":
    wrong = [
        f"{team}: expected {by_hand}, got {got}"
        for team, by_hand in CAP_SHEETS.items()
        if (got := cap_sheet(team)) != by_hand
    ]
    print("\n".join(wrong + [f"NOT CHECKED YET: {part}" for part in NOT_YET]))
    sys.exit(1 if wrong else 0)
