"""Trades between two teams, asked through the command line.

The Gulls have an apron salary of $201,091,658 and are locked under the first apron. The Foxes are exactly on it, and
locked too. The Goats are $1 over the second apron, with no lock. Expected answers are from the CBA, Article VII 2(e)
and 6(j). ONE_SIDE and what follows it were worked out from its text by someone who hadn't seen the code or its answers.
"""

import pytest

FIRST, SECOND = "first_apron", "second_apron"
CURRENT = "2026-27"


@pytest.fixture
def trade(ask, league):
    """Check a trade in the made-up league after some changes to it."""

    def run(*sides, edits=()):
        for edit in edits:
            league(*edit)
        (move,) = ask("trade", *sides, "--data", league.folder)["moves"]
        return move

    return run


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
                f"{team},{CURRENT},{first + i},active,{pay},0,0,,yes,made up\n"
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
        lines += [f"{id_},no,0,0,no,none,,none,no,none,made up\n" for id_ in range(9048, 9075)]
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


def test_not_knowing_about_the_taxpayer_mid_level_leaves_the_bigger_matching_rule_open(trade):
    """The bigger rule is the only way $9M brings back $13M, and S5 bars it for a team that used that mid-level."""
    row = "PNH,2026-27,none,,,,made up\n"
    move = trade("Herons", "9068", "Goats", "9053", edits=[("hard_caps.csv", row, "")])
    assert move["verdict"] != "legal"
    assert "S5" in open_rules(move, "PNH")


def test_a_lock_that_depends_on_bonuses_is_not_stated_as_certain(trade):
    """At his plain $12,100,000 he fits by plain matching, which brings no lock. His bonuses might push him past it."""
    edits = [("salaries.csv", "9053,active,13000000,0,0", "9053,active,12100000,1000000,0")]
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


def test_a_split_we_do_not_look_for_yet_is_unclear(one_side):
    """Two $10M players for two $19M ones: the bigger matching rule twice. The CBA never says it can't be done."""
    side = one_side(180 * M, [10 * M, 10 * M], [19 * M, 19 * M])
    assert side["checks"][0]["result"] == "unclear"
    assert [doubt["rule"] for doubt in side["unclear"]] == ["T5"]


def test_a_new_lock_is_named_and_one_the_team_already_has_is_not_new(trade):
    was = "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06"
    old = trade("Gulls", "Fairweather", "Goats", "Abner Whitlock")
    assert (team(old, "HCG")["locks"]["line"], team(old, "HCG")["locks"]["new"]) == (FIRST, False)
    new = trade(
        "Gulls", "Fairweather", "Goats", "Abner Whitlock", edits=[("hard_caps.csv", was, "HCG,2026-27,none,,,")]
    )
    assert new["verdict"] == "legal"
    assert team(new, "HCG")["locks"] == {"line": FIRST, "rule": "T1", "new": True, "may_be_avoided_by": ["T3"]}
    assert team(new, "RDG")["locks"] is None


# Rosters (rule T15)


@pytest.mark.parametrize(
    ("players", "sends", "extra", "result"),
    [(15, 1, 0, "pass"), (15, 1, 1, "broken"), (14, 1, 1, "pass"), (13, 2, 0, "pass"), (12, 2, 0, "unclear")],
)
def test_roster_size_after_the_trade(one_side, players, sends, extra, result):
    side = one_side(190 * M, [10 * M] * sends, [10 * M], players=players, extra_players=extra)
    roster = side["checks"][-1]
    assert roster["result"] == result
    assert roster["players"] == players - sends + 1 + extra
    assert roster["too_many"] == (1 if result == "broken" else 0)
    assert bool(roster["note"]) == (roster["players"] in (12, 13))


def test_a_fourth_two_way_player_is_one_too_many(trade, league):
    def with_two_way(*ids):
        path = league.folder / "salaries.csv"
        kept = [row for row in path.open() if row.split(",")[2] not in ids]
        path.write_text("".join(kept + [f"HCG,2026-27,{id_},two-way,,,,,,made up\n" for id_ in ids]))
        return check(trade("Gulls", "Kettleburn", "Goats", "Copperfield, Lionel Vanterpool"), "HCG", "roster")

    assert (with_two_way("9073")["result"], with_two_way("9073")["two_way"]) == ("pass", 3)
    roster = with_two_way("9072", "9073")
    assert (roster["result"], roster["too_many"], roster["too_many_two_way"]) == ("broken", 0, 1)


