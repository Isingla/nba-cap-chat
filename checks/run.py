"""Run every end-to-end check that can run today. See checks.json.

python3 checks/run.py          everything
python3 checks/run.py --quick  skip slow checks (used by the hook after each turn)

A check can print "NEEDS PERSON: ..." for something only Ishaan can settle, and "NOT CHECKED YET: ..." for a part of its
job it can't do yet. That line is shown under its result, and the check fails once STATUS.md says its step is finished.
"NOT RUN HERE: ..." is for a part that needs the private data. If that's all a check says, it's also the result.
"WAITING FOR THE DATA: ..." is for a part that needs a format change the private data doesn't have yet, and names it. A
check that says so never passes and doesn't fail. "NOT IN THE DATA YET: ..." lists those changes when the data is
checked.
"""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from files import ROOT
from status import current_step

TIMEOUT_SECONDS = 600
NOT_YET = "NOT CHECKED YET:"
NOT_HERE = "NOT RUN HERE:"
WAITING = "WAITING FOR THE DATA:"
BEHIND = "NOT IN THE DATA YET:"
SHOWN = (NOT_YET, NOT_HERE, WAITING, BEHIND)  # under a check that didn't fail


def lines_starting(start: str | tuple[str, ...], output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith(start)]


def run_commands(commands: list[list[str]], root: Path) -> tuple[bool, str]:
    output = ""
    for command in commands:
        try:
            done = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, f"{output}{' '.join(command)}: {error}"
        output += done.stdout
        if done.returncode:
            return False, output + done.stderr
    return True, output


def judge(check: dict, step_now: int, root: Path, quick: bool) -> tuple[str, str]:
    """Return PASS, FAIL, WAIT, SKIP, NOT RUN HERE or WAITING FOR THE DATA, and the detail."""
    globs = check["starts_with"]
    started = not globs or any(any(root.glob(g)) for g in globs)
    if check["commands"] and started:
        if quick and check.get("slow"):
            return "SKIP", ""
        ok, output = run_commands(check["commands"], root)
        if ok and check["step"] < step_now and lines_starting(NOT_YET, output):
            return "FAIL", f"Step {check['step']} is marked finished, but part of this check can't run yet\n{output}"
        if ok and output and lines_starting(NOT_HERE, output) == output.splitlines():
            return "NOT RUN HERE", output
        if ok and lines_starting(WAITING, output):
            return "WAITING FOR THE DATA", output
        return ("PASS" if ok else "FAIL"), output
    if check["step"] < step_now:
        return "FAIL", f"Step {check['step']} is marked finished, but this check doesn't run"
    if started:
        return "FAIL", "Work on this has started. Add the commands that check it to checks/checks.json"
    return "WAIT", ""


def main(root: Path = ROOT, quick: bool = False) -> int:
    checks = json.loads((root / "checks" / "checks.json").read_text())["checks"]
    try:
        step_now = current_step(root)
    except (OSError, ValueError) as error:
        print(f"FAIL  status: {error}")
        return 1
    failed, away, waiting, people = 0, 0, 0, []
    # The checks don't depend on each other, so they run side by side. Results still print in the order of checks.json.
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 1) as side_by_side:
        judged = list(side_by_side.map(lambda check: judge(check, step_now, root, quick), checks))
    for check, (result, detail) in zip(checks, judged, strict=True):
        label = f"step {check['step']}" if check["step"] else "always"
        print(f"{result}  {check['id']} ({label}): {check['what']}")
        people += lines_starting("NEEDS PERSON:", detail)
        waiting += result == "WAITING FOR THE DATA"
        away += len(lines_starting(NOT_HERE, detail))
        if result == "FAIL":
            failed += 1
            print("      " + "\n      ".join(detail.strip().splitlines()[-40:]))
        else:
            print("".join(f"      {line}\n" for line in lines_starting(SHOWN, detail)), end="")
    print("\n".join(["", *people]) if people else "")
    if away:
        print(
            f"{away} not run here, because they need the private data. docs/DATA-FORMAT.md says how to switch them on"
        )
    if waiting:
        print(f"{waiting} waiting for the private data to get a format change. Run them again once it has it")
    print(f"{failed} failed" if failed else "Everything that can run today passes")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(quick="--quick" in sys.argv[1:]))
