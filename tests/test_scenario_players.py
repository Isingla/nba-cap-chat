"""What one move changes about a player or a team that the next move needs to know (#31)."""

import pytest
from test_scenario import sheet, verdicts
from test_signing_own import FULL_AMOUNT, OVER_THE_FIRST_APRON, hold


def facts(row, player="9006"):
    """Swap a player's line in trade_facts.csv. row is what comes after minimum_deal and likely_bonus."""
    return ("trade_facts.csv", f"{player},no,0,0,no,none,,none,no,none,none,,,,", f"{player},no,{row}")


# With $22,500,000 less in pay the Herons have cap room, and rule M7 takes their two exceptions
ROOM = ("salaries.csv", "PNH,2026-27,9065,active,25000000,0,0,,yes", "PNH,2026-27,9065,active,2500000,0,0,,yes")


# Trades


def test_someone_who_came_with_cap_room_can_be_combined_at_once(plan):
    # Rule T13. $5,000,000 less in pay leaves the Herons with exactly $9,000,000 in room, and none for the next
    nine = ("salaries.csv", "PNH,2026-27,9065,active,25000000", "PNH,2026-27,9065,active,20000000")
    answer = plan(
        ("trade", "Goats", "9054", "Herons", "2028 second"),
        ("trade", "Herons", "9054, 9069", "Goats", "9053, 9059"),
        edits=[nine],
    )
    came, sent = (next(t for t in move["teams"] if t["team"]["id"] == "PNH")["checks"][0] for move in answer["moves"])
    assert [piece["rule"] for piece in came["pieces"]] == ["T6"]
    assert "T4" in [piece["rule"] for piece in sent["pieces"]]
    assert sent["combine_wait"] is None


def test_exceptions_a_team_loses_to_cap_room_stay_gone(plan):
    # Two trades use up most of the $26,500,000 in room. They would come back if they only counted as lost for now
    answer = plan(
        ("trade", "Goats", "9054", "Herons", "2028 second"),
        ("trade", "Goats", "9053", "Herons", "2027 second"),
        edits=[ROOM],
    )
    assert {e["status"] for e in sheet(answer, "PNH")["exceptions"]["list"]} == {"not available"}


def test_an_exception_used_after_january_10_goes_on_shrinking_as_fast(plan):
    """Rule S12: the daily cut is a share of what was unused on January 10, not of what's left after a trade."""

    def left(*moves, day):
        answer = plan(*moves, ("waive", "Gulls", "9013", "--on", day))
        (one,) = [e for e in sheet(answer, "HCG")["exceptions"]["list"] if e["exception"] == "bi-annual"]
        return one["amount"]

    # The Gulls' trade exception has run out by then, so $4,000,000 comes out of the $5,477,000. It shrinks from the
    # deadline on, February 11, counting from January 10
    take = ("trade", "Goats", "9055", "Gulls", "2028 second", "--on", "2027-02-08")
    for day in ("2027-02-12", "2027-02-20"):
        assert left(take, day=day) == left(day=day) - 4_000_000


def test_unknown_trade_bonus_leaves_his_new_pay_unconfirmed(plan):
    # With the biggest bonus the rules allow he would count for over $13,000,000 on the way out again
    answer = plan(
        ("trade", "Gulls", "9006", "Herons", "9067"),
        ("trade", "Herons", "9006", "Goats", "9053"),
        edits=[facts("0,,no,none,,none,no,none,none,,,,")],
    )
    assert answer["moves"][1]["verdict"] != "legal"
    his = next(p for p in sheet(answer, "RDG")["players"] if p["player"] == "9006")
    assert his["being_checked"]["source"] == "our estimate"


# Signings


def test_a_player_signed_as_a_free_agent_cannot_block_a_trade_but_a_re_signed_one_may(plan):
    # Rule T14. Both have to wait until March 26 (T11), after the deadline, so the trade itself isn't legal
    sign = ("sign", "Goats", "Dovetail", "5,000,000", "1", "--on", "2026-12-26")
    trade = ("trade", "Goats", "9101", "Herons", "2028 second", "--on", "2027-04-05")

    def about(edits):
        moves = plan(sign, trade, edits=edits)["moves"]
        doubts = [d["what"] for t in moves[1]["teams"] for d in t["unclear"]] + [d["what"] for d in moves[1]["unclear"]]
        return moves[0]["verdict"], any("can block a trade" in what for what in doubts)

    bird = hold("RDG", "full bird")
    assert about([bird])[1] is True
    undone = (bird[0], bird[2], bird[1])
    lower = ("salaries.csv", "RDG,2026-27,9055,active,4000000", "RDG,2026-27,9055,active,1000000")
    lower_too = ("salaries.csv", "RDG,2026-27,9054,active,9000000", "RDG,2026-27,9054,active,5000000")
    assert about([undone, lower, lower_too]) == ("legal", False)