def test_too_many_two_way_players_is_not_legal_even_when_it_is_short_of_regular_ones(trade, league):
    path = league.folder / "salaries.csv"
    kept = [row for row in path.open() if row.split(",")[2] not in ("9012", "9013", "9014", "9072", "9073")]
    path.write_text("".join(kept + [f"HCG,2026-27,{id_},two-way,,,,,,made up\n" for id_ in ("9072", "9073")]))
    roster = check(trade("Gulls", "9010, 9011", "Goats", "9058, Lionel Vanterpool"), "HCG", "roster")
    assert roster["players"] < 12 and roster["two_way"] == 4
    assert (roster["result"], roster["too_many_two_way"]) == ("broken", 1)


def test_a_two_way_player_does_not_count_in_the_matching(trade):
    move = trade("Gulls", "Kettleburn, Ignatius Birdsong", "Goats", "Jasper Copperfield")
    assert (check(move, "HCG")["result"], check(move, "HCG")["sends"]) == ("pass", 2_493_974)
    assert check(move, "RDG")["takes_back"] == 2_493_974


# Verdicts


def test_every_broken_rule_is_listed_even_with_something_unclear(trade):
    edits = [("trade_facts.csv", "9004,no,0,0,no,none,,none,no", "9004,no,0,0,no,none,,none,yes")]
    move = trade("Foxes", "Vanterpool", "Gulls", "Vernon Inkwell, Silas Kettleburn, 9012", edits=edits)
    assert move["verdict"] == "not legal"
    assert broken(move, "LKF") == {"salary matching", "hard cap", "roster"}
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
FACTS += "traded_away_by"


def facts(player, **changed):
    usual = dict(zip(FACTS.split(), ["no", "0", "0", "no", "none", "", "none", "no", "none"], strict=True))
    row = [usual | changed][0]
    return ("trade_facts.csv", *(f"{player},{','.join(r[c] for c in FACTS.split())},made up" for r in (usual, row)))


