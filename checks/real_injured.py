"""Try every real injured player exception (rule L15) through the command line, one trade at a time.

For each one: the best paid player who should fit goes into it, the cheapest one who shouldn't doesn't, and sending the
injured player ends it. Who fits comes straight from the private data: a deal that ends this season, paid at most the
exception's amount and $100,000. All of it is likely at best while one reporter says the league granted it.
"""

import csv
import json
import subprocess
import sys
from pathlib import Path

from files import ROOT
from private import folder_or_stop

EXTRA = 100_000


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def match(league: Path, team: str, sends: str, other: str, gets: str) -> tuple[dict, str]:
    """How the team's salaries match in this trade, and the trade's verdict."""
    day = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    command = ["uv", "run", "cap", "trade", team, sends, other, gets, "--on", day, "--all-ways", "--json"]
    done = subprocess.run([*command, "--data", str(league)], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"{team} sends {sends} for {gets}: the command line failed. {done.stdout}{done.stderr}")
    (move,) = json.loads(done.stdout)["moves"]
    ours = next(one for one in move["teams"] if one["team"]["id"] == team)
    return next(check for check in ours["checks"] if check["about"] == "salary matching"), move["verdict"]


def expiring(league: Path) -> list[tuple[int, str, str]]:
    """Everyone whose deal ends this season, with plain pay: his pay, his id and his team, the lowest paid first."""
    season = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    first = int(season[:4]) - (int(season[5:7]) < 7)
    season = f"{first}-{(first + 1) % 100:02}"
    salaries, facts = rows(league / "salaries.csv"), {r["player_id"]: r for r in rows(league / "trade_facts.csv")}
    later = {r["player_id"] for r in salaries if r["season"] > season and r["status"] != "waived"}
    later |= {r["player_id"] for r in rows(league / "rookie_extensions.csv")}
    found = []
    for r in salaries:
        plain = r["season"] == season and r["status"] == "active" and not r["checking"] and r["unlikely_bonus"] == "0"
        about = facts.get(r["player_id"], {})  # one on a minimum deal needs no exception (rule T7)
        plain = plain and about.get("trade_bonus") == "0" and about.get("minimum_deal") == "no"
        if plain and r["player_id"] not in later:
            found.append((int(r["cap_hit"]), r["player_id"], r["team"]))
    return sorted(found)


def by_it(check: dict) -> list[dict]:
    return [way for way in (check, *check["other_ways"]) if "L15" in way["way"]]


def problems(league: Path) -> tuple[list[str], int, int]:
    found, tried, fits = [], 0, 0
    day = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    for e in rows(league / "exceptions.csv"):
        if e["exception"] != "disabled player" or e["status"] != "available" or e["expires"] < day:
            continue
        team, limit = e["team"], int(e["amount"]) + EXTRA
        others = [one for one in expiring(league) if one[2] != team]
        over = next(one for one in others if one[0] > limit)
        for pay, player, giver in [one for one in others if one[0] <= limit][-1:]:  # a small one may fit nobody
            check, verdict = match(league, team, "$110,000", giver, player)
            fits += bool(by_it(check))
            if not by_it(check):
                found.append(f"{team}: {player} is paid ${pay:,} and the most is ${limit:,}, but he doesn't fit")
            elif e["unclear"] and check["way"] == ["L15"] and verdict == "legal":
                found.append(f"{team}: legal, though it isn't confirmed that the league granted the exception")
        check, _ = match(league, team, "$110,000", over[2], over[1])
        if by_it(check):
            found.append(f"{team}: {over[1]} is paid ${over[0]:,} and the most is ${limit:,}, but he fits")
        check, _ = match(league, team, e["injured_player"], over[2], "$110,000")
        if [one["player"] for one in check["injured"]["loses"]] != [e["injured_player"]]:
            found.append(f"{team}: sending {e['injured_player']} doesn't end the exception for him")
        tried += 1
    return found, tried, fits


if __name__ == "__main__":
    league = folder_or_stop("real injured player exceptions", "injured-player")
    found, tried, fits = problems(league)
    if not tried:
        print("No real team has an injured player exception it can still use, so there was nothing to try")
        sys.exit(0)
    done = f"All {tried} real injured player exceptions keep out who is paid too much and end when the player is traded"
    print("\n".join(found) or f"{done}. {fits} took in the best paid player who fits, and no player fits the others")
    sys.exit(1 if found else 0)
