"""Trades with three or more teams (rules T18 and T19), asked through the command line.

The answers were worked out by hand from the CBA, Article VII 6(j), and cbaguide's list of what counts as a touch.
Someone who hadn't seen the code read the touch rule separately. CIRCLE sends $12,000,000 to the Goats, $13,000,000 to
the Herons and $12,000,000 to the Gulls, so each team deals with both others.
"""

from itertools import permutations

import pytest
from test_trade import check, team

GULLS, GOATS, HERONS = "HCG", "RDG", "PNH"
CIRCLE = ("Gulls", "9006 to the Goats", "Goats", "9053 to the Herons", "Herons", "9067 to the Gulls")


def went(move, id_):
    return {p["player"]: p["to_team"]["id"] for p in team(move, id_)["sends"]}


def came(move, id_):
    return {p["player"]: p["from_team"]["id"] for p in team(move, id_)["gets"]}


def test_three_teams_each_get_their_own_answer(trade):
    move = trade(*CIRCLE)
    assert move["verdict"] == "legal"
    assert [t["team"]["id"] for t in move["teams"]] == [GULLS, HERONS, GOATS]
    assert (went(move, GULLS), came(move, GULLS)) == ({"9006": GOATS}, {"9067": HERONS})
    assert (went(move, GOATS), came(move, GOATS)) == ({"9053": HERONS}, {"9006": GULLS})
    assert (check(move, GOATS)["sends"], check(move, GOATS)["takes_back"]) == (13_000_000, 12_000_000)
    assert (check(move, HERONS)["sends"], check(move, HERONS)["takes_back"]) == (12_000_000, 13_000_000)
    assert {"T18", "T19"} <= set(move["rules"])


def test_one_team_with_a_problem_makes_the_whole_trade_not_legal(trade):
    """The Goats are over the second apron, so $15,000,000 for their $13,000,000 is $2,000,000 too much."""
    move = trade("Gulls", "9005 to Goats", "Goats", "9053 to Herons", "Herons", "9067 to Gulls")
    assert move["verdict"] == "not legal"
    assert {t["team"]["id"]: t["broken"] for t in move["teams"]} == {GULLS: False, HERONS: False, GOATS: True}
    assert team(move, GOATS)["fix"]["take_back_less"] == 2_000_000


def test_four_teams_in_a_ring(trade):
    move = trade(
        *("Gulls", "9006 to Goats", "Goats", "9053 to Herons"),
        *("Herons", "9068 to Foxes", "Foxes", "Zebulon Hollyhock to Gulls"),
    )
    assert (move["verdict"], len(move["teams"])) == ("legal", 4)


def test_any_order_of_teams_gives_the_same_answer_and_nobody_is_lost(ask):
    sides = [CIRCLE[i : i + 2] for i in (0, 2, 4)]
    answers = [ask("trade", *(part for side in order for part in side)) for order in permutations(sides)]
    assert all(answer == answers[0] for answer in answers)
    on = [p["player"] for sheet in answers[0]["cap_sheets"] for p in sheet["players"]]
    assert len(on) == len(set(on)) and {"9006", "9053", "9067"} <= set(on)
    (goats,) = [s for s in answers[0]["cap_sheets"] if s["team"]["id"] == GOATS]
    assert "9006" in [p["player"] for p in goats["players"]]


def test_a_player_who_cannot_go_to_one_team_can_go_to_the_other(trade):
    """The Gulls made Oakenfold the offer that the Miners matched, so only they can't get him (rule T14)."""

    def blocked(his_team, other):
        sides = ("Miners", f"9025 to {his_team}, 9027 to {other}", "Gulls", "9010 to Miners", "Goats", "9056 to Miners")
        checks = team(trade(*sides), "HCM")["checks"]
        return [c["player"] for c in checks if c["about"] == "trade date"]

    assert (blocked("Gulls", "Goats"), blocked("Goats", "Gulls")) == (["9025"], [])


def test_a_first_for_a_player_from_the_team_that_gets_it_is_fine_with_another_teams_cash(trade):
    sides = ("Gulls", "9006 to Goats", "Goats", "9053 to Herons, HCG 2027 first to Gulls")
    move = trade(*sides, "Herons", "$2,000,000 to Goats, 9067 to Gulls")
    assert [c["result"] for c in team(move, GOATS)["checks"] if c.get("rule") == "P6"] == ["pass"]


