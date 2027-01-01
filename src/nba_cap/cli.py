"""The command line. It reads what was typed, calls answer() and prints the result. It works nothing out itself."""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .data import BadData, load
from .engine import NOT_CHECKED, answer
from .form_answers import QUESTION, answer_form, in_form_words
from .typed import pieces
from .words import in_words

MADE_UP_LEAGUE = Path(__file__).resolve().parents[2] / "made-up-league"
SETTING = "NBA_CAP_DATA"
TRADE_USAGE = (
    'cap trade TEAM "PLAYER, PLAYER" TEAM "PLAYER, PICK, CASH" [--on DAY] [--all-ways] [--json] [--data DATA]. '
    'Write picks like "2029 first", "2028 second from the Goats", "2029 first top-4 protected" or "2029 first swap". '
    'Say what a protected pick turns into with "then": "2029 first top-4 protected, then 2030 second", '
    "or '2029 first top-4 protected, then $1,000,000'. "
    'If the trade picks up an option, write "PLAYER with his option picked up". '
    "Write cash like '$1,000,000', in single quotes: in double quotes the terminal changes $1. "
    "Write nothing for a team that sends none. "
    'With three or more teams, say who gets each thing: "PLAYER to TEAM, PICK to TEAM"'
)

SIGN_USAGE = (
    "cap sign TEAM PLAYER [SALARY] [YEARS] [--unlikely-bonuses $X] [--raise PERCENT] [--option] "
    "[--guaranteed SEASON HOW_MUCH] [--on DAY] [--all-ways] [--json] [--data DATA]. SALARY is what he's paid this "
    "season, like '$5,000,000' or 'minimum', or 'two-way' for a two-way deal. YEARS counts this season. Leave both out "
    "for the most the team can offer, or write 'most' and then YEARS. HOW_MUCH of a season is guaranteed is yes, no or "
    "an amount, and a SEASON is written like the one on a cap sheet. Repeat it for each season. One you leave out "
    "counts as fully "
    "guaranteed"
)
THEN = "then"
NOT_A_MOVE = ("sheet", "player", "form", "scenario", "-h", "--help")
SCENARIO_USAGE = (
    f"cap scenario MOVE {THEN} MOVE [{THEN} MOVE ...]. Type each move as you would on its own, such as "
    f'cap scenario waive Gulls "PLAYER" {THEN} sign Gulls "PLAYER" minimum 1 --on 2027-01-15. '
    "--json and --data go after any move"
)


def clock() -> datetime:
    """The time in New York, where the league keeps its own."""
    return datetime.now(ZoneInfo("America/New_York"))


def _line_up(typed: list[str], parser: argparse.ArgumentParser) -> argparse.Namespace:
    """Several moves, each typed as it would be on its own, with the word "then" in between."""
    moves: list[list[str]] = [[]]
    for word in typed:
        if word.lower() == THEN:
            moves.append([])
        else:
            moves[-1].append(word)
    if any(not move or move[0] in NOT_A_MOVE for move in moves):
        parser.error(f"scenario takes moves with the word {THEN} between them. {SCENARIO_USAGE}")
    each = [parser.parse_args(move) for move in moves]
    data = next((one.data for one in each if one.data), None)
    return argparse.Namespace(command="scenario", each=each, json=any(one.json for one in each), data=data)


def _asked(args: argparse.Namespace) -> dict:
    """What was typed, as the front door wants it."""
    if args.command == "scenario":
        asked = [_asked(one) for one in args.each]
        moves = [move for one in asked for move in one["moves"]]
        return {"moves": moves, "all_ways": any(one.get("all_ways") for one in asked)}
    if args.command == "sheet":
        return {"teams": [args.name]}
    if args.command == "player":
        return {"players": [args.name]}
    if args.command == "sign":
        move = {"kind": "sign", "team": args.team, "player": args.player, "salary": args.salary, "seasons": args.years}
        move |= {"unlikely_bonuses": args.unlikely_bonuses, "raise": args.yearly_raise, "day": args.on}
        move |= {"option": args.option, "guaranteed": args.guaranteed}
        return {"moves": [move], "all_ways": args.all_ways}
    if args.command in ("waive", "claim"):
        move = {"kind": args.command, "team": args.team, "player": args.player, "day": args.on}
        return {"moves": [move], "all_ways": args.command == "claim" and args.all_ways}
    if args.command == "reported":
        return {"moves": [{"kind": "reported", "name": args.name, "day": args.on}], "all_ways": args.all_ways}
    if args.command != "trade":
        return {"moves": [{"kind": args.command}]}
    sends = []
    for team, typed in zip(args.sides[::2], args.sides[1::2], strict=True):
        sends.append((team, pieces(typed)))
    return {"moves": [{"kind": "trade", "sends": sends, "day": args.on}], "all_ways": args.all_ways}


def _form(file: str) -> object:
    """What is in the file, or None if it can't be read as a form. answer_form() then says so."""
    try:
        return json.loads(sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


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
    known = commands.add_parser("reported", parents=[shared], help="check a reported trade or signing")
    known.add_argument("name", metavar="PLAYER", help="a player in it, or its name on our lists")
    known.add_argument("--all-ways", action="store_true", help="show the other legal ways to do it too")
    known.add_argument("--on", metavar="DAY", help="check it on another day, such as 2027-01-31. Without it: today")
    sign = commands.add_parser(
        "sign",
        parents=[shared],
        help="check signing a free agent, also to a two-way deal, or moving a two-way player to a regular deal",
        usage=SIGN_USAGE,
    )
    for name in ("team", "player"):
        sign.add_argument(name)
    for name in ("salary", "years"):
        sign.add_argument(name, nargs="?")
    sign.add_argument("--unlikely-bonuses", metavar="$X", help="this season's bonuses that he isn't likely to earn")
    sign.add_argument("--raise", dest="yearly_raise", metavar="PERCENT", help="yearly raise. Without it: the same pay")
    sign.add_argument("--option", action="store_true", help="the last season is an option, his or the team's")
    sign.add_argument(
        "--guaranteed",
        nargs=2,
        action="append",
        metavar=("SEASON", "HOW_MUCH"),
        help="how much of a season is guaranteed: yes, no or an amount. Repeat it for each season. Without it: all",
    )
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
    form = commands.add_parser("form", parents=[shared], help="answer a filled-in form, the way the chat does")
    form.add_argument("file", metavar="FILE", help="a form as JSON, or - to read it from what is piped in")
    form.add_argument("--all-ways", action="store_true", help="show the other legal ways for each move too")
    commands.add_parser("scenario", help="check several moves in a row", usage=SCENARIO_USAGE)
    argv = sys.argv[1:] if argv is None else argv
    lines_up = argv[:1] == ["scenario"] and argv[1:2] not in (["-h"], ["--help"])
    args = _line_up(argv[1:], parser) if lines_up else parser.parse_args(argv)
    for one in args.each if lines_up else [args]:
        if one.command == "trade" and (len(one.sides) < 4 or len(one.sides) % 2):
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
    if args.command == "form":
        result = answer_form(league, _form(args.file), all_ways=args.all_ways, clock=clock())
        print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else in_form_words(result))
        return 1 if any(one["result"] == QUESTION for one in result["answers"]) else 0
    result = answer(league, **_asked(args), clock=clock())
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else in_words(result))
    return 1 if result["questions"] else 0
