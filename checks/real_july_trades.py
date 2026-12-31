"""Check four real trades from July 6, 2026, the day the July freeze ended (rule L17).

The private data can give the league as it was just before each one. The league completed them that day, so the freeze
can't be a reason against any of them, or a doubt. The verdict isn't compared: other things nobody saved at the time,
such as open offers to free agents, still leave it at "can't tell".
"""

import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from private import folder_or_stop
from real_moves import run_move

DAY = "2026-07-06"
# The league's number for the trade, and what moved, as Hoops Rumors reported it. Linked picks and swaps are left out,
# because they can't be typed yet, and they make no difference to the freeze.
TRADES = {
    "Trade 2026000": ("Thunder", "Aaron Wiggins", "Hawks", "ATL 2030 second"),
    "Trade 2026002": ("76ers", "Paul George, PHI 2031 first", "Celtics", "Jaylen Brown"),
    "Trade 2026003": ("Thunder", "Isaiah Joe", "Pistons", "MIN 2030 second, DET 2031 second"),
    "Trade 2026004": (
        *("Rockets", "Dorian Finney-Smith, MEM 2027 second, HOU 2028 second, HOU 2033 second"),
        *("Hornets", "$110,000"),
    ),
}


def problems_with(data: Path, name: str) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        timeline = [sys.executable, str(data / "history" / "timeline.py"), name, folder]
        done = subprocess.run(timeline, capture_output=True, text=True)
        if done.returncode:
            return [f"{name}: the league before it couldn't be made. {done.stderr}"]
        move = run_move((*TRADES[name], "--on", DAY), Path(folder))
    found = []
    against = [*move["checks"], *move["unclear"], *(doubt for team in move["teams"] for doubt in team["unclear"])]
    if any(one["rule"] == "L17" for one in against) or "not legal" in move["verdict"]:
        found.append(f"{name}: expected nothing against it from the freeze, got {move['verdict']} {against}")
    if not any(note["rule"] == "L17" for note in move["notes"]):
        found.append(f"{name}: the answer doesn't say it has to be after noon")
    return found


def problems(data: Path) -> list[str]:
    with ThreadPoolExecutor() as pool:  # each one takes several seconds
        return [line for found in pool.map(lambda name: problems_with(data, name), TRADES) for line in found]


if __name__ == "__main__":
    found = problems(folder_or_stop("real trades from the day the July freeze ended"))
    print("\n".join(found) or f"None of the {len(TRADES)} real trades from {DAY} is held up by the July freeze")
    sys.exit(1 if found else 0)
