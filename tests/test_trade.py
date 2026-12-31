"""Trades between two teams, asked through the command line.

The Gulls have an apron salary of $201,091,658 and are locked under the first apron. The Foxes are exactly on it, and
locked too. The Goats are $1 over the second apron, with no lock. Expected answers are from the CBA, Article VII 2(e)
and 6(j). ONE_SIDE and what follows it were worked out from its text by someone who hadn't seen the code or its answers.
"""

from time import perf_counter

import pytest

FIRST, SECOND = "first_apron", "second_apron"
CURRENT = "2026-27"


def team(move, id_):
    (found,) = [t for t in move["teams"] if t["team"]["id"] == id_]
    return found


def check(move, id_, about="salary matching"):
    (found,) = [c for c in team(move, id_)["checks"] if c["about"] == about]
    return found


def broken(move, id_):
    return {c["about"] for c in team(move, id_)["checks"] if c["result"] == "broken"}


def open_rules(move, id_=None):
    return {doubt["rule"] for doubt in (team(move, id_) if id_ else move)["unclear"]}


@pytest.fixture
def one_side(ask, league):
    """The Goats' result when they start at a set apron salary and swap players paid these amounts with the Herons."""

    def run(before, sends, gets, *, players=14, lock="none,,,", extra_players=0):
        def rows(team, first, pays):
            return [
                f"{team},{CURRENT},{first + i},active,{pay},0,0,,yes,,made up\n"
                for i, pay in enumerate([*pays, *[0] * extra_players * (team == "PNH")])
            ]

        rest = players - len(sends) - 1
        goats = rows("RDG", 9048, [*sends, before - sum(sends), *[0] * rest])
        herons = rows("PNH", 9063, [*gets, 100_000_000])
        path = league.folder / "salaries.csv"
        kept = [row for row in path.open() if not row.startswith(("RDG", "PNH"))]
        path.write_text("".join([*kept, *goats, *herons]))
        facts = league.folder / "trade_facts.csv"
        lines = [row for row in facts.open() if not "9048" <= row[:4] <= "9074"]
        lines += [f"{id_},no,0,0,no,none,,none,no,none,none,,,made up\n" for id_ in range(9048, 9075)]
        facts.write_text("".join(lines))
        spent = league.folder / "exceptions.csv"
        spent.write_text("".join(row for row in spent.open() if not row.startswith("RDG")))
        with spent.open("a") as file:
            file.write(f"RDG,{CURRENT},bi-annual,not available,,,,Used last season,,made up\n")
        caps = league.folder / "hard_caps.csv"
        caps.write_text(caps.read_text().replace(f"RDG,{CURRENT},none,,,", f"RDG,{CURRENT},{lock}"))
        out = ",".join(str(9048 + i) for i in range(len(sends)))
        into = ",".join(str(9063 + i) for i in range(len(gets)))
        if extra_players:
            into += "," + ",".join(str(9063 + len(gets) + 1 + i) for i in range(extra_players))
        (move,) = ask("trade", "Goats", out, "Herons", into, "--data", league.folder)["moves"]
        return team(move, "RDG")

    return run


M = 1_000_000
NOT_LOCKED = (
    "hard_caps.csv",
    "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06",
    "HCG,2026-27,none,,,",
)
OVER_THE_CAP = ("salaries.csv", "9064,active,35000000", "9064,active,50000000")  # $15,000,000 more for the Herons
LEGAL = [  # apron salary before, what it sends, what it gets, the lock it brings
    (190 * M, [20 * M], [29_096_000], FIRST),
    (205 * M, [20 * M], [24_015_000], FIRST),  # ends exactly on the first apron
    (208 * M, [20 * M], [20_250_000], None),
    (208_765_000, [20 * M], [20_250_000], None),  # ends exactly on the first apron, so it keeps the extra $250,000
    (215 * M, [20 * M], [20 * M], None),
    (221_686_001, [12 * M, 8 * M], [19_999_999], SECOND),  # ends exactly on the second apron
    (230 * M, [12 * M, 8 * M], [11 * M, 8 * M], None),  # each on his own, so being over the second apron is fine
    (190 * M, [4 * M], [8_250_000], FIRST),
    (190 * M, [40 * M], [50_250_000], FIRST),
]
NOT_LEGAL = [  # apron salary before, what it sends, what it gets, how far off it is
    (190 * M, [20 * M], [29_096_001], 1),
    (205 * M, [20 * M], [24_015_001], 1),
    (215 * M, [20 * M], [20_250_000], 250_000),  # over the first apron, so no extra $250,000
    (
        208_765_001,
        [20 * M],
        [20_250_000],
        1,
    ),  # ends $1 over the first apron. A dollar less and it's on it, with the extra
    (215 * M, [20 * M], [20_000_001], 1),
    (221_686_001, [12 * M, 8 * M], [20 * M], 1),
    (230 * M, [12 * M, 8 * M], [9 * M, 9 * M], 1 * M),
    (190 * M, [10 * M, 10 * M], [36 * M], None),
    (190 * M, [4 * M], [8_250_001], 1),
    (190 * M, [40 * M], [50_250_001], 1),
]


@pytest.mark.parametrize(("before", "sends", "gets", "lock"), LEGAL)
def test_salaries_that_match_and_the_lock_they_bring(one_side, before, sends, gets, lock):
    side = one_side(before, sends, gets)
    assert side["checks"][0]["result"] == "pass"
    assert not side["broken"] and not side["unclear"]
    assert (side["locks"] or {"line": None})["line"] == lock


@pytest.mark.parametrize(("before", "sends", "gets", "off_by"), NOT_LEGAL)
def test_salaries_that_do_not_match_and_how_far_off(one_side, before, sends, gets, off_by):
    side = one_side(before, sends, gets)
    assert side["checks"][0]["result"] == "broken"
    if off_by is None:
        assert side["fix"]["take_back_less"] == 6_904_000
    else:
        assert (side["fix"]["take_back_less"], side["fix"]["at_least"]) == (off_by, False)