def test_an_unsettled_deal_for_more_than_is_left_uses_the_exception_up(plan, change_leans):
    # Without our own call on rule S12, we can't tell if an offer sheet gets the whole $6,064,000 after it shrank
    change_leans(lambda lean: lean.update(agreed=None) if lean["id"] == FULL_AMOUNT else None)
    sign = ("sign", "Goats", "Dovetail", "6,064,000", "2", "--on", "2027-02-12")
    answer = plan(sign, ("waive", "Goats", "9059"), edits=OVER_THE_FIRST_APRON)
    assert (answer["moves"][0]["verdict"], answer["moves"][0]["counted_as"]["rule"]) == ("can't tell", "S5")
    left = {e["exception"]: (e["status"], e["amount"]) for e in sheet(answer, "RDG")["exceptions"]["list"]}
    assert left["taxpayer mid-level"] == ("used up", 0)


def test_the_option_on_a_signed_deal_is_kept(plan):
    answer = plan(("sign", "Herons", "Dovetail", "2,900,000", "2", "--option"), ("waive", "Gulls", "9014"))
    (his,) = [p for later in sheet(answer, "PNH")["later_seasons"] for p in later["players"] if p["player"] == "9101"]
    assert his["option"] == "option"


def test_a_player_signed_then_waived_still_has_his_years(plan):
    answer = plan(
        ("sign", "Herons", "9103", "minimum", "1"),
        ("waive", "Herons", "9103"),
        ("sign", "Gulls", "9103", "minimum", "1", "--on", "2026-12-29"),
    )
    assert answer["moves"][2]["left_out"] is False
    assert "9103" in [p["player"] for p in sheet(answer, "HCG")["players"]]


# Waivers and claims


def test_a_claim_ends_only_what_his_old_team_owes_for_that_contract(plan):
    waive = ("waive", "Herons", "9068")
    answer = plan(waive, ("sign", "Herons", "9068", "2,900,000", "1", "--on", "2026-12-30"), waive)
    assert verdicts(answer) == ["legal"] * 3
    assert sheet(answer, "PNH")["dead_money_total"]["amount"] == 11_900_000
    answer = plan(
        waive, ("sign", "Herons", "9068", "2,900,000", "1", "--on", "2026-12-30"), waive, ("claim", "Gulls", "9068")
    )
    assert answer["moves"][3]["verdict"] == "legal"
    assert sheet(answer, "PNH")["dead_money_total"]["amount"] == 9_000_000


def test_a_claim_shows_the_team_that_lost_him(plan):
    answer = plan(("claim", "Herons", "9058"), ("waive", "Gulls", "9014"))
    assert [len(sheet(answer, "RDG", part)["players"]) for part in ("started_from", "cap_sheets")] == [13, 12]


@pytest.mark.parametrize(("until", "rule"), [("2027-03-01", "T17"), ("2027-01-10", "T16")])
def test_a_longer_wait_goes_on_after_a_claim(plan, until, rule):
    waits = facts(f"0,0,no,{until},T17,none,no,none,none,,,,", "9055")
    answer = plan(("claim", "Gulls", "9055"), ("waive", "Gulls", "9014"), edits=[waits])
    claim = answer["moves"][0]
    assert (claim["wait_rule"], claim["tradeable_from"]) == (rule, until if rule == "T17" else "2027-01-28")


@pytest.fixture
def forty_wins(league):
    """Thistlewood of the Goats has $500,000 more for 40 wins. Only the Gulls had them last season."""
    with open(league.folder / "team_results.csv", "w") as file:
        file.write("team,season,wins,reached,source\n")
        for team, wins in (("HCG", 50), ("RDG", 20), ("PNH", 20), ("LKF", 20), ("HCM", 20)):
            file.write(f"{team},2025-26,{wins},missed,made up\n")
    with open(league.folder / "bonuses.csv", "w") as file:
        file.write("player_id,season,amount,counts,own_part,team_part,all_known,condition,source\n")
        file.write("9055,2026-27,500000,no,yes,40 wins,yes,40 wins,made up\n")
    league("salaries.csv", "RDG,2026-27,9055,active,4000000,0,0", "RDG,2026-27,9055,active,3000000,500000,0")


