"""Run every end-to-end check that can run today. See checks.json.

python3 checks/run.py          everything
python3 checks/run.py --quick  skip slow checks (used by the hook after each turn)

A check can print "NEEDS PERSON: ..." for something only Ishaan can settle.
"""

import json
import subprocess
import sys
from pathlib import Path

from files import ROOT
from status import current_step

TIMEOUT_SECONDS = 600


def run_commands(commands: list[list[str]], root: Path) -> tuple[bool, str]:
    output = ""
    for command in commands:
        try:
            done = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, f"{output}{' '.join(command)}: {error}"
        output += done.stdout + done.stderr
        if done.returncode:
            return False, output
    return True, output


def judge(check: dict, step_now: int, root: Path, quick: bool) -> tuple[str, str]:
    """Return PASS, FAIL, WAIT or SKIP, and the detail."""
    globs = check["starts_with"]
    started = not globs or any(any(root.glob(g)) for g in globs)
    if check["commands"] and started:
        if quick and check.get("slow"):
            return "SKIP", ""
        ok, output = run_commands(check["commands"], root)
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
    failed, people = 0, []
    for check in checks:
        result, detail = judge(check, step_now, root, quick)
        label = f"step {check['step']}" if check["step"] else "always"
        print(f"{result}  {check['id']} ({label}): {check['what']}")
        people += [line for line in detail.splitlines() if line.startswith("NEEDS PERSON:")]
        if result == "FAIL":
            failed += 1
            print("      " + "\n      ".join(detail.strip().splitlines()[-40:]))
    print("\n".join(["", *people]) if people else "")
    print(f"{failed} failed" if failed else "Everything that can run today passes")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(quick="--quick" in sys.argv[1:]))
