"""A protected pick that turns into cash if it stays (rules L11 and M4), asked through the command line.

The cash counts in full on the day of the trade: cbaguide ("Conditional Cash-in-Trade"), Larry Coon's CBA FAQ (question
98) and Hoops Rumors' cash list for 2021/22. The limit for 2026-27 is $8,495,000 each way. That such a promise locks the
sender under the second apron ($221,686,000) is our own reading of the CBA, so an answer that needs it is "we say".
"""

import pytest
from conftest import NOBODY_IN
from test_trade import check, open_rules, team
from test_trade_cash import SENT as GULLS_SENT
from test_trade_cash import SOURCE, cash
from test_trade_cash import trade as paying  # noqa: F401  (the same trade, after some payments)
from test_trade_fallback_picks import holds, league  # noqa: F401  (every team has its own picks for 2029 to 2033)

FOXES, GULLS, GOATS, HERONS = "LKF", "HCG", "RDG", "PNH"
PICK = "2029 first top-4 protected"
SENT, GOT = "2026-08-15,LKF,HCM,7495000,", "2026-08-15,HCM,PNH,7495000,"


def sides(typed):
    return "Foxes", typed, "Herons", "9063"


def sent(move, id_=FOXES):
    return team(move, id_)["sends_assets"]


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        (f"{PICK}, then $1,000,000", "$1,000,000 in cash"),
        (f"{PICK} then $1,000,000", "$1,000,000 in cash"),
        (f"{PICK}, otherwise $1,000,000", "$1,000,000 in cash"),
        (f"{PICK} otherwise $1 million in cash", "$1,000,000 in cash"),
        (f"{PICK}, if not $1,000,000 instead", "$1,000,000 in cash"),
        (f"{PICK}, then it becomes $1,000,000", "$1,000,000 in cash"),
        (f"{PICK}, turns into $1,000,000", "$1,000,000 in cash"),
        (f"{PICK} to the Herons, then $1,000,000 to the Herons", "$1,000,000 in cash"),
        (f"{PICK}, then $1,000,000, then nothing", "$1,000,000 in cash"),
        (f"{PICK}, then cash considerations", "cash"),
        (f"{PICK}, then 2030 second and $2,000,000", "2030 second and $2,000,000 in cash"),
        (f"{PICK}, then 2030 second, and $2,000,000", "2030 second and $2,000,000 in cash"),
        (f"{PICK}, then $2,000,000 and 2030 second", "2030 second and $2,000,000 in cash"),
        (f"{PICK}, then 2030 and 2031 seconds and $1,000,000", "2030 second, 2031 second and $1,000,000 in cash"),
        (f"{PICK}, then 2030 second top-40 protected, then $5", "2030 second, top-40 protected, then $5 in cash"),
    ],
)
def test_the_ways_to_write_it(trade, typed, name):
    (found,) = sent(trade(*sides(typed)))
    assert found["name"] == f"2029 first, top-4 protected, then {name}"


def test_cash_after_a_comma_goes_either_way(trade):
    move = trade(*sides(f"{PICK}, then 2030 second, $2,000,000"))
    assert [a["name"] for a in sent(move)] == [
        f"{PICK.replace(' top', ', top')}, then 2030 second",
        "$2,000,000 in cash",
    ]


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("2029 first, then $1,000,000", "has no protection, so it always goes"),
        (f"{PICK}, then $1,000,000, then 2031 second", "nothing can come after cash"),
        (f"{PICK}, then 2030 second top-40 protected and $1,000,000", "a protected pick and cash in one step"),
        ("2029 first swap top-4 protected, then $1,000,000", "has a swap and something that comes after it"),
        (f"{PICK}, then $1.50", "Use whole dollars"),
        (f"{PICK}, then $1,000,000 if the Foxes make the playoffs", "Cash can only wait for a protected pick"),
        (f"{PICK}, then $1,000,000 unless he plays 50 games", "Cash can only wait for a protected pick"),
        ("$1,000,000 if the 2027 first stays", "Cash can only wait for a protected pick"),
        ("$1,000,000 if they make the playoffs", "Cash can only wait for a protected pick"),
        ("$1,000,000, then 2029 first", "Cash can only wait for a protected pick"),
        ("$1,000,000, or 2029 first", "Cash can only wait for a protected pick"),
        ("cash, otherwise a 2029 first", "Cash can only wait for a protected pick"),
        (f"{PICK}, then $1,000,000 when the Gulls win 50 games", "Cash can only wait for a protected pick"),
        (f"{PICK}, then $1,000,000 depending on wins", "Cash can only wait for a protected pick"),
        ("2029 first or $1,000,000", "Cash can only wait for a protected pick"),
        ("2029 first, or $1,000,000", "Cash can only wait for a protected pick"),
        (f"{PICK}, $1,000,000 as a backup", "Cash can only wait for a protected pick"),
    ],
)
def test_what_cannot_be_typed_is_asked_about(ask, league, typed, problem):  # noqa: F811
    (question,) = ask("trade", *sides(typed), "--data", league.folder, code=1)["questions"]
    assert problem in question["problem"]