def test_a_bonus_that_turned_around_with_a_claim_turns_back_with_a_trade(plan, forty_wins):
    answer = plan(("claim", "Gulls", "9055"), ("trade", "Gulls", "9055", "Herons", "9070"))
    claim, trade = answer["moves"]  # he has to wait to be traded (T16), but it says what he would count as
    assert claim["counts"] == {"salary": 3_500_000, "unlikely_bonuses": 0}
    assert [(c["on_old_team"], c["on_new_team"]) for t in trade["teams"] for c in t["counts"]] == [
        (3_500_000, 3_000_000)
    ]


def test_a_new_deal_does_not_have_the_bonuses_of_the_old_one(plan, forty_wins):
    answer = plan(
        ("waive", "Goats", "9055"),
        ("sign", "Herons", "9055", "3,900,000", "1", "--on", "2026-12-29"),
        ("waive", "Herons", "9055"),
        ("claim", "Gulls", "9055"),
    )
    assert verdicts(answer) == ["legal"] * 4
    assert answer["moves"][3]["counts"] == {"salary": 3_900_000, "unlikely_bonuses": 0}


def test_the_most_a_team_can_offer_goes_by_the_moves_before_it_and_counts_after(plan):
    most = ("sign", "Herons", "Dovetail")
    (alone, _) = plan(most, ("waive", "Gulls", "9014"))["moves"]
    # $9,000,000 for Whitlock's $13,000,000 uses the $4,000,000 the Herons are under the cap. They give up their
    # exceptions for that (M7), so only his minimum is left
    answer = plan(("trade", "Goats", "9053", "Herons", "9068"), most, ("waive", "Gulls", "9014"))
    then = answer["moves"][1]
    assert (alone["most_offer"]["salary"], then["way"]["rule"], then["deal"]["at_minimum"]) == (4_000_000, "S8", True)
    assert "9101" in [p["player"] for p in sheet(answer, "PNH")["players"]]


def test_the_most_we_cannot_tell_is_left_out(plan):
    first, second = plan(("sign", "Miners", "Dovetail"), ("waive", "Gulls", "9014"))["moves"]  # a salary is missing
    assert (first["verdict"], first["counted_as"]) == ("can't tell", None)
    assert second["builds_on"][0]["left_out"] is True


# A trade day that isn't confirmed (rule T11). He came in a sign-and-trade with a big raise


def doubt(until, sure="none", rule=""):
    return facts(f'0,0,no,"{sure}, maybe {until}",{rule},none,no,none,none,,,,', "9055")


ROOM_FOR_HIM = ("waive", "Gulls", "9014")


def to_the_herons(day):
    return ("trade", "Gulls", "9055", "Herons", "2028 second", "--on", day)


def test_the_doubt_about_a_trade_day_stays_after_a_trade(plan):
    moves = ROOM_FOR_HIM, ("trade", "Goats", "9055", "Gulls", "2027 second"), to_the_herons("2027-01-14")
    assert verdicts(plan(*moves)) == ["legal"] * 3
    assert verdicts(plan(*moves, edits=[doubt("2027-01-15")])) == ["legal", "likely legal", "likely legal"]


def test_it_stays_after_a_waiver_and_a_claim(plan):
    """The claim makes him wait until January 28, so a doubt past that is the only one that can still show."""
    moves = ("waive", "Goats", "9055"), ("claim", "Gulls", "9055"), ROOM_FOR_HIM, to_the_herons("2027-02-01")
    assert verdicts(plan(*moves)) == ["legal"] * 4
    answer = plan(*moves, edits=[doubt("2027-02-05")])
    assert verdicts(answer) == ["legal"] * 3 + ["likely legal"]
    assert "T11" in answer["moves"][3]["rules"] and "T11" not in answer["moves"][1]["rules"]


def test_a_new_deal_ends_it(plan):
    signed = ("sign", "Gulls", "9055", "minimum", "2", "--on", "2026-12-30")
    moves = ROOM_FOR_HIM, ("waive", "Goats", "9055"), signed, to_the_herons("2027-04-05")
    answer = plan(*moves, edits=[doubt("2027-05-30")])
    # His new wait ended on March 30, so only the old doubt could still bring in the rule
    assert len(answer["moves"]) == 4 and "T11" not in answer["moves"][3]["rules"]


def test_the_doubt_says_nothing_about_when_he_signed(plan, league):
    waive = ("waive", "Goats", "9055")
    plain = plan(waive, edits=[facts("0,0,no,2027-01-15,T11,none,no,none,none,,,,", "9055")])
    league("trade_facts.csv", "9055,no,0,0,no,2027-01-15,T11", '9055,no,0,0,no,"2027-01-15, maybe 2027-02-20",T11')
    assert plan(waive) == plain
