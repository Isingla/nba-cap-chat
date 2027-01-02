"""Rule L12: a player with a new extension of his rookie deal counts as two numbers until it starts on July 1.

Amounts are worked out by hand. Gideon Silverthorn (9039, on the Foxes) is paid $8,000,000, and his extension is
$142,000,000 over five seasons: $150,000,000 over six seasons is $25,000,000.
"""

import pytest

HIM = "9039"
SALARY = f"LKF,2026-27,{HIM},active,8000000,0,0,,yes"
ROW = f"{HIM},2027-28,24482759,142000000,5,0,,,made up"


def extended(**changed):
    """Another extension for him."""
    names = "player_id starts first_pay total seasons trade_bonus most_this_season going_by source".split()
    row = dict(zip(names, ROW.split(","), strict=True)) | changed
    return "rookie_extensions.csv", ROW, ",".join(f'"{v}"' if "," in v else v for v in map(str, row.values()))


def paid(now):
    return "salaries.csv", SALARY, SALARY.replace("8000000", str(now))


def side(move, team):
    return next(one for one in move["teams"] if one["team"]["id"] == team)


def match(move, team):
    return side(move, team)["checks"][0]


def test_he_counts_as_this_season_for_one_team_and_the_average_for_the_other(trade):
    """$10,000,000 and $140,000,000 over five seasons is $150,000,000 over six."""
    move = trade("Foxes", HIM, "Goats", "9054", edits=[paid(10_000_000), extended(total=140_000_000)])
    assert match(move, "LKF")["sends"] == 10_000_000
    assert match(move, "RDG")["takes_back"] == 25_000_000
    assert match(move, "RDG")["result"] == "broken"
    assert move["verdict"] == "not legal"


# How the average is worked out. Next season's cap is taken as $172,384,000, so a maximum starts at $43,096,000


@pytest.mark.parametrize(
    ("now", "row", "counts"),
    [
        (10_000_000, {"total": 140_000_000}, 25_000_000),
        # raises of 8% of the first season: 5.8 times $43,096,000 is $249,956,800
        (10_000_000, {"first_pay": "25%", "total": "145%"}, 43_326_133),
        # the same share of the cap, with the seasons all alike: $43,096,000 five times
        (10_000_000, {"first_pay": "25%", "total": "125%"}, 37_580_000),
        # a start above the maximum: all of it is cut by 43,096 / 50,000, to $172,384,000
        (15_000_000, {"first_pay": 50_000_000, "total": 200_000_000}, 31_230_667),
        (15_000_000, {"first_pay": 43_096_000, "total": 200_000_000}, 35_833_333),  # exactly the maximum
        (12_000_000, {"first_pay": 18_000_000, "total": 80_000_000, "seasons": 4}, 18_400_000),
        (8_000_000, {"first_pay": 12_000_000, "total": 12_000_000, "seasons": 1}, 10_000_000),
    ],
)
def test_the_average(trade, now, row, counts):
    move = trade("Foxes", HIM, "Goats", "9054", edits=[paid(now), extended(**row)])
    assert match(move, "RDG")["takes_back"] == counts
    assert match(move, "LKF")["sends"] == now


def test_unlikely_bonuses_stay_out_of_the_average(trade):
    bonus = "salaries.csv", SALARY, SALARY.replace("8000000,0,0", "8000000,600000,0")
    assert match(trade("Foxes", HIM, "Goats", "9054", edits=[bonus]), "RDG")["takes_back"] == 25_000_000


# Whether he fits, to the dollar. The Goats start with the same $200,000,000 as the Herons' others


