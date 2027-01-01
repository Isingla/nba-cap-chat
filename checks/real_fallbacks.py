"""Type protected picks from real trades and compare who could get each pick with our own picks list.

The private data has every pick's owner today. For each trade the picks go back to the team that sent them, and the
terms are typed the way Hoops Rumors reported them. Our picks list was made without this code.
"""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from files import ROOT
from private import folder_or_stop, verdict

# The trade, who sent and got the picks, whether they were traded on since, and what was typed
TRADES = [
    # The league has banned top-14 since, so this one is typed as top-11. It doesn't change who could get the picks
    ("Heat to Hornets, January 2024", "MIA", "CHA", False, "2027 first top-11 protected, then 2028 first"),
    ("Warriors to Wizards, July 2023", "GSW", "WAS", True, "2030 first top-20 protected, then 2030 second"),
    # Only the first of the two firsts they owe. The second one is owed "two years after", which can't be typed
    (
        "Nuggets to Thunder, June 2022",
        *("DEN", "OKC", False),
        "2027 first top-5 protected, then 2028 first top-5 protected, then 2029 first top-5 protected, "
        "then 2029 second",
    ),
]
PICKS = {  # which picks each one is about, worked out by hand
    "MIA": [("2027", "1"), ("2028", "1")],
    "GSW": [("2030", "1"), ("2030", "2")],
    "DEN": [("2027", "1"), ("2028", "1"), ("2029", "1"), ("2029", "2")],
}


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def save(path: Path, lines: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, lines[0])
        writer.writeheader()
        writer.writerows(lines)


def before(league: Path, copy: Path, giver: str) -> None:
    """The league with the giver's picks back on it, and every group of linked picks they were in taken apart."""
    shutil.copytree(league, copy, ignore=shutil.ignore_patterns(".git", "saved-days", "practice"))
    linked = rows(copy / "linked_firsts.csv")
    apart = [g for g in linked if any(pick.startswith(f"{giver}-") for pick in g["picks"].split())]
    names = {pick for group in apart for pick in group["picks"].split()}
    picks = rows(copy / "picks.csv")
    for pick in picks:
        ours = pick["team"] == giver and (pick["year"], pick["round"]) in PICKS[giver]
        if ours or pick["round"] == "1" and f"{pick['team']}-{pick['year']}" in names:
            pick |= {"owner": pick["team"], "could_go_to": "", "terms": "", "unclear": "", "frozen": "no"}
            pick |= {"once_owned": ""} if "once_owned" in pick else {}  # only for a pick nobody surely has
    save(copy / "linked_firsts.csv", [group for group in linked if group not in apart])
    save(copy / "picks.csv", picks)


def first_to_go(owners: list[str], giver: str) -> int | None:
    """Which of these firsts is the first one the team doesn't keep. That settles the first pick it owes."""
    return next((i for i, owner in enumerate(owners) if owner != giver), None)


def problems(league: Path) -> list[str]:
    found = []
    # The league as it was on one day, so later trades and the trade deadline don't make this fail
    day = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    listed = {(p["team"], p["year"], p["round"]): p for p in rows(league / "picks.csv")}
    groups = rows(league / "linked_firsts.csv")
    for name, giver, taker, traded_on, typed in TRADES:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "league"
            before(league, copy, giver)
            back = next(p for p in rows(copy / "picks.csv") if (p["owner"], p["round"]) == (taker, "2"))
            sides = [giver, typed, taker, f"{back['team']} {back['year']} second"]
            command = ["uv", "run", "cap", "trade", *sides, "--on", day, "--json", "--data", str(copy)]
            done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if done.returncode:
            found.append(f"{name}: the command line failed. {done.stdout}{done.stderr}")
            continue
        answer = json.loads(done.stdout)
        checks = [c for team in answer["moves"][0]["teams"] for c in team["checks"]]
        # Only the picks. The verdict also rests on offers to free agents, which that day's data doesn't settle
        wrong = [c["what"] or c["unclear"] for c in checks if c["about"] == "draft pick" and c["result"] != "pass"]
        if wrong or verdict(answer["moves"][0]) == "not legal":
            found.append(f"{name}: expected every pick rule to pass, got {answer['moves'][0]['verdict']} {wrong}")
            continue
        sheets = {sheet["team"]["id"]: sheet["picks"]["depends"] for sheet in answer["cap_sheets"]}
        for year, round_ in PICKS[giver]:
            could = {
                team
                for team, picks in sheets.items()
                for p in picks
                if (p["from"]["id"], str(p["year"]), str(p["round"])) == (giver, year, round_)
            }
            if could != {giver, taker}:
                found.append(f"{name}: the {year} round {round_} pick could go to {sorted(could)}")
            listed_for = set(listed[giver, year, round_]["could_go_to"].split())
            # What the team that sent it has left of a second may have been traded on too
            fits = giver in listed_for or round_ == "2"
            if not fits or not (listed_for - {giver} if traded_on else taker in listed_for):
                found.append(f"{name}: our list has the {year} round {round_} pick going to {sorted(listed_for)}")
        firsts = [f"{giver}-{year}" for year, round_ in PICKS[giver] if round_ == "1"]
        ends = set()
        for group in groups:
            at = [group["picks"].split().index(pick) for pick in firsts if pick in group["picks"].split()]
            if len(at) == len(firsts):
                ends |= {first_to_go([way.split()[i] for i in at], giver) for way in group["ways"].split("|")}
        if ends != {*range(len(firsts)), *([None] if "second" in typed else [])}:  # None if it keeps all its firsts
            found.append(f"{name}: in our list the first pick to go can be {ends}")
    return found


if __name__ == "__main__":
    found = problems(folder_or_stop("protected picks from real trades", inside="hand-checked"))
    print("\n".join(found) or f"All {len(TRADES)} trades with fallback picks give the owners in our picks list")
    sys.exit(1 if found else 0)
