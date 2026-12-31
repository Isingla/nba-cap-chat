"""Run the real command line and compare it with answers worked out by hand.

So far that is cap sheets, trades, signings, waivers and several moves in a row for the made-up league. What it can't
check yet is printed, so a pass
never looks like more than it is. Take a line out of NOT_YET only when the check for it is in here. Real teams are in
real_teams.py.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from files import ROOT

MADE_UP_LEAGUE = ROOT / "made-up-league"

# Worked out by hand from made-up-league/ and the lines in rule M1. None is a total that has to stay unknown.
CAP_SHEETS = {
    "Harbor City Gulls": {
        "team_salary": 198_000_000,
        "apron_salary": 201_091_658,
        "room": {"cap": -33_039_000, "tax": 1_336_342, "first_apron": 7_923_342, "second_apron": 20_594_342},
        "locked_under": "first_apron",
        "cap_room": 0,
        "tax_bill": 0,
        "picks_owned": 3,
    },
    "Harbor City Miners": {
        "team_salary": None,
        "apron_salary": None,
        "room": {"cap": None, "tax": None, "first_apron": None, "second_apron": None},
        "locked_under": "second_apron",
    },
    "Lakeport Foxes": {
        "team_salary": 209_015_000,
        "apron_salary": 209_015_000,
        "room": {"cap": -44_054_000, "tax": -8_587_000, "first_apron": 0, "second_apron": 12_671_000},
        "locked_under": "first_apron",
        "cap_room": 0,
        "tax_bill": 9_217_750,
    },
    "Ridgemont Goats": {
        "team_salary": 221_686_001,
        "apron_salary": 221_686_001,
        "room": {"cap": -56_725_001, "tax": -21_258_001, "first_apron": -12_671_001, "second_apron": -1},
        "locked_under": None,
        "cap_room": 0,
        "tax_bill": 91_947_507,
        "exceptions_left": [2_000_000, 6_064_000],
        "picks_owned": 5,
    },
    "Pinewood Herons": {
        "team_salary": 160_961_000,
        "room": {"cap": 4_000_000, "tax": 39_467_000, "first_apron": 48_054_000, "second_apron": 60_725_000},
        "cap_room": 0,  # its exceptions add up to $1 more than the $4,000,000 it is under the cap
        "exceptions_left": [1_000_001, 3_000_000],
        "tax_bill": 0,
    },
}
NOT_YET = [
    "real trades and signings the NBA approved this season (#33)",
]


# Made-up trades worked out by hand from the same files and the CBA: the verdict, then for each team with a problem what
# is broken and how much less it would have to take back.
TRADES = [
    (("Gulls", "Fairweather", "Goats", "Abner Whitlock"), "legal", {}),
    (("Gulls", "Thistlewood", "Foxes", "Vanterpool"), "legal", {}),
    # $15,000,000 for $17,000,000 the other way would put the Foxes over the line they are on and locked under
    (("Foxes", "Dov Underbough", "Gulls", "Kettleburn"), "not legal", {"LKF": (["T2", "T1", "M4"], 44_553)}),
    # Two players for a bigger one, by a team over the second apron
    (
        ("Goats", "Tobias Larkspur, Abner Whitlock", "Herons", "Greywater"),
        "not legal",
        {"RDG": (["T2", "T4", "T1", "T3", "T5"], 3_000_001)},
    ),
]

# How the salaries match, worked out by hand: the rules, the new lock, and what each player leaves as a trade exception.
WAYS = [
    # $13,000,000 for $9,000,000 leaves $4,000,000. The Herons have $4,000,000 of room and $9,000,000 leaving
    (
        ("Goats", "Abner Whitlock", "Herons", "Fennimore"),
        {"RDG": (["T2"], None, [4_000_000]), "PNH": (["T6"], None, [])},
    ),
    (
        ("Gulls", "Cormac Thistlewood, Quillfeather", "Goats", "Abner Whitlock"),
        # The Gulls already have the bigger rule's lock, so they use it on the smaller player and keep all $15,000,000
        {"HCG": (["T1"], None, [15_000_000])},
    ),
    # $4,000,000 goes into the $6,500,000 trade exception. The Goats get nobody back, so they keep it all
    (("Gulls", "nothing", "Goats", "Osgood Thistlewood"), {"HCG": (["T3"], None, []), "RDG": ([], None, [4_000_000])}),
]

# Who can be traded and when, worked out by hand from the CBA, Article VII 6(j)(4) and 8, and the by-laws, 4.01: the
# verdict, the rules broken, who has to agree or first waive a
# player, and the first day it could happen.
DATES = [
    # Nightingale waits until January 15. Pennyfeather waits until March 1, when nobody can trade, and his deal ends
    (("Gulls", "Edmund Nightingale", "Foxes", "Ulric Pennyfeather"), "not legal", {"T11", "T17"}, [], None),
    (("Gulls", "Edmund Nightingale", "Herons", "Winterbourne"), "not legal", {"T11"}, [], "2027-01-15"),
    (
        ("Gulls", "Edmund Nightingale", "Herons", "Winterbourne", "--on", "2027-01-14"),
        "not legal",
        {"T11"},
        [],
        "2027-01-15",
    ),
    (("Gulls", "Edmund Nightingale", "Herons", "Winterbourne", "--on", "2027-01-15"), "legal", set(), [], None),
    # $26,000,000 and $13,000,000 for $35,000,000. The Goats have to combine, and Applewhite can't be until February 3
    (("Goats", "9051, 9053", "Herons", "9064"), "not legal", {"T2", "T4", "T1", "T3", "T5"}, [], "2027-02-03"),
    (("Goats", "9051, 9053", "Herons", "9064", "--on", "2027-02-03"), "legal", set(), [], None),
    # The Gulls would have 16 players. The league won't hold the trade call until they have room (by-laws 4.05(e))
    (("Gulls", "Quillfeather", "Goats", "Abner Whitlock, Jasper Copperfield"), "legal", set(), ["HCG"], None),
    # The Foxes would have 16, and the money breaks two rules too, so a waiver wouldn't save it
    (("Foxes", "Vanterpool", "Gulls", "9004, 9010, 9012"), "not legal", {"T2", "T1", "M4"}, ["LKF"], None),
    # Eventide can block a trade
    (("Foxes", "Nestor Eventide", "Herons", "Ashgrove"), "legal", set(), ["9040"], None),
    # The Gulls made Oakenfold the offer that the Miners matched
    (("Miners", "Magnus Oakenfold", "Gulls", "9010"), "not legal", {"T14"}, [], None),
    # The day of the deadline and the day after. Both deals end this season
    (("Gulls", "9006", "Goats", "9053", "--on", "2027-02-11"), "legal", set(), [], None),
    (("Gulls", "9006", "Goats", "9053", "--on", "2027-02-12"), "not legal", {"T10"}, [], None),
]

# Bonuses, worked out by hand from the CBA, Article XXIV 2(a), II 7(f) and VII 3: changes to the league, the trade, the
# verdict, what each team counts for the players it sends and gets, and how much of a trade bonus has to be given up.
BONUS_ROW = "9052,2026-27,1000000,{},yes,round 1,yes,His team makes the playoffs,made up\n9002,2026-27,1500000"
MISSED = ("team_results.csv", "RDG,2025-26,47,round 1", "RDG,2025-26,30,missed")
SEVENTEEN = ("salaries.csv", "9053,active,13000000", "9053,active,17400000")
TEN_PERCENT = ("trade_facts.csv", "9053,no,0,0,", "9053,no,0,10,")
BONUSES = [
    # The example of an illegal trade in rule M9: $20,000,000 and a $1,000,000 playoff bonus for $20,500,000
    (
        [
            MISSED,
            ("salaries.csv", "9052,active,19000000,0", "9052,active,20000000,1000000"),
            ("salaries.csv", "9004,active,20000000", "9004,active,20500000"),
            ("bonuses.csv", "9002,2026-27,1500000", BONUS_ROW.format("no")),
        ],
        ("Goats", "9052", "Gulls", "9004"),
        ("not legal", {"RDG": (20_000_000, 20_500_000), "HCG": (20_500_000, 21_000_000)}, []),
    ),
    # 10% of the 107/174 of $17,400,000 he still has to earn is $1,070,000, and only the Gulls count it
    (
        [SEVENTEEN, TEN_PERCENT],
        ("Gulls", "Fairweather", "Goats", "9053"),
        ("legal", {"RDG": (17_400_000, 12_000_000), "HCG": (12_000_000, 18_470_000)}, []),
    ),
    # The Gulls can take $19,923,342. $20,000,000 is too much with or without the $1,229,885 bonus
    (
        [("salaries.csv", "9053,active,13000000", "9053,active,20000000"), TEN_PERCENT],
        ("Gulls", "Fairweather", "Goats", "9053"),
        ("not legal", {"RDG": (20_000_000, 12_000_000), "HCG": (12_000_000, 20_000_000)}, []),
    ),
    # At $19,000,000 the bonus is $1,168,391 and $923,342 of it fits
    (
        [("salaries.csv", "9053,active,13000000", "9053,active,19000000"), TEN_PERCENT],
        ("Gulls", "Fairweather", "Goats", "9053"),
        ("legal", {"RDG": (19_000_000, 12_000_000), "HCG": (12_000_000, 19_923_342)}, [245_049]),
    ),
]


# Picks and cash, worked out by hand from the by-laws, 7.03, the CBA, Article VII 2(e), 2(f) and 8(a), and the league's
# note on the new lottery: the trade, the verdict, and the rules broken. The first six break one pick rule each.
PICKS = [
    # The Gulls sent the Goats their 2027 first. The one of two they get in 2028 is all they have in those drafts
    (("Gulls", "9006, 2028 first", "Goats", "9053"), "not legal", {"P1"}),
    (("Gulls", "9006, 2034 second", "Goats", "9053"), "not legal", {"P2"}),
    (("Goats", "9053, 2028 first", "Gulls", "9006"), "not legal", {"P3"}),
    (("Goats", "9053, HCG 2027 first lottery protected", "Gulls", "9006"), "not legal", {"P4"}),
    (("Gulls", "9006, own 2027 first", "Goats", "9053"), "not legal", {"P5"}),
    (("Goats", "HCG 2027 first", "Gulls", "$5,000,000", "--on", "2027-01-20"), "not legal", {"P6"}),
    # The league bans top-12 to top-15 and says nothing about ranges, and nothing leans either way
    (("Goats", "9053, HCG 2027 first protected 5-14", "Gulls", "9006"), "can't tell", set()),
    # The Goats have two firsts in 2027
    (("Goats", "9053, HCG 2027 first", "Gulls", "9006, 2028 second"), "legal", set()),
    # The Goats are $1 over the second apron. Without cash it's fine
    (("Goats", "2028 second, $1,000,000", "Gulls", "2027 second"), "not legal", {"M4"}),
    (("Goats", "2028 second", "Gulls", "2027 second"), "legal", set()),
    # $110,000 is the least a team can send on its own
    (("Gulls", "2028 second", "Herons", "$1,000,000"), "legal", set()),
    (("Gulls", "2028 second", "Herons", "$109,999"), "not legal", {"X12"}),
    # The Foxes have sent $7,495,000 of $8,495,000 since July 1. The $2,000,000 they sent in June doesn't count
    (("Foxes", "$1,000,000", "Gulls", "2028 second"), "legal", set()),
    (("Foxes", "$1,000,001", "Gulls", "2028 second"), "not legal", {"L11"}),
    # The Foxes got $3,000,000 by one source, so they can get $5,495,000 more
    (("Gulls", "$4,994,999", "Foxes", "2028 second"), "legal", set()),
    (("Gulls", "$4,995,000", "Foxes", "2028 second"), "likely legal", set()),
    (("Gulls", "$5,995,000", "Foxes", "2028 second"), "likely not legal", set()),
    (("Gulls", "$5,995,001", "Foxes", "2028 second"), "not legal", {"L11"}),
    # A pick that turns into another. The Goats have two firsts in 2027, and their own 2028 first is frozen
    (
        ("Goats", "9053, HCG 2027 first top-4 protected, then 2028 second", "Gulls", "9006"),
        "legal",
        set(),
    ),
    (("Goats", "9053, HCG 2027 first top-4 protected, then 2028 first", "Gulls", "9006"), "not legal", {"P3"}),
    (("Foxes", "2027 first top-4 protected, then 2034 first", "Gulls", "2028 second"), "not legal", {"P2"}),
    # Two reports disagree on who gets the Herons' first
    (("Miners", "PNH 2028 first", "Herons", "2028 second"), "can't tell", set()),
]


# The July freeze (rule L17), by hand from the CBA, Article I (mm), and by-laws 4.01(a)(ii). The made-up league is from
# December, so its rosters and hard caps are moved to July 1.
SUMMER = [("league.json", "2026-12-26", "2026-07-01")] + [
    ("hard_caps.csv", day, "2026-07-01") for day in ("2026-12-15", "2026-07-06", "2026-07-10", "2026-07-08")
]
SUMMER += [("cash.csv", "2026-08-15", "2026-06-01"), ("cash.csv", "2026-09-10", "2026-06-02")]
FREEZE = [
    ("2026-07-01", ("Gulls", "Fairweather", "Goats", "Abner Whitlock"), "not legal"),
    ("2026-07-05", ("Gulls", "2028 second", "Goats", "2028 second"), "not legal"),
    ("2026-07-06", ("Gulls", "Fairweather", "Goats", "Abner Whitlock"), "legal"),
    ("2026-07-07", ("Gulls", "Fairweather", "Goats", "Abner Whitlock"), "legal"),
]


# Three or more teams, worked out by hand from the CBA, Article VII 6(j), and cbaguide's list of what counts as a touch:
# the verdict, and the rules each team breaks or likely breaks.
SPOKES = ("Gulls", "9006 to Goats", "Goats", "9053 to Gulls, 9055 to Herons", "Herons", "9070 to Goats")
GETS_ONLY = ("Gulls", "9006 to Goats, 9012 to Herons", "Goats", "9053 to Gulls, 9055 to Herons", "Herons")
THREE_TEAMS = [
    # $12,000,000, $13,000,000 and $12,000,000 go around in a circle
    (("Gulls", "9006 to Goats", "Goats", "9053 to Herons", "Herons", "9067 to Gulls"), "legal", {}),
    # The Goats can't take $15,000,000 for $13,000,000
    (
        ("Gulls", "9005 to Goats", "Goats", "9053 to Herons", "Herons", "9067 to Gulls"),
        "not legal",
        {"RDG": {"T2", "T1", "T3", "T5"}},
    ),
    # Nothing moves between the Gulls and the Herons, or not enough
    (SPOKES, "not legal", {"HCG": {"T19"}, "PNH": {"T19"}}),
    ((SPOKES[0], "9006 to Goats, $1,099,999 to Herons", *SPOKES[2:]), "not legal", {"HCG": {"T19"}, "PNH": {"T19"}}),
    ((SPOKES[0], "9006 to Goats, 2028 second to Herons", *SPOKES[2:]), "legal", {}),
    (
        (SPOKES[0], "9006 to Goats, 2028 second swap to Herons", *SPOKES[2:]),
        "likely not legal",
        {"HCG": {"T19"}, "PNH": {"T19"}},
    ),
    # Our own call: guides want a pick that really arrives, though not all of them (rule T19 in rules/rules.json)
    (
        (SPOKES[0], "9006 to Goats, 2028 second top-40 protected to Herons", *SPOKES[2:]),
        "we say not legal",
        {"HCG": {"T19"}, "PNH": {"T19"}},
    ),
    # The Herons get a player from each of the others. Cap guides say they have to send something too
    ((*GETS_ONLY, "nothing"), "likely not legal", {"PNH": {"T19"}}),
    ((*GETS_ONLY, "$54,999 to Gulls, $55,000 to Goats"), "likely not legal", {"PNH": {"T19"}}),
    ((*GETS_ONLY, "$55,000 to Gulls, $55,000 to Goats"), "legal", {}),
    ((*GETS_ONLY, "2027 second top-55 protected to Goats"), "legal", {}),
]


# Free agents, worked out by hand from the CBA, Article VII 2(e), 3(f), 5(c) and 6: the verdict, the rule of the way it
# works or None, what he counts, the rules on dates it breaks, and the new lock.
SIGNINGS = [
    # 107 of 174 days of $2,449,421. The Goats are over the second apron, where only this is left
    (("Goats", "Dovetail", "minimum", "1"), "legal", "S8", 1_506_253, set(), None),
    # The Gulls' bi-annual exception, a dollar more than it, and a season more than it allows
    (("Gulls", "Dovetail", "$5,477,000", "2"), "legal", "S7", 5_477_000, set(), None),
    (("Gulls", "Dovetail", "$5,477,001", "2"), "not legal", None, 5_477_001, set(), None),
    (("Gulls", "Dovetail", "$5,477,000", "3"), "not legal", None, 5_477_000, set(), None),
    # The Herons are $4,000,000 under the cap
    (("Herons", "Dovetail", "$4,000,000", "4"), "legal", "S1", 4_000_000, set(), None),
    (("Herons", "Dovetail", "$4,000,001", "4"), "not legal", None, 4_000_001, set(), None),
    # Waived from a $20,000,000 deal in December. A team over the first apron can't have him, and signing him is a lock
    (("Goats", "Hartsock", "minimum", "1"), "not legal", None, 1_506_253, set(), None),
    (("Herons", "Hartsock", "minimum", "1"), "legal", "S8", 1_506_253, set(), "first_apron"),
    # Still on waivers for a day, and the day after the season
    (("Goats", "Quimby", "minimum", "1", "--on", "2026-12-27"), "not legal", "S8", 1_492_176, {"S16"}, None),
    (("Gulls", "Dovetail", "minimum", "1", "--on", "2027-04-12"), "not legal", "S8", None, {"S15"}, None),
    # On a two-way deal with the Goats: only they can sign him, and for the minimum that is two seasons at most
    (("Goats", "9062", "minimum", "1"), "legal", "S8", 1_506_253, set(), None),
    (("Goats", "9062", "minimum", "3"), "not legal", None, 1_506_253, set(), None),
    (("Herons", "9062", "minimum", "1"), "not legal", None, None, set(), None),
    # Nobody knows how long Pemberley has been in the league, so nobody knows his minimum
    (("Goats", "Pemberley", "minimum", "1"), "can't tell", None, None, set(), None),
    # But nobody can be paid more than $57,736,350, and the Herons only have $4,000,000
    (("Herons", "Pemberley", "$60,000,000", "2"), "not legal", None, 60_000_000, set(), None),
]

# The most a team can offer, by hand from the same articles: the verdict, the salary, the seasons, the rule that pays,
# the new lock, and the most without that lock.
MOST = [
    (("Gulls", "Dovetail"), "legal", 5_477_000, 2, "S7", None, None),
    (("Gulls", "Dovetail", "most", "3"), "not legal", None, None, None, None, None),
    (("Herons", "Dovetail"), "legal", 4_000_000, 4, "S1", None, None),
    # Let go from a big deal, so every offer is a lock
    (("Herons", "Hartsock"), "legal", 4_000_000, 4, "S1", "first_apron", None),
    # 107 of 174 days of $3,506,659. The Goats are over the second apron, and the Foxes on the line that locks them
    (("Goats", "Dovetail"), "legal", 2_156_394, 2, "S8", None, None),
    (("Foxes", "Dovetail"), "not legal", None, None, None, None, None),
    (("Miners", "Dovetail"), "can't tell", None, None, None, None, None),
]

# A team's own free agent, and offer sheets, worked out by hand from the CBA, Articles II 7, VII 5 and 6, and XI 5. Who
# holds Dovetail and how, his qualifying offer, the signing, the verdict, the rule that pays and if the old team can.
OWN = [
    # Full rights: 30% of the cap and 8% raises for five seasons. A dollar more needs awards we have no list of
    ("RDG", "full bird", 0, ("Goats", "Dovetail", "$49,488,300", "5", "--raise", "8"), "legal", "S3", None),
    ("RDG", "full bird", 0, ("Goats", "Dovetail", "$49,488,301", "5"), "can't tell", "S3", None),
    # Early rights: 175% of $9,000,000, and never for one season plus an option
    ("RDG", "early bird", 0, ("Goats", "Dovetail", "$15,750,000", "4", "--raise", "8"), "legal", "S3", None),
    ("RDG", "early bird", 0, ("Goats", "Dovetail", "$15,750,001", "4"), "not legal", None, None),
    ("RDG", "early bird", 0, ("Goats", "Dovetail", "$15,750,000", "2", "--option"), "not legal", None, None),
    # Non-Bird rights: 120%, whole on February 11 and 140/174 of it on February 12
    ("RDG", "non-bird", 0, ("Goats", "Dovetail", "$10,800,000", "4", "--on", "2027-02-11"), "legal", "S3", None),
    ("RDG", "non-bird", 0, ("Goats", "Dovetail", "$8,689,655", "4", "--on", "2027-02-12"), "legal", "S3", None),
    ("RDG", "non-bird", 0, ("Goats", "Dovetail", "$8,689,656", "4", "--on", "2027-02-12"), "not legal", None, None),
    # The Gulls can match an offer sheet, which needs two seasons without an option and ends on March 1
    ("HCG", "non-bird", 9_500_000, ("Herons", "Dovetail", "$4,000,000", "2"), "legal", "S1", "yes"),
    ("HCG", "non-bird", 9_500_000, ("Herons", "Dovetail", "$4,000,000", "2", "--option"), "not legal", "S1", None),
    (
        "HCG",
        "non-bird",
        9_500_000,
        ("Herons", "Dovetail", "$3,000,000", "2", "--on", "2027-03-02"),
        "not legal",
        "S1",
        None,
    ),
]


# Waivers and claims, worked out by hand from the CBA, Article VII 2(e), 6(j) and 7(d), and by-laws 4.05 and 5.03 to
# 5.05. Quimby makes $4,200,000 and is on waivers until December 28. Edits, what is typed, the verdict, the rule that
# would pay for him and any other rule broken.
CLAIMS = [
    # The Gulls' smallest exception that fits him is $6,500,000, and they have to waive a 16th player
    ([], ("Gulls", "Quimby"), "legal", "T3", set()),
    # $200,000 over the Herons' $4,000,000 of room, which rests on the extra $250,000 of a trade
    ([], ("Herons", "Quimby"), "likely legal", "S1", set()),
    # The Goats are over the second apron with a $2,000,000 trade exception, so nothing pays for him
    ([], ("Goats", "Quimby"), "not legal", None, set()),
    # The team that waived him, and the day after he clears waivers
    ([], ("Foxes", "Quimby"), "not legal", None, {"S16"}),
    ([], ("Gulls", "Quimby", "--on", "2026-12-29"), "not legal", None, {"S16"}),
    # The Gulls sent him to the Foxes in October 2026, on a deal that ends in 2027, so they wait until July 1, 2027
    (
        [("last_trades.csv", "9064,LKF", "9104,HCG,LKF,2026-10-01,2026-12-26,2026-27,made up\n9064,LKF")],
        ("Gulls", "Quimby"),
        "not legal",
        "T3",
        {"L13"},
    ),
]
# Getting back a player the team let go, by the CBA, Article VII 7(d)(5) and 7(d)(6). Dovetail is a free agent and
# Quimby is on waivers. The row in let_go.csv, what is typed and the verdict. Each deal ended on January 15, 2026.
BACK = [
    # Bought out on a deal that ended with last season: one year is later than July 1, 2026
    (
        "HCG,{0},2026-01-15,no,yes,2025-26,",
        ("sign", "Gulls", "Dovetail", "minimum", "1", "--on", "2027-01-14"),
        "not legal",
    ),
    (
        "HCG,{0},2026-01-15,no,yes,2025-26,",
        ("sign", "Gulls", "Dovetail", "minimum", "1", "--on", "2027-01-15"),
        "legal",
    ),
    # Stretched on a deal that runs through this season
    ("HCG,{0},2026-01-15,yes,no,2026-27,", ("sign", "Gulls", "Dovetail", "minimum", "1"), "not legal"),
    ("HCG,{0},2026-01-15,yes,no,2026-27,", ("claim", "Gulls", "Quimby"), "not legal"),
    # Only one source, nobody knows, and another team
    ("HCG,{0},2026-01-15,yes,no,2026-27,a reporter", ("sign", "Gulls", "Dovetail", "minimum", "1"), "likely not legal"),
    ("HCG,{0},2026-01-15,,,2026-27,", ("sign", "Gulls", "Dovetail", "minimum", "1"), "can't tell"),
    ("LKF,{0},2026-01-15,yes,no,2026-27,", ("sign", "Gulls", "Dovetail", "minimum", "1"), "legal"),
]
# What stays as dead money. October 20 to December 28, when he clears waivers, is 70 of the season's 174 days
WAIVERS = [
    ([], ("Goats", "9053"), 13_000_000),
    ([("salaries.csv", "9053,active,13000000,0,0,,yes", "9053,active,13000000,0,0,,no")], ("Goats", "9053"), 5_229_885),
]


# After the regular season, worked out by hand from the CBA, Article VII 2(e) and 6(j), and the by-laws, 4.01(a): what
# the two players are paid this season and next, the Goats' playoffs, the verdict and the rules broken, on May 5, 2027.
AFTER_SEASON = [
    # $12,000,000 both ways, both seasons
    (((12, "12000000", "yes"), (12, "12000000", "yes")), "missed,,,", "legal", set()),
    # The example in rule T20: $20,000,000, but $5,000,000 guaranteed next season, for $10,000,000. The Gulls count
    # all $20,000,000. That is too much for $10,000,000, and $76,658 over the first apron, which they are locked under.
    # The $1,200,000 trade exception two reports disagree on is tried too, on its own and in a split.
    # It is far too small
    (
        ((10, "10000000", "yes"), (20, "25000000", '"partly, $5,000,000"')),
        "missed,,,",
        "not legal",
        {"T1", "T2", "T3", "T5", "M4"},
    ),
    # The example in rule T21: salaries that match, but his team is in the second round
    (((12, "12000000", "yes"), (12, "12000000", "yes")), "still in,,2027-05-05,9053", "not legal", {"T21"}),
    # The Gulls need the bigger rule for $1,000,000 more, so next season's first apron counts too (rule L1). That season
    # they pay $37,800,000, $21,000,000 and $4,000,000 besides Applewhite, and $13,000,000 for the player they get
    (((12, "12000000", "yes"), (13, "13000000", "yes")), "out,2027-05-04,,9053", "legal", set()),
    (((12, "12000000", "yes"), (13, "13000000", "yes")), "out,2027-05-04,,9053", "legal", set(), 133_215_000),
    (
        ((12, "12000000", "yes"), (13, "13000000", "yes")),
        "out,2027-05-04,,9053",
        "not legal",
        {"T1", "T2", "T3", "T5"},
        133_215_001,
    ),
]


def wrong_after_season(league: Path) -> list[str]:
    found = []
    for pay, playoffs, *expected in AFTER_SEASON:
        edits = [("league.json", "2026-12-26", "2027-05-05")]
        applewhite = expected.pop() if len(expected) == 3 else None  # what he is paid next season
        if applewhite:
            edits.append(("salaries.csv", "HCG,2027-28,9001,active,50400000", f"HCG,2027-28,9001,active,{applewhite}"))
        for player, was, (now, later, guaranteed) in zip(("HCG 9006", "RDG 9053"), (12, 13), pay, strict=True):
            team, id_ = player.split()
            row = f"{team},2026-27,{id_},active,{was}000000,0,0,,yes,,,made up\n"
            then = f"{team},2027-28,{id_},active,{later},0,0,,{guaranteed},,,made up\n"
            edits.append(("salaries.csv", row, row.replace(f"{was}000000", f"{now}000000") + then))
        rows = f"source\nHCG,2026-27,missed,,,,made up\nRDG,2026-27,{playoffs},made up"
        edits.append(("postseason.csv", "source", rows))
        with tempfile.TemporaryDirectory() as folder:
            move = run_move(("Gulls", "9006", "Goats", "9053"), changed(league, edits, folder))
        checks = [check for team in move["teams"] for check in team["checks"] if check["result"] == "broken"]
        if (got := [move["verdict"], {way["rule"] for c in checks for way in c.get("tried", [c])}]) != expected:
            found.append(
                f"After the season, {pay} with the Goats {playoffs} and {applewhite}: expected {expected}, got {got}"
            )
    return found


def changed(league: Path, edits: list[tuple[str, str, str]], folder: str) -> Path:
    copy = Path(folder) / "league"
    shutil.copytree(league, copy)
    for name, old, new in edits:
        text = (copy / name).read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise SystemExit(f"{old!r} is in {name} {text.count(old)} times, not once")
        (copy / name).write_text(text.replace(old, new), encoding="utf-8")
    return copy


def wrong_bonuses(league: Path) -> list[str]:
    found = []
    for edits, sides, expected in BONUSES:
        with tempfile.TemporaryDirectory() as folder:
            move = run_move(sides, changed(league, edits, folder))
        counts = {
            t["team"]["id"]: tuple(sum(p["salary"] for p in t[way]) for way in ("sends", "gets")) for t in move["teams"]
        }
        if (got := (move["verdict"], counts, [c["amount"] for c in move["conditions"]])) != expected:
            found.append(f"{' / '.join(sides)}: expected {expected}, got {got}")
    return found


def run_move(sides: tuple[str, ...], league: Path, kind: str = "trade") -> dict:
    command = ["uv", "run", "cap", kind, *sides, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    (move,) = json.loads(done.stdout)["moves"]
    return move


def trade(sides: tuple[str, ...], league: Path) -> tuple[str, dict]:
    move, problems = run_move(sides, league), {}
    for team in move["teams"]:
        broken = [check for check in team["checks"] if check["result"] == "broken"]
        rules = [way["rule"] for check in broken for way in check.get("tried", [check])]
        if broken:
            problems[team["team"]["id"]] = rules, team["fix"] and team["fix"]["take_back_less"]
    return move["verdict"], problems


def wrong_trades(league: Path) -> list[str]:
    found = []
    for sides, verdict, problems in TRADES:
        got = trade(sides, league)
        if got != (verdict, problems):
            found.append(f"{' / '.join(sides)}: expected {verdict} {problems}, got {got}")
    for sides, *expected in DATES:
        move = run_move(sides, league)
        checks = [*move["checks"], *(check for team in move["teams"] for check in team["checks"])]
        rules = {way["rule"] for c in checks if c["result"] == "broken" for way in c.get("tried", [c])}
        agree, first = (
            [c.get("player") or c["team"] for c in move["conditions"]],
            move["first_day"] and move["first_day"]["day"],
        )
        if (got := [move["verdict"], rules, agree, first]) != expected:
            found.append(f"{' / '.join(sides)}: expected {expected}, got {got}")
    for day, sides, verdict in FREEZE:
        with tempfile.TemporaryDirectory() as folder:
            move = run_move((*sides, "--on", day), changed(league, SUMMER, folder))
        broken = [(check["rule"], check["first_day"]) for check in move["checks"]]
        expected = verdict, [("L17", "2026-07-06")] if verdict == "not legal" else []
        if (got := (move["verdict"], broken)) != expected:
            found.append(f"{day}, {' / '.join(sides)}: expected {expected}, got {got}")
    for sides, *expected in PICKS:
        move = run_move(sides, league)
        checks = [check for team in move["teams"] for check in team["checks"]]
        got = [move["verdict"], {check["rule"] for check in checks if check["result"] == "broken"}]
        if got != expected:
            found.append(f"{' / '.join(sides)}: expected {expected}, got {got}")
    for sides, *expected in THREE_TEAMS:
        move = run_move(sides, league)
        broken = {
            team["team"]["id"]: {
                way["rule"] for c in team["checks"] if "broken" in c["result"] for way in c.get("tried", [c])
            }
            for team in move["teams"]
        }
        if (got := [move["verdict"], {team: rules for team, rules in broken.items() if rules}]) != expected:
            found.append(f"{' / '.join(sides)}: expected {expected}, got {got}")
    for sides, by_hand in WAYS:
        teams = {team["team"]["id"]: team for team in run_move(sides, league)["teams"]}
        for id_, expected in by_hand.items():
            match, locks = teams[id_]["checks"][0], teams[id_]["locks"]
            left = sorted(e["amount"] for e in match["new_exceptions"])
            got = (match["way"], locks["line"] if locks and locks["new"] else None, left)
            if (match["result"], got) != ("pass", expected):
                found.append(f"{' / '.join(sides)}, {id_}: expected {expected}, got {match['result']} {got}")
    return found


def wrong_signings(league: Path) -> list[str]:
    found = []
    for typed, *expected in SIGNINGS:
        move = run_move(typed, league, "sign")
        rule, counts = move["way"] and move["way"]["rule"], move["deal"] and move["deal"]["counts"]
        dates = {c["rule"] for c in move["checks"] if c["about"] == "date" and c["result"] == "broken"}
        lock = move["lock"] and move["lock"]["line"]
        if expected[2] is None:  # not worked out by hand
            counts = None
        if (got := [move["verdict"], rule, counts, dates, lock]) != expected:
            found.append(f"{' '.join(typed)}: expected {expected}, got {got}")
    for typed, *expected in MOST:
        move = run_move(typed, league, "sign")
        most, lock = move["most_offer"], move["lock"] and move["lock"]["line"]
        without = most["without_lock"] and most["without_lock"]["deal"]["pays"]
        got = [move["verdict"], most["salary"], most["seasons"], move["way"] and move["way"]["rule"], lock, without]
        if got != expected:
            found.append(f"The most, {' '.join(typed)}: expected {expected}, got {got}")
    for team, rights, offer, typed, *expected in OWN:
        row = ("holds.csv", f"{team},2026-27,,none,,,,,,", f"{team},2026-27,9101,{rights},9000000,8,{offer},,,")
        with tempfile.TemporaryDirectory() as folder:
            move = run_move(typed, changed(league, [row], folder), "sign")
        got = [move["verdict"], move["way"] and move["way"]["rule"]]
        got.append(move["match"]["can"] if move["match"] and move["verdict"] == "legal" else None)
        if got != expected:
            found.append(f"{' '.join(typed)}, {team} with {rights} rights: expected {expected}, got {got}")
    return found


def wrong_waivers(league: Path) -> list[str]:
    found = []
    for edits, typed, *expected in CLAIMS:
        with tempfile.TemporaryDirectory() as folder:
            move = run_move(typed, changed(league, edits, folder), "claim")
        broken = {check["rule"] for check in move["checks"] if check["result"] == "broken"}
        if (got := [move["verdict"], move["way"] and move["way"]["rule"], broken]) != expected:
            found.append(f"Claim, {' '.join(typed)}: expected {expected}, got {got}")
    for row, (what, *typed), verdict in BACK:
        who = {"Dovetail": "9101", "Quimby": "9104"}[typed[1]]
        header = (league / "let_go.csv").read_text(encoding="utf-8").splitlines()[0]
        with tempfile.TemporaryDirectory() as folder:
            edit = ("let_go.csv", header, f"{header}\n{row.format(who)},made up")
            move = run_move(typed, changed(league, [edit], folder), what)
        if move["verdict"] != verdict:
            found.append(f"Getting back, {' '.join([what, *typed])}: expected {verdict}, got {move['verdict']}")
    for edits, typed, stays in WAIVERS:
        with tempfile.TemporaryDirectory() as folder:
            move = run_move(typed, changed(league, edits, folder), "waive")
        if (got := (move["verdict"], move["dead_money"][0]["best"])) != ("legal", stays):
            found.append(f"Waive, {' '.join(typed)}: expected legal and {stays}, got {got}")
    return found


# Several moves in a row, worked out by hand:
# 1. The Goats combine $19,000,000 and $13,000,000 for $25,000,000 and end at $214,686,001, locked under the second
#    apron. The Herons go up by $7,000,000 to $167,961,000 with the bigger matching rule, which locks the first apron.
# 2. Silverthorn's whole $2,449,421 stays on the Gulls' books.
# 3. $4,000,000 for $2,449,421: the Gulls go up by $1,550,579 and the Goats down by as much, to $213,135,422.
# 4. The taxpayer mid-level is $6,064,000. The Goats then have $219,199,422, which is $2,486,578 under the line.
# 5. $3,000,000 more would put them over it. On its own it breaks nothing for the Herons.
IN_A_ROW = [
    ["trade", "Goats", "9052, 9053", "Herons", "9065"],
    ["waive", "Gulls", "9014"],
    ["trade", "Gulls", "9012", "Goats", "9055"],
    ["sign", "Goats", "Dovetail", "6,064,000", "1"],
    ["trade", "Goats", "9054", "Herons", "9067"],
    ["waive", "Goats", "9054"],
]
ENDS = {
    "HCG": (199_550_579, 14, "first_apron"),
    "RDG": (219_199_422, 13, "second_apron"),
    "PNH": (167_961_000, 12, "first_apron"),
}
STARTS = {"HCG": (198_000_000, 15, "first_apron"), "RDG": (221_686_001, 13, None), "PNH": (160_961_000, 11, None)}


def wrong_in_a_row(league: Path) -> list[str]:
    """Each move has to start from where the one before it left the teams, and nothing after a broken one counts."""
    typed = [word for i, move in enumerate(IN_A_ROW) for word in (["then"] * bool(i) + move)]
    command = ["uv", "run", "cap", "scenario", *typed, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    answer, found = json.loads(done.stdout), []

    def teams(part: str) -> dict:
        return {
            sheet["team"]["id"]: (sheet["team_salary"]["amount"], len(sheet["players"]), sheet["hard_cap"]["line"])
            for sheet in answer[part]
        }

    for what, got, expected in (
        ("verdicts", [move["verdict"] for move in answer["moves"]], ["legal"] * 4 + ["not legal"]),
        ("where it stopped", answer["scenario"]["stopped_at"], {"move": 5, "why": "not legal"}),
        ("starts", teams("started_from"), STARTS),
        ("ends", teams("cap_sheets"), ENDS),
    ):
        if got != expected:
            found.append(f"Several moves in a row, {what}: expected {expected}, got {got}")
    return found


def cap_sheet(team: str, league: Path) -> dict:
    """The parts of a cap sheet that a person works out by hand."""
    command = ["uv", "run", "cap", "sheet", team, "--json", "--data", str(league)]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{done.stdout}{done.stderr}")
    (sheet,) = json.loads(done.stdout)["cap_sheets"]
    return {
        "dead_money": sheet["dead_money_total"]["amount"],
        "team_salary": sheet["team_salary"]["amount"],
        "tax_salary": sheet["tax_salary"]["amount"],
        "apron_salary": sheet["apron_salary"]["amount"],
        "room": {line["line"]: line["room"] for line in sheet["lines"]},
        "locked_under": sheet["hard_cap"]["line"],
        "cap_room": sheet["cap_room"]["amount"],
        "tax_bill": sheet["tax_bill"]["amount"],
        "exceptions_left": sorted(e["amount"] for e in sheet["exceptions"]["list"] if e["status"] == "available"),
        "picks_owned": len(sheet["picks"]["owns"]),
    }


def compare(answers: dict[str, dict], league: Path) -> list[str]:
    """What's wrong, one line for each team. Only the parts worked out by hand are compared."""
    wrong = []
    for team, by_hand in answers.items():
        sheet = cap_sheet(team, league)
        got = {part: sheet[part] for part in by_hand}
        if got != by_hand:
            wrong.append(f"{team}: expected {by_hand}, got {got}")
    return wrong


if __name__ == "__main__":
    wrong = compare(CAP_SHEETS, MADE_UP_LEAGUE) + wrong_trades(MADE_UP_LEAGUE) + wrong_bonuses(MADE_UP_LEAGUE)
    wrong += wrong_after_season(MADE_UP_LEAGUE) + wrong_signings(MADE_UP_LEAGUE)
    wrong += wrong_waivers(MADE_UP_LEAGUE) + wrong_in_a_row(MADE_UP_LEAGUE)
    print("\n".join(wrong + [f"NOT CHECKED YET: {part}" for part in NOT_YET]))
    sys.exit(1 if wrong else 0)