def test_a_first_for_one_teams_cash_and_another_teams_player(trade):
    """By-laws 7.03 don't say if the league looks at the whole trade or at who gets the first."""

    def sold(payer):
        gulls = "9006 to Herons" + ", $2,000,000 to Goats" * (payer == "Gulls")
        herons = "9067 to Goats" + ", $2,000,000 to Goats" * (payer == "Herons")
        move = trade("Gulls", gulls, "Goats", "9053 to Gulls, HCG 2027 first to Gulls", "Herons", herons)
        return [c["result"] for c in team(move, GOATS)["checks"] if c.get("rule") == "P6"]

    assert (sold("Gulls"), sold("Herons")) == (["unclear"], ["unclear"])


# Rule T19: each team deals with two others

PAIRS = {"Gulls": "9006 to Goats", "Goats": "9053 to Gulls, 9055 to Herons", "Herons": "9070 to Goats"}


def linked(trade, thing, giver="Gulls", taker="Herons"):
    """The Goats trade with both others. thing is all that moves between the Gulls and the Herons."""
    sides = PAIRS | {giver: f"{PAIRS[giver]}, {thing} to {taker}"} if thing else PAIRS
    return trade(*(part for side in sides.items() for part in side))


def test_two_teams_that_only_deal_with_the_third_break_the_rule(trade):
    move = linked(trade, None)
    assert move["verdict"] == "not legal"
    results = {t["team"]["id"]: check(move, t["team"]["id"], "touch")["result"] for t in move["teams"]}
    assert results == {GULLS: "broken", HERONS: "broken", GOATS: "pass"}


@pytest.mark.parametrize(
    ("thing", "result", "verdict"),
    [
        ("9012", "pass", "legal"),
        ("Ignatius Birdsong", "pass", "legal"),  # a two-way player
        ("2028 second", "pass", "legal"),
        ("2028 first", "pass", "not legal"),  # it always gets one of two, but then has no first in 2027 and 2028
        ("2027 second top-40 protected", "we say broken", "we say not legal"),
        ("draft rights to Ivo Santangelo", "unclear", "can't tell"),
        ("cash", "unclear", "can't tell"),
        ("$1,100,000", "pass", "legal"),
        ("$600,000, $500,000 to Herons, $0.5 million", "pass", "legal"),
        ("$1,099,999", "broken", "not legal"),
        ("2028 second swap", "likely broken", "likely not legal"),
        ("2028 second swap to Herons, 2027 second top-40 protected", "we say broken", "we say not legal"),
    ],
)
def test_what_counts_as_dealing_with_a_team(trade, thing, result, verdict):
    thing = thing.replace("$600,000,", "$600,000 to Herons,")
    move = linked(trade, thing)
    assert [check(move, id_, "touch")["result"] for id_ in (GULLS, HERONS)] == [result, result]
    assert (check(move, GOATS, "touch")["result"], move["verdict"]) == ("pass", verdict)
    assert "T19" in move["rules"]
    if "we say" in verdict:
        text = "Gulls only deal with the Goats, by our own call on one rule"
        assert (move["reason"]["text"], move["reason"]["rule"]) == (text, "T19")


@pytest.mark.parametrize("pick", ["2033 second", "own 2027 first"])  # not in the data, and already the Goats'
def test_a_pick_it_may_not_have_says_so(trade, pick):
    (doubt,) = [d["what"] for d in team(linked(trade, pick), HERONS)["unclear"] if d["rule"] == "T19"]
    assert "it isn't clear that the team sending it has it" in doubt


def test_getting_something_counts_as_much_as_sending_it(trade):
    assert linked(trade, "2028 second", "Herons", "Gulls")["verdict"] == "legal"


def test_a_pick_a_team_only_might_get_is_not_sure_to_go(trade):
    """The Foxes only get the Miners' 2027 first at 6-30."""
    sides = ("Gulls", "9006 to Goats", "Goats", "9053 to Gulls, 2028 second to Foxes")
    move = trade(*sides, "Foxes", "2027 first from the Miners to the Gulls")
    assert check(move, "LKF", "touch")["result"] == "we say broken"


# Rule T19: each team sends something and gets something. The answers are from the table in ticket #80


GETS_ONLY = ("Gulls", "9006 to Goats, 9012 to Herons", "Goats", "9053 to Gulls, 9055 to Herons", "Herons")
SENDS_ONLY = ("Gulls", "9006 to Goats", "Goats", "9053 to Gulls", "Herons", "9070 to Goats, 9071 to Gulls")


