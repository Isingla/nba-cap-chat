"""Put every real trade and signing of this season through the command line, on the league as it was just before it.

The league approved each one, so none may come back "not legal", "likely not legal" or "we say not legal". If one
does, it's a miss: it goes on rules/scorecard.json and the rule is fixed. A "can't tell" has to name what is missing,
and there can't be more of them than MOST_CANT_TELL, and each has to be one of those named here.

Most of the unsure ones are from July, when nobody saved which unsigned players a team still had rights to. So each of
those is tried again with that gap filled in by what the real move itself shows: the team had the rights it used, and no
team had anything else open. We don't count that as an answer. It only shows that no other rule objects.

Kinds of moves the command line doesn't check yet are counted apart. Two-way deals are in real_two_way_signings.py.
--show prints each answer.
"""

import contextlib
import csv
import io
import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from files import ROOT
from private import folder_or_stop

from nba_cap import cli
from nba_cap.records import build

MOST_CANT_TELL = 77  # set 2027-01-02. It was 71 until S14 stopped calling six offers "legal" that it couldn't know
# Each one has its name here, so a new one can't hide behind an old one that got solved. First the ones that only lack
# what nobody saved in July, by their number in the league's log. With that filled in, every one is legal (#294).
JULY = {
    "Trade": """
        2026000 2026001 2026002 2026003 2026004 2026005 2026008 2026010 2026011 2026016
    """,
    "Signing": """
        1152649 1152702 1152843 1152844 1152845 1152861 1152869 1152872 1152874 1152879 1152882 1152883
        1152886 1152890 1152891 1152893 1152895 1152896 1152897 1152898 1152903 1152904 1152905 1152911
        1152951 1152956 1152957 1153020 1153045 1153047 1153055 1153056 1153059 1153064 1153065 1153091
        1153092 1153093 1153099 1153102 1153108 1153109 1153113 1153120 1153128 1153134 1153183 1153200
        1153202 1153206 1153231 1153249 1153256 1153272 1153283 1153313 1153350 1153447 1153640 1153679
        1154655
    """,
    "Added": "3",  # the league's log leaves this signing out
}
# And the others, with what each one lacks
OTHERS = {
    "Trade 2026009": "what was published doesn't settle who gets a first",
    "Trade 2026014": "a swap can't say which of the other team's seconds it is for (#293)",
    "Trade 2026019": "a swap can't say which of the other team's seconds it is for (#293)",
    "Signing 1154284": "nobody printed what he is paid",
    "Signing 1153088": "we don't check a draft pick's first deal yet",
}
CANT_TELL = "can't tell"
TWO_WAY = "two-way"
SAID = {TWO_WAY: TWO_WAY, "10-day": "10-day", "exten": "extension"}  # a word in a record, and the kind of deal it means
FROM_A_RECORD = "what its record says"  # the daily records don't name the exception a deal was signed with
WE_SAY = ("we say legal", "we say not legal")
YES = ("legal", "likely legal", "we say legal")
ROUNDS = {"1": "first", "2": "second"}
# How signings.csv says a deal was made, for the kinds nothing checks yet, and the rule they wait for
NOT_BUILT = {
    "sign-and-trade": "L4",
    "rookie scale contract": "L6",
    "second-round pick exception": "L6",
    "rookie scale extension": "L8",
    "veteran extension": "L8",
    "extension": "L8",
    "10-day": "L14",
}
RIGHTS = {"Bird rights": "full bird", "Early Bird rights": "early bird", "Non-Bird rights": "non-bird"}
GAPS = ("S2", "S14", "M3", "M5", "M6", "M7")  # the rules that need to know a team's unsigned players


class CantType(Exception):
    """We don't know something a person would have to type. It says the rule and what."""


def rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def text_of(lines: list[dict], columns: list[str]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(lines)
    return out.getvalue()


# ------------------------------------------------------------------------------------ what a person would type


def typed_pick(line: dict, before: dict[str, str]) -> list[str]:
    """A pick or a swap. The better or worse of several is typed as each pick it could be, which is never less."""
    picks = [pick.split("-") for pick in line["picks"].split()]
    if line["kind"] == "swap":
        team, year, round_ = next((pick for pick in picks if pick[0] == line["from"]), picks[0])
        return [f"{team} {year} {ROUNDS[round_]} swap"]
    now = {(row["team"], row["year"], row["round"]): row for row in rows(before["picks.csv"])}
    terms, found = re.search(r"protected (\d+)-(\d+)", line["what"]), []
    for team, year, round_ in picks:
        row = now[team, year, round_]
        if line["from"] in (row["owner"], *row["could_go_to"].split()):
            # Terms that were already on it aren't typed again
            new = f" protected {terms[1]}-{terms[2]}" if terms and row["owner"] == line["from"] else ""
            found.append(f"{team} {year} {ROUNDS[round_]}{new}")
    if not found:
        raise ValueError(f"{line['from']} had none of {line['picks']}")
    return found


def trade_typed(lines: list[dict], before: dict[str, str]) -> list[str]:
    sends = {team: [] for line in lines for team in (line["from"], line["to"])}
    for line in lines:
        if line["kind"] in ("pick", "swap"):
            things = typed_pick(line, before)
        elif line["kind"] == "cash":
            things = [f"${int(line['amount']):,}"]
        else:
            things = [f"draft rights to {line['what']}" if line["kind"] == "rights" else line["nba_id"]]
        sends[line["from"]] += [f"{thing} to {line['to']}" if len(sends) > 2 else thing for thing in things]
    return ["trade", *(word for team, said in sends.items() for word in (team, ", ".join(said) or "nothing"))]


def sign_typed(line: dict, before: dict[str, str], after: dict[str, str]) -> list[str]:
    """This season's pay, the seasons, the raise, and if the last one is an option. A deal at the minimum is typed so:
    its later seasons then follow the league's minimums, which can go up by more than a raise may."""
    mine = (r for r in rows(after["salaries.csv"]) if (r["player_id"], r["team"]) == (line["nba_id"], line["team"]))
    first, *later = sorted((r for r in mine if r["status"] == "active"), key=lambda row: row["season"])
    if not first["cap_hit"]:
        raise CantType("M2", "what he was paid. Nobody printed it")
    figures = json.loads((ROOT / "rules" / "figures.json").read_text())[first["season"]]
    known = [*rows(before["free_agents.csv"]), *rows(before["trade_facts.csv"])]
    years = next((r["years"].partition(",")[0] for r in known if r["player_id"] == line["nba_id"]), "")
    least = figures["full_minimum_by_years"][min(int(years), 10)] if years else None
    minimum = line["signed_with"] == "minimum exception" or int(first["cap_hit"]) == least
    if line["signed_with"] == FROM_A_RECORD:
        about = next((r for r in rows(after["trade_facts.csv"]) if r["player_id"] == line["nba_id"]), {})
        minimum |= about.get("minimum_deal") == "yes"
    # Where nobody printed the seasons of a minimum deal, he was let go again. It can be for one or two
    typed = ["sign", line["team"], line["nba_id"], "minimum" if minimum else first["cap_hit"], line["years"] or "1"]
    # A deal signed during the season pays part of this one, so what it counts for doesn't show how big the raise is
    whole = line.get("day", "") < figures["regular_season_starts"]
    if later and later[0]["cap_hit"] and not minimum and whole:
        pay = int(first["cap_hit"])
        typed += ["--raise", f"{100 * (int(later[0]['cap_hit']) - pay) / pay:.3f}"]
    if int(first["unlikely_bonus"] or 0):
        typed += ["--unlikely-bonuses", first["unlikely_bonus"]]
    return [*typed, "--option"] if later and later[-1]["option"] and line["years"] else typed


# -------------------------------------------------------------------------------------------- the real moves


def old_moves(data: Path, past) -> list[dict]:
    """The ones in history/, which the data can be taken back to: its id in the league's log, the day and the kind."""
    lines, found = rows((data / "history" / "trades.csv").read_text(encoding="utf-8")), []
    for name in dict.fromkeys(line["trade"] for line in lines):
        mine = [line for line in lines if line["trade"] == name]
        kind = next((line["kind"] for line in mine if line["kind"] in NOT_BUILT), "trade")
        found.append({"id": name, "day": mine[0]["date"], "kind": kind, "lines": mine})
    short = {event["id"] for event in past.events if "10-Day" in event["description"]}
    deals: dict[tuple, dict] = {}
    for line in rows((data / "history" / "signings.csv").read_text(encoding="utf-8")):
        kind = "10-day" if line["id"] in short else line["signed_with"] or "not known"
        same = tuple(line[part] for part in line if part not in ("id", "date"))
        if same in deals:  # the league's log has this one on two days, and his pay is only known after the second
            deals[same]["last_id"] = line["id"]
        else:
            deals[same] = {"id": line["id"], "last_id": line["id"], "day": line["date"], "kind": kind, "line": line}
    return [*found, *deals.values()]


def new_moves(data: Path, start: dict[str, str]) -> list[dict]:
    """Every trade and regular signing since the starting point, from the records in moves/. Each has its own league."""
    earlier, found = {}, []
    for path in sorted((data / "moves").glob("*.json")):
        moves = json.loads(path.read_text(encoding="utf-8"))["moves"]
        for n, move in enumerate(moves):
            name = next((one for one in move["log"] if re.search("trade|signing|converted", one, re.I)), None)
            if not name or not move["facts"]:
                continue
            before = build(start, {**earlier, path.stem: json.dumps({"moves": moves[:n]})})
            after = build(start, {**earlier, path.stem: json.dumps({"moves": moves[: n + 1]})})
            one = {"id": name, "day": path.stem, "before": before, "after": after}
            if (kind := kind_of(name, moves[n]["what"])) == "trade":
                found.append(one | {"kind": kind, "lines": traded(before, after)})
            elif kind != TWO_WAY:
                found.append(one | {"kind": kind, "line": signed(before, after, path.stem)})
        earlier[path.stem] = path.read_text(encoding="utf-8")
    return found


def kind_of(name: str, what: str) -> str:
    """The kind of move a record is, by its name in the league's log and what it says."""
    if "trade" in name.lower():
        return "trade"
    what = what.lower()
    if "from a two-way" in what:  # moved to a regular deal, which is typed like a signing
        return "signing"
    return next((kind for word, kind in SAID.items() if word in what), "signing")


def traded(before: dict[str, str], after: dict[str, str]) -> list[dict]:
    """What went from one team to another, from the two leagues. A pick that now has terms is "unclear", because nothing
    here says what a person would type for them."""
    found = []
    terms = ("owner", "could_go_to", "terms")
    was = {(r["team"], r["year"], r["round"]): [r[part] for part in terms] for r in rows(before["picks.csv"])}
    for r in rows(after["picks.csv"]):
        pick = (r["team"], r["year"], r["round"])
        if [r[part] for part in terms] != was[pick] and not (r["owner"] and was[pick][0]):
            return [{"kind": "unclear", "what": " ".join(pick)}]

    def owners(files: dict[str, str], name: str, key: tuple[str, ...], who: str) -> dict:
        lines = (r for r in rows(files[name]) if r.get("status") != "waived")
        return {tuple(r[part] for part in key): r[who] for r in lines}

    for kind, name, key, who in (
        ("player", "salaries.csv", ("player_id",), "team"),
        ("rights", "draft_rights.csv", ("player_id",), "team"),
        ("pick", "picks.csv", ("team", "year", "round"), "owner"),
    ):
        was, now = owners(before, name, key, who), owners(after, name, key, who)
        names = {r["player_id"]: r["name"] for r in rows(after["players.csv"])}
        for one, to in now.items():
            if was.get(one, to) != to:
                line = {"kind": kind, "from": was[one], "to": to, "nba_id": one[0], "picks": "-".join(one)}
                found.append(line | {"what": names.get(one[0], "")})
    paid = Counter(tuple(r.items()) for r in rows(after["cash.csv"]))
    for row in map(dict, paid - Counter(tuple(r.items()) for r in rows(before["cash.csv"]))):
        found.append({"kind": "cash", "from": row["from_team"], "to": row["to_team"], "amount": row["amount"]})
    return found


def signed(before: dict[str, str], after: dict[str, str], day: str) -> dict | None:
    """The player with a regular deal he didn't have. None if the two leagues don't show one."""

    def deals(files: dict[str, str]) -> dict:
        found = {}
        for row in rows(files["salaries.csv"]):
            if row["status"] == "active":
                found.setdefault((row["team"], row["player_id"]), []).append(row)
        return found

    was, now = deals(before), deals(after)

    def what(deals: dict, one: tuple) -> list:
        return [(row["season"], row["cap_hit"]) for row in deals.get(one, ())]

    # Somebody new on the team comes first. Otherwise it's one who signed again with his own, as after a 10-day deal
    new = [one for one in now if one not in was] or [one for one in now if what(now, one) != what(was, one)]
    if len(new) != 1:
        return None
    ((team, player),) = new
    about = {"team": team, "nba_id": player, "years": str(len(now[new[0]])), "signed_with": FROM_A_RECORD}
    return about | {"day": day}


# ------------------------------------------------------------------------------------------------ the answers


def fill_gaps(files: dict[str, str], move: dict) -> dict[str, str]:
    """The league with no unknown holds: a team that none are listed for has only the rights this move used, and a
    first-round pick who may not have counted yet doesn't."""
    header = files["holds.csv"].split("\n", 1)[0].split(",")
    season, holds = min(row["season"] for row in rows(files["salaries.csv"])), rows(files["holds.csv"])
    teams = {row["team"] for row in rows(files["teams.csv"])} - {h["team"] for h in holds if h["season"] == season}
    line, free = move.get("line", {}), {row["player_id"]: row for row in rows(files["free_agents.csv"])}
    for team in sorted(teams):
        row = dict.fromkeys(header, "") | {"team": team, "season": season, "hold": "none", "source": "made up"}
        his = free.get(line.get("nba_id"))
        if line.get("team") == team and his and (rights := RIGHTS.get(line["signed_with"])):
            row |= {"player_id": line["nba_id"], "hold": rights, "pay": his["pay_last_season"]}
            row |= {"years": his["years"].partition(",")[0], "offer": "0"}
        holds.append(row)
    rights = rows(files["draft_rights.csv"])
    for row in rights:
        if row["pick"].isdigit() and int(row["pick"]) <= 30 and not row["hold_off"]:
            row["hold_off"] = "yes"
    filled = {"holds.csv": text_of(holds, header)}
    return (
        files | filled | {"draft_rights.csv": text_of(rights, files["draft_rights.csv"].split("\n", 1)[0].split(","))}
    )


def ask(typed: list[str], files: dict[str, str]) -> dict:
    """What the command line prints for this, as data."""
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(out):
        for name, text in files.items():
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="")
        cli.main([*typed, "--json", "--data", folder])
    said = json.loads(out.getvalue())
    if said.get("questions") or "moves" not in said:
        raise ValueError(f"{typed} got a question back: {said.get('questions') or said}")
    return said["moves"][0]