@pytest.mark.parametrize(
    ("before", "sends", "gets"),
    [
        (190 * M, 20 * M, 33_123_457),
        (205 * M, 20 * M, 30 * M),
        (215 * M, 20 * M, 27_300_001),
        (221 * M, 3 * M, 9 * M),
        (190 * M, 4_000_001, 15 * M),
        (150 * M, 60 * M, 90 * M),
    ],
)
def test_taking_back_that_much_less_or_sending_that_much_more_makes_it_pass(one_side, before, sends, gets):
    fix = one_side(before, [sends], [gets])["fix"]
    less, more = fix["take_back_less"], fix["or_send_more"]
    assert one_side(before, [sends], [gets - less])["checks"][0]["result"] == "pass"
    assert one_side(before, [sends], [gets - less + 1])["checks"][0]["result"] == "broken"
    assert one_side(before, [sends, more], [gets])["checks"][0]["result"] == "pass"
    assert one_side(before, [sends, more - 1], [gets])["checks"][0]["result"] != "pass"


def test_the_taxpayer_mid_level_rules_out_the_bigger_matching_rule(one_side):
    lock = "second apron,S5,Used the taxpayer mid-level,2026-07-08"
    side = one_side(200 * M, [10 * M], [15 * M], lock=lock)
    assert side["fix"]["take_back_less"] == 4_750_000
    assert [way["barred_by"] for way in side["checks"][0]["tried"]] == [None, "S5"]


def test_a_team_locked_under_the_first_apron_cannot_go_a_dollar_over(one_side):
    lock = "first apron,S4,Used the full mid-level,2026-07-08"
    side = one_side(209_015_000, [10 * M], [10_000_001], lock=lock)
    (cap,) = [c for c in side["checks"] if c["about"] == "hard cap"]
    assert (cap["result"], cap["over_by"], cap["rule"]) == ("broken", 1, "M4")
    side = one_side(209_015_000, [10 * M], [10 * M], lock="first apron,S4,Used the full mid-level,2026-07-08")
    assert not side["broken"]


def test_a_team_locked_under_the_second_apron_cannot_go_a_dollar_over(one_side):
    lock = "second apron,T4,Combined two players in one trade,2026-07-08"
    side = one_side(221_686_000, [8 * M, 6 * M], [8 * M, 6_000_001], lock=lock)
    (cap,) = [c for c in side["checks"] if c["about"] == "hard cap"]
    assert (cap["result"], cap["over_by"]) == ("broken", 1)
    assert not one_side(221_686_000, [8 * M, 6 * M], [8 * M, 6 * M], lock=lock)["broken"]


def test_adding_a_player_has_to_leave_the_team_able_to_combine(trade):
    """$4M for $8M is $4M short. But one more $4M player still leaves the Goats $1 over the second apron, where salaries
    can't be combined, so he has to be paid $1 more."""
    fix = team(trade("Goats", "9055", "Miners", "9024"), "RDG")["fix"]
    assert (fix["take_back_less"], fix["or_send_more"]) == (4 * M, 4_000_001)
    assert trade("Goats", "9055, 9056", "Miners", "9024")["verdict"] == "not legal"


@pytest.mark.parametrize(
    ("left", "result"), [("taxpayer mid-level,used up,0", "broken"), ("full mid-level,available,8980000", "pass")]
)
def test_a_team_with_part_of_a_full_mid_level_left_has_not_used_the_taxpayer_one(trade, left, result):
    """By the CBA, VII 6(f)(1), a deal that leaves a team at or under the first apron uses the full one."""
    edits = [
        ("salaries.csv", "RDG,2026-27,9048,active,55000000", "RDG,2026-27,9048,active,30000000"),
        ("hard_caps.csv", "RDG,2026-27,none,,,", "RDG,2026-27,second apron,S5,Used the taxpayer mid-level,2026-07-08"),
        ("exceptions.csv", "RDG,2026-27,taxpayer mid-level,available,6064000", f"RDG,2026-27,{left}"),
    ]
    move = trade("Goats", "9053", "Gulls", "9005", edits=edits)  # $13,000,000 for $15,000,000
    (goats,) = [team for team in move["teams"] if team["team"]["id"] == "RDG"]
    assert goats["checks"][0]["result"] == result


def test_not_knowing_about_the_taxpayer_mid_level_leaves_the_bigger_matching_rule_open(trade):
    """Over the cap, the bigger rule is the only way $9M brings back $13M, and S5 bars it for a team that used that
    mid-level."""
    edits = [("hard_caps.csv", "PNH,2026-27,none,,,,made up\n", ""), OVER_THE_CAP]
    move = trade("Herons", "9068", "Goats", "9053", edits=edits)
    assert move["verdict"] != "legal"
    assert "S5" in open_rules(move, "PNH")


def test_a_lock_that_depends_on_bonuses_is_not_stated_as_certain(trade):
    """At his plain $12,100,000 he fits by plain matching, which brings no lock. His bonuses might push him past it."""
    edits = [("salaries.csv", "9053,active,13000000,0,0", "9053,active,12100000,1000000,0"), NOT_LOCKED]
    side = team(trade("Gulls", "9006", "Goats", "9053", edits=edits), "HCG")
    assert side["locks"]["line"] == FIRST
    assert "M9" in side["checks"][0]["lock_may_be_avoided_by"]


def test_a_player_who_cannot_be_combined_can_still_go_along_for_nothing(trade):
    """$12M alone can bring back up to $21,096,000, so the $3.3M player's wait to be combined doesn't matter."""
    move = trade("Gulls", "9006, 9010", "Goats", "9053", edits=[facts("9010", combine_from="2027-02-03")])
    assert (check(move, "HCG")["result"], check(move, "HCG")["way"]) == ("pass", ["T1"])


def test_an_unknown_salary_is_not_added_up_as_zero(trade):
    edits = [("salaries.csv", "9053,active,13000000", "9053,active,")]
    move = trade("Gulls", "9006", "Goats", "9053", edits=edits)
    assert (check(move, "HCG")["sends"], check(move, "HCG")["takes_back"]) == (12 * M, None)
    assert (check(move, "RDG")["sends"], check(move, "RDG")["takes_back"]) == (None, 12 * M)


def test_a_new_lock_is_named_and_one_the_team_already_has_is_not_new(trade):
    old = trade("Gulls", "Fairweather", "Goats", "Abner Whitlock")
    assert (team(old, "HCG")["locks"]["line"], team(old, "HCG")["locks"]["new"]) == (FIRST, False)
    new = trade("Gulls", "Fairweather", "Goats", "Abner Whitlock", edits=[NOT_LOCKED])
    assert new["verdict"] == "legal"
    assert team(new, "HCG")["locks"] == {"line": FIRST, "rule": "T1", "new": True, "next_season": False} | {
        "may_be_avoided_by": ["T3"]
    }
    assert team(new, "RDG")["locks"] is None


