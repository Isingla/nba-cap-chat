"""Check the limit of three two-way seasons with one team on the real teams (rule L19).

Everyone on a two-way deal now who has used up three seasons with another team is found in the data. That team can't
get him by a trade or a claim, and another team isn't stopped. The claim is tried on a copy of the private data in
which his team has just waived him.
"""

import json
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from private import folder_or_stop
from real_bans import read, write
from real_moves import run_move

MOST = 3


def on_waivers(data: Path, folder: Path, player: str, day: str) -> None:
    """Copy the league into folder, with him waived that day."""
    for path in [*data.glob("*.csv"), data / "league.json"]:
        shutil.copy(path, folder)
    salaries, facts = read(folder / "salaries.csv"), read(folder / "trade_facts.csv")
    (deal,) = [row for row in salaries if row["player_id"] == player]
    (fact,) = [row for row in facts if row["player_id"] == player]
    write(folder / "salaries.csv", [row for row in salaries if row is not deal])
    write(folder / "trade_facts.csv", [row for row in facts if row is not fact])
    waiting = read(folder / "on_waivers.csv")
    carried = {name: fact[name] for name in ("minimum_deal", "likely_bonus", "two_way_ends")}
    write(folder / "on_waivers.csv", [deal | carried, *waiting])
    free = read(folder / "free_agents.csv")
    until = (date.fromisoformat(day) + timedelta(days=2)).isoformat()
    his = dict.fromkeys(free[0], "") | {"player_id": player, "years": fact["years"], "waived": day, "free_from": until}
    write(folder / "free_agents.csv", [*free, his | {"old_salary": "two-way", "source": "made up"}])


def result(move: dict) -> str | None:
    """What rule L19 says about him in this move."""
    every = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
    return next((check["result"] for check in every if check.get("rule") == "L19"), None)


def problems_with(data: Path, player: str, now: str, spent: str, day: str) -> list[str]:
    other = next(row["team"] for row in read(data / "teams.csv") if row["team"] not in (now, spent))
    found = []
    with tempfile.TemporaryDirectory() as folder:
        on_waivers(data, Path(folder), player, day)
        for team in (spent, other):
            moves = {
                "trade": run_move((now, player, team, "nothing"), data),
                "claim": run_move((team, player, "--on", day), Path(folder), "claim"),
            }
            for kind, move in moves.items():
                wanted = "broken" if team == spent else None
                if result(move) != wanted or (wanted and move["verdict"] != "not legal"):
                    found.append(f"{player}, {kind} by {team}: got {move['verdict']}, {move['checks']}")
    return found


if __name__ == "__main__":
    data = folder_or_stop("three two-way seasons with one team, on the real teams")
    about = json.loads((data / "league.json").read_text(encoding="utf-8"))
    teams = {row["player_id"]: row["team"] for row in read(data / "salaries.csv") if row["status"] == "two-way"}
    sure = [row for row in read(data / "two_way_seasons.csv") if not row["going_by"]]
    spent = [
        pair for pair, seasons in Counter((row["player_id"], row["team"]) for row in sure).items() if seasons >= MOST
    ]
    barred = [(player, teams[player], team) for player, team in spent if teams.get(player, team) != team]
    found = [line for player, now, team in barred for line in problems_with(data, player, now, team, about["as_of"])]
    print(
        "\n".join(found)
        or "Trades and claims are stopped for the team where he has three seasons, and for no other: "
        f"{len(barred)} on a two-way deal now"
    )
    if not barred:
        print("Nobody on a two-way deal now has used up three seasons with another team, so there was nothing to try")
    sys.exit(1 if found else 0)
