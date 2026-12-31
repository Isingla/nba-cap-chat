"""The command line. It reads what was typed, calls answer() and prints the result. It works nothing out itself."""

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .data import BadData, load
from .engine import NOT_CHECKED, answer
from .words import in_words

MADE_UP_LEAGUE = Path(__file__).resolve().parents[2] / "made-up-league"
SETTING = "NBA_CAP_DATA"
ONE_NAME = re.compile(r"(?:\$\s*\d{1,3}(?:,\d{3})+(?!\d)|[^,])+")  # the commas inside $1,000,000 don't end a name
TRADE_USAGE = (
    'cap trade TEAM "PLAYER, PLAYER" TEAM "PLAYER, PICK, CASH" [--on DAY] [--all-ways] [--json] [--data DATA]. '
    'Write picks like "2029 first", "2028 second from the Goats", "2029 first top-4 protected" or "2029 first swap". '
    'Say what a protected pick turns into with "then": "2029 first top-4 protected, then 2030 second". '
    'If the trade picks up an option, write "PLAYER with his option picked up". '
    'Write cash like "$1,000,000". Write nothing for a team that sends none. '
    'With three or more teams, say who gets each thing: "PLAYER to TEAM, PICK to TEAM"'
)

SIGN_USAGE = (
    "cap sign TEAM PLAYER [SALARY] [YEARS] [--unlikely-bonuses $X] [--raise PERCENT] [--option] [--on DAY] "
    "[--all-ways] [--json] [--data DATA]. SALARY is what he's paid this season, like '$5,000,000' or 'minimum'. YEARS "
    "counts this season. Leave both out for the most the team can offer, or write 'most' and then YEARS"
)


def clock() -> datetime:
    """The time in New York, where the league keeps its own."""
    return datetime.now(ZoneInfo("America/New_York"))


def _asked(args: argparse.Namespace) -> dict:
    """What was typed, as the front door wants it."""
    if args.command == "sheet":
        return {"teams": [args.name]}
    if args.command == "player":
        return {"players": [args.name]}
    if args.command == "sign":
        move = {"kind": "sign", "team": args.team, "player": args.player, "salary": args.salary, "seasons": args.years}
        move |= {"unlikely_bonuses": args.unlikely_bonuses, "raise": args.yearly_raise, "day": args.on}
        move["option"] = args.option
        return {"moves": [move], "all_ways": args.all_ways}
    if args.command in ("waive", "claim"):
        move = {"kind": args.command, "team": args.team, "player": args.player, "day": args.on}
        return {"moves": [move], "all_ways": args.command == "claim" and args.all_ways}
    if args.command != "trade":
        return {"moves": [{"kind": args.command}]}
    sends = []
    for team, typed in zip(args.sides[::2], args.sides[1::2], strict=True):
        names = [name.strip() for name in ONE_NAME.findall(typed) if name.strip()]
        sends.append((team, [] if [name.lower() for name in names] == ["nothing"] else names))
    return {"moves": [{"kind": "trade", "sends": sends, "day": args.on}], "all_ways": args.all_ways}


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
    trade = commands.add_parser(
        "trade", parents=[shared], help="check a trade between two or more teams", usage=TRADE_USAGE
    )
    trade.add_argument("sides", nargs="+", metavar="TEAM SENDS")
    trade.add_argument("--all-ways", action="store_true", help="show the other legal ways to match the salaries too")
    trade.add_argument("--on", metavar="DAY", help="check it on another day, such as 2027-01-31. Without it: today")
    sign = commands.add_parser("sign", parents=[shared], help="check signing a free agent", usage=SIGN_USAGE)
    for name in ("team", "player"):
        sign.add_argument(name)
    for name in ("salary", "years"):
        sign.add_argument(name, nargs="?")
    sign.add_argument("--unlikely-bonuses", metavar="$X", help="this season's bonuses that he isn't likely to earn")
    sign.add_argument("--raise", dest="yearly_raise", metavar="PERCENT", help="yearly raise. Without it: the same pay")
    sign.add_argument("--option", action="store_true", help="the last season is an option, his or the team's")
    sign.add_argument("--all-ways", action="store_true", help="show the other legal ways to sign him too")
    sign.add_argument("--on", metavar="DAY", help="check it on another day, such as 2027-01-31. Without it: today")
    for kind, about in (("waive", "check waiving a player"), ("claim", "check claiming a player another team waives")):
        waiver = commands.add_parser(kind, parents=[shared], help=about)
        waiver.add_argument("team")
        waiver.add_argument("player")
        waiver.add_argument(
            "--on", metavar="DAY", help="check it on another day, such as 2027-01-31. Without it: today"
        )
        if kind == "claim":
            waiver.add_argument("--all-ways", action="store_true", help="show the other ways to pay for it too")
    for kind, name in NOT_CHECKED.items():
        commands.add_parser(kind, parents=[shared], help=f"{name}: not checked yet").add_argument("rest", nargs="*")
    args = parser.parse_args(argv)
    if args.command == "trade" and (len(args.sides) < 4 or len(args.sides) % 2):
        trade.error("give each team and then what it sends, with commas in between")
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
    result = answer(league, **_asked(args), clock=clock())
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else in_words(result))
    return 1 if result["questions"] else 0