# Rosters (rule T15)


@pytest.mark.parametrize(
    ("players", "sends", "extra", "result"),
    [(15, 1, 0, "pass"), (15, 1, 1, "waive first"), (14, 1, 1, "pass"), (13, 2, 0, "pass"), (12, 2, 0, "unclear")],
)
def test_roster_size_after_the_trade(one_side, players, sends, extra, result):
    side = one_side(190 * M, [10 * M] * sends, [10 * M], players=players, extra_players=extra)
    roster = side["checks"][-1]
    assert roster["result"] == result
    assert roster["players"] == players - sends + 1 + extra
    assert roster["too_many"] == (1 if result == "waive first" else 0)
    assert bool(roster["note"]) == (roster["players"] in (12, 13))


def test_a_fourth_two_way_player_is_one_too_many(trade, league):
    def with_two_way(*ids):
        path = league.folder / "salaries.csv"
        kept = [row for row in path.open() if row.split(",")[2] not in ids]
        path.write_text("".join(kept + [f"HCG,2026-27,{id_},two-way,,,,,,,made up\n" for id_ in ids]))
        return check(trade("Gulls", "Kettleburn", "Goats", "Copperfield, Lionel Vanterpool"), "HCG", "roster")

    assert (with_two_way("9073")["result"], with_two_way("9073")["two_way"]) == ("pass", 3)
    roster = with_two_way("9072", "9073")
    assert (roster["result"], roster["too_many"], roster["too_many_two_way"]) == ("waive first", 0, 1)


def test_too_many_two_way_players_needs_a_waiver_even_when_it_is_short_of_regular_ones(trade, league):
    path = league.folder / "salaries.csv"
    kept = [row for row in path.open() if row.split(",")[2] not in ("9012", "9013", "9014", "9072", "9073")]
    path.write_text("".join(kept + [f"HCG,2026-27,{id_},two-way,,,,,,,made up\n" for id_ in ("9072", "9073")]))
    roster = check(trade("Gulls", "9010, 9011", "Goats", "9058, Lionel Vanterpool"), "HCG", "roster")
    assert roster["players"] < 12 and roster["two_way"] == 4
    assert (roster["result"], roster["too_many_two_way"]) == ("waive first", 1)


# The Gulls have 15 players, and this leaves them with 16. By-laws 4.05(e) and 6.11: the league won't hold the trade
# call without room for everyone a team gets, and a waived player is off the roster once the league has the request.
ONE_TOO_MANY = ("Gulls", "Quillfeather", "Goats", "Abner Whitlock, Jasper Copperfield")
WAIVE = {"rule": "T15", "team": "HCG", "name": "Gulls", "what": "first waives players it isn't trading"}
WAIVE |= {"players": 1, "two_way": 0}


def test_a_trade_that_leaves_16_players_is_legal_if_the_team_first_waives_one(trade, ask, words):
    move = trade(*ONE_TOO_MANY)
    assert (move["verdict"], move["conditions"], move["first_day"]) == ("legal", [WAIVE], None)
    assert "T15" in move["rules"]
    said = words("trade", *ONE_TOO_MANY)
    assert "LEGAL, if the Gulls first waive a player they aren't trading (rule T15), checked as of" in said
    assert "It would have 1 player too many, so it first has to waive one it isn't trading (rule T15)." in said
    assert "That leaves 16 players and 1 two-way, counting the one it has to waive." in said
    assert "These still count the pay of anyone it waives." in said
    assert "NOT LEGAL" not in said


def test_a_waiver_does_not_save_a_trade_that_breaks_another_rule(trade, words):
    sides = ("Foxes", "Vanterpool", "Gulls", "Vernon Inkwell, Silas Kettleburn, 9012")
    move = trade(*sides)
    assert (move["verdict"], check(move, "LKF", "roster")["result"]) == ("not legal", "waive first")
    said = words("trade", *sides)
    assert "NOT LEGAL, checked as of" in said
    assert "It would have 1 player too many, so it first has to waive one it isn't trading (rule T15)." in said


def test_two_players_too_many_needs_two_waivers(trade, words):
    sides = ("Gulls", "Quillfeather", "Goats", "9053, 9055, 9056")
    assert trade(*sides)["conditions"] == [WAIVE | {"players": 2}]
    said = words("trade", *sides)
    assert "It would have 2 players too many, so it first has to waive that many it isn't trading (rule T15)." in said
    assert "That leaves 17 players and 1 two-way, counting the 2 it has to waive." in said


def test_the_first_day_a_trade_could_happen_names_the_waiver_too(league, words):
    league(*facts("9053", tradeable_from="2027-01-15", wait_rule="T11"))
    said = words("trade", *ONE_TOO_MANY, "--data", league.folder)
    assert "The first day this trade could happen is January 15, 2027, if the Gulls first waive a player" in said


def test_a_team_already_over_the_limit_is_still_unclear_when_only_its_two_way_players_grow(trade, league):
    """More than 15 is only allowed in special cases, and this trade doesn't change that."""
    path = league.folder / "salaries.csv"
    ids = ("9072", "9073", "9074")
    kept = [row for row in path.open() if row.split(",")[2] not in ids]
    new = [f"RDG,2026-27,{id_},two-way,,,,,,,made up\n" for id_ in ids[:2]]
    path.write_text("".join([*kept, *new, "HCG,2026-27,9074,active,2449421,0,0,,yes,,made up\n"]))
    move = trade("Gulls", "Quillfeather", "Goats", "Abner Whitlock, Lionel Vanterpool, 9072, 9073")
    roster = check(move, "HCG", "roster")
    assert (roster["players"], roster["two_way"], roster["result"]) == (16, 4, "unclear")


def test_a_waiver_does_not_settle_something_unclear(trade):
    move = trade(*ONE_TOO_MANY, edits=[facts("9053", can_veto="")])
    assert (move["verdict"], move["conditions"]) == ("can't tell", [WAIVE])


def test_a_player_who_has_to_agree_and_a_waiver_are_both_named(league, words):
    league(*facts("9053", can_veto="yes"))
    said = words("trade", *ONE_TOO_MANY, "--data", league.folder)
    assert "LEGAL, if Abner Whitlock agrees to it (rule T14) and the Gulls first waive a player they aren't" in said


