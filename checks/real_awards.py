"""Check the one real signing this season that an award made possible: Jalen Duren's with the Pistons (rule S9).

He had four years in the league and had just made an All-NBA team when he was a free agent, so the Pistons could pay him
up to 30% of the cap: $287 million over five seasons with 8% raises, as Bleacher Report and Front Office Sports wrote.
Nobody else could go over 25%. The private data can give the league as it was just before he signed for less. We don't
know everything the Pistons had that day, so the check is about his maximum and not the verdict.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from private import folder_or_stop
from real_moves import run_move

SIGNING, DAY, HIM = "Signing 1154655", "2026-10-02", "1631105"
REPORTED = 287_000_000  # over five seasons. 5.8 times the first one, with 8% raises
AWARD = [{"season": "2025-26", "award": "All-NBA third team"}]


def over(move: dict) -> dict:
    return next((check for check in move["checks"] if check.get("why") == "over his maximum"), {})


def problems(data: Path) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        timeline = [sys.executable, str(data / "history" / "timeline.py"), SIGNING, folder]
        done = subprocess.run(timeline, capture_output=True, text=True)
        if done.returncode:
            return [f"the league before he signed couldn't be made. {done.stderr}"]

        def sign(team: str, pay: int, seasons: int) -> dict:
            return run_move((team, HIM, str(pay), str(seasons), "--on", DAY), Path(folder), "sign")

        found = []
        higher = over(sign("Pistons", 60_000_000, 5)).get("limit")
        if not higher or abs(higher * 5.8 - REPORTED) > 500_000:
            return [
                f"his maximum with the Pistons is {higher}, and five seasons of it aren't the reported ${REPORTED:,}"
            ]
        named = [note["given"] for note in sign("Pistons", higher, 5)["notes"] if note["note"] == "awards"]
        if over(sign("Pistons", higher, 5)) or named != [AWARD]:
            found.append(f"${higher:,} from the Pistons should be allowed because of {AWARD}, and it names {named}")
        # Nobody saved who held whose rights that day, so for the Bulls the answer asks if he had his last deal with them.
        bulls = sign("Bulls", higher, 4)
        if bulls["verdict"] == "legal" or not any("had his last deal with" in one["what"] for one in bulls["unclear"]):
            found.append(
                f"the Bulls' answer doesn't say that only his last team could pay him that: {bulls['unclear']}"
            )
        if over(sign("Pistons", higher, 3)).get("awards", {}).get("because") != "needs four seasons":
            found.append("three seasons at his higher maximum should be too short")
    return found


if __name__ == "__main__":
    found = problems(folder_or_stop("the real player whose award raised his maximum", "awards"))
    print(
        "\n".join(found)
        or "Jalen Duren's maximum with the Pistons is the one reported, and no other team's is that high"
    )
    sys.exit(1 if found else 0)