@pytest.mark.parametrize("then", ["then {}", "then 2030 second and {}"])
@pytest.mark.parametrize(
    ("paid", "breaks", "said"),
    [
        (SENT, FOXES, "the Foxes can send $1,000,000 more in cash this season, and this trade sends $1,000,001"),
        (GOT, HERONS, "the Herons can get $1,000,000 more in cash this season, and this trade gives them $1,000,001"),
    ],
)
def test_it_counts_in_full_on_the_day_of_the_trade(paying, then, paid, breaks, said):  # noqa: F811
    exact = paying(*sides(f"{PICK}, {then.format('$1,000,000')}"), paid=[paid])
    assert (cash(exact, breaks)["result"], cash(exact, breaks)["left_after"]) == ("pass", 0)
    over = paying(*sides(f"{PICK}, {then.format('$1,000,001')}"), paid=[paid])
    assert (over["verdict"], cash(over, breaks)["what"]) == ("not legal", said)


def test_it_is_added_to_the_other_cash_in_the_trade(paying):  # noqa: F811
    move = paying(*sides(f"{PICK}, then $600,000, $400,001"), paid=[SENT])
    assert (cash(move, FOXES)["over_by"], cash(move, FOXES)["only_if_a_pick_stays"]) == (
        1,
        {"amount": 600_000, "several": False},
    )


@pytest.mark.parametrize(("amount", "verdict"), [("$500,000", "likely legal"), ("$1,500,000", "likely not legal")])
def test_one_source_on_an_earlier_payment_matters_the_same(paying, amount, verdict):  # noqa: F811
    move = paying("Gulls", f"9006, 2029 second top-40 protected, then {amount}", "Goats", "9053", paid=[
        "2026-08-15,HCG,PNH,6895000,", "2026-09-15,HCG,LKF,600000,news story",
    ])  # fmt: skip
    assert (move["verdict"], team(move, GULLS)["rests_on"][0]["figure"]["links"]) == (verdict, [SOURCE])


def test_without_an_amount_it_says_how_much_is_left(paying):  # noqa: F811
    move = paying("Gulls", "9006, 2029 second top-40 protected, then cash", "Goats", "9053", paid=[GULLS_SENT])
    assert (move["verdict"], open_rules(move, GULLS), open_rules(move, GOATS)) == ("can't tell", {"L11"}, {"L11"})
    assert [cash(move, id_)["left"] for id_ in (GULLS, GOATS)] == [1_000_000, 8_495_000]


def test_the_part_we_know_can_be_over_the_limit_by_itself(paying):  # noqa: F811
    move = paying(*sides(f"{PICK}, then $1,000,001 and cash"), paid=[SENT])
    assert (move["verdict"], cash(move, FOXES)["over_by"]) == ("not legal", 2)


def test_a_choice_of_picks_keeps_the_cash(ask, league):  # noqa: F811
    """The Foxes don't have their own 2030 first, and hold two others."""
    for edit in (("picks.csv", "LKF,2030,1,LKF", "LKF,2030,1,HCG"), holds("HCM,2030,1"), holds("PNH,2030,1")):
        league(*edit)
    for typed, then in [
        (f"{PICK}, then 2030 first and $1,000,000", "then 2030 first from the Miners and $1,000,000 in cash"),
        ("2030 first top-4 protected, then $1,000,000", "then $1,000,000 in cash"),
    ]:
        (question,) = ask("trade", *sides(typed), "--data", league.folder, code=1)["questions"]
        picked = question["options"][0]["id"]
        (move,) = ask("trade", *sides(picked), "--data", league.folder)["moves"]
        assert sent(move)[0]["name"].endswith(then)


# The pick