def why(move: dict) -> list[dict]:
    return [*move["unclear"], *(doubt for team in move["teams"] for doubt in team["unclear"])]


past = None


def start(data: str) -> None:
    """Each process reads the past for itself, because on a Mac a new one doesn't get what this one has."""
    global past
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(data) / "history"))
    import timeline

    past = timeline.Past()


def answer(move: dict) -> dict:
    """Our answer, what it's missing, and the answer with the gaps of July filled in if that is all it's missing."""
    about = {part: move[part] for part in ("id", "day", "kind")} | {"typed": [], "filled": None}
    if move["kind"] in NOT_BUILT:
        return about | {"verdict": CANT_TELL, "why": [(NOT_BUILT[move["kind"]], "a kind of move we don't check yet")]}
    try:
        if "line" in move and not move["line"]:
            raise CantType("", "its record doesn't show one new deal")
        if unclear := [line["what"] for line in move.get("lines", ()) if line["kind"] == "unclear"]:
            raise CantType(
                "P5", f"what the terms on the {unclear[0]} pick were. The data can't be typed back from them"
            )
        if "before" in move:
            before, after = move["before"], move["after"]
        else:
            at = past.index(move["id"])
            then = past.index(move.get("last_id", move["id"])) + 1
            before, after = past._at(at, move["day"]), past._at(then, move["day"])
        typed = sign_typed(move["line"], before, after) if "line" in move else trade_typed(move["lines"], before)
        typed += ["--on", move["day"]]
        said = ask(typed, before)
        filled = None
        if said["verdict"] == CANT_TELL and {doubt["rule"] for doubt in why(said)} & set(GAPS):
            again = ask(typed, fill_gaps(before, move))
            filled = {"verdict": again["verdict"], "why": [(d["rule"], d["what"]) for d in why(again)], "said": again}
    except CantType as missing:
        return about | {"verdict": CANT_TELL, "why": [missing.args]}
    except Exception as error:  # noqa: BLE001  one that can't be tried is a line in the list, not the end of it
        return about | {"verdict": "not tried", "why": [("", f"{type(error).__name__}: {error}")]}
    about |= {"typed": typed, "filled": filled, "said": said}
    return about | {"verdict": said["verdict"], "why": [(doubt["rule"], doubt["what"]) for doubt in why(said)]}