def test_a_team_with_nobody_else_to_waive_cannot_make_room(trade, league, words):
    """One two-way player for four. None is left to waive, and a player it gets can't be the one, by cbaguide."""
    path = league.folder / "salaries.csv"
    ids = ("9072", "9073", "9074")
    kept = [row for row in path.open() if row.split(",")[2] not in ids]
    path.write_text("".join(kept + [f"RDG,2026-27,{id_},two-way,,,,,,,made up\n" for id_ in ids]))
    sides = ("Gulls", "Ignatius Birdsong", "Goats", "Lionel Vanterpool, 9072, 9073, 9074")
    move = trade(*sides)
    roster = check(move, "HCG", "roster")
    assert (roster["result"], roster["two_way"], roster["too_many_two_way"]) == ("broken", 4, 1)
    assert (move["verdict"], move["conditions"]) == ("not legal", [])
    said = words("trade", *sides, "--data", league.folder)
    assert "NOT LEGAL: it would have 1 two-way player too many, and not enough others to waive (rule T15)." in said


def test_a_two_way_player_does_not_count_in_the_matching(trade):
    move = trade("Gulls", "Kettleburn, Ignatius Birdsong", "Goats", "Jasper Copperfield")
    assert (check(move, "HCG")["result"], check(move, "HCG")["sends"]) == ("pass", 2_493_974)
    assert check(move, "RDG")["takes_back"] == 2_493_974


# Verdicts


def test_every_broken_rule_is_listed_even_with_something_unclear(trade):
    edits = [("trade_facts.csv", "9004,no,0,0,no,none,,none,no", "9004,no,0,0,no,none,,none,")]
    move = trade("Foxes", "Vanterpool", "Gulls", "Vernon Inkwell, Silas Kettleburn, 9012", edits=edits)
    assert move["verdict"] == "not legal"
    assert broken(move, "LKF") == {"salary matching", "hard cap"}
    assert check(move, "LKF", "roster")["result"] == "waive first"
    assert open_rules(move, "HCG") == {"T14"}


def test_a_legal_trade_moves_every_player_to_exactly_one_team(ask):
    answer = ask("trade", "Gulls", "9006, 9010", "Goats", "9053, 9055")
    assert answer["moves"][0]["verdict"] == "legal"
    gulls, goats = ([p["player"] for p in [*s["players"], *s["two_way"]]] for s in answer["cap_sheets"])
    assert len({*gulls, *goats}) == len(gulls) + len(goats) == 16 + 14
    assert {"9053", "9055"} <= set(gulls) and {"9006", "9010"} <= set(goats)


def test_the_lock_a_trade_brings_is_on_the_cap_sheet_after_it(ask):
    causes = ask("trade", "Gulls", "9006", "Goats", "9053")["cap_sheets"][0]["hard_cap"]["causes"]
    assert [cause["rule"] for cause in causes] == ["S4", "T1"]


def test_a_trade_that_is_not_legal_leaves_the_teams_as_they_were(ask):
    answer = ask("trade", "Foxes", "Vanterpool", "Gulls", "Vernon Inkwell")
    assert answer["moves"][0]["verdict"] == "not legal"
    before = [ask("sheet", name)["cap_sheets"][0] for name in ("Gulls", "Foxes")]
    assert answer["cap_sheets"] == before


@pytest.mark.parametrize(
    ("one", "two"),
    [
        (("Gulls", "Fairweather, 9008"), ("Goats", "Abner Whitlock, 9055")),
        (("Foxes", "Vanterpool"), ("Gulls", "Vernon Inkwell")),
        (("Miners", "Merriweather"), ("Gulls", "9001")),
        (("Gulls", "cash, 9001"), ("Herons", "9063, 2029 first")),
    ],
)
def test_the_order_of_the_teams_changes_nothing(ask, one, two):
    assert ask("trade", *one, *two) == ask("trade", *two, *one)


# Things we don't know, and rules we don't check yet. Each has to stop a legal trade from being called legal.
SWAP = ("Gulls", "9006", "Goats", "9053")  # $12,000,000 for $13,000,000, and legal
FACTS = "minimum_deal likely_bonus trade_bonus rookie_extension tradeable_from wait_rule combine_from can_veto "
FACTS += "cannot_go_to traded_away_by max_percent pay_last_season"


def facts(player, **changed):
    usual = dict(
        zip(FACTS.split(), ["no", "0", "0", "no", "none", "", "none", "no", "none", "none", "", ""], strict=True)
    )
    row = [usual | changed][0]
    return ("trade_facts.csv", *(f"{player},{','.join(r[c] for c in FACTS.split())},made up" for r in (usual, row)))


@pytest.mark.parametrize(
    ("edit", "rule", "says"),
    [
        (facts("9053", rookie_extension=""), "L12", "whether Abner Whitlock was just given a rookie extension"),
        (facts("9053", tradeable_from=""), "T11", "whether Abner Whitlock still has to wait"),
        (facts("9053", can_veto=""), "T14", "whether Abner Whitlock can block a trade"),
        (facts("9053", traded_away_by=""), "L13", "whether the Gulls already traded Abner Whitlock away"),
        (("salaries.csv", "9053,active,13000000,0,0", "9053,active,,0,0"), "M2", "Abner Whitlock's salary"),
        (("salaries.csv", "9001,active,48000000,0,0", "9001,active,,0,0"), "M2", "Abner Applewhite's salary"),
        (("salaries.csv", "9001,active,48000000,0", "9001,active,48000000,"), "M3", "Applewhite's unlikely bonuses"),
        (("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,"), "L2", "pay is guaranteed"),
        (("holds.csv", "HCG,2026-27,,none,,,,,,made up\n", ""), "M3", "an open offer to a restricted free agent"),
    ],
)
def test_a_missing_fact_gives_cant_tell_and_is_named(trade, edit, rule, says):
    assert trade(*SWAP)["verdict"] == "legal"
    move = trade(*SWAP, edits=[edit])
    assert move["verdict"] == "can't tell"
    found = [doubt for t in move["teams"] for doubt in t["unclear"] if doubt["rule"] == rule]
    assert [says in doubt["what"] and doubt["missing_fact"] for doubt in found] in ([True], [True, True])


def test_a_player_with_no_trade_facts_gives_cant_tell(trade):
    (name, was, _) = facts("9053")
    move = trade(*SWAP, edits=[(name, was + "\n", "")])
    assert move["verdict"] == "can't tell"
    assert open_rules(move, "HCG") | open_rules(move, "RDG") == {
        "L12",
        "L13",
        "T11",
        "T14",
    }  # and no trade bonus is big enough to matter