@pytest.mark.parametrize(
    "pick",
    [
        PICK,
        "2028 first top-10 protected",
        "2027 first top-14 protected",
        "2034 first top-4 protected",
        "2029 first from the Goats top-4 protected",
        "2032 first top-12 protected",
    ],
)
def test_the_pick_rules_say_the_same_without_the_cash(trade, pick):
    def picks(typed):
        found = team(trade("Foxes", f"Vanterpool, {typed}", "Gulls", "Cormac Thistlewood"), FOXES)["checks"]
        return [c for c in found if c["about"] == "draft pick"]

    assert picks(pick) == picks(f"{pick}, then $1,000,000") != []


def test_every_way_it_can_turn_out_is_listed(trade):
    (found,) = sent(trade(*sides(f"{PICK}, then 2030 second top-40 protected, then $1,000,000")))
    assert found["ways"] == [["2029 first"], ["2030 second"], ["$1,000,000 in cash"]]
    (found,) = sent(trade(*sides(f"{PICK}, then 2030 second and $1,000,000")))
    assert found["ways"] == [["2029 first"], ["2030 second", "$1,000,000 in cash"]]


def test_the_cap_sheet_says_what_is_owed_if_it_stays(ask, league):  # noqa: F811
    def terms(typed, year):
        both = "Foxes", f"Vanterpool, {typed}", "Gulls", "Cormac Thistlewood"
        sheets = ask("trade", *both, "--data", league.folder)["cap_sheets"]
        (foxes,) = [s for s in sheets if s["team"]["id"] == FOXES]
        return [p["terms"] for p in foxes["picks"]["depends"] if p["year"] == year]

    first = "The Gulls get it unless it lands 1-4. Then the Foxes keep it and owe $1,000,000 in cash."
    assert terms(f"{PICK}, then $1,000,000", 2029) == [first]
    assert terms(f"{PICK}, then 2030 second top-40 protected, then $1,000,000", 2030) == [
        "The Gulls get it only if the 2029 first from the Foxes lands 1-4, unless this one lands 31-40. Otherwise the "
        "Foxes keep it. If this one stays too, the Foxes owe $1,000,000 in cash."
    ]


def test_a_first_given_for_a_pick_that_may_turn_into_cash_gives_cant_tell(trade):
    """No source says if a first can go for cash and other picks (rule P6), and this is a promise of both."""
    move = trade("Foxes", "2029 first", "Herons", "2029 second top-40 protected, then $1,000,000")
    assert "P6" in open_rules(move, FOXES)


# Dealing with two teams (rule T19)


THREE = ("Goats", "9053 to Gulls, 9055 to Herons", "Herons", "9070 to Goats")


def gulls_and_herons(trade, typed):
    """The Gulls deal with the Goats for sure. What is typed here is all they have with the Herons."""
    return trade("Gulls", f"9006 to Goats, {typed}", *THREE)


@pytest.mark.parametrize(
    ("typed", "result", "called"),
    [
        ("2027 second top-40 protected to Herons, then $1,100,000", "pass", ["T19-promised-cash"]),
        ("2027 second top-40 protected to Herons, then $1,099,999", "we say broken", ["T19-pick-that-might-not-go"]),
        ("2027 second top-40 protected to Herons, then cash", "unclear", []),
        ("2027 second top-40 protected to Herons, then $600,000, $500,000 to Herons", "pass", ["T19-promised-cash"]),
        (
            "2027 second top-40 protected to Herons, then $600,000, $499,999 to Herons",
            "we say broken",
            ["T19-pick-that-might-not-go"],
        ),
        ("2027 second top-40 protected to Herons, then $1,100,000, cash to Herons", "unclear", []),
        ("2027 second top-40 protected to Herons, then $1,000,000, $1,100,000 to Herons", "pass", []),
    ],
)
def test_a_pick_or_enough_cash_counts_as_dealing_with_a_team_by_our_reading(trade, typed, result, called):
    """$1,100,000 is cbaguide's least cash between two teams. Either the pick goes or that much does."""
    found = check(gulls_and_herons(trade, typed), GULLS, "touch")
    assert (found["result"], found["leans"]) == (result, called)


def test_enough_promised_cash_is_we_say_legal_and_says_why(trade):
    move = gulls_and_herons(trade, "2027 second top-40 protected to Herons, then $1,100,000")
    assert move["verdict"] == "we say legal"
    assert [call["id"] for call in move["leans"]] == ["T19-promised-cash"]