@pytest.fixture
def fits(one_side, league, ask):
    """The Goats' part when they get 9063 from the Herons. He is paid $8,000,000 now, and counts as $25,000,000."""

    def run(before, sends, exception=None, seasons=5, total=142_000_000, now=8_000_000, **more):
        one_side(before, sends, [now], **more)
        with (league.folder / "exceptions.csv").open("a") as file:
            file.write(f"RDG,2026-27,{exception},,made up,\n" if exception else "")
        league("trade_facts.csv", "9063,no,0,0,no,", "9063,no,0,0,yes,")
        row = f"9063,2027-28,{total // seasons},{total},{seasons},0,,,made up"
        league("rookie_extensions.csv", ROW, f"{ROW}\n{row}")
        path = league.folder / "salaries.csv"
        later = [
            f"PNH,20{y}-{y + 1},9063,active,{total // seasons},0,,,yes,,,made up\n" for y in range(27, 27 + seasons)
        ]
        path.write_text(path.read_text() + "".join(later))
        run.move = ask("trade", *one_side.sides, "--data", league.folder)["moves"][0]
        return side(run.move, "RDG")

    return run


@pytest.mark.parametrize(
    ("before", "sends", "exception", "rule"),
    [
        (190_000_000, [24_750_000], None, "T2"),  # and $250,000 more
        (190_000_000, [15_904_000], None, "T1"),  # and $9,096,000 more
        (190_000_000, [], "trade,available,24750000,2027-05-01,none,Made by trading X", "T3"),
        (140_211_000, [], None, "T6"),  # $24,750,000 under the cap of $164,961,000, and $250,000 more
    ],
)
def test_he_fits_to_the_dollar(fits, before, sends, exception, rule):
    team = fits(before, sends, exception)
    assert (team["checks"][0]["result"], team["checks"][0]["way"]) == ("pass", [rule])


@pytest.mark.parametrize(
    ("before", "sends", "exception"),
    [
        (190_000_000, [15_903_999], None),
        (190_000_000, [], "trade,available,24749999,2027-05-01,none,Made by trading X"),
        (140_211_001, [], None),
    ],
)
def test_a_dollar_short_is_not_legal(fits, before, sends, exception):
    assert fits(before, sends, exception)["checks"][0]["result"] == "broken"


def test_the_same_amount_is_enough_over_the_apron(fits):
    """Over the first apron there is no bigger rule, and no $250,000 more."""
    assert fits(240_000_000, [25_000_000])["checks"][0]["result"] == "pass"
    assert fits.move["verdict"] == "legal"


def test_a_dollar_short_of_plain_matching_over_the_apron(fits):
    assert fits(240_000_000, [24_999_999])["checks"][0]["result"] == "broken"


def test_every_total_after_the_trade_uses_what_he_is_paid(fits):
    """$190,000,000 without the $20,000,000 they send, and with his $8,000,000."""
    team = fits(190_000_000, [20_000_000], lock="first apron,T1,Bigger matching,2026-12-15")
    assert team["after"]["team_salary"]["amount"] == team["after"]["apron_salary"]["amount"] == 178_000_000
    assert fits.move["verdict"] == "legal"
    (herons,) = [one for one in fits.move["teams"] if one["team"]["id"] == "PNH"]
    assert herons["checks"][0]["sends"] == 8_000_000
    assert herons["after"]["team_salary"]["amount"] == 120_000_000


def test_a_hard_cap_goes_by_what_he_is_paid(fits):
    """$226,015,000 less the $25,000,000 they send and with his $8,000,000 is the first apron exactly. By the average
    they would be $17,000,000 more, and over it."""
    lock = "first apron,T1,Bigger matching,2026-12-15"
    team = fits(226_015_000, [25_000_000], lock=lock)
    (cap,) = [check for check in team["checks"] if check["about"] == "hard cap"]
    assert cap["result"] == "pass" and team["after"]["apron_salary"]["amount"] == 209_015_000


@pytest.mark.parametrize(("seasons", "result"), [(3, "pass"), (4, "broken")])
def test_a_mid_level_exception_needs_four_seasons_or_fewer(fits, seasons, result):
    """This season and the extension's all count. The average is $10,000,000 both times."""
    total = 10_000_000 * (seasons + 1) - 8_000_000
    team = fits(190_000_000, [], "full mid-level,available,15044000,2027-04-11,,", seasons=seasons, total=total)
    assert team["checks"][0]["result"] == result
    if result == "pass":
        assert team["checks"][0]["way"] == ["T8"]