def test_not_knowing_if_a_team_is_locked_matters_only_over_the_first_apron(trade):
    was = "RDG,2026-27,none,,,,made up\n"
    move = trade(*SWAP, edits=[("hard_caps.csv", was, "")])
    assert (move["verdict"], open_rules(move, "RDG")) == ("can't tell", {"M4"})
    was = "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06,made up\n"
    move = trade(*SWAP, edits=[("hard_caps.csv", was, "")])
    assert open_rules(move, "HCG") == {"S5"}  # under the first apron, so only what it already used matters


@pytest.mark.parametrize(
    ("edit", "rule"),
    [
        (facts("9053", rookie_extension="yes"), "L12"),
        (facts("9053", traded_away_by="LKF HCG"), "L13"),
        (("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,partly"), "L2"),
    ],
)
def test_a_rule_we_do_not_check_yet_gives_cant_tell_and_is_named(trade, edit, rule):
    move = trade(*SWAP, edits=[edit])
    assert move["verdict"] == "can't tell"
    assert rule in open_rules(move) | open_rules(move, "HCG") | open_rules(move, "RDG")
    assert rule in move["rules"]


@pytest.mark.parametrize(
    "edits",
    [
        [facts("9053", tradeable_from="2026-12-26", wait_rule="T11")],  # he can be traded that day
        [facts("9053", traded_away_by="LKF")],
        [facts("9006", trade_bonus="15", can_veto="no")],  # below: it only counts for the team he joins
        [("league.json", "2026-12-26", "2027-02-11")],  # deadline day
        [
            ("league.json", "2026-12-26", "2027-01-08"),  # from this day his full pay counts (CBA VII 6(j)(6)(i))
            ("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,no"),
        ],
    ],
)
def test_a_rule_that_does_not_apply_changes_nothing_for_the_gulls(trade, edits):
    move = trade(*SWAP, edits=edits)
    assert check(move, "HCG")["result"] == "pass" and not open_rules(move, "HCG") and not open_rules(move)


def test_the_day_before_january_8_unguaranteed_pay_still_counts_for_less(trade):
    partly = ("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,no")
    move = trade(*SWAP, edits=[partly, ("league.json", "2026-12-26", "2027-01-07")])
    assert open_rules(move, "HCG") == {"L2"}


def test_bonuses_judged_again_only_matter_when_they_could_change_the_answer(trade):
    """The Gulls can take up to $5,148,842 for a $2,449,421 player: 200% plus $250,000."""
    small = ("Gulls", "9012", "Goats", "9055")
    bonus = ("salaries.csv", "9055,active,4000000,0", "9055,active,4900000,248842")
    assert open_rules(trade(*small, edits=[bonus, *NO_EXCEPTIONS]), "HCG") == set()
    move = trade(*small, edits=[("salaries.csv", "9055,active,4900000,248842", "9055,active,4900000,248843")])
    assert (check(move, "HCG")["result"], open_rules(move, "HCG")) == ("unclear", {"M9"})


COMBINE = ("Goats", "9052, 9054", "Foxes", "9036, 9042")  # $19M and $9M for $24M and $3M


def test_a_recent_arrival_can_be_swapped_but_not_combined(trade):
    room = ("salaries.csv", "RDG,2026-27,9050,active,35000000", "RDG,2026-27,9050,active,34000000")
    move = trade(*COMBINE, edits=[room])
    assert (check(move, "RDG")["way"], team(move, "RDG")["locks"]["line"]) == (["T4"], SECOND)
    move = trade(*COMBINE, edits=[facts("9052", combine_from="2027-02-03")])
    assert (check(move, "RDG")["result"], move["verdict"]) == ("broken", "not legal")
    alone = trade("Goats", "9052", "Foxes", "9037")
    assert open_rules(alone, "RDG") == set()


def test_combining_two_minimum_players_outside_the_open_weeks_is_not_checked_yet(trade):
    """It takes the $3M player and both $2,449,421 ones, who are on minimum deals, to bring back $12M. For $9M, the $3M
    player and one of them are enough."""
    edits = [("salaries.csv", "HCM,2026-27,9020,active,,", "HCM,2026-27,9020,active,30000000,")]
    asked = (
        "HCM,2026-27,disabled player,asked for,9000000,2027-03-10,,For an injured player. The league has not answered"
    )
    edits.append(("exceptions.csv", asked + ",,made up\n", ""))
    assert check(trade("Miners", "9028, 9029, 9030", "Herons", "9067", edits=edits), "HCM")["way"] == ["T1"]
    early = [
        ("league.json", "2026-12-26", "2026-12-14"),
        ("hard_caps.csv", "bigger matching rule in a trade,2026-12-15", "bigger matching rule in a trade,2026-12-10"),
    ]
    assert open_rules(trade("Miners", "9028, 9029, 9030", "Herons", "9067", edits=early), "HCM") == {"L3"}
    assert check(trade("Miners", "9028, 9029, 9030", "Herons", "9068"), "HCM")["result"] == "pass"


# Splitting a trade, saved exceptions, cap room and minimum deals (rules T3 and T5 to T8)

TRADE_EXCEPTION = "HCG,2026-27,trade,available,6500000,2027-02-05,first apron,Made by trading Dexter Coalbrook,,made up"
DISPUTED = "HCG,2026-27,trade,available,1200000,2027-07-06,none,Made by trading Ansel Rookwood,"
DISPUTED += '"Two reports differ by $200,000. This is the lower one",made up'
BI_ANNUAL = "HCG,2026-27,bi-annual,available,5477000,2027-04-11,,,,made up"
SETTLED = ("exceptions.csv", DISPUTED + "\n", "")  # without the exception whose size isn't known
ONLY_BI_ANNUAL = [("exceptions.csv", row + "\n", "") for row in (TRADE_EXCEPTION, DISPUTED)]
NO_EXCEPTIONS = [*ONLY_BI_ANNUAL, ("exceptions.csv", BI_ANNUAL, BI_ANNUAL.replace("available,5477000", "used up,0"))]


def paid(player, was, now):
    return ("salaries.csv", f"{player},active,{was}", f"{player},active,{now}")


