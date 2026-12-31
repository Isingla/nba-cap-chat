"""How much of a made-up deal is guaranteed, and what that changes later in the line of moves (#138).

Crispin Dovetail signs with the Herons for $3,000,000 on December 26, 107 days before the season ends on April 11. A
player waived that day is on waivers through December 28, so he has earned 3 of those 107 days, $84,112 (rule S17).
"""

import pytest
from conftest import NO_CASH_YET
from test_scenario import sheet, verdicts

THREE = ("sign", "Herons", "Dovetail", "3,000,000", "2")
WAIVE = ("waive", "Herons", "Dovetail")
NOW, NEXT = "2026-27", "2027-28"


def signed(*guarantees, deal=THREE):
    """The signing with what was typed about each season, such as ("2027-28", "no")."""
    return (*deal, *(word for season, how in guarantees for word in ("--guaranteed", season, how)))


def left(answer):
    """What he leaves in each season, from the last move."""
    return {part["season"]: part["best"] for part in answer["moves"][-1]["dead_money"]}


def taken_as_guaranteed(move):
    return [note["seasons"] for note in move["notes"] if note.get("note") == "taken as guaranteed"]


@pytest.mark.parametrize(
    ("guarantees", "stays"),
    [
        ([(NOW, "yes"), (NEXT, "yes")], (3_000_000, 3_000_000)),
        ([(NOW, "yes"), (NEXT, "no")], (3_000_000, 0)),
        ([(NOW, "no"), (NEXT, "no")], (84_112, 0)),
        ([(NOW, "$1,000,000"), (NEXT, "$500,000")], (1_000_000, 500_000)),
        ([(NOW, "$50,000"), (NEXT, "1.5 million")], (84_112, 1_500_000)),  # he has already earned more than $50,000
        ([(NEXT, "$3,000,000")], (3_000_000, 3_000_000)),
        ([(NEXT, "$0")], (3_000_000, 0)),
    ],
)
def test_each_season_leaves_what_is_guaranteed_or_what_he_has_earned(plan, guarantees, stays):
    answer = plan(signed(*guarantees), WAIVE)
    assert verdicts(answer) == ["legal", "legal"]
    assert left(answer) == dict(zip((NOW, NEXT), stays, strict=True))
    assert sheet(answer, "PNH")["dead_money_total"]["amount"] == stays[0]


@pytest.mark.parametrize(("day", "stays"), [("2027-01-07", 1_000_000), ("2027-01-08", 3_000_000)])
def test_all_of_this_season_counts_once_everyones_pay_is_guaranteed(plan, day, stays):
    # Rule S17: someone waived on January 8 is still under contract on January 10
    answer = plan(signed((NOW, "$1,000,000"), (NEXT, "no")), (*WAIVE, "--on", day))
    assert left(answer) == {NOW: stays, NEXT: 0}


def test_with_nothing_typed_it_all_stays_and_the_waiver_says_why(plan, words, league):
    answer = plan(THREE, WAIVE)
    assert left(answer) == {NOW: 3_000_000, NEXT: 3_000_000}
    assert taken_as_guaranteed(answer["moves"][1]) == [[NOW, NEXT]]
    said = words("scenario", *THREE, "then", *WAIVE)
    assert "Nobody said how much of his pay for 2026-27 and 2027-28 is guaranteed, so this takes all of it" in said


@pytest.mark.parametrize(
    ("guarantees", "day", "seasons"),
    [
        ([(NOW, "no")], "2026-12-26", [[NEXT]]),
        ([(NEXT, "no")], "2026-12-26", [[NOW]]),
        ([(NEXT, "no")], "2027-01-08", []),  # this season is guaranteed by then, whoever said what
        ([(NOW, "yes"), (NEXT, "yes")], "2026-12-26", []),
    ],
)
def test_only_seasons_that_rest_on_a_guess_are_named(plan, guarantees, day, seasons):
    answer = plan(signed(*guarantees), (*WAIVE, "--on", day))
    assert taken_as_guaranteed(answer["moves"][1]) == seasons


def test_a_player_already_on_a_team_is_never_a_guess(plan):
    answer = plan(("waive", "Goats", "9051"), ("waive", "Goats", "9053"))
    assert [taken_as_guaranteed(move) for move in answer["moves"]] == [[], []]


