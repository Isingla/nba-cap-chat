"""When Claude is about to stop: run the quick checks, and make sure STATUS.md kept up with the work."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2]).resolve()
STATUS_LAG_SECONDS = 600


def main() -> int:
    event = json.load(sys.stdin)
    if event.get("stop_hook_active"):  # already sent back once, so don't loop
        return 0
    sys.path.insert(0, str(ROOT / "checks"))
    from files import public_files

    times = {p: p.stat().st_mtime for p in public_files(ROOT)}
    memo_path = Path(tempfile.gettempdir()) / f"cap-chat-stop-{event.get('session_id', 'none')}.json"
    memo = json.loads(memo_path.read_text()) if memo_path.exists() else {}

    state = f"{len(times)}:{max(times.values(), default=0)}"
    if memo.get("passed") != state:
        done = subprocess.run([sys.executable, "checks/run.py", "--quick"], cwd=ROOT, capture_output=True, text=True)
        if done.returncode:
            print(f"Checks failed. Fix these before stopping:\n{done.stdout}{done.stderr}", file=sys.stderr)
            return 2
        memo["passed"] = state

    status = ROOT / "STATUS.md"
    status_time = times.get(status, 0)
    behind = max(times.values(), default=0) - status_time > STATUS_LAG_SECONDS
    remind = behind and memo.get("reminded") != status_time  # once per version of STATUS.md
    if remind:
        memo["reminded"] = status_time
    memo_path.write_text(json.dumps(memo))
    if remind:
        print(
            "Files changed after STATUS.md was last updated. If what's done, next, decided or waiting on Ishaan "
            "changed, update it now. If nothing did, just stop.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