def matched(move, id_):
    """Which players go with which, and by what rule."""
    return [(p["rule"], *([x["player"] for x in p[side]] for side in ("sends", "gets"))) for p in pieces(move, id_)]


def pieces(move, id_):
    return check(move, id_)["pieces"]


def new_exceptions(move, id_):
    return [(e["player"], e["amount"], e["expires"]) for e in check(move, id_)["new_exceptions"]]


def test_a_trade_that_only_works_when_it_is_split(one_side):
    """Two $10M players for two $19M ones. Together they bring back $29,096,000, but each alone brings $19,096,000."""
    side = one_side(180 * M, [10 * M, 10 * M], [19 * M, 19 * M])
    match = side["checks"][0]
    assert (match["result"], match["way"], side["locks"]["line"]) == ("pass", ["T1", "T5"], FIRST)
    assert side["locks"]["may_be_avoided_by"] == []
    assert sorted(len(p["sends"]) * len(p["gets"]) for p in match["pieces"]) == [1, 1]
    assert one_side(180 * M, [10 * M, 10 * M], [19 * M, 19_096_001])["checks"][0]["result"] == "broken"


def test_a_trade_split_three_ways_keeps_the_biggest_trade_exception(one_side):
    """The same shape as the Grizzlies' half of the Jaren Jackson Jr. trade of February 3, 2026, with made-up salaries.
    The $30M player is matched with the $5M one alone, which leaves $25M. The others go in two groups, such as $6M for
    $12M and $2M + $2.5M for $9M. In one group those three bring back at most $19,596,000, and $21M has to come back.
    https://www.hoopsrumors.com/2024/06/hoops-rumors-glossary-traded-player-exception-5.html says why teams split."""
    sends, gets = [30 * M, 6 * M, 2 * M, 2_500_000], [5 * M, 9 * M, 8 * M, 4 * M]
    match = one_side(180 * M, sends, gets, lock="first apron,T1,Made up,2026-12-15")["checks"][0]
    assert sorted(p["rule"] for p in match["pieces"]) == ["T1", "T1", "T2"]
    (alone,) = [p for p in match["pieces"] if p["rule"] == "T2"]
    assert ([p["player"] for p in alone["sends"]], [p["player"] for p in alone["gets"]]) == (["9048"], ["9063"])
    assert [e["amount"] for e in match["new_exceptions"]] == [25 * M]


def test_an_exception_that_partly_guaranteed_pay_could_shrink_is_still_shown(trade):
    """Until January 8 his $4,000,000 may count for less, so the amount isn't sure. The exception is."""
    partly = ("salaries.csv", "9056,active,4000000,0,0,,yes", "9056,active,4000000,0,0,,no")
    (new,) = check(trade("Goats", "9056", "Herons", "nothing", edits=[partly]), "RDG")["new_exceptions"]
    assert (new["amount"], new["sure"]) == (4 * M, False)


def test_not_knowing_if_a_team_has_cap_room_is_said(trade):
    """Without it, he leaves a $9,000,000 trade exception. A team with cap room gets none."""
    row = "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,,"
    edits = [("exceptions.csv", row + ",made up", row + "Reports differ,made up")]
    match = check(trade("Herons", "9068", "Goats", "nothing", edits=edits), "PNH")
    assert match["result"] == "pass" and [doubt["rule"] for doubt in match["depends_on"]] == ["M7"]


def test_a_contract_that_is_too_long_stays_out_of_an_exception_of_unknown_size(trade):
    row = "PNH,2026-27,full mid-level,available,3000000,2027-04-11,,,"
    now = "RDG,2026-27,9053,active,13000000"
    years = "".join(f"RDG,{season},9053,active,13000000,,,,yes,,made up\n" for season in ("2030-31", "2029-30"))
    years += "".join(f"RDG,{season},9053,active,13000000,,,,yes,,made up\n" for season in ("2028-29", "2027-28"))
    edits = [("exceptions.csv", row + ",made up", row + "Reports differ,made up"), OVER_THE_CAP]
    sides = ("Herons", "9070", "Goats", "9053")
    assert check(trade(*sides, edits=edits), "PNH")["result"] == "unclear"
    match = check(trade(*sides, edits=[("salaries.csv", now, years + now)]), "PNH")
    assert match["result"] == "broken"


def test_two_minimum_players_can_be_combined_at_any_time(trade):
    """Three minimum players for a $4,000,000 one in early December. L3 stops all three together, but not two of them,
    which needs only the second-apron lock the Miners already have."""
    edits = [
        ("salaries.csv", "HCM,2026-27,9020,active,,", "HCM,2026-27,9020,active,65000000,"),
        ("league.json", "2026-12-26", "2026-12-14"),
        ("hard_caps.csv", "bigger matching rule in a trade,2026-12-15", "bigger matching rule in a trade,2026-12-10"),
    ]
    match = check(trade("Miners", "9029, 9030, 9031", "Goats", "9055", edits=edits), "HCM")
    assert (match["result"], match["way"], len(match["pieces"][0]["sends"])) == ("pass", ["T4"], 2)


def test_a_trade_exception_takes_in_a_player_and_shrinks(ask):
    answer = ask("trade", "Gulls", "nothing", "Goats", "9055")  # $4,000,000 into $6,500,000
    move = answer["moves"][0]
    assert (check(move, "HCG")["result"], check(move, "HCG")["way"]) == ("pass", ["T3"])
    used = pieces(move, "HCG")[0]["exception"]
    assert (used["had"], used["left"]) == (6_500_000, 2_500_000)


def test_a_trade_exception_takes_a_player_paid_up_to_250_000_more(trade):
    sides = ("Gulls", "nothing", "Goats", "9055")
    assert check(trade(*sides, edits=[paid("9055", 4000000, 6750000)]), "HCG")["result"] == "pass"
    move = trade(*sides, edits=[paid("9055", 6750000, 6750001), SETTLED])
    assert (check(move, "HCG")["result"], team(move, "HCG")["fix"]["take_back_less"]) == ("broken", 1)


def test_two_exceptions_are_never_added_together_for_one_player(trade):
    """$6,500,000 and $5,477,000 take in two $3,900,000 players, one each, but not one $7,800,000 player."""
    smaller = [paid(id_, 4000000, 3900000) for id_ in ("9055", "9056")]
    two = trade("Gulls", "nothing", "Goats", "9055, 9056", edits=[*smaller, SETTLED])
    assert sorted((rule, len(gets)) for rule, _, gets in matched(two, "HCG")) == [("T3", 1), ("T8", 1)]
    assert "T5" in check(two, "HCG")["way"]
    one = trade("Gulls", "nothing", "Goats", "9055", edits=[paid("9055", 3900000, 7800000)])
    assert (check(one, "HCG")["result"], team(one, "HCG")["fix"]["take_back_less"]) == ("broken", 1_050_000)


