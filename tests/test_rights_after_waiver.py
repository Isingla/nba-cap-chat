"""Rule L13 after a made-up waiver, for a player whose draft rights were traded before he signed (#147).

The team that sent him to the one that waived him is free to trade for him (by-law 4.05(b)). The league files don't say
who got his rights, so these tests are also about when the answer has to stay "likely legal".
"""

import pytest
from test_trade import facts

ROOKIE = "9070"  # the Herons have him, and the Goats sent them his draft rights
SENT = "RDG:2026-06-24:rights"
ROOM = ("waive", "Gulls", "9014")
WAIVE = ("waive", "Herons", ROOKIE)
CLAIM = ("claim", "Gulls", ROOKIE)
LIKELY = "a team he went to later waived him"
SIGN = ("sign", "Gulls", ROOKIE, "minimum", "1", "--on", "2026-12-29")


def back(day="2027-02-01", to="Goats", gets="9056"):
    """The Gulls trade him to a team that had his rights once."""
    return ("trade", "Gulls", ROOKIE, to, gets, "--on", day)


SIGNED_BACK = back("2027-04-01", gets="2028 second")  # his new deal can't be traded for three months


def rookie(sent=SENT, **changed):
    name, old, new = facts(ROOKIE, traded_away_by=sent, **changed)
    return name, old, new + "0"  # his years in the league, so he can be signed again


def l13(move):
    """What the trade rests on, breaks or can't settle under this rule."""
    checks = [c for team in move["teams"] for c in team["checks"] if c.get("rule") == "L13" and c["result"] == "broken"]
    doubts = [d for team in move["teams"] for part in ("rests_on", "unclear") for d in team[part] if d["rule"] == "L13"]
    return [d["what"] for d in doubts] + [c["why"] for c in checks]


def test_the_team_that_sent_his_rights_can_trade_for_him_after_a_claim(plan):
    answer = plan(ROOM, WAIVE, CLAIM, back(), edits=[rookie()])
    assert [move["verdict"] for move in answer["moves"]] == ["legal"] * 4
    assert l13(answer["moves"][-1]) == []


def test_the_same_when_he_is_signed_after_the_waiver(plan):
    answer = plan(ROOM, WAIVE, SIGN, SIGNED_BACK, edits=[rookie()])
    assert answer["moves"][2]["verdict"] == "legal"
    assert l13(answer["moves"][-1]) == []


def test_only_the_last_team_that_sent_his_rights_is_free(plan):
    sent = rookie(f"LKF:2026-06-23:rights {SENT}")
    assert l13(plan(ROOM, WAIVE, CLAIM, back(), edits=[sent])["moves"][-1]) == []
    last = plan(ROOM, WAIVE, CLAIM, back(to="Foxes", gets="2028 second"))["moves"][-1]
    assert LIKELY in l13(last)[0]


@pytest.mark.parametrize(
    "edits",
    [
        # A 10-day deal with the Foxes ran out before the Herons got him
        [rookie(), ("let_go.csv", "RDG,9061,", f"LKF,{ROOKIE},2026-12-10,no,no,2026-27,,made up\nRDG,9061,")],
        # He adds something for the tax, and a draft pick his own team signs doesn't (rule M8)
        [rookie(), ("salaries.csv", f"{ROOKIE},active,3612737,0,0", f"{ROOKIE},active,3612737,0,500000")],
        [rookie(), ("salaries.csv", f"{ROOKIE},active,3612737,0,0", f"{ROOKIE},active,3612737,0,")],
        # A free agent could have this wait (rule T11), whether it's over or not
        [rookie(tradeable_from="2027-01-27", wait_rule="T11")],
        [rookie(tradeable_from="2026-12-15", wait_rule="T11")],
        # He was claimed (rule T16)
        [rookie(tradeable_from="2027-01-05", wait_rule="T16")],
        # He has been waived since
        [rookie(f"LKF:2026-06-23:waived {SENT}")],
    ],
    ids=[
        "deal ran out",
        "tax top-up",
        "top-up not known",
        "free agent's wait",
        "free agent's wait, over",
        "claimed",
        "waived before",
    ],
)
def test_it_stays_likely_if_he_may_have_joined_some_other_way(plan, edits):
    last = plan(ROOM, WAIVE, CLAIM, back(), edits=edits)["moves"][-1]
    assert last["verdict"] == "likely legal"
    assert LIKELY in l13(last)[0]