def test_the_mid_level_is_used_at_the_average(fits):
    team = fits(190_000_000, [], "full mid-level,available,9999999,2027-04-11,,", seasons=3, total=32_000_000)
    assert team["checks"][0]["result"] == "broken"


@pytest.fixture
def with_bonuses(fits, league, one_side, ask):
    """The Goats take him into a mid-level that has this much left, for a second-round pick. He averages $10,000,000,
    and has $1,000,000 in unlikely bonuses on top."""

    def run(has):
        fits(190_000_000, [], f"full mid-level,available,{has},2027-04-11,,", seasons=3, total=32_000_000)
        league("salaries.csv", "9063,active,8000000,0,", "9063,active,8000000,1000000,")
        path = league.folder / "bonuses.csv"
        path.write_text(path.read_text() + "9063,2026-27,1000000,no,yes,finals,yes,a made-up bonus,made up\n")
        run.sides = "Goats", "2028 second", "Herons", "9063", "--data", league.folder
        (move,) = ask("trade", *run.sides)["moves"]
        return move

    return run


def test_unlikely_bonuses_likely_have_to_fit_on_top_of_the_average(with_bonuses, words):
    """Our reading of VII 8(g) and 6(e)(1). Without them he would fit."""
    move = with_bonuses(10_500_000)
    assert (move["verdict"], match(move, "RDG")["result"]) == ("likely not legal", "likely broken")
    (fact,) = [f for f in side(move, "RDG")["rests_on"] if f["rule"] == "L12"]
    assert fact["both_sides"]["for"] and fact["both_sides"]["against"]
    assert "have to fit too, on top of his average" in words("trade", *with_bonuses.sides)


@pytest.mark.parametrize(("has", "result"), [(11_000_000, "pass"), (9_999_999, "broken")])
def test_where_those_bonuses_change_nothing_the_answer_stays_firm(with_bonuses, has, result):
    move = with_bonuses(has)
    assert match(move, "RDG")["result"] == result
    assert not [fact for fact in side(move, "RDG")["rests_on"] if fact["rule"] == "L12"]


# What is left of an exception isn't settled


def test_part_of_a_saved_exception_is_left_and_we_are_not_sure_how_much(fits, one_side, words, league):
    team = fits(190_000_000, [], "trade,available,30000000,2027-05-01,none,Made by trading X")
    (piece,) = team["checks"][0]["pieces"]
    assert piece["exception"]["left"] == 5_000_000  # or $22,000,000, by what he is paid
    said = words("trade", *one_side.sides, "--data", league.folder)
    assert "We aren't sure how much is left." in said


def test_a_new_exception_from_him_is_not_sure_either(fits, one_side, words, league):
    """Over the apron $40,000,000 for him leaves $15,000,000 by the average, or $32,000,000 by what he is paid."""
    team = fits(240_000_000, [40_000_000])
    (made,) = team["checks"][0]["new_exceptions"]
    assert (made["amount"], made["not_sure_because_of"]) == (15_000_000, ["Leopold Marchbanks"])
    assert "We aren't sure how big it is." in words("trade", *one_side.sides, "--data", league.folder)


def test_a_bonus_that_may_be_likely_counts_in_full_for_the_mid_level_if_it_is_not(fits, league, one_side, ask):
    """He is paid $8,000,000 with $1,000,000 of it a bonus, and the average of four seasons is $10,000,000. If the bonus
    isn't likely any more, that is $9,750,000 and $1,000,000 on top."""
    kind = "full mid-level,available,10500000,2027-04-11,,"
    assert fits(190_000_000, [], kind, seasons=3, total=32_000_000)["checks"][0]["result"] == "pass"
    path = league.folder / "bonuses.csv"
    path.write_text(path.read_text() + "9063,2026-27,1000000,yes,,,no,a made-up bonus,made up\n")
    league("trade_facts.csv", "9063,no,0,", "9063,no,1000000,")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert match(move, "RDG")["result"] == "unclear"