@pytest.mark.parametrize(("bonus", "result"), [(1_477_000, "pass"), (1_477_001, "broken")])
def test_unlikely_bonuses_count_against_a_bi_annual_exception(trade, bonus, result):
    """Rule T8: $4,000,000 and his bonus into $5,477,000, with no extra $250,000."""
    bonuses = ("salaries.csv", "9055,active,4000000,0", f"9055,active,4000000,{bonus}")
    move = trade("Gulls", "nothing", "Goats", "9055", edits=[bonuses, *ONLY_BI_ANNUAL])
    assert check(move, "HCG")["result"] == result


@pytest.mark.parametrize(("last", "result"), [("2027-28", "pass"), ("2028-29", "broken")])
def test_a_bi_annual_exception_takes_only_deals_with_two_seasons_left(trade, last, result):
    seasons = [season for season in ("2028-29", "2027-28") if season <= last]
    now = "RDG,2026-27,9055,active,4000000"
    more = "".join(f"RDG,{season},9055,active,4000000,,,,yes,,made up\n" for season in seasons)
    move = trade("Gulls", "nothing", "Goats", "9055", edits=[("salaries.csv", now, more + now), *ONLY_BI_ANNUAL])
    assert check(move, "HCG")["result"] == result


def test_a_minimum_player_needs_no_matching_unless_he_has_a_trade_bonus(trade):
    sides = ("Foxes", "nothing", "Goats", "9058")
    move = trade(*sides)
    assert (check(move, "LKF")["result"], check(move, "LKF")["way"]) == ("pass", ["T7"])
    edits = [("trade_facts.csv", "9058,yes,0,0,", "9058,yes,0,15,"), *NO_EXCEPTIONS]
    move = trade("Gulls", "nothing", "Goats", "9058", edits=edits)
    condition = move["conditions"][0]  # with it he counts, and the Gulls have nothing to match him with
    assert (condition["player"], condition["rule"], condition["whole"]) == ("9058", "T9", True)
    assert check(move, "HCG")["way"] == ["T7"]


ROOM = ("Herons", "9068", "Goats", "9053")  # $9,000,000 for $13,000,000


def test_cap_room_is_counted_after_its_own_players_leave(trade):
    """$4,000,000 under the cap plus the $9,000,000 leaving, and $250,000: $13,250,000. It brings no lock."""
    move = trade(*ROOM, edits=[paid("9053", 13000000, 13250000)])
    assert (check(move, "PNH")["way"], team(move, "PNH")["locks"]) == (["T6"], None)
    move = trade(*ROOM, edits=[paid("9053", 13250000, 13250001)])
    assert (check(move, "PNH")["way"], team(move, "PNH")["locks"]["line"]) == (["T1"], FIRST)


def test_using_cap_room_gives_up_the_other_exceptions(ask):
    answer = ask("trade", *ROOM)
    (move,), sheets = answer["moves"], {s["team"]["id"]: s for s in answer["cap_sheets"]}
    assert [e["amount"] for e in check(move, "PNH")["gives_up"]] == [3_000_000, 1_000_001]
    assert not [e for e in sheets["PNH"]["exceptions"]["list"] if e["status"] == "available"]
    assert new_exceptions(move, "PNH") == []


def test_every_other_legal_way_is_there_when_asked_for(ask):
    assert check(ask("trade", *ROOM)["moves"][0], "PNH")["other_ways"] == []
    ways = check(ask("trade", *ROOM, "--all-ways")["moves"][0], "PNH")["other_ways"]
    assert [(way["way"], way["locks_under"]) for way in ways] == [(["T1"], FIRST)]


def test_the_trade_exception_a_team_gets_lasts_a_year_and_is_on_its_cap_sheet(ask):
    answer = ask("trade", *ROOM)  # the Goats send $13,000,000 for $9,000,000
    assert new_exceptions(answer["moves"][0], "RDG") == [("9053", 4 * M, "2027-12-26")]
    (sheet,) = [s for s in answer["cap_sheets"] if s["team"]["id"] == "RDG"]
    assert 4 * M in [e["amount"] for e in sheet["exceptions"]["list"]]


def test_combining_salaries_leaves_no_trade_exception(trade):
    move = trade("Goats", "9052, 9054", "Foxes", "9036, 9042", edits=[paid("9042", 3000000, 1000000)])
    assert check(move, "RDG")["way"] == ["T4"] and new_exceptions(move, "RDG") == []


def test_no_exception_can_help_with_a_player_who_is_too_expensive(trade):
    """The Herons' exceptions hold $3,000,000 and $1,000,001. Cap room is best: $4,000,000 and $250,000."""
    move = trade("Herons", "nothing", "Goats", "9054")  # $9,000,000
    assert check(move, "PNH")["result"] == "broken"
    fix = {"take_back_less": 4_750_000, "or_send_more": 4_375_000, "at_least": False, "smaller_change_by": []}
    assert team(move, "PNH")["fix"] == fix


def test_a_trade_with_many_players_answers_in_a_few_seconds(trade):
    started = perf_counter()
    trade("Gulls", ",".join(str(i) for i in range(9004, 9012)), "Goats", ",".join(str(i) for i in range(9050, 9058)))
    assert perf_counter() - started < 5


# Moves and names


def test_a_team_that_sends_nothing_gives_cant_tell(trade):
    move = trade("Foxes", "9043", "Goats", "nothing")
    assert move["verdict"] != "legal"
    assert open_rules(move) == {"X12"}


def test_the_word_pick_never_means_a_player_called_pickett(trade, ask, league):
    edits = [("players.csv", "9006,Jasper Fairweather", "9006,Jalen Pickett")]
    gulls = team(trade("Gulls", "2028 second round pick, 9010", "Goats", "9055", edits=edits), "HCG")
    assert ([p["player"] for p in gulls["sends"]], len(gulls["sends_assets"])) == (["9010"], 1)
    (question,) = ask("trade", "Gulls", "pick, 9010", "Goats", "9055", "--data", league.folder, code=1)["questions"]
    assert (question["asked"], question["about"]) == ("pick", "pick")


