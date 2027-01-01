"""Check what each real player with a new extension of his rookie deal counts for in a trade (rule L12).

Each one is typed in a trade for the next one, until the extensions start. What he counts for on his own team and on
the new one has to be within $300 of Hoops Rumors' list, and the new team's answer has to name a trade bonus in the
extension if there is one. That someone has none is named too while only one source says so, unless the trade fails.
That list is in the private data, in
team-status/rookie_extensions.csv, and no answer is built from it.
"""

import json
import sys
from pathlib import Path

from private import folder_or_stop
from real_bans import read
from real_moves import run_move

CLOSE = 300  # dollars
BONUS = "L12-trade-bonus"  # the question in rules.json


def problems_with(move: dict, mine: dict, theirs: dict) -> list[str]:
    """Look at it from the team that sends mine and gets theirs."""
    side = next(side for side in move["teams"] if side["team"]["id"] == mine["team"])
    money = next((check for check in side["checks"] if check.get("about") == "salary matching"), None)
    if money is None:
        return [f"{mine['player']} for {theirs['player']}: nothing about {mine['team']}'s money"]
    wanted = {"sends": int(mine["hoops_rumors_old_team"]), "takes_back": int(theirs["hoops_rumors_new_team"])}
    found = [
        f"{mine['player']} for {theirs['player']}: {mine['team']} {name} ${money[name]:,}, not ${amount:,}"
        for name, amount in wanted.items()
        if abs(money[name] - amount) > CLOSE
    ]
    rests, has_bonus = any(one.get("question") == BONUS for one in money["rests_on"]), theirs["trade_bonus"][0] != "0"
    if rests != has_bonus:
        found.append(
            f"{theirs['player']} to {mine['team']}: the trade bonus in his extension is {'not ' * has_bonus}named"
        )
    says_none = any("has no trade bonus" in one["what"] for one in money["rests_on"])
    if says_none != (money["result"] == "pass" and "only" in theirs["trade_bonus"]):
        found.append(f"{theirs['player']} to {mine['team']}: whose word it is that he has no trade bonus is off")
    return found


def this_season(data: Path) -> str:
    day = json.loads((data / "league.json").read_text(encoding="utf-8"))["as_of"]
    start = int(day[:4]) - (day[5:] < "07-01")
    return f"{start}-{(start + 1) % 100:02}"


if __name__ == "__main__":
    data = folder_or_stop("what each new rookie extension counts for in a trade", "rookie-extensions")
    on = {row["player_id"]: row["team"] for row in read(data / "salaries.csv") if row["status"] == "active"}
    extended = {row["player_id"] for row in read(data / "rookie_extensions.csv")}
    listed = read(data / "team-status" / "rookie_extensions.csv")
    season = this_season(data)
    listed = [row for row in listed if row["starts"] > season]  # the list is about the season before they start
    found = [f"{row['player']} isn't in rookie_extensions.csv" for row in listed if row["nba_id"] not in extended]
    here = [row | {"team": on[row["nba_id"]]} for row in listed if row["nba_id"] in on and row["nba_id"] in extended]
    tried = 0
    for one, other in zip(here, [*here[1:], *here[:1]], strict=True):
        if one["team"] == other["team"]:
            continue
        move = run_move((one["team"], one["nba_id"], other["team"], other["nba_id"]), data)
        found += problems_with(move, one, other) + problems_with(move, other, one)
        tried += 1
    print("\n".join(found) or f"{tried} trades of the {len(here)} players count what Hoops Rumors says, on both sides")
    if not tried:
        print(
            "No two players with an extension that hasn't started are on different teams, so there was nothing to try"
        )
    sys.exit(1 if found else 0)
