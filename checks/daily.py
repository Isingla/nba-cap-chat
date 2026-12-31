"""Put saved days through the daily job, and compare what comes out with answers worked out by hand.

The two made-up days are in made-up-days/, each on top of the made-up league and its records. One has waived players and
the other a trade. The private repo has real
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

TRADE_DAY = "2026-12-31"
TO_CHECK = (
    "Trade 8, 2026-12-31: The Gulls sent the Goats the Gulls' 2028 second-round pick. Check the terms, and if anything "
    "else moved. If it was a swap, a pick of the Goats' can change too, and it isn't marked"
)
# The Goats traded Whitlock's $13,000,000 for Fairweather's $12,000,000. Their payroll was $221,686,001 less the
# $2,837,738 player they traded in the records, so $218,848,263, and it drops by $1,000,000. They get an exception of
# that size. The Gulls took back more than they sent, so rule T1 locks them. The pick has no sure owner until someone
# reads the terms.
TRADED = {
    "salaries.csv": ["HCG,2026-27,9053,active,13000000,", "RDG,2026-27,9006,active,12000000,"],
    "exceptions.csv": ["RDG,2026-27,trade,available,1000000,2027-12-31,none,Made by trading Abner Whitlock to HCG,,"],
    "hard_caps.csv": ["HCG,2026-27,first apron,T1,Used the bigger matching rule to get Abner Whitlock,2026-12-31,"],
    "picks.csv": ["HCG,2028,2,,HCG RDG,"],
}
GOATS = 217_848_263


def made_up_trade() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    evidence = daily.read_day(ROOT / "made-up-days" / f"{TRADE_DAY}.json")
    done = daily.run(TRADE_DAY, evidence, start, records.read(ROOT / "made-up-records"))
    if done.report["failed"] or done.report["needs_owner"] or done.files is None:
        return done.report["failed"] + done.report["needs_owner"]
    found = [
        f"{name} has no row {row}"
        for name, rows in TRADED.items()
        for row in rows
        if not any(line.startswith(row) for line in done.files[name].splitlines())
    ]
    if done.report["to_check"] != [TO_CHECK]:
        found.append(f"to_check: expected {TO_CHECK}, got {done.report['to_check']}")
    if (salary := _sheet("Goats", done.files)["team_salary"]) != GOATS:
        found.append(f"Goats team_salary: expected {GOATS}, got {salary}")
    second = daily.run(TRADE_DAY, evidence, start, done.records)
    if (second.files, second.records) != (done.files, done.records):
        found.append("the trade's day twice changed something the second time")
    return found


def _sheet(team: str, files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            (Path(folder) / name).write_text(text, encoding="utf-8")
        return cap_sheet(team, Path(folder))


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
    sheet = _sheet("Foxes", first.files)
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
    if found := made_up_day() + made_up_trade():
        sys.exit("\n".join(found))
    print("The made-up days give the answers worked out by hand")
    if found := real_days(folder_or_stop("real saved days")):
        sys.exit("\n".join(found))
    print("Every real saved day gives what the hand-written records say")