def test_a_guarantee_changes_nothing_before_he_is_waived(ask):
    def checked(*guarantees):
        answer = ask(*signed(*guarantees))
        (move,) = answer["moves"]
        kept = {part: value for part, value in move.items() if part not in ("deal", "rules")}
        totals = {
            part: value for part, value in sheet(answer, "PNH").items() if part not in ("players", "later_seasons")
        }
        return kept, move["deal"] | {"guaranteed": None}, totals

    assert checked((NOW, "no"), (NEXT, "$1")) == checked()


# Questions


@pytest.mark.parametrize(
    ("guarantee", "says"),
    [
        ((NEXT, "$3,150,001"), "is more than he is paid in 2027-28, which is $3,150,000"),
        ((NOW, "$3,000,001"), "is more than he is paid in 2026-27, which is $3,000,000"),
        (("2028-29", "no"), "isn't a season of this deal"),
        (("2025-26", "yes"), "isn't a season of this deal"),
        (("next year", "no"), "isn't a season of this deal"),
        ((NEXT, "half"), "isn't a guarantee we can read"),
        ((NEXT, "$1,000,000.50"), "isn't a guarantee we can read"),
        ((NEXT, "50%"), "isn't a guarantee we can read"),
    ],
)
def test_a_guarantee_that_cannot_be_right_gets_a_question_and_no_verdict(sign, guarantee, says):
    (question,) = sign(*signed(guarantee)[1:], "--raise", "5", code=1)
    assert question["about"] == "guarantee" and says in question["problem"]


def test_two_guarantees_for_one_season_get_a_question(sign):
    (question,) = sign(*signed((NEXT, "no"), ("2027-2028", "yes"))[1:], code=1)
    assert "more than one guarantee" in question["problem"]


def test_a_guarantee_needs_a_salary(sign):
    (question,) = sign("Herons", "Dovetail", "--guaranteed", NOW, "no", code=1)
    assert "needs a salary" in question["problem"]


def test_a_guarantee_on_a_minimum_deal_goes_by_the_minimum(sign, plan):
    deal = ("sign", "Herons", "Dovetail", "minimum", "2")
    pays = sign(*deal[1:])["deal"]["pays"]
    (question,) = sign(*signed((NOW, f"${pays + 1:,}"), deal=deal)[1:], code=1)
    assert f"is more than he is paid in 2026-27, which is ${pays:,}" in question["problem"]
    # Next season's minimum isn't out yet, and it can't be this much
    (question,) = sign(*signed((NEXT, "$5,000,000"), deal=deal)[1:], code=1)
    assert "is more than he can be paid in 2027-28" in question["problem"]
    answer = plan(signed((NOW, "no"), (NEXT, "$1,000,000"), deal=deal), WAIVE)
    assert left(answer)[NEXT] == 1_000_000


def test_a_minimum_salary_with_a_raise_goes_by_what_it_comes_to(sign):
    # 5% more than $2,156,394 is $2,264,214. With a raise it isn't a minimum deal, so next season's pay is known
    deal = ("Dovetail", "minimum", "2", "--raise", "5", "--guaranteed", NEXT)
    assert sign("Herons", *deal, "$2,264,213")["verdict"] == "legal"
    (question,) = sign("Herons", *deal, "$2,264,215", code=1)
    assert "is more than he is paid in 2027-28, which is $2,264,214" in question["problem"]


# What the signing says back


def test_the_signing_says_back_what_was_typed(plan, words):
    typed = signed((NOW, "$1,000,000"), (NEXT, "no"), deal=(*THREE[:4], "3"))
    deal = plan(typed, WAIVE)["moves"][0]["deal"]
    assert deal["guaranteed"] == {
        "typed": [
            {"season": NOW, "guaranteed": "partly", "amount": 1_000_000},
            {"season": NEXT, "guaranteed": "no", "amount": None},
        ],
        "not_said": ["2028-29"],
        "all_counts_from": "2027-01-08",
    }
    said = words(*typed)
    assert "Guaranteed, as typed: $1,000,000 of 2026-27 and none of 2027-28. Nothing was typed for 2028-29" in said
    assert "From January 8, 2027, waiving him leaves all of this season's pay whatever was typed (rule S17)" in said


# Trades after the season