def test_when_older_terms_can_take_the_pick_neither_may_go(trade):
    """If the Foxes get it under older terms, the Herons get no pick, and it never stayed, so maybe no cash either."""
    older = [("picks.csv", "HCG,2027,2,HCG,,,", "HCG,2027,2,,HCG LKF,The Foxes get it if it lands 41-60,")]
    typed = "9006 to Goats, 2027 second top-40 protected to Herons, then $1,100,000"
    move = trade("Gulls", typed, *THREE, edits=older)
    found = check(move, GULLS, "touch")
    assert (found["result"], found["leans"], move["verdict"]) == ("unclear", [], "can't tell")


def test_without_our_call_enough_promised_cash_is_a_question(trade, change_leans):
    change_leans(lambda lean: lean.update(agreed=None) if lean["id"] == "T19-promised-cash" else None)
    move = gulls_and_herons(trade, "2027 second top-40 protected to Herons, then $1,100,000")
    assert (check(move, GULLS, "touch")["result"], open_rules(move, GULLS)) == ("unclear", {"T19"})


# The lock under the second apron (rule M4)

PROMISE = "9053, 2029 second top-40 protected, then $1,000,000"


def goats_end(over):
    """After sending 9053 for 9006 the Goats are this far over the second apron. In the made-up league they'd be
    $999,999 under it. 9054, who stays, makes up the difference."""
    return [("salaries.csv", "9054,active,9000000", f"9054,active,{9_000_000 + 999_999 + over}")]


@pytest.mark.parametrize(("over", "verdict"), [(0, "legal"), (1, "we say not legal")])
def test_a_promise_keeps_the_sender_under_the_second_apron_by_our_reading(trade, over, verdict):
    move = trade("Goats", PROMISE, "Gulls", "9006", edits=goats_end(over))
    goats = team(move, GOATS)
    assert (move["verdict"], goats["cash_lock"]["by_promise"], goats["cash_lock"]["new"]) == (verdict, True, True)
    assert [call["id"] for call in move["leans"]] == ["M4-promised-cash"] * over
    assert check(move, GOATS, "hard cap")["over_by"] == over if over else "legal" in move["verdict"]
    assert team(move, GULLS)["cash_lock"] is None


@pytest.mark.parametrize(("over", "verdict", "asks"), [(0, "legal", set()), (1, "can't tell", {"M4"})])
def test_without_our_call_only_a_team_over_the_line_is_a_question(trade, change_leans, over, verdict, asks):
    change_leans(lambda lean: lean.update(agreed=None) if lean["id"] == "M4-promised-cash" else None)
    move = trade("Goats", PROMISE, "Gulls", "9006", edits=goats_end(over))
    assert (move["verdict"], open_rules(move, GOATS)) == (verdict, asks)


def test_cash_that_goes_for_sure_locks_it_without_a_doubt(trade):
    move = trade("Goats", f"{PROMISE}, $1,000,000", "Gulls", "9006", edits=goats_end(1))
    assert (move["verdict"], team(move, GOATS)["cash_lock"]["by_promise"]) == ("not legal", False)


def test_a_lock_from_matching_is_still_said(trade):
    """The Herons combine two players, which locks them for sure. The promise can't hide that."""
    combined = ("Herons", "9063, 9064{}", "Goats", "9048")
    plain, promised = (
        trade(*[side.format(more) for side in combined]) for more in ("", ", 2029 second top-40 protected, then $5")
    )
    assert team(promised, HERONS)["locks"] == team(plain, HERONS)["locks"]


QUIMBY = [
    ("on_waivers.csv", "9104,active,4200000,0,0,,yes,,,no", "9104,active,2449421,0,0,,yes,,,yes"),
]
# 9042 now makes as much as 9055, plus a $1 bonus he isn't expected to earn. That counts for the aprons, not matching.
BONUS = [
    ("salaries.csv", "9041,active,5000000", "9041,active,4000000"),  # keeps the Foxes on their own line
    ("salaries.csv", "9042,active,3000000,0", "9042,active,4000000,1"),
    (
        "bonuses.csv",
        "9002,2026-27,500000,no",
        "9042,2026-27,1,no,no,none,yes,All-Defense,made up\n9002,2026-27,500000,no",
    ),
]


