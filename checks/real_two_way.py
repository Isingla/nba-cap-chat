"""Move real two-way players to regular deals.

Every such move this season, on the league as it was just before it, has to come out legal, with the team's real way to
pay for it and its real salary. Today, one two-way player of each team is tried too: the minimum for what is left of his
deal is the team's own option, and the next team can't sign him.
"""

import csv
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from private import folder_or_stop
from real_moves import run_move

LEGAL = ("legal", "likely legal", "we say legal")
WAYS = {
    "non-taxpayer mid-level exception": "S4",
    "taxpayer mid-level exception": "S5",
    "room exception": "S6",
    "bi-annual exception": "S7",
    "minimum exception": "S8",
    "cap room": "S1",
}


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def moved_up(data: Path) -> list[dict]:
    """Each line of the league's log this season where a player on a two-way deal got a regular one from his team.

    Not one whose two-way deal had run out first, so that he was a free agent: signings.csv says those re-signed.
    """
    on_two_way, found = {}, []
    log = read(data / "history" / "log.csv")
    starts = min(line["date"] for line in log)
    earlier = read(next((data / "team-status" / "inputs").glob("player_moves_*.csv")))
    for line in [line for line in earlier if line["date"] < starts] + log:
        who, says = line["nba_id"], line["description"]
        if "Two-Way Contract" in says:
            on_two_way[who] = line["team"]
        elif line["type"] == "Trade" and who in on_two_way:
            on_two_way[who] = line["team"]
        elif line["type"] == "Waive":
            on_two_way.pop(who, None)
        elif line["type"] in ("Signing", "ContractConverted") and on_two_way.pop(who, None) == line["team"]:
            found += [line] if "id" in line else []
    again = {row["id"] for row in read(data / "history" / "signings.csv") if row["relation"] == "re-signed"}
    return [line for line in found if line["id"] not in again]


def real_move(data: Path, line: dict) -> str | None:
    """What is wrong with our answer on a real one. "" if nothing is, and None if he had no two-way deal then."""
    team, player = line["team"], line["nba_id"]
    signed = next((row for row in read(data / "history" / "signings.csv") if row["id"] == line["id"]), None)
    his = [row for row in read(data / "salaries.csv") if row["player_id"] == player and row["team"] == team]
    with tempfile.TemporaryDirectory() as folder:
        command = [sys.executable, "-B", str(data / "history" / "timeline.py"), line["id"], folder]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
        rows = [row for row in read(Path(folder) / "salaries.csv") if row["player_id"] == player]
        if not any(row["status"] == "two-way" and row["team"] == team for row in rows):
            return None
        if not signed or not his or not his[0]["cap_hit"]:
            return f"{line['id']}: what he signed for isn't in signings.csv and salaries.csv"
        pay = "minimum" if signed["signed_with"] == "minimum exception" else his[0]["cap_hit"]
        move = run_move((team, player, pay, signed["years"], "--on", line["date"]), Path(folder), "sign")
    got = move["verdict"] in LEGAL, move["way"] and move["way"]["rule"], move["deal"] and move["deal"]["counts"]
    got += (move["deal"] and move["deal"]["top_up"],)
    expected = True, WAYS[signed["signed_with"]], int(his[0]["cap_hit"]), int(his[0]["min_top_up"] or 0)
    return "" if got == expected else f"{line['id']}: expected {expected}, got {got}, {move['verdict']}"


def today(data: Path, season: str, team: str, player: str, other: str) -> list[str]:
    ends = {row["player_id"]: row["two_way_ends"] for row in read(data / "trade_facts.csv")}[player]
    left = "1" if ends.startswith(season) else "2"
    mine, theirs = (run_move((one, player, "minimum", left), data, "sign") for one in (team, other))
    found = []
    if not mine["from_two_way"] or mine["from_two_way"]["how"] != ("option" if ends else "not known"):
        found.append(f"{team}, {player}: the minimum for what is left should be the team's option")
    if theirs["verdict"] != "not legal" or theirs["checks"][0]["rule"] != "S18":
        found.append(f"{other}, {player}: {theirs['verdict']}, but he is on a two-way deal with {team}")
    return found


if __name__ == "__main__":
    data = folder_or_stop("moving a real two-way player to a regular deal")
    here = [row for row in read(data / "salaries.csv") if row["status"] == "two-way"]
    teams = [row["team"] for row in read(data / "teams.csv")]
    asked = []
    for i, team in enumerate(teams):
        if his := [row for row in here if row["team"] == team]:
            row = his[i % len(his)]
            asked.append((row["season"], team, row["player_id"], teams[(i + 1) % len(teams)]))
    lines = moved_up(data)
    with ThreadPoolExecutor(4) as at_once:
        moved = [said for said in at_once.map(lambda line: real_move(data, line), lines) if said is not None]
        found = [said for said in moved if said]
        found += [said for one in at_once.map(lambda pair: today(data, *pair), asked) for said in one]
    if not moved:
        found.append("no real move to try, but there was one on September 21, 2026")
    print(
        "\n".join(found)
        or f"Every real move this season ({len(moved)}) comes out legal, with the real pay. Tried today for {len(asked)} teams"
    )
    sys.exit(1 if found else 0)