def line_of(one: dict) -> str:
    doubts = "; ".join(f"{rule} {what}".strip() for rule, what in dict.fromkeys(map(tuple, one["why"])))
    filled = f". With July's gaps filled in: {one['filled']['verdict']}" if one["filled"] else ""
    return f"{one['id']}, {one['day']}, {one['kind']}: {one['verdict']}. {doubts}{filled}"


def named(july: dict[str, str] = JULY) -> set[str]:
    return {f"{kind} {number}" for kind, numbers in july.items() for number in numbers.split()}


def unsure(got: list[dict]) -> list[dict]:
    return [one for one in got if one["verdict"] == CANT_TELL and one["kind"] not in NOT_BUILT]


def problems(got: list[dict], most: int = MOST_CANT_TELL, july: set[str] | None = None, others=OTHERS) -> list[str]:
    """What is wrong with our answers on moves the league approved."""
    july = named() if july is None else july
    found = [f"{line_of(one)} {one.get('typed')}" for one in got if one["verdict"] not in (*YES, CANT_TELL)]
    found += [
        f"{one['id']}: can't tell, and it doesn't say why"
        for one in got
        if not one["why"] and CANT_TELL == one["verdict"]
    ]
    for one in got:
        if one["filled"] and "not legal" in one["filled"]["verdict"]:
            found.append(f"{one['id']}: with July's gaps filled in it's {one['filled']['verdict']}. {one['typed']}")
    for one in unsure(got):
        if one["id"] in july and not (one["filled"] and one["filled"]["verdict"] in YES):
            found.append(f"{line_of(one)}. It is listed as one that only lacks what nobody saved in July")
        elif one["id"] not in july and one["id"] not in others:
            found.append(f"{line_of(one)}. It isn't on the list of the ones we know about")
    if (count := len(unsure(got))) > most:
        found.append(f"{count} real moves are can't tell, and the limit is {most}")
    if not got:
        found.append("no real move to try. The private data is read wrong")
    return found


