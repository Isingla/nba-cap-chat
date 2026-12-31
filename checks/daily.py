"""Put a saved day through the daily job, and compare what comes out with answers worked out by hand.

The made-up day is made-up-days/2026-12-30.json, on top of the made-up league and its records. The private repo has real
days, and its replay.py compares them with the records people wrote.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from files import ROOT
from private import folder_or_stop
from real_moves import MADE_UP_LEAGUE, cap_sheet

from nba_cap import daily, records

DAY = "2026-12-30"
# Two Foxes were waived. Birdsong was owed $3,000,000. A story and Capsheets both print a buyout at $2,000,000, which is
# more than the 74 of 174 days he had been paid for. Underbough is owed all $2,449,421, but only BALLDONTLIE prints it.
SHEET = {  # so the Foxes drop by $1,000,000 from the sheet in real_moves.py
    "dead_money": 4_449_421,
    "team_salary": 208_015_000,
    "apron_salary": 208_015_000,
    "room": {"cap": -43_054_000, "tax": -7_587_000, "first_apron": 1_000_000, "second_apron": 13_671_000},
}
REPORT = {
    "changed": [
        ("The Foxes waived Basil Birdsong", [(3_000_000, 2_000_000, "confirmed", "news story")]),
        ("The Foxes waived Dov Underbough", [(2_449_421, 2_449_421, "being checked", "BALLDONTLIE")]),
    ],
    "needs_owner": [
        "Signing 6, 2026-12-30: Harbor City Miners signed a free agent. The job doesn't handle this kind of move yet"
    ],
    "ahead_of_the_log": ["Capsheets shows dead money for Magnus Oakenfold on the Miners"],
    "failed": [],
}


def made_up_day() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    evidence = daily.read_day(ROOT / "made-up-days" / f"{DAY}.json")
    first = daily.run(DAY, evidence, start, records.read(ROOT / "made-up-records"))
    if first.files is None:
        return first.report["failed"]
    found = []
    got = {part: first.report[part] for part in REPORT}
    got["changed"] = [
        (one["what"], [(pay["was"], pay["now"], pay["state"], pay["source"]) for pay in one["pay"]])
        for one in got["changed"]
    ]
    found += [
        f"report {part}: expected {REPORT[part]}, got {got[part]}" for part in REPORT if got[part] != REPORT[part]
    ]
    with tempfile.TemporaryDirectory() as folder:
        for name, text in first.files.items():
            (Path(folder) / name).write_text(text, encoding="utf-8")
        sheet = cap_sheet("Foxes", Path(folder))
    found += [
        f"Foxes {part}: expected {SHEET[part]}, got {sheet[part]}" for part in SHEET if sheet[part] != SHEET[part]
    ]
    second = daily.run(DAY, evidence, start, first.records)
    if (second.files, second.records) != (first.files, first.records) or second.report["changed"]:
        found.append("the same day twice changed something the second time")
    return found


def real_days(folder: Path) -> list[str]:
    command = [sys.executable, "-B", str(folder / "replay.py")]
    done = subprocess.run(command, capture_output=True, text=True, env=os.environ | {"NBA_CAP_CODE": str(ROOT)})
    return [(done.stdout + done.stderr).strip()] if done.returncode else []


if __name__ == "__main__":
    if found := made_up_day():
        sys.exit("\n".join(found))
    print("The made-up day gives the answers worked out by hand")
    if found := real_days(folder_or_stop("real saved days")):
        sys.exit("\n".join(found))
    print("Every real saved day gives what the hand-written records say")
