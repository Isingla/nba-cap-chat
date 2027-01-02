"""Run one group of the tests. checks.json runs the groups side by side: uv run python checks/run_tests.py 1

Groups are worked out from the files that are there, so a new test file is always in one and nobody has to list it.
"""

import subprocess
import sys
from pathlib import Path

from files import ROOT

GROUPS = 4
# Seconds of the slowest files, measured 2026-12-31, so the groups take about as long as each other. The rest take about
# 1. These only decide which group a file is in. A wrong or missing one makes a run slower, never smaller.
SLOW = {
    "test_main_data.py": 50,
    "test_save.py": 17,
    "test_trial.py": 15,
    "test_collect.py": 13,
    "test_team_news.py": 13,
    "test_most_offer.py": 12,
    "test_daily_signings.py": 10,
    "test_signing_unknown_years.py": 8,
    "test_daily_trades.py": 5,
    "test_daily.py": 5,
    "test_daily_claims.py": 4,
    "test_how_sure.py": 4,
    "test_league_days.py": 4,
    "test_daily_waivers.py": 4,
    "test_trade.py": 3,
    "test_private_data_checks.py": 3,
    "test_ways.py": 3,
}
# No cache folder, because all groups would write it at once.
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
NOT_TESTS = {"conftest.py", "__init__.py"}


def groups(root: Path = ROOT) -> list[list[Path]]:
    """Every Python file in tests/, in GROUPS lists. Each goes to the list with the least to do, slowest first."""
    found = [p for p in (root / "tests").rglob("*.py") if p.name not in NOT_TESTS]
    lists, seconds = [[] for _ in range(GROUPS)], [0] * GROUPS
    for path in sorted(found, key=lambda p: (-SLOW.get(p.name, 1), p.as_posix())):
        least = seconds.index(min(seconds))
        lists[least].append(path)
        seconds[least] += SLOW.get(path.name, 1)
    return lists


def main(root: Path, number: int) -> int:
    done = subprocess.run([*PYTEST, *groups(root)[number - 1]], cwd=root, capture_output=True, text=True)
    print(done.stdout + done.stderr)
    return done.returncode


if __name__ == "__main__":
    sys.exit(main(ROOT, int(sys.argv[1])))