def summary(got: list[dict]) -> str:
    """How many of each verdict. "We say" is counted apart from "can't tell", and so is a kind nothing checks yet."""
    lines = []
    for what, mine in (
        ("trades", [one for one in got if one["kind"] == "trade"]),
        ("signings", [one for one in got if one["kind"] != "trade" and one["kind"] not in NOT_BUILT]),
    ):
        count = ", ".join(f"{n} {verdict}" for verdict, n in Counter(one["verdict"] for one in mine).most_common())
        said = sum(one["verdict"] in WE_SAY for one in mine)
        lines.append(f"{len(mine)} real {what}: {count}, and {said} where it's our own call")
    open_ = {one["id"] for one in unsure(got)}
    july = Counter(one["filled"]["verdict"] for one in unsure(got) if one["id"] in named() and one["filled"])
    lines.append(f"{len(open_)} can't tell, and the limit is {MOST_CANT_TELL}:")
    lines.append(
        f"  {len(open_ & named())} lack what nobody saved in July. If their teams had no other open offer and no other "
        f"rights then, they are: {', '.join(f'{n} {verdict}' for verdict, n in july.most_common())}"
    )
    lines += [f"  {name}: {why}" for name, why in OTHERS.items() if name in open_]
    if solved := sorted((named() | set(OTHERS)) - open_):
        lines.append(f"  Answered by now, so take them off the list and lower the limit: {', '.join(solved)}")
    later = Counter(one["kind"] for one in got if one["kind"] in NOT_BUILT)
    lines.append(f"{sum(later.values())} more are of a kind we don't check yet: {dict(later)}")
    return "\n".join(lines)


if __name__ == "__main__":
    data = folder_or_stop("every real trade and signing this season")
    start(str(data))
    moves = [*old_moves(data, past), *new_moves(data, past.start)]
    with ProcessPoolExecutor(4, initializer=start, initargs=(str(data),)) as at_once:
        got = list(at_once.map(answer, moves))
    if "--show" in sys.argv:
        print("\n".join(line_of(one) for one in got))
    found = problems(got)
    print("\n".join([*found, summary(got)]))
    sys.exit(1 if found else 0)