# The Goats' exception is made $27,000,000, and they are far under the first apron
BIG_EXCEPTION = [
    ("exceptions.csv", "RDG,2026-27,trade,available,2000000", "RDG,2026-27,trade,available,27000000"),
    ("salaries.csv", "RDG,2026-27,9048,active,55000000", "RDG,2026-27,9048,active,25000000"),
]
INTO_IT = ["trade", "Foxes", HIM, "Goats", "2027 second"]


def test_the_next_move_knows_that_the_rest_of_the_exception_is_not_sure(plan):
    """$2,000,000 of it is left, or $19,000,000, and the next player is paid $3,612,737."""
    moves = plan(INTO_IT, ["trade", "Herons", "9070", "Goats", "2028 second"], edits=BIG_EXCEPTION)["moves"]
    assert moves[0]["verdict"] == "legal"
    rests_on = side(moves[1], "RDG")["rests_on"]
    assert moves[1]["verdict"] == "likely not legal" and any("exception" in fact["what"] for fact in rests_on)


def test_the_table_at_the_end_does_not_give_that_amount_as_sure(league, words):
    for edit in BIG_EXCEPTION:
        league(*edit)
    said = words("scenario", *INTO_IT, "then", "waive", "Goats", "9055", "--data", league.folder)
    assert "$2,000,000, not sure" in said.split("Trade exception (Made by")[-1]


def test_the_table_does_not_say_for_sure_that_it_is_used_up(league, words):
    """At his average all $25,000,000 of it is gone. At his pay $17,000,000 is left."""
    league(BIG_EXCEPTION[0][0], BIG_EXCEPTION[0][1], BIG_EXCEPTION[0][2].replace("27000000", "25000000"))
    league(*BIG_EXCEPTION[1])
    said = words("scenario", *INTO_IT, "then", "waive", "Goats", "9055", "--data", league.folder)
    assert "used up, not sure" in said.split("Trade exception (Made by")[-1]


# A trade bonus in the extension


def likely(move, team="RDG"):
    return [fact for fact in side(move, team)["rests_on"] if fact["rule"] == "L12"]


def test_without_a_trade_bonus_the_answer_is_firm(trade):
    move = trade("Foxes", HIM, "Goats", "9054")
    assert move["verdict"] == "not legal" and not likely(move)


TWENTY_FIVE = "salaries.csv", "9051,active,26000000", "9051,active,25000000"  # what the Goats send for him
BONUS = {"trade_bonus": "15", "most_this_season": 8_000_000}


def at_the_most(**row):
    return extended(**BONUS | row)


def test_a_bonus_that_has_no_room_is_named_and_makes_the_answer_likely(fits, one_side, league, ask, words):
    fits(190_000_000, [24_750_000])
    assert fits.move["verdict"] == "legal"
    league("rookie_extensions.csv", "28400000,142000000,5,0,,", "28400000,142000000,5,15,8000000,")
    asked = ("trade", *one_side.sides, "--data", league.folder)
    (move,) = ask(*asked)["moves"]
    assert move["verdict"] == "likely legal"
    (fact,) = likely(move)
    assert "trade bonus" in fact["what"] and fact["both_sides"]
    assert side(move, "RDG")["after"]["apron_salary"]["amount"] == 173_250_000  # nothing was added
    assert "trade bonus in Leopold Marchbanks's new extension adds nothing" in words(*asked)


def test_a_trade_that_fails_by_the_average_is_likely_not_legal_with_such_a_bonus(trade):
    """Here only the Goats' money is wrong: the Foxes get $8,000,000 for $8,000,000."""
    eight = "salaries.csv", "9054,active,9000000", "9054,active,8000000"
    firm = trade("Foxes", HIM, "Goats", "9054", edits=[eight])
    assert match(firm, "LKF")["result"] == "pass" and firm["verdict"] == "not legal"
    move = trade("Foxes", HIM, "Goats", "9054", edits=[at_the_most()])
    assert move["verdict"] == "likely not legal" and likely(move)


