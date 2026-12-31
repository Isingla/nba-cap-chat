"""Check the league's real bans on the real teams (rule L18). So far that is the Bucks and Gary Trent Jr.

The barred team can't get him by a trade, a claim or a signing, and the ban stops no other team. The signing is tried
on a copy of the private data in which the team he plays for has waived him and he has cleared waivers.
"""

import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path

from files import ROOT
from private import folder_or_stop
from real_moves import run_move

WAIVED, FREE = "2026-12-27", "2026-12-29"  # both before the data's own day


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def without_a_team(data: Path, folder: Path, player: str) -> None:
    """Copy the league into folder, with him waived and free to sign."""
    for path in [*data.glob("*.csv"), data / "league.json"]:
        shutil.copy(path, folder)
    salaries = read(folder / "salaries.csv")
    for row in salaries:
        if row["player_id"] == player:
            row["status"] = "waived"
    write(folder / "salaries.csv", salaries)
    free = [row for row in read(folder / "free_agents.csv") if row["player_id"] != player]
    his = dict.fromkeys(free[0], "") | {"player_id": player, "years": "8", "waived": WAIVED, "free_from": FREE}
    write(folder / "free_agents.csv", [*free, his | {"source": "made up"}])


def stopped(move: dict) -> bool:
    every = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return any(check.get("rule") == "L18" for check in every)


def problems_with(data: Path, ban: dict) -> list[str]:
    player, barred, found = ban["player_id"], ban["team"], []
    deals = [row for row in read(data / "salaries.csv") if row["player_id"] == player and row["status"] != "waived"]
    now = deals[0]["team"] if deals else None  # nobody can trade him while he has no team
    other = next(row["team"] for row in read(data / "teams.csv") if row["team"] not in (barred, now))
    with tempfile.TemporaryDirectory() as folder:
        without_a_team(data, Path(folder), player)
        for team in (barred, other):
            moves = {"trade": run_move((now, player, team, "nothing"), data)} if now else {}
            moves |= {
                "claim": run_move((team, player), data, "claim"),
                "minimum signing": run_move((team, player, "minimum", "1"), Path(folder), "sign"),
                "bigger signing": run_move((team, player, "5,000,000", "2"), Path(folder), "sign"),
            }
            for kind, move in moves.items():
                if stopped(move) != (team == barred) or (team == barred and move["verdict"] != "not legal"):
                    found.append(f"{ban['name']}, {kind} by {team}: got {move['verdict']}, {move['checks']}")
    return found


if __name__ == "__main__":
    data = folder_or_stop("the league's real bans on the real teams")
    bans = json.loads((ROOT / "rules" / "bans.json").read_text(encoding="utf-8"))["bans"]
    found = [line for ban in bans for line in problems_with(data, ban)]
    names = ", ".join(f"{ban['name']} and {ban['team']}" for ban in bans)
    print("\n".join(found) or f"Trades, claims and signings are stopped for the barred team only: {names}")
    sys.exit(1 if found else 0)
