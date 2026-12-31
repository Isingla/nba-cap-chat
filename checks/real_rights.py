"""Type every real player whose draft rights a team holds, through the real command line.

One trade for each team that holds any: it sends them all, by name. Each has to be read as the right player and pass rule
P5, one that rests on someone's word has to say whose, and afterwards the other team has to hold them and nobody else.
Then a few are sent by a team that doesn't hold them, which has to be "not legal" and name the team that does.
"""

import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from files import ROOT
from private import folder_or_stop

NOT_THEIRS = 3  # how many to try from the wrong team
CASH = "$110,000"  # what the other team sends. Whether it can is not what this checks


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def trade(league: Path, day: str, giver: str, players: list[str], taker: str) -> dict:
    sent = ", ".join(f"draft rights to {name}" for name in players)
    sides = [giver, sent, taker, CASH]
    command = ["uv", "run", "cap", "trade", *sides, "--on", day, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"{giver} sends {sent}: the command line failed. {done.stdout}{done.stderr}")
    return json.loads(done.stdout)


def rights(answer: dict, team: str) -> list[dict]:
    sides = {side["team"]["id"]: side for side in answer["moves"][0]["teams"]}
    return [c for c in sides[team]["checks"] if c["about"] == "draft rights" and c["rule"] == "P5"]


def problems(league: Path) -> tuple[list[str], int]:
    found, held = [], defaultdict(list)
    day = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    names = {p["player_id"]: p["name"] for p in rows(league / "players.csv")}
    listed = rows(league / "draft_rights.csv")
    if not listed:
        return ["the real list of draft rights is empty"], 0
    for row in listed:
        held[row["team"]].append(row)
    teams = [t["team"] for t in rows(league / "teams.csv")]
    for giver, his in held.items():
        taker = next(t for t in teams if t != giver)
        answer = trade(league, day, giver, [names[r["player_id"]] for r in his], taker)
        side = next(s for s in answer["moves"][0]["teams"] if s["team"]["id"] == giver)
        if [asset["player"] for asset in side["sends_assets"]] != [r["player_id"] for r in his]:
            found.append(f"{giver}: a name was read as someone else: {side['sends_assets']}")
        for row, check in zip(his, rights(answer, giver), strict=True):
            says = [fact["figure"]["source"] for fact in check["rests_on"]]
            if (check["result"], says) != ("pass", [row["going_by"]] if row["going_by"] else []):
                found.append(f"{giver} holds {names[row['player_id']]}'s rights, and the answer is {check}")
        after = {s["team"]["id"]: {r["player"] for r in s["draft_rights"]} for s in answer["cap_sheets"]}
        if after[giver] or not {r["player_id"] for r in his} <= after[taker]:
            found.append(f"{giver}: after the trade its rights aren't all with {taker}")
    for row in listed[:NOT_THEIRS]:
        giver, taker = [t for t in teams if t != row["team"]][:2]
        (check,) = rights(trade(league, day, giver, [names[row["player_id"]]], taker), giver)
        owner = next(t["name"] for t in rows(league / "teams.csv") if t["team"] == row["team"])
        if "broken" not in check["result"] or owner not in check["what"]:
            found.append(f"{giver} sent {names[row['player_id']]}'s rights, which {row['team']} holds: {check}")
    return found, len(listed)


if __name__ == "__main__":
    found, tried = problems(folder_or_stop("the draft rights of real players"))
    print("\n".join(found) or f"All {tried} players whose draft rights a real team holds are read and placed right")
    sys.exit(1 if found else 0)
