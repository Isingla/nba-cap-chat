"""The command line. It reads what was typed, calls answer() and prints the result. It works nothing out itself."""

import argparse
import json
import os
from pathlib import Path

from .data import BadData, load
from .engine import answer
from .words import in_words

MADE_UP_LEAGUE = Path(__file__).resolve().parents[2] / "made-up-league"
SETTING = "NBA_CAP_DATA"


def main(argv: list[str] | None = None) -> int:
    """Return 0 for an answer, and 1 if a name or the data has to be cleared up first."""
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--json", action="store_true", help="print clean data instead of words")
    shared.add_argument(
        "--data", type=Path, help=f"folder with the league's data. Without it: {SETTING}, then the made-up league"
    )
    parser = argparse.ArgumentParser(prog="cap", description="Look up NBA cap sheets and contracts.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sheet", parents=[shared], help="show a team's cap sheet").add_argument("name")
    commands.add_parser("player", parents=[shared], help="show a player's contract").add_argument("name")
    args = parser.parse_args(argv)
    setting = os.environ.get(SETTING)
    try:
        league = load(args.data or Path(setting or MADE_UP_LEAGUE))
    except BadData as error:
        if setting and not args.data:
            error.problems.append(f"the folder comes from the setting {SETTING}, which is {setting}")
        if args.json:
            print(json.dumps({"error": "bad data", "problems": error.problems}, indent=2, ensure_ascii=False))
        else:
            print("\n".join(["This data can't be used until these are fixed:", *(f"  {p}" for p in error.problems)]))
        return 1
    result = answer(league, **{"teams" if args.command == "sheet" else "players": [args.name]})
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else in_words(result))
    return 1 if result["questions"] else 0