def test_it_stays_likely_if_we_do_not_know_how_long_he_has_to_wait(plan):
    """Then he may have signed as a free agent. A claim leaves the wait itself unknown, so he signs here."""
    last = plan(ROOM, WAIVE, SIGN, SIGNED_BACK, edits=[rookie(tradeable_from="")])["moves"][-1]
    assert LIKELY in l13(last)[0]


def test_it_stays_likely_if_the_team_that_waives_him_sent_his_rights_itself(plan):
    """He came back to the Herons some way the data doesn't show."""
    trade = back(to="Herons", gets="2028 second")
    last = plan(ROOM, WAIVE, CLAIM, trade, edits=[rookie("PNH:2026-06-24:rights")])["moves"][-1]
    assert last["verdict"] == "likely legal" and LIKELY in l13(last)[0]


def test_a_new_draft_picks_own_wait_changes_nothing(plan):
    edits = [rookie(tradeable_from="2026-10-10", wait_rule="T11")]  # a free agent's can't end before December 15
    assert l13(plan(ROOM, WAIVE, CLAIM, back(), edits=edits)["moves"][-1]) == []


def test_it_stays_likely_when_a_later_team_waives_him(plan):
    """In the same scenario: the Herons trade him to the Goats, who waive him. Only the Herons are free then."""
    away = ("trade", "Herons", ROOKIE, "Goats", "9056")
    trade = back(to="Miners", gets="9027")
    answer = plan(away, ROOM, ("waive", "Goats", ROOKIE), CLAIM, trade, edits=[rookie("HCM:2026-06-24:rights")])
    assert [move["verdict"] for move in answer["moves"][:4]] == ["legal"] * 4
    assert LIKELY in l13(answer["moves"][-1])[0]


def test_it_stays_likely_when_the_data_has_a_later_trade(plan):
    edits = [
        rookie(f"{SENT} LKF:2026-12-16"),
        ("last_trades.csv", "9064,LKF", f"{ROOKIE},LKF,PNH,2026-12-16,,,made up\n9064,LKF"),
    ]
    assert LIKELY in l13(plan(ROOM, WAIVE, CLAIM, back(), edits=edits)["moves"][-1])[0]


def test_if_we_do_not_know_who_traded_him_that_stays_unknown(plan):
    last = plan(ROOM, WAIVE, CLAIM, back(), edits=[rookie("")])["moves"][-1]
    assert "whether the Goats already traded" in l13(last)[0]


def test_a_two_way_player_is_no_different(plan):
    two_way = ("salaries.csv", f"{ROOKIE},active,3612737,0,0,,yes", f"{ROOKIE},two-way,,,,,")
    answer = plan(WAIVE, CLAIM, back(gets="9062"), edits=[rookie(), two_way])
    assert answer["moves"][1]["verdict"] == "legal"
    assert l13(answer["moves"][-1]) == []


@pytest.mark.parametrize(("sender", "doubts"), [("RDG", 0), ("LKF", 1)], ids=["to the Herons", "to a team before"])
def test_a_player_traded_under_a_contract_comes_out_as_before(plan, sender, doubts):
    """Only the team that sent him to the Herons is free. With LKF there, the Goats traded him before the Foxes did."""
    away = "RDG:2026-07-10" + " LKF:2026-07-20" * doubts
    came = ("last_trades.csv", "9064,LKF", f"{ROOKIE},{sender},PNH,2026-07-20,,,made up\n9064,LKF")
    assert len(l13(plan(ROOM, WAIVE, CLAIM, back(), edits=[rookie(away), came])["moves"][-1])) == doubts