@pytest.fixture
def after_season(plan, league):
    """Dovetail goes from the Herons to the Goats on May 5, once his three months are up. The answer for the trade."""
    path = league.folder / "postseason.csv"
    path.write_text(path.read_text() + "".join(f"{t},2026-27,missed,,,,made up\n" for t in ("HCM", "RDG", "PNH")))

    def run(*guarantees, deal=THREE):
        swap = ("trade", "Herons", "Dovetail", "Goats", "2029 second", "--on", "2027-05-05")
        return plan(signed(*guarantees, deal=deal), swap)["moves"][1]

    return run


def sends(move):
    (herons,) = [team for team in move["teams"] if team["team"]["id"] == "PNH"]
    return herons["checks"][0]["sends"]


@pytest.mark.parametrize(("guarantee", "counts"), [("yes", 3_000_000), ("$1,000,000", 1_000_000), ("$1", 1), ("no", 0)])
def test_after_the_season_he_counts_for_the_guaranteed_part_of_next_season(after_season, guarantee, counts):
    move = after_season((NEXT, guarantee))
    assert sends(move) == counts
    assert not [note for note in move["notes"] if "nobody said" in note["what"]]


def test_a_trade_after_the_season_says_when_the_guarantee_is_a_guess(after_season):
    move = after_season((NOW, "yes"))
    assert sends(move) == 3_000_000
    (note,) = [note for note in move["notes"] if "nobody said" in note["what"]]
    assert note["rule"] == "T20" and "Crispin Dovetail's pay for 2027-28" in note["what"]


def test_after_the_season_a_minimum_deal_counts_for_what_was_typed_too(after_season):
    # Next season's minimum isn't known, but the guaranteed part of it is
    move = after_season((NEXT, "$1,000,000"), deal=("sign", "Herons", "Dovetail", "minimum", "2"))
    assert sends(move) == 1_000_000


def test_a_trade_that_turns_his_option_down_says_nothing_about_that_season(after_season, plan):
    swap = ("trade", "Herons", "Dovetail with his option turned down", "Goats", "2029 second", "--on", "2027-05-05")
    move = plan((*THREE, "--option"), swap)["moves"][1]
    assert move["verdict"] == "not legal" and not [note for note in move["notes"] if "nobody said" in note["what"]]


# What carries over to a new team


def test_a_team_that_claims_him_takes_the_guarantee_over(plan):
    guessed = plan(THREE, WAIVE, ("claim", "Gulls", "Dovetail"), code=0)
    typed = plan(signed((NOW, "no"), (NEXT, "no")), WAIVE, ("claim", "Gulls", "Dovetail"))
    assert [part["guaranteed"] for part in typed["moves"][2]["contract"]] == ["no", "no"]
    assert [part["guarantee_is_a_guess"] for part in guessed["moves"][2]["contract"]] == [True, True]
    assert not any(part["guarantee_is_a_guess"] for part in typed["moves"][2]["contract"])


def test_a_new_deal_starts_over(plan):
    # Waived on December 26 he can sign on December 28. The first deal's guess doesn't stick to the second one
    again = ("sign", "Herons", "Dovetail", "minimum", "1", "--guaranteed", NOW, "yes", "--on", "2026-12-28")
    assert taken_as_guaranteed(plan(THREE, WAIVE, again, WAIVE)["moves"][3]) == []


def test_an_option_year_typed_as_not_guaranteed_stays_that_way_once_picked_up(after_season, plan):
    deal = (*THREE, "--option")
    swap = ("trade", "Herons", "Dovetail with his option picked up", "Goats", "2029 second", "--on", "2027-05-05")
    move = plan(signed((NEXT, "no"), deal=deal), swap)["moves"][1]
    assert sends(move) == 0


@pytest.mark.parametrize(("typed", "notes"), [((), ["L2"]), (((NOW, "yes"),), [])])
def test_a_trade_before_january_8_says_when_this_seasons_guarantee_is_a_guess(plan, typed, notes):
    # Signed in September, so he can be traded from December 15 (rule T11)
    answer = plan(
        signed(*typed, deal=("sign", "Herons", "Dovetail", "minimum", "2")),
        ("trade", "Herons", "Dovetail", "Goats", "2029 second", "--on", "2026-12-20"),
        edits=[
            ("league.json", '"2026-12-26"', '"2026-09-10"'),
            ("hard_caps.csv", "2026-12-15", "2026-07-08"),
            *NO_CASH_YET,
        ],
    )
    assert [note["rule"] for note in answer["moves"][1]["notes"] if "nobody said" in note["what"]] == notes
