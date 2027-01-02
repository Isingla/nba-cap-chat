"""The page can count on every field in answer-shapes/, and every one of them is in a real answer.

uv run python checks/answer_shapes.py        run the tests in answer_shapes.txt and look at what their answers show
uv run python checks/answer_shapes.py pick   run every test and write that list again, as short as it can be

Each answer in the tests has to fit the shapes (fits_shape in tests/conftest.py). That alone can't notice a field that
is only there sometimes, a list that is always empty or a verdict that never comes. So this fails if the answers
together don't show every field filled in, every one that can be empty empty, and every word on every list. That
includes every verdict, every way to sign a player and every reason a rule is broken. They are all typed into the
command line, about made-up teams.
"""

import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from files import ROOT
from run_tests import GROUPS, PYTEST

sys.path.insert(0, str(ROOT / "src"))
from nba_cap.shapes import Shapes  # noqa: E402

LIST = ROOT / "checks" / "answer_shapes.txt"
# The code allows for these, but no trade or signing we tried gives one. The page still has to expect them.
NEVER_SEEN = {
    # Sending one more player who is paid enough has always been a way to fix it.
    "trade.json#/$defs/team/properties/fix/oneOf/0/properties/or_send_more is empty",
    # A bigger offer that we say isn't legal. None of today's own calls on signings says no.
    "signing.json#/$defs/not_sure/properties/leans/items",
}


def answers_show(tests: list[str]) -> dict[str, set[str]] | str:
    """What the answers in each test show, by its name. What pytest said if one fails."""
    with tempfile.TemporaryDirectory() as folder:
        setting = os.environ | {"ANSWER_SHAPES_SEEN": folder}
        parts = [part for i in range(GROUPS) if (part := tests[i::GROUPS])]
        pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True}
        runs = [subprocess.Popen([*PYTEST, *part], cwd=ROOT, env=setting, **pipes) for part in parts]
        said = [(run.communicate()[0], run.returncode) for run in runs]
        if failed := [text for text, code in said if code]:
            return "\n".join(failed)
        found = defaultdict(set)
        for path in Path(folder).iterdir():
            for line in path.open():
                name, shown = json.loads(line)
                found[name].update(shown)
        return found


def fewest(shown: dict[str, set[str]], wanted: set[str]) -> list[str]:
    """A short list of tests that together show all of it, one that shows the most first."""
    left, picked = wanted & set().union(*shown.values()), []
    while left:
        best = max(sorted(shown), key=lambda name: len(shown[name] & left))
        picked.append(best)
        left -= shown[best]
    return sorted(picked)


def main(pick: bool) -> int:
    shapes = Shapes()
    if wrong := shapes.mistakes():
        print("\n".join(wrong))
        return 1
    tests = sorted(f"tests/{path.name}" for path in (ROOT / "tests").glob("test_*.py"))
    shown = answers_show(tests if pick else LIST.read_text().split())
    if isinstance(shown, str):
        print(shown)
        return 1
    wanted = shapes.places()
    if gone := NEVER_SEEN - wanted | NEVER_SEEN & set().union(*shown.values()):
        print(
            "\n".join(["Take these off NEVER_SEEN, because they are shown now or aren't in the files:", *sorted(gone)])
        )
        return 1
    wanted -= NEVER_SEEN
    if pick:
        LIST.write_text("\n".join([*fewest(shown, wanted), ""]))
    if missing := sorted(wanted - set().union(*shown.values())):
        print("\n".join(missing))
        print(f"No answer shows these {len(missing)}. answer-shapes/README.md says what to do")
        return 1
    print(f"{len(shown)} tests show all {len(wanted)} things an answer can have")
    return 0


if __name__ == "__main__":
    sys.exit(main(pick=sys.argv[1:] == ["pick"]))