@pytest.mark.parametrize(
    ("edit", "rule", "says"),
    [
        (facts("9053", trade_bonus=""), "T9", "whether Abner Whitlock gets a bonus if he's traded"),
        (facts("9053", rookie_extension=""), "L12", "whether Abner Whitlock was just given a rookie extension"),
        (facts("9053", tradeable_from=""), "T11", "whether Abner Whitlock still has to wait"),
        (facts("9053", can_veto=""), "T14", "whether Abner Whitlock can block a trade"),
        (facts("9053", traded_away_by=""), "L13", "whether the Gulls already traded Abner Whitlock away"),
        (("salaries.csv", "9053,active,13000000,0,0", "9053,active,,0,0"), "M2", "Abner Whitlock's salary"),
        (("salaries.csv", "9001,active,48000000,0,0", "9001,active,,0,0"), "M2", "Abner Applewhite's salary"),
        (("salaries.csv", "9001,active,48000000,0", "9001,active,48000000,"), "M3", "Applewhite's unlikely bonuses"),
        (("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,"), "L2", "pay is guaranteed"),
        (("holds.csv", "HCG,2026-27,,none,,,,,made up\n", ""), "M3", "an open offer to a restricted free agent"),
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
    assert open_rules(move, "HCG") | open_rules(move, "RDG") == {"L12", "L13", "T9", "T11", "T14"}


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
        (facts("9053", trade_bonus="7.5"), "T9"),
        (facts("9053", tradeable_from="2027-01-15", wait_rule="T11"), "T11"),
        (facts("9053", tradeable_from="2027-01-15", wait_rule="T12"), "T12"),
        (facts("9053", can_veto="yes"), "T14"),
        (facts("9053", traded_away_by="LKF HCG"), "L13"),
        (("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,partly"), "L2"),
        (("league.json", "2026-12-26", "2027-02-12"), "T10"),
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
    assert open_rules(trade(*small, edits=[bonus]), "HCG") == set()
    move = trade(*small, edits=[("salaries.csv", "9055,active,4900000,248842", "9055,active,4900000,248843")])
    assert (check(move, "HCG")["result"], open_rules(move, "HCG")) == ("unclear", {"M9"})


COMBINE = ("Goats", "9052, 9054", "Foxes", "9036, 9042")  # $19M and $9M for $24M and $3M


def test_a_recent_arrival_can_be_swapped_but_not_combined(trade):
    room = ("salaries.csv", "RDG,2026-27,9050,active,35000000", "RDG,2026-27,9050,active,34000000")
    move = trade(*COMBINE, edits=[room])
    assert (check(move, "RDG")["way"], team(move, "RDG")["locks"]["line"]) == (["T4"], SECOND)
    move = trade(*COMBINE, edits=[facts("9052", combine_from="2027-02-03")])
    assert open_rules(move, "RDG") == {"T13"}
    alone = trade("Goats", "9052", "Foxes", "9037")
    assert open_rules(alone, "RDG") == set()


def test_combining_two_minimum_players_outside_the_open_weeks_is_not_checked_yet(trade):
    sides = ("Miners", "9028, 9029, 9030", "Herons", "9068")  # $7.9M of small deals for one $9M player
    edits = [("salaries.csv", "HCM,2026-27,9020,active,,", "HCM,2026-27,9020,active,1000000,")]
    assert check(trade(*sides, edits=edits), "HCM")["way"] == ["T1"]
    early = [
        ("league.json", "2026-12-26", "2026-12-14"),
        ("hard_caps.csv", "bigger matching rule in a trade,2026-12-15", "bigger matching rule in a trade,2026-12-10"),
    ]
    assert "L3" in open_rules(trade(*sides, edits=early), "HCM")


def test_a_way_we_do_not_look_for_yet_is_named(trade):
    move = trade("Gulls", "nothing", "Goats", "9055")  # $4,000,000 fits a $6,500,000 trade exception
    assert (check(move, "HCG")["result"], open_rules(move, "HCG")) == ("unclear", {"T3", "T8"})
    move = trade("Foxes", "nothing", "Goats", "9058")  # on a minimum deal, and the Foxes have no exceptions
    assert check(move, "LKF")["result"] == "unclear" and "T7" in open_rules(move, "LKF")


def test_no_exception_can_help_with_a_player_who_is_too_expensive(trade):
    """The Herons' exceptions hold $3,000,000 and $1,000,001, and they are $4,000,000 under the cap."""
    move = trade("Herons", "nothing", "Goats", "9054")  # $9,000,000
    assert check(move, "PNH")["result"] == "broken"
    assert team(move, "PNH")["fix"] == {
        **{"take_back_less": 9 * M, "or_send_more": 4_375_000, "at_least": False},
        "smaller_change_by": ["T6", "T8"],  # they could cover part of it
    }
    move = trade("Herons", "nothing", "Goats", "9056")  # $4,000,000
    assert open_rules(move, "PNH") >= {"T6"}


# Moves and names


@pytest.mark.parametrize(
    ("typed", "rules"),
    [("2029 first", {"P5"}), ("Foxes 2nd round pick", {"P5"}), ("cash", {"M4", "L11"}), ("$1,000,000", {"M4", "L11"})],
)
def test_picks_and_cash_are_not_checked_yet(trade, typed, rules):
    move = trade("Gulls", f"9006, {typed}", "Goats", "9053")
    assert (move["verdict"], open_rules(move)) == ("can't tell", rules)


def test_a_team_that_sends_nothing_gives_cant_tell(trade):
    move = trade("Foxes", "9043", "Goats", "nothing")
    assert move["verdict"] != "legal"
    assert open_rules(move) == {"X12"}


def test_the_word_pick_never_means_a_player_called_pickett(trade):
    edits = [("players.csv", "9006,Jasper Fairweather", "9006,Jalen Pickett")]
    move = trade("Gulls", "pick, 9010", "Goats", "9055", edits=edits)
    assert [player["player"] for player in team(move, "HCG")["sends"]] == ["9010"]
    assert open_rules(move) == {"P5"}


@pytest.mark.parametrize("kind", ["sign", "waive", "claim", "extend", "sign-and-trade"])
def test_other_moves_say_they_are_not_checked_yet(ask, words, kind):
    (move,) = ask(kind, "Gulls", "9001")["moves"]
    assert move["verdict"] == "can't tell" and "we don't check" in move["unclear"][0]["what"]
    assert "Not checked yet" in words(kind)


def test_three_teams_are_not_checked_yet(ask):
    (move,) = ask("trade", "Gulls", "9001", "Foxes", "9033", "Goats", "9048")["moves"]
    assert (move["verdict"], move["rules"]) == ("can't tell", ["T18", "T19"])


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
    folder = league(*facts("9053", trade_bonus="15", can_veto=""))
    said = words("trade", *SWAP, "--data", folder)
    assert "CAN'T TELL, checked" in said
    assert "Not checked yet: Abner Whitlock gets a bonus if he's traded" in said
    assert "We don't know whether Abner Whitlock can block a trade (rule T14)." in said