def test_a_broken_date_is_still_not_legal_with_such_a_bonus(trade):
    wait = ("trade_facts.csv", "9039,no,0,0,yes,none,,", "9039,no,0,0,yes,2027-02-01,T11,")
    assert trade("Foxes", HIM, "Goats", "9054", edits=[at_the_most(), wait])["verdict"] == "not legal"


@pytest.mark.parametrize(
    "row",
    [
        {"trade_bonus": "15", "most_this_season": 9_000_000},  # $1,000,000 of room
        {"trade_bonus": "15", "most_this_season": ""},
        {"trade_bonus": "", "most_this_season": 9_000_000},
    ],
)
def test_a_bonus_with_room_left_is_cant_tell_where_it_could_change_the_answer(trade, row):
    """The Goats match to the dollar without it: $25,000,000 for $25,000,000 and over the first apron."""
    edits = [("salaries.csv", "9048,active,55000000", "9048,active,75000000"), TWENTY_FIVE, extended(**row)]
    move = trade("Foxes", HIM, "Goats", "9051", edits=edits)
    found = [d for d in side(move, "RDG")["unclear"] if d["rule"] == "T9"]
    assert match(move, "RDG")["result"] == "unclear" and "new extension adds" in found[0]["what"]


def test_a_bonus_with_room_counts_in_every_season_of_the_average(fits, league, one_side, ask):
    """Cut to $1,000,000 a season it makes the average $26,000,000, and the Goats can take $25,166,667 at most."""
    sends = 15_904_000 + 166_667
    fits(190_000_000, [sends])
    assert fits.move["verdict"] == "legal"
    league("rookie_extensions.csv", "28400000,142000000,5,0,,", "28400000,142000000,5,15,9000000,")
    (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
    assert match(move, "RDG")["result"] == "unclear" and move["verdict"] == "can't tell"


def test_a_small_bonus_with_room_does_not_matter_when_there_is_space(trade):
    """$1,200,000 more in all is $200,000 more on average, and the Goats send $26,000,000."""
    move = trade("Foxes", HIM, "Goats", "9051", edits=[extended(trade_bonus="15, up to 1200000", most_this_season="")])
    assert match(move, "RDG")["result"] == "pass" and not side(move, "RDG")["unclear"]


ONE_SOURCE = {"trade_bonus": "0, only Hoops Rumors"}


def test_no_bonus_from_one_source_makes_a_legal_trade_likely_and_says_whose_word_it_is(trade, league, words):
    move = trade(*INTO_IT[1:], edits=[*BIG_EXCEPTION, extended(**ONE_SOURCE)])
    (fact,) = likely(move)
    assert match(move, "RDG")["result"] == "pass" and move["verdict"] == "likely legal"
    assert fact["what"] == "that Gideon Silverthorn's new extension has no trade bonus"
    assert fact["figure"]["source"] == "Hoops Rumors" and not likely(move, "LKF")
    said = words(*INTO_IT, "--data", league.folder)
    assert "new extension has no trade bonus" in said and "Hoops Rumors" in said


def test_a_trade_that_fails_without_a_bonus_is_still_not_legal(trade):
    """A bonus could only make him count for more."""
    move = trade("Foxes", HIM, "Goats", "9054", edits=[extended(**ONE_SOURCE)])
    assert match(move, "RDG")["result"] == "broken" and move["verdict"] == "not legal"
    assert not [fact for fact in match(move, "RDG")["rests_on"] if fact["rule"] == "L12"]


def test_no_bonus_that_is_confirmed_is_firm(trade):
    move = trade(*INTO_IT[1:], edits=BIG_EXCEPTION)
    assert move["verdict"] == "legal" and not likely(move)


def test_whose_word_it_is_no_longer_matters_after_the_first_trade(plan):
    edits = [*BIG_EXCEPTION, extended(**ONE_SOURCE)]
    moves = plan(INTO_IT, ["trade", "Goats", HIM, "Herons", "9065"], edits=edits)["moves"]
    assert moves[0]["verdict"] == "likely legal" and likely(moves[0])
    assert not likely(moves[1], "PNH")


def test_the_bonus_is_used_up_by_the_first_trade(plan):
    moves = plan(INTO_IT, ["trade", "Goats", HIM, "Herons", "9065"], edits=[*BIG_EXCEPTION, at_the_most()])["moves"]
    assert moves[0]["verdict"] == "likely legal" and likely(moves[0])
    assert match(moves[1], "PNH")["takes_back"] == 25_000_000
    assert not likely(moves[1], "PNH")


# Facts we don't have


def test_an_extension_we_have_no_amounts_for_is_cant_tell_and_named(trade):
    move = trade("Foxes", HIM, "Goats", "9051", edits=[extended(first_pay="", total="")])
    (doubt,) = [d for d in side(move, "RDG")["unclear"] if d["rule"] == "L12"]
    assert doubt["what"] == "what Gideon Silverthorn's new extension pays" and doubt["missing_fact"]


def test_amounts_from_one_source_make_the_answer_likely(trade):
    move = trade("Foxes", HIM, "Goats", "9051", edits=[extended(going_by="Capsheets"), TWENTY_FIVE])
    (fact,) = likely(move)
    assert match(move, "RDG")["result"] == "pass" and fact["figure"]["source"] == "Capsheets"


def test_he_has_one_number_once_the_extension_has_started(trade):
    """A row is left behind on July 1, and then it does nothing."""
    move = trade("Foxes", HIM, "Goats", "9054", edits=[extended(starts="2026-27")])
    assert match(move, "RDG")["takes_back"] == 8_000_000 and match(move, "RDG")["result"] == "pass"


def test_after_the_season_he_still_counts_as_the_average(after):
    move = after("Foxes", HIM, "Goats", "9054")
    assert match(move, "RDG")["takes_back"] == 25_000_000 and match(move, "LKF")["sends"] == 8_000_000


def test_it_is_said_in_words_with_the_rule_and_its_link(words):
    said = words("trade", "Foxes", HIM, "Goats", "9054")
    assert (
        "Gideon Silverthorn counts as $8,000,000 for the Foxes and $25,000,000 for the Goats, because his new "
        "extension is averaged in (rule L12)." in said
    )
    assert "L12 Players just given an extension" in said and "(salary matching" in said


@pytest.mark.parametrize(
    ("changed", "says"),
    [
        ({"first_pay": "25%"}, "both dollars or both a share"),
        ({"first_pay": "30%", "total": "170%"}, "as 25%"),
        ({"seasons": 6}, "seasons"),
        ({"total": 20_000_000}, "all the new seasons"),
        ({"trade_bonus": "20"}, "15%"),
        ({"trade_bonus": "a lot"}, "trade_bonus"),
        ({"trade_bonus": "0, only "}, "trade_bonus"),
        ({"trade_bonus": "5, only Hoops Rumors"}, "trade_bonus"),
        ({"starts": "2027"}, "starts"),
        ({"source": ""}, "source"),
    ],
)
def test_a_wrong_row_is_refused(ask, league, changed, says):
    folder = league(*extended(**changed))
    problems = ask("sheet", "Gulls", "--data", folder, code=1)["problems"]
    assert any(one.startswith("rookie_extensions.csv line 2") and says in one for one in problems), problems


def test_a_row_for_someone_without_such_an_extension_is_refused(ask, league):
    folder = league("trade_facts.csv", "9039,no,0,0,yes", "9039,no,0,0,no")
    (problem,) = ask("sheet", "Gulls", "--data", folder, code=1)["problems"]
    assert "has to be yes" in problem


def test_his_trade_bonus_is_only_in_one_file(ask, league):
    league("trade_facts.csv", "9039,no,0,0,yes", "9039,no,0,10,yes")
    folder = league(*at_the_most())
    (problem,) = ask("sheet", "Gulls", "--data", folder, code=1)["problems"]
    assert "only goes here" in problem