@pytest.mark.parametrize(
    ("sends", "result", "verdict"),
    [
        ("nothing", "likely broken", "likely not legal"),
        ("$55,000 to Gulls, $55,000 to Goats", "pass", "legal"),
        ("$54,999 to Gulls, $55,000 to Goats", "likely broken", "likely not legal"),
        ("$110,000 to Goats", "pass", "legal"),
        ("$1 to Goats", "likely broken", "likely not legal"),
        ("cash to Goats", "unclear", "can't tell"),
        ("cash to Goats, $110,000 to Gulls", "pass", "can't tell"),
        ("draft rights to Ivo Santangelo to Goats", "unclear", "can't tell"),
        ("2028 second swap to Goats", "pass", "legal"),
        # In July 2026 the league approved a six-team trade where all the Clippers got was a top-55 protected second
        ("2027 second top-55 protected to Goats", "pass", "legal"),
        ("2028 second to Goats", "pass", "legal"),
    ],
)
def test_a_team_has_to_send_something(trade, sends, result, verdict):
    move = trade(*GETS_ONLY, sends)
    assert (check(move, HERONS, "send and get")["result"], move["verdict"]) == (result, verdict)
    assert check(move, HERONS, "touch")["result"] == "pass"  # it still deals with both
    assert {check(move, id_, "send and get")["result"] for id_ in (GULLS, GOATS)} == {"pass"}


@pytest.mark.parametrize(
    ("gets", "result"),
    [
        ("", "likely broken"),
        (", $110,000 to Herons", "pass"),
        (", $109,999 to Herons", "likely broken"),
        (", cash to Herons", "unclear"),
        (", draft rights to Ivo Santangelo to Herons", "unclear"),
        (", 2028 second swap to Herons", "pass"),
    ],
)
def test_a_team_has_to_get_something(trade, gets, result):
    sides = list(SENDS_ONLY)
    sides[1] += gets
    assert check(trade(*sides), HERONS, "send and get")["result"] == result


def test_cash_that_comes_from_two_teams_is_added_up(trade):
    sides = list(SENDS_ONLY)
    sides[1], sides[3] = sides[1] + ", $55,000 to Herons", sides[3] + ", $55,000 to Herons"
    assert check(trade(*sides), HERONS, "send and get")["result"] == "pass"


def test_dealing_with_one_team_is_still_not_legal_when_it_also_sends_nothing(trade):
    move = trade("Gulls", "9006 to Goats", "Goats", "9053 to Gulls, 9055 to Herons", "Herons", "nothing")
    assert (move["verdict"], check(move, HERONS, "touch")["result"]) == ("not legal", "broken")


def test_two_teams_are_not_held_to_it(trade):
    move = trade("Gulls", "9006", "Goats", "9053")
    assert "send and get" not in {c["about"] for t in move["teams"] for c in t["checks"]}


def test_sending_nothing_in_words(words):
    said = words("trade", *GETS_ONLY, "nothing")
    assert (
        "LIKELY NOT LEGAL: it gets something and sends nothing. Cap guides say every team in a trade has to send "
        "something and get something (rule T19). We found it in no official text, and cbaguide says"
    ) in said
    said = words("trade", *GETS_ONLY, "$54,999 to Gulls, $55,000 to Goats")
    assert "it gets something and sends only $109,999 in cash, when it takes $110,000 to count" in said
    said = words("trade", *GETS_ONLY[:2], "Goats", "9053 to Gulls, $50,000 to Herons", "Herons", "9070 to Gulls")
    assert "gets only" not in said  # the Goats' player is enough
    said = words("trade", "Gulls", "9006 to Goats", "Goats", "9053 to Gulls", "Herons", "nothing")
    assert "LIKELY NOT LEGAL: it sends nothing and gets nothing. Cap guides say" in said


@pytest.mark.parametrize(
    ("sends", "on", "said_so"),
    [
        ("2027 second top-55 protected to Goats", "2026-12-26", True),
        ("2027 second top-55 protected to Goats", "2026-10-20", True),  # the season's first day
        ("2027 second top-55 protected to Goats", "2026-10-18", False),
        ("2028 second top-55 protected to Goats", "2026-12-26", False),  # not the very next draft
        ("2027 second top-55 protected, then 2028 second to Goats", "2026-12-26", False),  # something always goes
        ("2027 second top-55 protected to Goats, 2028 second to Gulls", "2026-12-26", False),
        ("2027 second to Goats", "2026-12-26", False),
    ],
)
def test_a_pick_that_can_vanish_in_the_next_draft_gets_a_warning(words, league, sends, on, said_so):
    league("hard_caps.csv", "2026-12-15", "2026-09-15")
    folder = league("league.json", "2026-12-26", on)
    said = words("trade", *GETS_ONLY, sends, "--data", folder)
    assert ("may not count once the season has started. Only cbaguide says so (rule T19)" in said) is said_so


# What people type


