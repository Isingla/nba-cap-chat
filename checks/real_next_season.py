"""Check next season's apron total for all 30 real teams, as if it were May 5, 2027 (rule L1).

This adds each team's rows up here, straight from salaries.csv, and compares that with what the command line says. Each
team gives another one $200,000 for its cheapest player next season, and sending cash needs it under the second apron
next season too. This season's cap and second apron are written out here again, so a wrong number there doesn't pass.
"""

import csv
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from private import folder_or_stop
from real_moves import changed, run_move

DAY, NOW, LATER = "2027-05-05", "2026-27", "2027-28"
CAP, SECOND_APRON = 164_961_000, 221_686_000


def rows(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def pay(cell: str) -> float:
    """A share of the cap goes by this season's, and the highest one counts. Pay nobody has reported
    adds nothing, as in the command line's "at least"."""
    if not cell:
        return 0
    return float(cell.split(" to ")[-1].rstrip("%")) / 100 * CAP if cell.endswith("%") else float(cell)


def cheapest(folder: Path, team: str) -> dict[str, str]:
    """The player with the lowest pay next season, out of those whose deal is sure to go on."""
    ours = [row for row in rows(folder, "salaries.csv") if (row["team"], row["season"]) == (team, LATER)]
    sure = [row for row in ours if row["status"] == "active" and row["cap_hit"].isdecimal() and not row["option"]]
    return min(sure, key=lambda row: int(row["cap_hit"]))


def by_hand(folder: Path, team: str) -> int:
    salaries = [row for row in rows(folder, "salaries.csv") if row["team"] == team and row["status"] != "two-way"]
    bonus_now = {row["player_id"]: row["unlikely_bonus"] for row in salaries if row["season"] == NOW}
    return round(
        sum(
            pay(row["cap_hit"])
            + int(row["unlikely_bonus"] or bonus_now[row["player_id"]] or 0)
            + int(row["min_top_up"] or 0)
            for row in salaries
            if row["season"] == LATER
        )
    )


def problems_with(folder: Path, team: str, other: str) -> list[str]:
    gets = cheapest(folder, other)
    move = run_move((team, "$200,000", other, gets["player_id"], "--on", DAY), folder)
    (ours,) = [one for one in move["teams"] if one["team"]["id"] == team]
    total, expected = ours["next_season"]["apron_salary"]["at_least"], by_hand(folder, team)
    expected += int(gets["cap_hit"]) + int(gets["unlikely_bonus"] or 0)
    if total != expected:
        return [f"{team}: expected ${expected:,} next season, got ${total:,}"]
    (check,) = [one for one in ours["checks"] if one["about"] == "next season"]
    if ("broken" in check["result"]) != (expected > SECOND_APRON):
        return [f"{team}: ${expected:,} next season is {check['result']}, against the second apron"]
    if "--show" in sys.argv:
        print(team, f"{expected:,}", check["result"], move["verdict"], ours["next_season"]["missing"], sep=" | ")
    return []


def problems(data: Path) -> list[str]:
    teams = [row["team"] for row in rows(data, "teams.csv")]
    as_of = (data / "league.json").read_text(encoding="utf-8").partition('"as_of": "')[2][:10]
    with tempfile.TemporaryDirectory() as folder:
        league = Path(folder) / "real"
        league.mkdir()
        for file in (*data.glob("*.csv"), data / "league.json"):
            shutil.copy(file, league)
        out = "".join(f"{team},{NOW},missed,,,,made up for this check\n" for team in teams)
        head = "team,season,status,out_on,checked_on,roster,source\n"
        copy = changed(league, [("league.json", as_of, DAY)], folder)
        (copy / "postseason.csv").write_text(head + out, encoding="utf-8")
        with ThreadPoolExecutor() as pool:  # each one takes a second or two
            found = pool.map(lambda pair: problems_with(copy, *pair), zip(teams, teams[1:] + teams[:1], strict=True))
            return [line for lines in found for line in lines]


if __name__ == "__main__":
    found = problems(folder_or_stop("next season's apron totals for real teams"))
    print("\n".join(found) or "Next season's apron total is right for all 30 real teams")
    sys.exit(1 if found else 0)
