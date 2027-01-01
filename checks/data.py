"""Check the private data where it is available. NBA_CAP_DATA says which folder it is in.

The engine has to load it and make a cap sheet for all 30 teams. Then the data's own checks run: sources, ids, odd
raises, and team totals against reported payrolls. Those stay with the data, because they name real players and amounts.
"""

import os
import subprocess
import sys
from pathlib import Path

from files import ROOT
from private import folder_or_stop

from nba_cap.data import BadData, load
from nba_cap.engine import answer

TEAMS = 30


def problems(folder: Path) -> list[str]:
    if folder.is_relative_to(ROOT):
        return [f"{folder} is inside this public repo. Move it out"]
    try:
        league = load(folder)
    except BadData as error:
        return error.problems
    found = ["this is a made-up league, not the private data"] if league.made_up else []
    if len(league.teams) != TEAMS:
        found.append(f"teams.csv has {len(league.teams)} teams, not {TEAMS}")
    for sheet in answer(league, teams=[team.full_name for team in league.teams.values()])["cap_sheets"]:
        found += [f"{sheet['team']['name']}: {warning}" for warning in sheet["warnings"]]
    if not (folder / "check.py").is_file():
        return [*found, f"{folder} has no check.py"]
    this_code = os.environ | {"NBA_CAP_CODE": str(ROOT)}  # not the folder beside the data, which can be another version
    own = subprocess.run([sys.executable, "check.py"], cwd=folder, env=this_code, capture_output=True, text=True)
    return found + ([own.stdout + own.stderr] if own.returncode else [])


if __name__ == "__main__":
    found = problems(folder_or_stop("the private data's own checks"))
    print("\n".join(found) or f"All {TEAMS} teams load, and the data's own checks pass")
    sys.exit(1 if found else 0)