@pytest.mark.parametrize(
    ("gulls", "about", "problem"),
    [
        ("9006", "taker", "doesn't say which team gets it"),
        ("9006 to the Foxes", "taker", "isn't one other team in this trade"),
        ("9006 to the Gulls", "taker", "isn't one other team in this trade"),
        ("9006 to Goats, Fairweather to Herons", "player", "goes to two teams"),
        ("2028 second to Goats, 2028 second to Herons", "pick", "same pick in it twice"),
        ("9053 to Goats", "player", "not on the Gulls"),
        ("draft rights to Ivo Santangelo", "taker", "doesn't say which team gets it"),
    ],
)
def test_a_trade_that_is_not_clear_is_asked_about(ask, words, gulls, about, problem):
    sides = ("trade", "Gulls", gulls, *CIRCLE[2:])
    (question,) = ask(*sides, code=1)["questions"]
    assert question["about"] == about and problem in question["problem"]
    assert problem in words(*sides, code=1)


def test_the_same_team_twice_is_asked_about(ask):
    (question,) = ask("trade", *CIRCLE, "Gulls", "9007 to Goats", code=1)["questions"]
    assert (question["asked"], question["problem"]) == ("Gulls", "same team twice")


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("2028 second to the Goats top-40 protected", "2028 second, top-40 protected"),
        ("2028 second protected 31 to 40 to Goats", "2028 second, top-40 protected"),
        ("2028 second from the Miners to the Goats", "2028 second from the Miners"),
        ("2028 second to Goats from the Miners", "2028 second from the Miners"),
        ("2028 second swap with the Goats", "the right to swap 2028 seconds"),
        ("$2 million in cash to the Goats", "$2,000,000 in cash"),
        ("$2 million to the Goats in cash", "$2,000,000 in cash"),
        ("cash to Goats $2,000,000", "$2,000,000 in cash"),
        ("2028 round 2 pick to Goats round 2", "2028 second"),
        ("the draft rights to Ivo Santangelo to the Goats", "the draft rights to Ivo Santangelo"),
    ],
)
def test_picks_and_cash_say_who_gets_them(trade, typed, name):
    move = trade("Gulls", f"9006 to Goats, {typed}", *CIRCLE[2:])
    (asset,) = team(move, GULLS)["sends_assets"]
    assert (asset["name"], asset["to_team"]["id"]) == (name, GOATS)


def test_a_choice_for_an_unclear_pick_can_be_typed_as_it_is(ask, league):
    """The Gulls have both other teams' 2027 seconds and not their own."""
    league("picks.csv", "HCG,2027,2,HCG", "HCG,2027,2,none")
    league("picks.csv", "HCM,2027,2,HCM", "HCM,2027,2,HCG")
    folder = league("picks.csv", "PNH,2027,2,PNH", "PNH,2027,2,HCG")

    def asked(sends, **code):
        return ask("trade", "Gulls", sends, *CIRCLE[2:], "--data", folder, **code)

    (question,) = asked("9006 to Goats, 2027 second to Goats", code=1)["questions"]
    assert len(question["options"]) == 2
    (move,) = asked(f"9006 to Goats, {question['options'][0]['id']}")["moves"]
    assert team(move, GULLS)["sends_assets"][0]["to_team"]["id"] == GOATS


def test_a_trade_between_two_teams_can_say_it_too(trade):
    assert trade("Gulls", "9006 to the Goats", "Goats", "9053")["verdict"] == "legal"


# Words


def test_three_teams_in_words(words):
    said = words("trade", *CIRCLE)
    for line in [
        "Sends to the Ridgemont Goats: Jasper Fairweather $12,000,000",
        "Gets from the Pinewood Herons: Barnaby Stonebridge $12,000,000",
        "That rule is only on cap sites. We found it in no official text (rule T19).",
        "T18 Trades with three or more teams (trade, not fully confirmed) https://",
        'T19 Three or more teams: each must "touch" two others (trade, not fully confirmed) https://cbaguide.com',
    ]:
        assert line in said, line
    assert "rule T19" not in words("trade", "Gulls", "9006", "Goats", "9053")


def test_a_broken_touch_rule_in_words(words):
    sides = [part for side in PAIRS.items() for part in side]
    said = words("trade", *sides)
    assert "NOT LEGAL: it only deals with the Goats, and in a trade with three or more teams each one has to" in said
    for thing, line in [
        ("$1,000,000", "With the Herons, $1,000,000 in cash is too little to count, because it takes $1,100,000"),
        ("2028 second swap", "LIKELY NOT LEGAL: it only deals with the Goats"),
        ("2027 second top-40 protected", "WE SAY NOT LEGAL: it only deals with the Goats"),
    ]:
        assert line in words("trade", "Gulls", f"9006 to Goats, {thing} to Herons", *sides[2:]), line
