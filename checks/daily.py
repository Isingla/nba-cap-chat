"""Put saved days through the daily job, and compare what comes out with answers worked out by hand.

The made-up days are in made-up-days/, on top of the made-up league and its records: waived players, a trade, signings
with an extension and a waiver claim, and then the day that pay becomes guaranteed. The private repo
has real days, and its replay.py compares them with the records people wrote.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from files import ROOT
from private import folder_or_stop
from real_moves import MADE_UP_LEAGUE, cap_sheet

from nba_cap import daily, records

DAY = "2026-12-30"
# Two Foxes were waived. Birdsong was owed $3,000,000. A story and Capsheets both print a buyout at $2,000,000, which is
# more than the 74 of 174 days he had been paid for. Underbough is owed all $2,449,421, but only BALLDONTLIE prints it.
# Neither has cleared waivers, and a claim would make it $0, so nothing is confirmed yet (#159, agreed 2026-12-31).
SHEET = {  # so the Foxes drop by $1,000,000 from the sheet in real_moves.py
    "dead_money": 4_449_421,
    "team_salary": 208_015_000,
    "apron_salary": 208_015_000,
    "room": {"cap": -43_054_000, "tax": -7_587_000, "first_apron": 1_000_000, "second_apron": 13_671_000},
}
REPORT = {
    "changed": [
        ("The Foxes waived Basil Birdsong", [(3_000_000, 2_000_000, "being checked", "news story")]),
        ("The Foxes waived Dov Underbough", [(2_449_421, 2_449_421, "being checked", "BALLDONTLIE")]),
    ],
    "needs_owner": [
        "Signing 6, 2026-12-30: Harbor City Miners signed a free agent. The job doesn't handle this kind of deal yet"
    ],
    "ahead_of_the_log": ["Capsheets shows dead money for Magnus Oakenfold on the Miners"],
    "failed": [],
}
# With no claim in the log two days after his waivers end, Birdsong's amount is confirmed. Underbough's isn't: he has
# cleared too, but there is still one source.
CLEARED_DAY = "2027-01-04"
CLEARED = {
    "salaries.csv": [
        "LKF,2026-27,9042,waived,2000000,0,0,,yes,,",
        "LKF,2026-27,9046,waived,2449421,0,0,,yes,BALLDONTLIE,",
    ]
}

TRADE_DAY = "2026-12-31"
TO_CHECK = (
    "Trade 8, 2026-12-31: The Gulls sent the Goats the Gulls' 2028 second-round pick. Check the terms, and if anything "
    "else moved. If it was a swap, a pick of the Goats' can change too, and it isn't marked. Once the terms are known, "
    "once_owned in picks.csv needs the teams that owned the pick outright and put them on it (rule P5)"
)
ASK_CASH = (
    "Trade 8, 2026-12-31: If any cash moved, and how much. The log never shows it, and each payment needs a row in "
    "cash.csv (rule L11), with the team that sent it locked under the second apron in hard_caps.csv (rule M4)"
)
ASK_RIGHTS = (
    "Trade 8, 2026-12-31: If the draft rights to anyone moved. The log never shows those either. His row in "
    "draft_rights.csv needs the new team, the day in since, and the team that sent them at the end of traded_away_by "
    "(rules P5 and L13). A first-round pick's hold in holds.csv moves too (rule M6)"
)
# The Goats traded Whitlock's $13,000,000 for Fairweather's $12,000,000. Their payroll was $221,686,001 less the
# $2,837,738 player they traded in the records, so $218,848,263, and it drops by $1,000,000. They get an exception of
# that size. The Gulls took back more than they sent, so rule T1 locks them. The pick has no sure owner until someone
# reads the terms.
TRADED = {
    "salaries.csv": ["HCG,2026-27,9053,active,13000000,", "RDG,2026-27,9006,active,12000000,"],
    "exceptions.csv": ["RDG,2026-27,trade,available,1000000,2027-12-31,none,Made by trading Abner Whitlock to HCG,,"],
    "hard_caps.csv": ["HCG,2026-27,first apron,T1,Used the bigger matching rule to get Abner Whitlock,2026-12-31,"],
    "picks.csv": ["HCG,2028,2,,HCG RDG,"],
}
GOATS = 217_848_263

SIGNING_DAY = "2027-01-07"
# From December 31 there are 102 of 174 days left, and from January 4 there are 98. The minimums are $1,357,763,
# $2,185,116 and $2,449,421 for 0, 1 and 2 years in the league. On a deal of one season the league pays what is over two
# years' minimum. A free agent with under two years counts for the tax as if he had two (rule M8), so Applegate and
# Birdsong each have a top-up. Anything that only our scale gives is still being checked.
SIGNED = {
    "salaries.csv": [
        "RDG,2026-27,9105,waived,140771,0,0,,yes,minimum,",  # 10 days of $2,449,421, over since January 7
        "PNH,2026-27,9100,two-way,,0,0,,,,",
        "RDG,2026-27,9102,active,1280930,0,154937,,not reported,,",  # 102 days of $2,185,116, and of the $264,305 gap
        "HCG,2026-27,9005,active,15000000,0,0,,yes,,",  # an extension leaves this season alone
        "HCG,2027-28,9005,active,15000000,,,,not reported,our estimate,new deal,",  # with 8% raises, $48,600,000 in all
        "HCG,2028-29,9005,active,16200000,,,,not reported,our estimate,new deal,",
        "HCG,2029-30,9005,active,17400000,,,,not reported,our estimate,new deal,",
        "HCM,2026-27,9104,active,1379559,0,0,,not reported,minimum,new deal,",  # not printed. 98 days of $2,449,421
        "PNH,2026-27,9103,active,1379559,0,0,,not reported,,",
        "HCG,2026-27,9017,active,1230698,0,148861,,not reported,minimum,new deal,",  # 98 days of $2,185,116 and the gap
        "HCM,2026-27,9073,active,2449421,0,0,,yes,,",  # the claim. His old team has no row for him any more
    ],
    "trade_facts.csv": [
        "9005,no,0,0,no,2027-06-30,T12,",  # raises over 5%, so six months from December 31
        "9100,no,0,0,no,2027-01-30,T11,",
        "9102,yes,0,0,no,2027-03-31,T11,",
        "9073,yes,0,0,no,2027-02-06,T16,2027-03-06,",
    ],
    "exceptions.csv": [
        "HCM,2026-27,taxpayer mid-level,available,6064000,2027-04-11,,,What the Miners used to sign Fergus Quimby on "
        "2027-01-04 is still being checked,",
        # The Herons are $5,249,421 under the cap, more than these two add up to, so they go (rule M7).
        "PNH,2026-27,full mid-level,not available,,,,Lost to cap room,,",
        "PNH,2026-27,bi-annual,not available,,,,Lost to cap room,,",
    ],
    "hard_caps.csv": ["PNH,2026-27,first apron,S13,Signed Roderick Hartsock after he was waived this season"],
}
SIGNING_REPORT = {
    "to_check": [
        # Nobody in the made-up league has said how long these two have been in it (#137)
        "Signing 12, 2026-12-31: How long Nolan Ashgrove has been in the league. Without that, nobody "
        "can sign him in our answers once he is let go (rule S8)",
        "Signing 14, 2026-12-31: If Cormac Thistlewood's extension has a trade bonus. Put it in trade_bonus in "
        "trade_facts.csv right away, with its limit in dollars if it has one. He gets it in the first trade from today "
        "on, even before the extension starts. If he signed it as part of a trade, it's the next trade (rule T9)",
        "ConvertedSigning 17, 2027-01-04: What Ignatius Birdsong adds for the tax. It's 0 if the Gulls held his draft "
        "rights when he first signed",
        "Signing 15, 2027-01-04: What the Miners used to sign Fergus Quimby. It could be the taxpayer mid-level, so "
        "the team could be locked under an apron",
        "AwardOnWaivers 19, 2027-01-06: How long Montague Saltmarsh has been in the league. Without that, nobody "
        "can sign him in our answers once he is let go (rule S8)",
        # So he could be new, and his deal is for one season, as that offer is (rule L14)
        "AwardOnWaivers 19, 2027-01-06: If Montague Saltmarsh is a second-round pick who signed the one-season offer a "
        "team had to make him this season. Until required_offers.csv says so, or says none, a two-way deal with him is "
        "only likely legal (rule L14)",
    ],
    "needs_owner": [],
    "failed": [],
}
# The Goats had $218,848,263, and add $140,771 and $1,280,930. The top-up only counts for the tax. The Herons had
# $159,711,579, add $1,379,559 and lose Saltmarsh's $2,449,421. Their two-way player adds nothing.
SIGNING_SHEETS = {
    "Goats": {"team_salary": 220_269_964, "tax_salary": 220_424_901},
    "Herons": {"team_salary": 158_641_717, "tax_salary": 158_641_717},
}

GUARANTEE_DAY = "2027-01-10"
# The log missed Dovetail's deal, and the Foxes announced it. From January 8 there are 94 of 174 days left, and he
# counts that part of $2,449,421. Nobody has said if the other four's deals were guaranteed, and on January 10 they all
# are (rule S17). A site also has Oldcastle on the Gulls for the second day. Nobody announced that, so we don't.
GUARANTEED = {
    "salaries.csv": [
        "LKF,2026-27,9101,active,1323250,0,0,,yes,minimum,",
        "HCG,2026-27,9017,active,1230698,0,148861,,yes,minimum,",
        "HCM,2026-27,9104,active,1379559,0,0,,yes,minimum,",
        "RDG,2026-27,9102,active,1280930,0,154937,,yes,,",
        "PNH,2026-27,9103,active,1379559,0,0,,yes,,",
    ]
}
GUARANTEE_REPORT = {
    "changed": [
        "The Foxes signed Crispin Dovetail for the rest of the season",
        "Ignatius Birdsong's pay for 2026-27 is now guaranteed",
        "Fergus Quimby's pay for 2026-27 is now guaranteed",
        "Corwin Applegate's pay for 2026-27 is now guaranteed",
        "Roderick Hartsock's pay for 2026-27 is now guaranteed",
    ],
    "rosters": ["BALLDONTLIE has Hamish Oldcastle on the Gulls, and we have him on no team"],
    "to_check": [],
    "needs_owner": [],
    "failed": [],
}


def made_up_signings() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    evidence = daily.read_day(ROOT / "made-up-days" / f"{SIGNING_DAY}.json")
    done = daily.run(SIGNING_DAY, evidence, start, records.read(ROOT / "made-up-records"))
    if done.files is None:
        return done.report["failed"]
    found = [
        f"report {part}: expected {expected}, got {done.report[part]}"
        for part, expected in SIGNING_REPORT.items()
        if done.report[part] != expected
    ]
    found += _missing(SIGNED, done.files)
    if any(line.startswith("PNH,2026-27,9073,") for line in done.files["salaries.csv"].splitlines()):
        found.append("the Herons still have a row for the player who was claimed from them")
    for team, expected in SIGNING_SHEETS.items():
        sheet = _sheet(team, done.files)
        found += [
            f"{team} {part}: expected {expected[part]}, got {sheet[part]}"
            for part in expected
            if sheet[part] != expected[part]
        ]
    second = daily.run(SIGNING_DAY, evidence, start, done.records)
    if (second.files, second.records) != (done.files, done.records):
        found.append("the signings' day twice changed something the second time")
    return found


def made_up_january_10() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    signings, evidence = (daily.read_day(ROOT / "made-up-days" / f"{day}.json") for day in (SIGNING_DAY, GUARANTEE_DAY))
    before = daily.run(SIGNING_DAY, signings, start, records.read(ROOT / "made-up-records"))
    done = daily.run(GUARANTEE_DAY, evidence, start, before.records)
    if done.files is None:
        return done.report["failed"]
    got = {part: done.report[part] for part in GUARANTEE_REPORT} | {
        "changed": [one["what"] for one in done.report["changed"]]
    }
    found = [
        f"report {part}: expected {expected}, got {got[part]}"
        for part, expected in GUARANTEE_REPORT.items()
        if got[part] != expected
    ]
    found += _missing(GUARANTEED, done.files)
    second = daily.run(GUARANTEE_DAY, evidence, start, done.records)
    if (second.files, second.records) != (done.files, done.records):
        found.append("January 10 twice changed something the second time")
    return found


def _missing(expected: dict[str, list[str]], files: dict[str, str]) -> list[str]:
    return [
        f"{name} has no row {row}"
        for name, rows in expected.items()
        for row in rows
        if not any(line.startswith(row) for line in files[name].splitlines())
    ]


def made_up_trade() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    evidence = daily.read_day(ROOT / "made-up-days" / f"{TRADE_DAY}.json")
    done = daily.run(TRADE_DAY, evidence, start, records.read(ROOT / "made-up-records"))
    if done.report["failed"] or done.report["needs_owner"] or done.files is None:
        return done.report["failed"] + done.report["needs_owner"]
    found = _missing(TRADED, done.files)
    if done.report["to_check"] != [TO_CHECK, ASK_CASH, ASK_RIGHTS]:
        found.append(f"to_check: expected {[TO_CHECK, ASK_CASH, ASK_RIGHTS]}, got {done.report['to_check']}")
    if (salary := _sheet("Goats", done.files)["team_salary"]) != GOATS:
        found.append(f"Goats team_salary: expected {GOATS}, got {salary}")
    second = daily.run(TRADE_DAY, evidence, start, done.records)
    if (second.files, second.records) != (done.files, done.records):
        found.append("the trade's day twice changed something the second time")
    return found


def _sheet(team: str, files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            (Path(folder) / name).write_text(text, encoding="utf-8")
        return cap_sheet(team, Path(folder))


def made_up_day() -> list[str]:
    start = {path.name: path.read_text(encoding="utf-8") for path in MADE_UP_LEAGUE.iterdir()}
    evidence = daily.read_day(ROOT / "made-up-days" / f"{DAY}.json")
    first = daily.run(DAY, evidence, start, records.read(ROOT / "made-up-records"))
    if first.files is None:
        return first.report["failed"]
    found = []
    got = {part: first.report[part] for part in REPORT}
    got["changed"] = [
        (one["what"], [(pay["was"], pay["now"], pay["state"], pay["source"]) for pay in one["pay"]])
        for one in got["changed"]
    ]
    found += [
        f"report {part}: expected {REPORT[part]}, got {got[part]}" for part in REPORT if got[part] != REPORT[part]
    ]
    sheet = _sheet("Foxes", first.files)
    found += [
        f"Foxes {part}: expected {SHEET[part]}, got {sheet[part]}" for part in SHEET if sheet[part] != SHEET[part]
    ]
    second = daily.run(DAY, evidence, start, first.records)
    if (second.files, second.records) != (first.files, first.records) or second.report["changed"]:
        found.append("the same day twice changed something the second time")
    waiting = [row for row in first.files["salaries.csv"].splitlines() if "unless he was claimed" in row]
    if len(waiting) != 2:
        found.append(f"two amounts wait for a player to clear waivers, and {len(waiting)} say so")
    again = [id_ for one in first.report["open"] for id_ in one["log"]]
    later = daily.run(CLEARED_DAY, evidence | {"again": again}, start, first.records)
    return found + (_missing(CLEARED, later.files) if later.files else later.report["failed"])


def real_days(folder: Path) -> list[str]:
    command = [sys.executable, "-B", str(folder / "replay.py")]
    done = subprocess.run(command, capture_output=True, text=True, env=os.environ | {"NBA_CAP_CODE": str(ROOT)})
    return [(done.stdout + done.stderr).strip()] if done.returncode else []


if __name__ == "__main__":
    if found := made_up_day() + made_up_trade() + made_up_signings() + made_up_january_10():
        sys.exit("\n".join(found))
    print("The made-up days give the answers worked out by hand")
    if found := real_days(folder_or_stop("real saved days")):
        sys.exit("\n".join(found))
    print("Every real saved day gives what the hand-written records say")
