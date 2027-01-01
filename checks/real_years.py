"""Let go one player of every real team, and sign him with the next team for the minimum, by his years in the league.

The answer can be "not legal", because some teams have no way to add anyone. It can never be "can't tell", and he has to
be paid the minimum for his years: for all 30 it has to be the same number of the season's 174 days.
"""

import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from files import ROOT
from private import folder_or_stop

SEASON_DAYS = 174
PAST_WAIVERS = timedelta(days=3)


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def pairs(data: Path, season: str) -> list[tuple[str, str, str]]:
    """Each team, one of its players, one further down the list each time so that the pay differs, and the next team."""
    teams = [row["team"] for row in read(data / "teams.csv")]
    here = [row for row in read(data / "salaries.csv") if row["season"] == season and row["status"] == "active"]
    found = []
    for i, team in enumerate(teams):
        his = [row["player_id"] for row in here if row["team"] == team]
        found.append((team, his[i % len(his)], teams[(i + 1) % len(teams)]))
    return found


def let_go_and_signed(data: Path, day: date, team: str, player: str, to: str) -> dict:
    command = ["uv", "run", "cap", "scenario", "waive", team, player, "then", "sign", to, player, "minimum", "1"]
    command += ["--on", str(day + PAST_WAIVERS), "--json", "--data", str(data)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    return json.loads(done.stdout)["moves"][1]


def problems(asked: list, moves: list[dict], years: dict[str, str], minimums: list[int]) -> list[str]:
    found, days = [], {}
    for (team, player, to), move in zip(asked, moves, strict=True):
        if move["verdict"] == "can't tell" or not move["deal"]:
            found.append(f"{player}, let go by {team} and signed by {to}: {move['verdict']}, {move['unclear']}")
            continue
        his = minimums[min(int(years[player].split(",")[0]), len(minimums) - 1)]
        days[player] = move["deal"]["pays"] * SEASON_DAYS / his
    usual = round(max(days.values(), default=0))
    # Half a dollar of rounding is far less than a hundredth of a day
    found += [f"{player}: paid for {n:.2f} days, not {usual}" for player, n in days.items() if abs(n - usual) > 0.01]
    return found


if __name__ == "__main__":
    data = folder_or_stop("signing a real player for the minimum after he is let go")
    league = json.loads((data / "league.json").read_text())
    day = date.fromisoformat(league["as_of"])
    start = day.year if day.month > 6 else day.year - 1
    season = f"{start}-{(start + 1) % 100:02}"
    minimums = json.loads((ROOT / "rules" / "figures.json").read_text())[season]["full_minimum_by_years"]
    asked = pairs(data, season)
    # He is let go today, so he can't be signed on a day that goes by older data
    today = max(day, datetime.now(ZoneInfo("America/New_York")).date())
    with ThreadPoolExecutor(4) as at_once:
        moves = list(at_once.map(lambda pair: let_go_and_signed(data, today, *pair), asked))
    years = {row["player_id"]: row["years"] for row in read(data / "trade_facts.csv")}
    found = problems(asked, moves, years, minimums)
    print(
        "\n".join(found)
        or f"A player of each of {len(asked)} real teams gets an answer about the minimum for his years"
    )
    sys.exit(1 if found else 0)
