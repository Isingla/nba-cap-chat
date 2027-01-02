"""The finished page in a real browser, at computer and phone size. site/tests says what is tested.

python3 checks/site.py            build the page and run its tests
python3 checks/site.py pictures   save the pictures of the answers again. Look at each one before you commit it
"""

import hashlib
import shutil
import subprocess
import sys

from files import ROOT

SITE = ROOT / "site"
INSTALLED = SITE / "node_modules" / ".installed-from"  # which package-lock.json the installed packages came from


def run(*command: str) -> bool:
    done = subprocess.run(command, cwd=SITE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if done.returncode:
        print(f"{' '.join(command)} failed:\n{done.stdout[-6000:]}")
    return not done.returncode


def main(pictures: bool) -> int:
    if not shutil.which("npm"):
        print("The page needs Node 22 or later. Get it from nodejs.org")
        return 1
    lock = hashlib.sha256((SITE / "package-lock.json").read_bytes()).hexdigest()
    if not INSTALLED.exists() or INSTALLED.read_text() != lock:
        if not run("npm", "ci", "--no-fund", "--no-audit"):
            return 1
        INSTALLED.write_text(lock)
    test = ["npx", "playwright", "test", "--trace", "off", *["--update-snapshots=all"] * pictures]
    if not run("npm", "run", "build") or not run(*test):
        return 1
    print("The page gives the command line's verdicts")
    if sys.platform == "linux":
        print("Every picture is the same as the saved one")
    else:
        print("The pictures weren't compared, because they were saved on Linux. GitHub compares them")
    print("NOT CHECKED YET: team pages, the daily limit (#255) and the page with chat turned off")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] == ["pictures"]))
