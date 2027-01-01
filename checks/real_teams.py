"""Compare a few real teams' cap sheets with answers from someone who hadn't seen ours.

They are in the private data's hand-checked/ folder. The league as it was that day is kept with them, so a later trade
doesn't make them wrong.
"""

import json
import sys
from pathlib import Path

from private import folder_or_stop
from real_moves import compare

TEAMS = 3  # at least
PARTS = {"dead_money", "team_salary", "tax_salary", "apron_salary", "room", "locked_under"} | {
    *("cap_room", "tax_bill", "exceptions_left", "picks_owned"),
}


def problems(folder: Path) -> list[str]:
    path = folder / "cap-sheets.json"
    if not path.is_file():
        return [f"there are no hand-checked answers at {path}"]
    answers = json.loads(path.read_text(encoding="utf-8"))
    found = [f"{team}: needs exactly {sorted(PARTS)}" for team, by_hand in answers.items() if set(by_hand) != PARTS]
    if len(answers) < TEAMS:
        found.append(f"{path} has {len(answers)} teams, not {TEAMS}")
    if not any(by_hand.get("dead_money") for by_hand in answers.values()):
        found.append("no hand-checked team has dead money")
    if not any(by_hand.get("locked_under") for by_hand in answers.values()):
        found.append("no hand-checked team is locked under an apron")
    if not any(by_hand.get("tax_bill") for by_hand in answers.values()):
        found.append("no hand-checked team pays tax")
    if not any((by_hand.get("room", {}).get("cap") or 0) > 0 for by_hand in answers.values()):
        found.append("no hand-checked team is under the cap")
    return found or compare(answers, folder)


if __name__ == "__main__":
    found = problems(folder_or_stop("real teams' cap sheets", inside="hand-checked"))
    print("\n".join(found) or "Every hand-checked real team matches")
    sys.exit(1 if found else 0)
