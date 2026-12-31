"""Check the most every real team can offer one free agent, by typing it back in.

The same offer has to be legal, and a dollar more never is, for any number of seasons. If a team can offer nothing, not
even a minimum deal is legal. The free agents come from the
data itself: the first ones on the list who aren't held by a team, and one each held team's own player.
"""

import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from private import folder_or_stop
from real_moves import run_move

LEGAL = ("legal", "likely legal", "we say legal")
LONGEST = 5  # seasons, rule S10
OWN_PLAYERS = ("full bird", "early bird", "non-bird")


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def pairs(data: Path) -> list[tuple[str, str]]:
    """Each team with a player to sign: its own if it holds one, or else the next one nobody holds."""
    free = [row["player_id"] for row in read(data / "free_agents.csv")]
    signed = {row["player_id"] for row in read(data / "salaries.csv") if row["status"] != "waived"}
    holds = [row for row in read(data / "holds.csv") if row["player_id"]]
    held = {row["player_id"] for row in holds}
    anyone = [player for player in free if player not in held | signed]
    ours = {row["team"]: row["player_id"] for row in holds if row["hold"] in OWN_PLAYERS and row["player_id"] in free}
    teams = [row["team"] for row in read(data / "teams.csv")]
    return [(team, ours.get(team) or anyone[i]) for i, team in enumerate(teams)]


def problem(data: Path, team: str, player: str) -> str | None:
    found = run_move((team, player), data, "sign")
    most = found["most_offer"]
    if most["salary"] is None:
        typed = run_move((team, player, "minimum", "1"), data, "sign")
        agree = "legal" not in {found["verdict"], typed["verdict"]} and typed["verdict"] not in LEGAL
        return None if agree else f"{team}, {player}: {found['verdict']}, but a minimum deal is {typed['verdict']}"
    typed = run_move((team, player, str(most["salary"]), str(most["seasons"])), data, "sign")
    if typed["verdict"] != found["verdict"]:
        return f"{team}, {player}: {found['verdict']} as the most, {typed['verdict']} when typed"
    for seasons in range(1, LONGEST + 1):
        more = run_move((team, player, str(most["salary"] + 1), str(seasons)), data, "sign")
        if more["verdict"] in LEGAL:
            return f"{team}, {player}: a dollar more is {more['verdict']} for {seasons} seasons"
    return None


if __name__ == "__main__":
    data = folder_or_stop("the most each real team can offer a free agent")
    asked = pairs(data)
    with ThreadPoolExecutor(4) as at_once:
        found = [line for line in at_once.map(lambda pair: problem(data, *pair), asked) if line]
    print("\n".join(found) or f"Typed back in, the most holds to the dollar for {len(asked)} real teams")
    sys.exit(1 if found else 0)
