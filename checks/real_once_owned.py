"""Let every real team add protection to each pick of another team that it only has on terms, through the command line.

One trade for each team: it sends all of them, each protected at the best place in the round. Rule P5 has to say what
once_owned in the private data says: likely legal for a team that protected the pick itself, likely not for one that
only ever had it on terms, and "can't tell" where that isn't settled.
"""

import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from files import ROOT
from private import folder_or_stop

ROUNDS = {"1": ("first", 1), "2": ("second", 31)}  # with its best place


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def p5(league: Path, giver: str, sent: list[str], taker: str) -> list[dict]:
    day = json.loads((league / "league.json").read_text(encoding="utf-8"))["as_of"]
    sides = [giver, ", ".join(sent), taker, "$110,000"]
    command = ["uv", "run", "cap", "trade", *sides, "--on", day, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"{giver} sends {sent}: the command line failed. {done.stdout}{done.stderr}")
    team = next(t for t in json.loads(done.stdout)["moves"][0]["teams"] if t["team"]["id"] == giver)
    return [c for c in team["checks"] if c["about"] == "draft pick" and c["rule"] == "P5"]


def expected(pick: dict, team: str) -> str:
    """The word for the answer, from the data alone."""
    mine = dict(part.split(":") for part in pick["once_owned"].split() if ":" in part).get(team)
    if pick["unclear"] or not pick["once_owned"] or mine == "?":
        return "can't tell"
    return "likely legal" if mine else "likely not legal"


def came_to(check: dict) -> str:
    names = {"pass": "legal", "unclear": "can't tell", "likely broken": "likely not legal", "broken": "not legal"}
    return "likely " * (check["result"] == "pass" and bool(check["rests_on"])) + names[check["result"]]


def every_team(league: Path) -> tuple[list[str], int, int]:
    found, on_terms, can = [], defaultdict(list), 0
    picks, teams = rows(league / "picks.csv"), [t["team"] for t in rows(league / "teams.csv")]
    for pick in picks:
        for team in pick["could_go_to"].split():
            if team != pick["team"]:
                on_terms[team].append(pick)
    for giver, his in on_terms.items():
        sent = []
        for pick in his:
            which, best = ROUNDS[pick["round"]]
            sent.append(f"{pick['year']} {which} from {pick['team']} top-{best} protected")
        for pick, check in zip(his, p5(league, giver, sent, next(t for t in teams if t != giver)), strict=True):
            want, got = expected(pick, giver), came_to(check)
            can += want == "likely legal"
            if want != got:
                found.append(f"{giver}, {pick['team']} {pick['year']} round {pick['round']}: {got}, and not {want}")
    return found, sum(map(len, on_terms.values())), can


if __name__ == "__main__":
    league = folder_or_stop("who can add protection to real picks", "pick-once-owned")
    found, tried, can = every_team(league)
    found += [] if can else ["no real team can add protection, so this tried nothing"]
    print(
        "\n".join(found)
        or f"Protection is judged right on all {tried} claims to other teams' picks, and {can} can likely have it"
    )
    sys.exit(1 if found else 0)