@pytest.mark.parametrize(
    ("later", "edits"),
    [
        (["sign", "Goats", "9102", "minimum", "1"], []),
        (["claim", "Goats", "Quimby"], QUIMBY),
        (["trade", "Goats", "9055", "Foxes", "9042"], BONUS),
    ],
)
def test_the_lock_holds_every_later_move_by_our_reading(plan, later, edits):
    """After the promise the Goats are exactly on the line, so nobody who costs a dollar more can come in."""
    without = plan(["trade", "Goats", "9053", "Gulls", "9006"], later, edits=goats_end(0) + edits)
    assert [move["verdict"] for move in without["moves"]] == ["legal", "legal"]
    answer = plan(["trade", "Goats", PROMISE, "Gulls", "9006"], later)
    assert [move["verdict"] for move in answer["moves"]] == ["legal", "we say not legal"]
    (goats,) = [s for s in answer["cap_sheets"] if s["team"]["id"] == GOATS]
    assert (goats["hard_cap"]["status"], goats["hard_cap"]["by_promise"]) == ("not locked", True)


@pytest.mark.parametrize(
    ("pick", "verdict"), [("", "not legal"), ("2029 second top-40 protected, then ", "we say not legal")]
)
@pytest.mark.parametrize("over", [0, 1])
def test_after_the_season_the_lock_holds_next_season_too(ask, words, league, pick, verdict, over):  # noqa: F811
    """The next trade is plain matching, and leaves the Gulls that much over next season's second apron (rule L1)."""
    league("league.json", '"2026-12-26"', '"2027-04-12"')
    with (league.folder / "postseason.csv").open("a") as file:
        file.write(NOBODY_IN)
    for team_, player, pay_next in (("HCG", "9014", 2_000_000), ("RDG", "9058", 2_449_421)):
        row = f"{team_},2026-27,{player},active,2449421,0,0,,yes,,,made up\n"
        league("salaries.csv", row, row + row.replace("2026-27", "2027-28").replace("2449421", str(pay_next)))
    # Next season the Gulls pay $62,800,000 besides Applewhite, and get $2,449,421 in the second trade
    row = "HCG,2027-28,9001,active,"
    league("salaries.csv", row + "50400000", row + str(221_686_000 + over - 62_800_000 - 2_449_421))
    first = ["trade", "Gulls", f"{pick}$200,000", "Herons", "2028 second"]
    later = ["then", "trade", "Gulls", "9014", "Goats", "9058"]
    typed = ["scenario", *first, *later, "--on", "2027-04-12", "--data", league.folder]
    second = ask(*typed)["moves"][1]
    assert second["verdict"] == (verdict if over else "legal")
    if over:
        (check_,) = [c for c in team(second, GULLS)["checks"] if c["about"] == "next season"]
        assert (check_["over_by"], check_["by_promise"]) == (1, bool(pick))
        why = "it promised cash, so it has to be" if pick else "it is already locked"
        assert f"NOT LEGAL: {why} under the second apron next season too, and would be $1 over it" in words(*typed)


def test_a_player_told_to_give_up_a_bonus_only_by_our_reading(trade, words, league):  # noqa: F811
    """9006 has a trade bonus and the Goats would be exactly on the line without it."""
    edits = [*goats_end(0), ("trade_facts.csv", "9006,no,0,0,", "9006,no,0,10,")]
    plain = trade("Goats", "9053", "Gulls", "9006", edits=edits)
    assert plain["conditions"] == []
    move = trade("Goats", PROMISE, "Gulls", "9006")
    assert [(c["rule"], c["by_promise"]) for c in move["conditions"]] == [("T9", True)]
    said = words("trade", "Goats", PROMISE, "Gulls", "9006", "--data", league.folder)
    assert "needed only by our reading that promised cash locks a team (rule M4)" in said


def after_the_season(league, applewhite, checking=""):  # noqa: F811
    """April 12, with 9006 and 9053 on $12,000,000 both seasons. Applewhite makes this much next season."""
    league("league.json", '"2026-12-26"', '"2027-04-12"')
    with (league.folder / "postseason.csv").open("a") as file:
        file.write(NOBODY_IN)
    for team_, player, now in (("HCG", "9006", 12_000_000), ("RDG", "9053", 13_000_000)):
        row = f"{team_},2026-27,{player},active,{now},0,0,,yes,,,made up\n"
        both = [row.replace(str(now), "12000000").replace("2026-27", s) for s in ("2026-27", "2027-28")]
        league("salaries.csv", row, "".join(both))
    row = "HCG,2027-28,9001,active,"
    league("salaries.csv", f"{row}50400000,0,0,,yes,,", f"{row}{applewhite},0,0,,yes,{checking},")


SWAP_WITH_PROMISE = ("trade", "Gulls", "9006, 2029 second top-40 protected, then $1,000,000", "Goats", "9053")
# The Gulls pay $62,800,000 besides Applewhite next season, and get $12,000,000
ON_THE_LINE = 221_686_000 - 62_800_000 - 12_000_000