@pytest.mark.parametrize("kind", ["waive", "claim", "extend", "sign-and-trade"])
def test_other_moves_say_they_are_not_checked_yet(ask, words, kind):
    (move,) = ask(kind, "Gulls", "9001")["moves"]
    assert move["verdict"] == "can't tell" and "we don't check" in move["unclear"][0]["what"]
    assert "Not checked yet" in words(kind)


@pytest.mark.parametrize(
    ("sides", "problem"),
    [
        (("Gulls", "9006", "Gulls", "9007"), "same team twice"),
        (("Gulls", "9006", "Goats", "9033"), "not on the Goats"),
        (("Gulls", "9016", "Goats", "9053"), "not on the Gulls"),  # waived
        (("Gulls", "Nobody Atall", "Goats", "9053"), "not found"),
        (("Gulls", "9006", "Goat herders", "9053"), "not found"),
    ],
)
def test_a_name_that_does_not_fit_is_asked_about(ask, sides, problem):
    answer = ask("trade", *sides, code=1)
    assert answer["moves"] == [] and [q["problem"] for q in answer["questions"]] == [problem]


def test_a_name_two_players_share_means_the_one_on_that_team(trade):
    move = trade("Gulls", "Larkspur", "Goats", "Larkspur")  # Horace and Tobias. Abner Larkspur is a Miner
    assert [team(move, id_)["sends"][0]["player"] for id_ in ("HCG", "RDG")] == ["9002", "9052"]


def test_a_player_typed_twice_is_sent_once(trade):
    assert len(team(trade("Gulls", "9006, Fairweather", "Goats", "9053"), "HCG")["sends"]) == 1


def test_half_a_trade_is_a_mistake_in_typing(ask, capsys):
    with pytest.raises(SystemExit):
        ask("trade", "Gulls", "9006", "Goats")
    assert "give each team and then what it sends" in capsys.readouterr().err


# Words


def test_a_legal_trade_in_words(words):
    said = words("trade", *SWAP)
    for line in [
        "LEGAL, checked as of December 26, 2026",
        "Sends Jasper Fairweather $12,000,000",
        "OK: the salaries match by the bigger matching rule (rule T1). It sends $12,000,000 and takes",
        "That leaves 15 players and 1 two-way. First apron: under by $6,923,342. Second apron: under by $19,594,342.",
        "T1 Bigger matching rule (under the first apron) (salary matching) https://",
        "Made-up league, not real teams.",
    ]:
        assert line in said, line


def test_a_trade_that_is_not_legal_in_words(words):
    said = words("trade", "Foxes", "Vanterpool", "Gulls", "Vernon Inkwell")
    for line in [
        "NOT LEGAL, checked",
        "Plain matching (rule T2): the most is $17,000,000, so this is $3,000,000 too much.",
        "bigger matching rule (rule T1): the team can't end up over the first apron, and it would be $3,000,000 over.",
        "NOT LEGAL: it is locked under the first apron and would be $3,000,000 over it (rule M4).",
        "To fix the money, take back $3,000,000 less, or add a player paid $3,000,000.",
    ]:
        assert line in said, line


def test_cant_tell_in_words_says_what_is_missing_and_what_is_not_checked(words, league):
    folder = league(*facts("9053", rookie_extension="yes", can_veto=""))
    said = words("trade", *SWAP, "--data", folder)
    assert "CAN'T TELL, checked" in said
    assert "Not checked yet: Abner Whitlock was just given a rookie extension" in said
    assert "We don't know whether Abner Whitlock can block a trade (rule T14)." in said


def test_a_split_trade_in_words(words):
    """What goes with whom, what is left of the exceptions, the new ones, and the other legal ways when asked for."""
    said = words("trade", "Herons", "9068", "Goats", "9053", "--all-ways")
    for line in [
        "OK: the salaries match by cap room (rule T6). It sends $9,000,000 and takes back $13,000,000.",
        "To use cap room it has to give up its $3,000,000 full mid-level exception and its $1,000,001 bi-annual",
        "Another legal way: the bigger matching rule (rule T1). It locks the team under the first apron.",
        "It gets a new trade exception of $4,000,000 for Abner Whitlock, until December 26, 2027 (rule T3).",
        "T3 Saved trade exceptions (salary matching, not fully confirmed) https://",
        "T6 Trading into cap room (salary matching, not fully confirmed) https://",
    ]:
        assert line in said, line
    said = words("trade", "Gulls", "nothing", "Goats", "9055, 9058")
    for line in [
        "a saved trade exception (rule T3) and taking players on minimum deals, who need no matching (rule T7).",
        "Osgood Thistlewood: its $6,500,000 trade exception (Made by trading Dexter Coalbrook), rule T3. After this",
        "Jasper Copperfield: taking players on minimum deals, who need no matching (rule T7).",
    ]:
        assert line in said, line


def test_words_say_when_every_legal_way_locks_the_team(words, league):
    said = words("trade", *SWAP, "--data", league(*NOT_LOCKED))
    assert "There may be a way that avoids it, but we can't be sure (rules: T3)." in said
    said = words("trade", *SWAP, "--data", league(*SETTLED))
    assert "This trade locks the team under the first apron" in said
    assert "Every legal way to match the salaries does." in said


def test_words_name_the_one_player_who_was_matched(words):
    """The Foxes send $17M and $11M for $19M. The bigger rule on the $11M one alone is enough."""
    said = words("trade", "Foxes", "9037, 9038", "Goats", "9052")
    assert "Tobias Larkspur for Zebulon Hollyhock: the bigger matching rule (rule T1)" in said


def test_words_say_why_an_exception_does_not_take_him(words, league):
    for row in (TRADE_EXCEPTION, DISPUTED):
        folder = league("exceptions.csv", row + "\n", "")
    now = "RDG,2026-27,9055,active,4000000"
    years = "".join(f"RDG,{season},9055,active,4000000,,,,yes,,made up\n" for season in ("2028-29", "2027-28"))
    league("salaries.csv", now, years + now)
    said = words("trade", "Gulls", "nothing", "Goats", "9055", "--data", folder)
    assert "a player here has too many seasons left on his contract for it" in said


def test_a_lock_in_another_way_names_its_rule(ask):
    assert "M4" in ask("trade", *ROOM, "--all-ways")["moves"][0]["rules"]
