"""Every rule that can stop a move, tried three ways on the made-up league (#33):

- a move that only just works,
- the same move a dollar, a day or one fact further, which comes back "not legal" because of that rule and no other, and
- the first move again without a fact the rule needs, which comes back "can't tell" and never "legal".

NEVER_ALONE says why the other rules can't stop a move by themselves. A rule in neither list fails the last test.
"""

import csv
import io
import json
from pathlib import Path

import pytest

from nba_cap import facts

M = 1_000_000


def put(name, who, **cells):
    """Change cells in the rows that start with these, such as put("salaries.csv", "RDG 2026-27 9053", cap_hit=1)."""
    return ("put", name, str(who).split("," if "," in str(who) else None), cells)


def add(name, **cells):
    return ("add", name, [], {"source": "made up"} | cells)


def drop(name, *who):
    """Take out every row with all of these in it."""
    return ("drop", name, who, {})


def made(folder, edits):
    for how, name, who, cells in edits:
        path = folder / name
        if name == "league.json":
            path.write_text(json.dumps(json.loads(path.read_text()) | cells))
            continue
        header, rows = (lambda r: (r.fieldnames, list(r)))(csv.DictReader(io.StringIO(path.read_text())))
        cells = {column: str(value) for column, value in cells.items()}
        assert set(cells) <= set(header), f"{name} has no {set(cells) - set(header)}"
        if how == "add":
            rows.append(dict.fromkeys(header, "") | cells)
        else:
            mine = [row for row in rows if all(part in row.values() for part in who)]
            assert mine or how == "drop", f"{name} has no row for {who}"
            for row in mine:
                row.update(cells)
            if how == "drop":
                rows = [row for row in rows if row not in mine]
        out = io.StringIO()
        writer = csv.DictWriter(out, header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        path.write_text(out.getvalue())


def pay(player, amount, **more):
    return put("salaries.csv", f"2026-27 {player}", cap_hit=amount, **more)


def about(player, **cells):
    return put("trade_facts.csv", player, **cells)


def hold(team, kind, player=9101, pay=9 * M, years=8, offer=0, **more):
    return [
        drop("holds.csv", team),
        add(
            "holds.csv",
            team=team,
            season="2026-27",
            player_id=player,
            hold=kind,
            pay=pay,
            years=years,
            offer=offer,
            **more,
        ),
    ]


def trade(*sides, on=None):
    return ["trade", *sides, *(["--on", on] if on else [])]


def sign(*typed, on=None):
    return ["sign", *typed, *(["--on", on] if on else [])]


SWAP = trade("Gulls", "9006", "Goats", "9053")
GOATS_UNDER = [pay(9048, 35 * M)]  # $20,000,000 less, so they are under the first apron
NOT_LOCKED = put("hard_caps.csv", "HCG", hard_cap="none", rule_id="", cause="", date="")
EXAMPLES = {}


def example(rule, fine, bad, unknown, edits=(), worse=(), why=None, unknown_in="fine"):
    """bad is what to type, if that is what differs, and worse is what changes in the data.
    unknown takes the fact away. It's None for the rules in NO_FACT, which says why.
    why is the rule the answer names, if that is another one: the way this one gets used.
    unknown_in is "bad" where the fine move is fine whatever the fact is."""
    EXAMPLES[rule] = (fine, bad or fine, unknown, [*edits], [*worse], why or rule, unknown_in)


# ---------------------------------------------------------------------------------------------- how much is counted

CASH = trade("Goats", "9060, $110,000", "Herons", "9071")
example("M2", sign("Herons", "Dovetail", "4,000,000", 1), None, [pay(9063, "")], worse=[pay(9070, 3_612_738)], why="S1")
AT_THE_LINE = pay(9001, 52_895_763)  # with this and his bi-annual deal the Gulls are exactly at the first apron
example(
    "M3",
    sign("Gulls", "Dovetail", "5,477,000", 2),
    None,
    [pay(9002, 36 * M, unlikely_bonus="")],
    edits=[drop("salaries.csv", "HCG", "9014"), drop("bonuses.csv", "9002"), AT_THE_LINE],
    worse=[pay(9002, 36 * M, unlikely_bonus=2_000_001)],
    why="S7",
)
example("M4", CASH, None, [drop("hard_caps.csv", "RDG")], edits=[pay(9048, 54_999_999)], worse=[pay(9048, 55 * M)])

example(
    "S17",
    sign("Gulls", "Dovetail", "5,477,000", 2),
    None,
    [put("salaries.csv", "2026-27 9016", cap_hit="")],
    edits=[drop("salaries.csv", "HCG", "9014"), AT_THE_LINE],
    worse=[put("salaries.csv", "2026-27 9016", cap_hit=4_000_001)],
    why="S7",
)

# --------------------------------------------------------------------------------------------- matching in a trade

LOW = pay(9048, 30 * M)  # the Goats are $32,328,999 under the first apron
example("T1", SWAP, None, [pay(9053, "")], edits=[LOW, pay(9006, 22_096_000)], worse=[pay(9006, 22_096_001)])
example("T2", SWAP, None, [pay(9053, "")], edits=[pay(9006, 13 * M)], worse=[pay(9006, 13_000_001)])
NOT_SURE = drop("exceptions.csv", "HCG", "1200000")
NO_CREDIT = drop("exceptions.csv", "HCG", "trade")
INTO_IT = trade("Gulls", "9012", "Herons", "9069", on="2027-02-05")
example(
    "T3",
    INTO_IT,
    None,
    [drop("exceptions.csv", "HCG")],
    edits=[NOT_SURE, pay(9069, 6_750_000)],
    worse=[pay(9069, 6_750_001)],
)
TWO = trade("Goats", "9055, 9056", "Herons", "9069")
example("T4", TWO, None, [pay(9048, "")], edits=[pay(9069, 7_999_999)], worse=[pay(9069, 8 * M)])
ROOM_FOR_ONE = drop("salaries.csv", "HCG", "9014")
example(
    "T5",
    trade("Gulls", "9012", "Goats", "9055, 9056"),
    trade("Gulls", "9012", "Goats", "9055"),
    [drop("exceptions.csv", "HCG")],
    edits=[NOT_SURE, ROOM_FOR_ONE, pay(9055, 6_750_000), pay(9056, 5_100_000)],
    worse=[pay(9055, 11_850_000)],
    why="T3",
)
FOR_A_PICK = trade("Herons", "2028 second", "Goats", "9055")
example("T6", FOR_A_PICK, None, [pay(9063, "")], edits=[pay(9055, 4_250_000)], worse=[pay(9055, 4_250_001)])
example(
    "T7",
    trade("Foxes", "9046", "Goats", "2027 second"),
    None,
    [about(9046, minimum_deal="")],
    worse=[about(9046, minimum_deal="no")],
    why="T2",
)
example(
    "T8",
    trade("Gulls", "2028 second", "Goats", "9055"),
    None,
    [drop("exceptions.csv", "HCG")],
    edits=[ROOM_FOR_ONE, NO_CREDIT, pay(9055, 5_477_000)],
    worse=[pay(9055, 5_477_001)],
)

# ---------------------------------------------------------------------------------------------- when, and to whom

EARLY = trade("Gulls", "9009", "Herons", "9068", on="2027-01-15")
example("T11", EARLY, trade(*EARLY[1:-2], on="2027-01-14"), [about(9009, tradeable_from="", wait_rule="")])
# The data has the day that each of these waits is over, so here they only differ by the rule it names. test_scenario.py
# and test_trade_dates.py have the days themselves.
for rule, too_soon in (
    ("T12", "2027-01-09"),
    ("T16", "2027-01-04"),
    ("T17", "2027-01-09"),
):  # T16's last days are "likely"
    example(
        rule,
        trade(*SWAP[1:], on="2027-01-10"),
        trade(*SWAP[1:], on=too_soon),
        [about(9053, tradeable_from="", wait_rule="")],
        edits=[pay(9006, 13 * M), about(9053, tradeable_from="2027-01-10", wait_rule=rule)],
    )
BOTH = ("Goats", "9051, 9052", "Herons", "9063")
example(
    "T13",
    trade(*BOTH, on="2027-02-03"),
    trade(*BOTH, on="2027-02-02"),
    [about(9051, combine_from="")],
    edits=[LOW],
    why="T4",
)
SAME = pay(9006, 13 * M)
example(
    "T14",
    SWAP,
    None,
    [about(9053, can_veto="", cannot_go_to="")],
    edits=[SAME],
    worse=[about(9053, can_veto="yes", cannot_go_to="HCG")],
)
example(
    "L13",
    SWAP,
    None,
    [about(9053, traded_away_by="")],
    edits=[SAME],
    worse=[about(9053, traded_away_by="HCG:2026-07-10")],
)
AFTER = "2027-04-12"  # the regular season ends on April 11
OUT = [
    add("postseason.csv", team=id_, season="2026-27", status="missed") for id_ in ("HCG", "HCM", "LKF", "RDG", "PNH")
]
TWO_WAY = trade("Gulls", "2028 second", "Goats", "9062", on=AFTER)
example(
    "T10",
    TWO_WAY,
    None,
    [about(9062, two_way_ends="")],
    edits=[*OUT, about(9062, two_way_ends="2027-28")],
    worse=[about(9062, two_way_ends="2026-27")],
)


def next_year(team, player, amount, guaranteed="yes"):
    return add(
        "salaries.csv",
        team=team,
        season="2027-28",
        player_id=player,
        status="active",
        cap_hit=amount,
        unlikely_bonus=0,
        min_top_up=0,
        guaranteed=guaranteed,
    )


LATE = trade(*SWAP[1:], on=AFTER)
LONGER = [*OUT, SAME, next_year("HCG", 9006, 13 * M)]
example(
    "T20",
    LATE,
    None,
    [put("salaries.csv", "2027-28 9053", guaranteed="not reported")],
    edits=[*LONGER, next_year("RDG", 9053, 13 * M)],
    worse=[put("salaries.csv", "2027-28 9053", guaranteed="no")],
    why="T2",
)
example(
    "T21",
    LATE,
    None,
    [drop("postseason.csv", "RDG")],
    edits=[*LONGER, next_year("RDG", 9053, 13 * M)],
    worse=[
        put("league.json", "", as_of=AFTER),
        put("postseason.csv", "RDG", status="still in", checked_on=AFTER, roster="9053"),
    ],
)
SPOKES = ("Gulls", "9006 to Goats", "Goats", "9053 to Gulls, 9055 to Herons", "Herons")
OPEN = {"owner": "", "could_go_to": "PNH RDG", "terms": "Nobody published them", "unclear": "Nobody published them"}
example(
    "T19",
    trade(*SPOKES, "2028 second to Gulls"),
    trade(*SPOKES, "2028 second to Goats"),
    [put("picks.csv", "PNH 2028 2", **OPEN)],
    edits=[SAME],
)
ON_LINE = [*OUT, next_year("HCG", 9006, 13 * M), next_year("RDG", 9053, 13 * M)]
OTHERS = 37_800_000 + 21 * M + 4 * M  # the Gulls' other pay next season
example(
    "L1",
    LATE,
    None,
    [put("salaries.csv", "2027-28 9001", cap_hit="")],
    edits=[*ON_LINE, put("salaries.csv", "2027-28 9001", cap_hit=209_015_000 - OTHERS - 13 * M)],
    worse=[put("salaries.csv", "2027-28 9001", cap_hit=209_015_001 - OTHERS - 13 * M)],
    why="T1",
)
IN_JULY = [put("league.json", "", as_of="2026-07-01"), drop("cash.csv", "2026-08-15"), drop("cash.csv", "2026-09-10")]
IN_JULY += [
    put("hard_caps.csv", day, date="2026-07-01") for day in ("2026-12-15", "2026-07-06", "2026-07-10", "2026-07-08")
]
example("L17", trade(*SWAP[1:], on="2026-07-07"), trade(*SWAP[1:], on="2026-07-05"), None, edits=[*IN_JULY, SAME])
PLAYOFF_BONUS = add(
    "bonuses.csv",
    player_id=9065,
    season="2026-27",
    amount=M,
    counts="no",
    own_part="yes",
    team_part="round 1",
    all_known="yes",
    condition="His team makes the playoffs",
)
example(
    "M9",
    trade("Goats", "9051", "Herons", "9065"),
    None,
    [drop("team_results.csv", "RDG")],
    edits=[
        PLAYOFF_BONUS,
        pay(9065, 25_500_000, unlikely_bonus=M),
        put("team_results.csv", "RDG", wins=30, reached="missed"),
    ],
    worse=[put("team_results.csv", "RDG", wins=47, reached="round 1")],
    why="T2",
)
example(
    "L12",
    trade("Foxes", "9039", "Goats", "2027 second"),
    None,
    [about(9039, rookie_extension=""), drop("rookie_extensions.csv", "9039")],
    edits=[LOW, put("exceptions.csv", "RDG,trade", amount=24_750_000)],
    worse=[put("rookie_extensions.csv", "9039", total=142_000_006)],
    why="T3",
)

# ------------------------------------------------------------------------------------------------- draft picks

LAST = [
    put("picks.csv", "PNH 2028 1", owner="PNH", could_go_to="", terms="", unclear=""),
    drop("linked_firsts.csv", "PNH-2028"),
]
WHOSE = [put("picks.csv", "PNH 2027 1", **OPEN)]
example(
    "P1",
    trade("Herons", "9069, 2027 first", "Gulls", "9007"),
    None,
    [put("picks.csv", "PNH 2028 1", **OPEN)],
    edits=LAST,
    worse=[put("picks.csv", "PNH 2028 1", owner="RDG")],
)
example(
    "P2",
    trade("Foxes", "2028 second", "Gulls", "2028 second"),
    trade("Foxes", "2034 second", "Gulls", "2028 second"),
    None,
)
example(
    "P3",
    trade("Goats", "2028 first", "Gulls", "2028 second"),
    None,
    None,
    edits=[put("picks.csv", "RDG 2028 1", frozen="no")],
    worse=[put("picks.csv", "RDG 2028 1", frozen="yes")],
)
example(
    "P4",
    trade("Herons", "2027 first top-11 protected", "Gulls", "2028 second"),
    trade("Herons", "2027 first top-12 protected", "Gulls", "2028 second"),
    WHOSE,
    edits=LAST,
)
example(
    "P5",
    trade("Gulls", "own 2027 first", "Foxes", "2028 second"),
    None,
    [put("picks.csv", "HCG 2027 1", owner="", could_go_to="HCG RDG", terms="Open", unclear="Nobody published it")],
    edits=[put("picks.csv", "HCG 2027 1", owner="HCG")],
    worse=[put("picks.csv", "HCG 2027 1", owner="RDG")],
)
example(
    "P6",
    trade("Herons", "2027 first", "Gulls", "2028 second"),
    trade("Herons", "2027 first", "Gulls", "$5,000,000"),
    WHOSE,
    edits=LAST,
)
example("X12", trade("Herons", "$110,000", "Goats", "9058"), trade("Herons", "$109,999", "Goats", "9058"), None)

# -------------------------------------------------------------------------------------------------- signings

example("S1", sign("Herons", "Dovetail", "4,000,000", 4), sign("Herons", "Dovetail", "4,000,001", 4), [pay(9063, "")])
NO_HOLDS = [drop("holds.csv", "RDG")]
BIG = sign("Goats", "Dovetail", "16,000,000", 2)
example(
    "S2",
    BIG,
    None,
    NO_HOLDS,
    edits=hold("RDG", "full bird"),
    worse=[drop("holds.csv", "RDG"), add("holds.csv", team="RDG", season="2026-27", hold="none")],
    why="S5",
)
example(
    "S3",
    sign("Goats", "Dovetail", "15,750,000", 2),
    sign("Goats", "Dovetail", "15,750,001", 2),
    NO_HOLDS,
    edits=hold("RDG", "early bird"),
)
WHOLE = put("exceptions.csv", "RDG,taxpayer mid-level", exception="full mid-level", amount=15_044_000)
example(
    "S4",
    sign("Goats", "Dovetail", "15,044,000", 4),
    sign("Goats", "Dovetail", "15,044,001", 4),
    [drop("exceptions.csv", "RDG")],
    edits=[pay(9048, 20 * M), WHOLE],
)
example(
    "S5",
    sign("Goats", "Dovetail", "6,064,000", 2),
    sign("Goats", "Dovetail", "6,064,001", 2),
    [drop("exceptions.csv", "RDG")],
    edits=[pay(9048, 45 * M)],
)
USED_ITS_ROOM = [
    drop("exceptions.csv", "PNH"),
    add(
        "exceptions.csv",
        team="PNH",
        season="2026-27",
        exception="room mid-level",
        status="available",
        amount=9_366_000,
        expires="2027-04-11",
    ),
    pay(9063, 49 * M),
]
example(
    "S6",
    sign("Herons", "Dovetail", "9,366,000", 3),
    sign("Herons", "Dovetail", "9,366,001", 3),
    [drop("exceptions.csv", "PNH")],
    edits=USED_ITS_ROOM,
)
example(
    "S7",
    sign("Gulls", "Dovetail", "5,477,000", 2),
    sign("Gulls", "Dovetail", "5,477,001", 2),
    [drop("exceptions.csv", "HCG")],
    edits=[ROOM_FOR_ONE],
)
NO_YEARS = [put("free_agents.csv", "9101", years="")]
example("S8", sign("Goats", "Dovetail", "minimum", 2), sign("Goats", "Dovetail", "minimum", 3), NO_YEARS)
FULL = hold("RDG", "full bird")
LONG = ("--raise", 8)
example(
    "S9",
    sign("Goats", "Dovetail", "49,488,300", 5, *LONG),
    sign("Goats", "Dovetail", "49,488,301", 5, *LONG),
    [*NO_YEARS, *hold("RDG", "full bird", years="")],
    edits=FULL,
)
example(
    "S10",
    sign("Goats", "Dovetail", "10,000,000", 5, *LONG),
    sign("Goats", "Dovetail", "10,000,000", 5, "--raise", 8.1),
    NO_HOLDS,
    edits=FULL,
)
BONUS = ("--unlikely-bonuses",)
example(
    "S11",
    sign("Goats", "Dovetail", "10,000,000", 2, *BONUS, "1,500,000"),
    sign("Goats", "Dovetail", "10,000,000", 2, *BONUS, "1,500,001"),
    NO_HOLDS,
    edits=FULL,
)
SHRINKS = ("Goats", "Dovetail", "10,800,000", 2)
example(
    "S12",
    sign(*SHRINKS, on="2027-02-11"),
    sign(*SHRINKS, on="2027-02-12"),
    NO_HOLDS,
    edits=hold("RDG", "non-bird"),
    why="S3",
)
example(
    "S13",
    sign("Goats", "Hartsock", "minimum", 1),
    None,
    [put("free_agents.csv", "9103", old_salary="")],
    edits=[put("free_agents.csv", "9103", old_salary=15_044_000)],
    worse=[put("free_agents.csv", "9103", old_salary=15_044_001)],
)
SHEET = sign("Herons", "Dovetail", "4,000,000", 2)
example(
    "S14",
    SHEET,
    [*SHEET, "--option"],
    [drop("holds.csv", "HCG"), put("free_agents.csv", "9101", years=4)],
    edits=hold("HCG", "non-bird", offer=9_500_000),
    unknown_in="bad",
)
DAY = ("Goats", "Dovetail", "minimum", 1)
example("S15", sign(*DAY, on="2027-04-11"), sign(*DAY, on="2027-04-12"), None)
example(
    "S16",
    ["claim", "Herons", "Quimby"],
    None,
    [put("on_waivers.csv", "9104", cap_hit="")],
    edits=[put("on_waivers.csv", "9104", cap_hit=4 * M)],
    worse=[put("on_waivers.csv", "9104", cap_hit=4_250_001)],
    why="S1",
)
example("S18", sign("Goats", "9062", "minimum", 1), sign("Herons", "9062", "minimum", 1), [about(9062, years="")])


# ------------------------------------------------------------------------------------------------ the rest

GAVE = ("Goats", "2028 second")
example("L11", trade("Gulls", "$8,495,000", *GAVE), trade("Gulls", "$8,495,001", *GAVE), None)
TO_TWO_WAY = ("Foxes", "Applegate", "two-way", 1)
example(
    "L14",
    sign(*TO_TWO_WAY, on="2027-03-04"),
    sign(*TO_TWO_WAY, on="2027-03-05"),
    [put("free_agents.csv", "9102", years="")],
)
INJURED = add(
    "exceptions.csv",
    team="RDG",
    season="2026-27",
    exception="disabled player",
    status="available",
    amount=4 * M,
    expires="2027-03-10",
    injured_player=9050,
)
example(
    "L15",
    trade("Goats", "2027 second", "Foxes", "9042"),
    None,
    [drop("exceptions.csv", "RDG")],
    edits=[INJURED, pay(9042, 4_100_000)],
    worse=[pay(9042, 4_100_001)],
)


def two_way_year(season):
    return add("two_way_seasons.csv", player_id=9062, team="HCG", season=season)


MIDYEAR = trade("Gulls", "2028 second", "Goats", "9062")
example(
    "L19",
    MIDYEAR,
    None,
    [about(9062, two_way_ends="")],
    edits=[two_way_year("2023-24"), two_way_year("2024-25"), about(9062, two_way_ends="2026-27")],
    worse=[two_way_year("2022-23")],
)
LET_GO = ("Gulls", "Dovetail", "minimum", 1)
example(
    "L9",
    sign(*LET_GO, on="2027-01-15"),
    sign(*LET_GO, on="2027-01-14"),
    [put("let_go.csv", "9101", stretched="", bought_out="")],
    edits=[
        ROOM_FOR_ONE,
        add(
            "let_go.csv",
            team="HCG",
            player_id=9101,
            ended="2026-01-15",
            stretched="no",
            bought_out="yes",
            deal_ends="2025-26",
        ),
    ],
    unknown_in="bad",
)


# A team with too many can waive one it has, and the answer says so. This one has nobody else: one two-way player for
# three is the most it can have, and for four it's one too many
FILL_IN = [drop("salaries.csv", player) for player in ("9072", "9073", "9074")]
FILL_IN += [
    add("salaries.csv", team="RDG", season="2026-27", player_id=player, status="two-way")
    for player in (9072, 9073, 9074)
]
BACKUPS = ("Gulls", "9017", "Goats")
example(
    "T15",
    trade(*BACKUPS, "9062, 9072, 9073"),
    trade(*BACKUPS, "9062, 9072, 9073, 9074"),
    None,
    edits=FILL_IN,
)

# What the rule needs to know is all in what was typed, so nothing can be missing
NO_FACT = {
    "L11": "The cash typed and a list of payments, which can't say that one is missing: the league publishes none",
    "L17": "The day of the trade",
    "P2": "The year of the pick and the day of the trade",
    "P3": "The day a pick froze. The data doesn't load without a yes or a no",
    "S15": "The day he signs",
    "T15": "Who is on each team, which the data always has. After the season it's also whether a team is still playing",
    "X12": "What each team sends",
}
# Where the answer names the missing fact under the rule that explains it: M2 is a salary, P5 is who has a pick
MISSING_AS = {
    **dict.fromkeys(("S17", "T1", "T2", "T4", "T6", "L1", "S1"), "M2"),
    **dict.fromkeys(("T5", "T8", "L15"), "T3"),  # which exceptions a team has left
    **dict.fromkeys(("S5", "S6", "S7"), "S4"),  # and the ones for signings
    **dict.fromkeys(("S3", "S10", "S11", "S12"), "S2"),  # whether his old team has his rights
    **dict.fromkeys(("T12", "T16", "T17"), "T11"),  # the day he can be traded
    **dict.fromkeys(("P4", "P6"), "P5"),
    "S18": "S8",  # his years in the league
}


# Rules that can't stop a move by themselves: why, a move that works, and the same one without a fact the rule needs
IN_ROOM = sign("Herons", "Dovetail", "4,000,000", 4)
RIGHTS = put("draft_rights.csv", "9304", team="PNH", hold_off="")
NEVER_ALONE = {
    "M1": ("It holds the season's lines. M4 is the rule that stops a team at one", None, None),
    "M5": ("A team can give up the players it holds to get its room", IN_ROOM, [drop("holds.csv", "PNH")]),
    "M6": ("A team can give up a first-round pick's rights to get its room", IN_ROOM, [RIGHTS]),
    "M7": ("A team can give up its exceptions to get its room", IN_ROOM, [drop("exceptions.csv", "PNH")]),
    "M8": ("The tax costs money and stops nothing", None, None),
    "T9": (
        "A player can give up his trade bonus, and the answer says how much",
        [*SWAP],
        [pay(9053, 19_500_000), about(9053, trade_bonus="")],
    ),
    "T18": (
        "It says that the other rules hold for each of three or more teams. T19 is the one that stops such a trade",
        None,
        None,
    ),
}
# Its bans are in the rules folder, so its tests swap that, both ways
ELSEWHERE = {"L18": "test_league_bans.py"}


def checks(move):
    return [*move["checks"], *(check for team in move.get("teams", ()) for check in team["checks"])]


def reasons(move):
    """The rules whose checks fail. Money is "matching" for a trade, and "no way" for a signing nothing can pay."""
    found = {check.get("rule") or "matching" for check in checks(move) if "broken" in check["result"]}
    return found or ({"no way"} if not move.get("way", True) else set())


def tried(move):
    """The rules we tried for the money, for the ways that don't work."""
    ways = [way for check in checks(move) for way in check.get("tried", ()) if check["result"] == "broken"]
    ways += move.get("tried") or ()
    return {way["rule"] for way in ways} | {way["barred_by"] for way in ways if way["barred_by"]}


def missing(move):
    """What the answer says it doesn't know, as rules."""
    return {d["rule"] for d in [*move["unclear"], *(d for team in move.get("teams", ()) for d in team["unclear"])]}


@pytest.fixture
def answer(ask, league):
    def run(typed, edits):
        made(league.folder, edits)
        (move,) = ask(*typed, "--data", league.folder)["moves"]
        return move

    return run


@pytest.mark.parametrize("rule", EXAMPLES)
def test_the_move_just_before_the_limit_is_legal(answer, rule):
    fine, _, _, edits, _, _, _ = EXAMPLES[rule]
    assert answer(fine, edits)["verdict"] == "legal"


@pytest.mark.parametrize("rule", EXAMPLES)
def test_one_step_further_is_not_legal_because_of_this_rule(answer, rule):
    _, bad, _, edits, worse, why, _ = EXAMPLES[rule]
    move = answer(bad, [*edits, *worse])
    assert move["verdict"] == "not legal"
    assert reasons(move) == {why} or (reasons(move) in ({"matching"}, {"no way"}) and why in tried(move))


@pytest.mark.parametrize("rule", [rule for rule, parts in EXAMPLES.items() if parts[2]])
def test_without_a_fact_it_needs_we_cant_tell(answer, rule):
    fine, bad, unknown, edits, worse, _, where = EXAMPLES[rule]
    move = answer(bad if where == "bad" else fine, [*edits, *(worse if where == "bad" else ()), *unknown])
    assert move["verdict"] == "can't tell" and MISSING_AS.get(rule, rule) in missing(move)


def test_the_ones_with_nothing_to_take_away_say_why():
    assert {rule for rule, parts in EXAMPLES.items() if not parts[2]} == set(NO_FACT)


@pytest.mark.parametrize("rule", [rule for rule, (_, _, unknown) in NEVER_ALONE.items() if unknown])
def test_a_rule_that_only_counts_needs_its_facts_too(answer, rule):
    _, fine, unknown = NEVER_ALONE[rule]
    move = answer(fine, unknown)
    assert move["verdict"] == "can't tell" and rule in missing(move)


def test_every_rule_we_build_now_is_here():
    ours = {
        rule["id"] for rule in json.loads((facts.RULES / "rules.json").read_text())["rules"] if rule["status"] == "now"
    }
    assert ours | {"L9"} == set(EXAMPLES) | set(NEVER_ALONE) | set(ELSEWHERE)
    for rule, name in ELSEWHERE.items():
        assert f"rule {rule}" in (Path(__file__).parent / name).read_text()


@pytest.mark.parametrize("typed", [("4,000,000", 1), ("4,000,000", 2, "--option")])
def test_an_offer_that_a_restricted_player_could_not_take_waits_for_every_teams_list(answer, typed):
    """Rule S14. Nobody listed whom the Gulls still hold, so Dovetail could be theirs to match for (#33)."""
    young, unlisted = put("free_agents.csv", "9101", years=3), drop("holds.csv", "HCG")
    assert answer(sign("Herons", "Dovetail", *typed), [young])["verdict"] == "legal"
    move = answer(sign("Herons", "Dovetail", *typed), [unlisted])
    assert (move["verdict"], missing(move)) == ("can't tell", {"S14"})


def test_an_offer_he_could_take_either_way_or_a_player_nobody_can_match_for_is_still_legal(answer):
    unlisted = drop("holds.csv", "HCG")
    offer = ("Herons", "Dovetail", "4,000,000")
    assert answer(sign(*offer, 2), [put("free_agents.csv", "9101", years=3), unlisted])["verdict"] == "legal"
    assert answer(sign(*offer, 3), [put("free_agents.csv", "9101", years=4)])["verdict"] == "legal"
    assert answer(sign(*offer, 1), [put("free_agents.csv", "9101", years=5)])["verdict"] == "legal"


@pytest.mark.parametrize(
    "years, seasons, verdict",
    [
        (2, 3, "can't tell"),
        ("", 3, "can't tell"),
        (3, 3, "legal"),
        (3, 2, "legal"),
        (4, 3, "legal"),
        (4, 2, "can't tell"),
    ],
)
def test_only_a_player_with_one_or_two_years_has_a_limit_on_an_offer_sheet(answer, years, seasons, verdict):
    """Above the full mid-level. After a rookie deal, four years, two seasons may be one too few."""
    edits = [put("free_agents.csv", "9101", years=years), pay(9063, 8 * M), drop("holds.csv", "HCG")]
    move = answer(sign("Herons", "Dovetail", "16,000,000", seasons), edits)
    assert move["verdict"] == verdict
    assert ("S14" in missing(move)) == (verdict == "can't tell")