@pytest.mark.parametrize(("checking", "verdict"), [("", "legal"), ("BALLDONTLIE", "likely legal")])
def test_unconfirmed_pay_that_could_break_next_seasons_line_is_named(ask, league, checking, verdict):  # noqa: F811
    """The promise brings the line in only by our reading, and their total passes. Pay that's further off wouldn't."""
    after_the_season(league, ON_THE_LINE - 20_000_000, checking)
    (move,) = ask(*SWAP_WITH_PROMISE, "--on", "2027-04-12", "--data", league.folder)["moves"]
    named = [fact["what"] for fact in team(move, GULLS)["rests_on"]]
    assert (move["verdict"], len(named)) == (verdict, bool(checking))


def test_a_bonus_given_up_for_next_seasons_line_is_by_our_reading_too(ask, words, league):  # noqa: F811
    after_the_season(league, ON_THE_LINE)
    league("trade_facts.csv", "9053,no,0,0,", "9053,no,0,10,")
    typed = [*SWAP_WITH_PROMISE, "--on", "2027-04-12", "--data", league.folder]
    (move,) = ask(*typed)["moves"]
    assert [(c["rule"], c["by_promise"]) for c in move["conditions"]] == [("T9", True)]
    assert "needed only by our reading that promised cash locks a team (rule M4)" in words(*typed)


def placed_terms(ask, league, typed):  # noqa: F811
    answer = ask("trade", "Foxes", typed, "Herons", "2031 second", "--data", league.folder)
    (foxes,) = [s for s in answer["cap_sheets"] if s["team"]["id"] == FOXES]
    return [p["terms"] for part in ("owns", "owes", "depends", "unclear") for p in foxes["picks"][part] if p["terms"]]


def test_a_pick_on_older_terms_still_names_the_cash(ask, league):  # noqa: F811
    league("picks.csv", "LKF,2030,2,LKF,,", "LKF,2030,2,,HCM LKF,Miners get it at 31-35")
    terms = placed_terms(ask, league, f"{PICK}, then 2030 second top-40 protected, then $1,000,000")
    assert any(
        "That counts only if it would have gone to the Foxes. If this one stays too, the Foxes owe $1,000,000 in cash."
        in one
        for one in terms
    )


# Words


def test_it_in_words(words, league):  # noqa: F811
    typed = f"9006, {PICK}, then 2030 second and $1,000,000"
    league(
        "hard_caps.csv",
        "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06",
        "HCG,2026-27,none,,,",
    )
    said = words("trade", "Gulls", typed, "Goats", "9053", "--data", league.folder)
    for line in [
        "The 2029 first stays if it lands 1-4. Then the 2030 second and $1,000,000 in cash go instead.",
        "The $1,000,000 only goes if the pick stays, but it counts in full now, even if it's never paid (rule L11).",
        "After this it can send $7,495,000 more in cash this season (rule L11).",
        "After this it can get $7,495,000 more in cash this season (rule L11).",
        "By our reading, promising cash like that locks a team under the second apron for the rest of the season",
        "That isn't confirmed.",
    ]:
        assert line in said
    said = words("trade", *sides(f"{PICK}, then $1,000,000"), "--data", league.folder)
    assert "The 2029 first stays if it lands 1-4. Then $1,000,000 in cash goes instead." in said


def test_a_team_over_the_line_in_words(words, league):  # noqa: F811
    league(*goats_end(1)[0])
    said = words("trade", "Goats", PROMISE, "Gulls", "9006", "--data", league.folder)
    assert "WE SAY NOT LEGAL: it promised cash, so it has to be under the second apron, and would be $1 over it" in said
    assert "What would settle it:" in said


def test_the_lock_in_the_table_after_several_moves(words, league):  # noqa: F811
    moves = ["trade", "Goats", PROMISE, "Gulls", "9006", "then", "waive", "Goats", "9055"]
    said = words("scenario", *moves, "--data", league.folder)
    assert "no line     we say second apron" in said


def test_two_promises_in_words(words, league):  # noqa: F811
    typed = f"{PICK}, then $1,000,000, 2031 second top-40 protected, then $2,000,000"
    said = words("trade", *sides(typed), "--data", league.folder)
    assert "The $3,000,000 only goes in full if each of those picks stays, but it counts in full now" in said
    assert "counted again if that pick is traded on. Only cbaguide says it is (rule L11)" in said
