"""New protection on a first that older terms already cover (rules P1, P5 and T19, #97), asked through the command line.

The Foxes owe the Gulls their 2029 first if it lands 6-30. If it lands 1-5, they owe their 2030 first instead. Every
other first from 2029 on is its team's own. The Stepien answers are the ticket's table, which a blind second answer
agreed with.
"""

import pytest
from test_trade import check, team
from test_trade_picks import trade  # noqa: F401  (every team has its own picks from 2029 to 2033)

TEAMS = {"Gulls": "HCG", "Foxes": "LKF", "Herons": "PNH", "Goats": "RDG"}
OWED = "HCG LKF|LKF HCG"
LANDS = "6-30 1-30|1-5 1-30"
NEVER, NEVER_SWAPS = "can never arrive", "can never happen"
NOT_SAID = "our data doesn't say exactly where"


def terms(landings=LANDS, ways=OWED, unclear=""):
    return [
        ("picks.csv", "LKF,2029,1,LKF,,", "LKF,2029,1,,HCG LKF,Gulls get it at 6-30"),
        ("picks.csv", "LKF,2030,1,LKF,,", "LKF,2030,1,,HCG LKF,Gulls get it if the 2029 first lands 1-5"),
        ("linked_firsts.csv", "HCM-2027,", f"LKF-2029 LKF-2030,{ways},{unclear},{landings}\nHCM-2027,"),
    ]


@pytest.fixture
def send(trade):  # noqa: F811
    """The Foxes send the Herons this, on top of a player for a player."""
    return lambda sent, *args, **more: trade("Foxes", f"9033, {sent}", "Herons", "9063", edits=terms(*args, **more))


def rule(move, name, id_="LKF"):
    return [c for c in team(move, id_)["checks"] if c.get("rule") == name and c["about"] == "draft pick"]


def results(move, name, id_="LKF"):
    return [c["result"] for c in rule(move, name, id_)]


def unsure(move, name, id_="LKF"):
    return [d["what"] for d in team(move, id_)["unclear"] if d["rule"] == name]


@pytest.mark.parametrize(
    ("sent", "stepien"),
    [
        ("2029 first top-5 protected", "pass"),
        ("2029 first top-3 protected", "broken"),
        ("2029 first", "broken"),
        ("2031 first top-5 protected", "broken"),
        ("2029 first 4-30 protected", "broken"),  # at 1-3 it goes, and so does the 2030 first
        ("2030 first top-5 protected", "broken"),  # at 6-30 both years go
        ("2029 first top-10 protected", "pass"),
        ("2029 first 6-30 protected", "broken"),
    ],
)
def test_only_places_that_fit_both_terms_count(send, sent, stepien):
    assert results(send(sent), "P1") == [stepien]


def test_a_pick_that_can_never_arrive_is_cant_tell_and_says_why(send):
    move = send("2029 first top-5 protected")
    assert move["verdict"] == "can't tell"
    (what,) = unsure(move, "P5")
    assert NEVER in what and "only still has the 2029 first at 1-5" in what and "to the Gulls" in what
    assert not any("P1" == d["rule"] for d in team(move, "LKF")["unclear"])


def test_it_says_so_in_words(words, league, send):
    send("2029 first top-5 protected")
    said = words("trade", "Foxes", "9033, 2029 first top-5 protected", "Herons", "9063", "--data", league.folder)
    assert NEVER in said and "(rule P5)" in said


@pytest.mark.parametrize("sent", ["2029 first top-3 protected", "2029 first", "2031 first top-5 protected"])
def test_a_pick_that_can_arrive_is_not_said_to_be_stuck(send, sent):
    assert results(send(sent), "P5") == ["pass"]


# What the data doesn't say


@pytest.mark.parametrize(
    ("sent", "stepien", "p5"),
    [
        ("2029 first top-5 protected", "unclear", "unclear"),
        ("2029 first top-3 protected", "unclear", "unclear"),
        ("2029 first", "broken", "pass"),
        ("2031 first top-5 protected", "broken", "pass"),
    ],
)
def test_without_landing_places_it_never_sounds_sure(send, sent, stepien, p5):
    move = send(sent, landings="")
    assert (results(move, "P1"), results(move, "P5")) == ([stepien], [p5])
    assert move["verdict"] == ("not legal" if stepien == "broken" else "can't tell")
    assert p5 == "pass" or NOT_SAID in unsure(move, "P5")[0]


def test_a_second_with_older_terms_has_no_landing_places_either(trade):  # noqa: F811
    """linked_firsts.csv only has firsts. This one could be protected everywhere older terms leave it."""
    edits = [("picks.csv", "LKF,2030,2,LKF,,", "LKF,2030,2,,HCM LKF,Miners get it at 45-60")]
    move = trade("Foxes", "9033, 2030 second top-44 protected", "Herons", "9063", edits=edits)
    assert move["verdict"] == "can't tell" and NOT_SAID in unsure(move, "P5")[0]
    move = trade("Foxes", "9033, 2030 second", "Herons", "9063")
    assert results(move, "P5") == ["pass"]


def test_a_way_that_is_only_unclear_in_some_places_is_sure_in_the_others(send):
    """Say nobody has published who gets it at 4-5, so the Foxes may keep it there or not."""
    lands = "6-30 1-30/?4-5 1-30|1-3 1-30/?4-5 1-30"
    assert results(send("2029 first top-3 protected", lands), "P1") == ["unclear"]


def test_it_is_sure_where_the_places_are(send):
    lands = "6-30 1-30/?4-5 1-30|1-3 1-30/?4-5 1-30"
    assert results(send("2029 first 2-30 protected", lands), "P1") == ["broken"]


# A fallback


@pytest.mark.parametrize(
    ("sent", "stepien"),
    [
        # It lands 4-5 and goes, and then the 2030 first goes to the Gulls
        ("2029 first top-3 protected, then 2031 first", "broken"),
        # It stays at 1-5, the 2030 first goes to the Gulls and the 2031 first to the Herons
        ("2029 first top-5 protected, then 2031 first", "broken"),
        # At 1-5 the 2030 first is the Gulls'. At 6-30 nobody knows if the fallback is owed
        ("2029 first top-5 protected, then 2030 first", "unclear"),
        ("2029 first top-5 protected, then 2033 first", "pass"),
    ],
)
def test_a_fallback_uses_the_same_landing_place(send, sent, stepien):
    assert results(send(sent), "P1") == [stepien]


def test_which_of_the_two_never_arrives(send):
    """When the 2029 first stays at 1-5, older terms send the 2030 first to the Gulls."""
    dead = [what for what in unsure(send("2029 first top-5 protected, then 2030 first"), "P5") if NEVER in what]
    assert len(dead) == 1 and "the 2029 first at 1-5" in dead[0]


# Two picks at once


def same_draft(landings="1-29 2-30|2-30 1-29"):
    """The Foxes get the better of their own 2029 first and the Herons'. The Goats get the other one."""
    return [
        ("picks.csv", "LKF,2029,1,LKF,,", "LKF,2029,1,,LKF RDG,Foxes get the better one"),
        ("picks.csv", "PNH,2029,1,PNH,,,no,,made up,", "PNH,2029,1,,LKF RDG,The same,no,,made up,LKF:1-30"),
        ("linked_firsts.csv", "HCM-2027,", f"LKF-2029 PNH-2029,LKF RDG|RDG LKF,,{landings}\nHCM-2027,"),
    ]


def test_the_better_of_two_can_be_protected(trade):  # noqa: F811
    move = trade("Foxes", "9033, 2029 first top-29 protected", "Gulls", "9006", edits=same_draft())
    assert NEVER in " ".join(unsure(move, "P5"))  # the better of two is never 30th


def test_two_picks_in_one_draft_may_not_land_there_together(trade):  # noqa: F811
    """They have both 2029 firsts and no 2030 one only if both land 1-5. Our data has the places for each pick by
    itself, so once one has to land 4-5 we can't be sure what that leaves for the other."""
    ways = "LKF LKF HCG|LKF RDG LKF|RDG LKF LKF,,1-5 1-5 1-30|1-30 6-30 1-30|6-30 1-5 1-30"
    edits = [
        ("picks.csv", "LKF,2029,1,LKF,,", "LKF,2029,1,,LKF RDG,see the Herons' one"),
        ("picks.csv", "PNH,2029,1,PNH,,", "PNH,2029,1,,LKF RDG,Foxes get it at 1-5"),
        ("picks.csv", "LKF,2030,1,LKF,,", "LKF,2030,1,,HCG LKF,Gulls get it if the Foxes have both"),
        ("linked_firsts.csv", "HCM-2027,", f"LKF-2029 PNH-2029 LKF-2030,{ways}\nHCM-2027,"),
    ]
    sent = [f"2029 first from the {name} top-3 protected" for name in ("Foxes", "Herons")]
    move = trade("Foxes", f"9033, {', '.join(sent)}", "Gulls", "9006", edits=edits)
    assert results(move, "P1") == ["unclear"]
    assert "can land that way together" in " ".join(unsure(move, "P1"))


# Swaps


@pytest.mark.parametrize(
    ("protection", "landings", "p5"),
    [
        ("top-5", LANDS, NEVER_SWAPS),
        ("top-3", LANDS, None),
        ("top-5", "", NOT_SAID),
        ("top-3", "", NOT_SAID),
    ],
)
def test_a_protected_swap_is_judged_by_the_same_place(send, protection, landings, p5):
    """The Foxes only still have that first at 1-5, so top-5 protection never lets the Herons swap."""
    move = send(f"right to swap 2029 firsts {protection} protected", landings=landings)
    said = " ".join(unsure(move, "P5"))
    assert (p5 in said) if p5 else not said
    assert move["verdict"] == ("can't tell" if p5 else "legal")


def test_a_swap_that_can_never_happen_may_not_be_enough_to_send(trade):  # noqa: F811
    move = trade("Foxes", "right to swap 2029 firsts top-5 protected", "Herons", "2033 second", edits=terms())
    assert NEVER_SWAPS in " ".join(unsure(move, "X12"))


def test_a_swap_that_can_never_happen_is_no_link(trade):  # noqa: F811
    touch = check(circle(trade, "right to swap 2029 firsts top-5 protected"), "LKF", "touch")
    assert touch["result"] == "likely broken" and NEVER_SWAPS in touch["what"]


def test_a_swap_with_a_pick_the_other_team_may_lose(trade):  # noqa: F811
    """The Goats only keep their first at 1-5, and the Foxes own theirs. Protection on theirs doesn't stop the swap."""
    edits = [(file, old.replace("LKF", "RDG"), new.replace("LKF", "RDG")) for file, old, new in terms()]
    move = trade("Foxes", "9033, right to swap 2029 firsts top-5 protected", "Goats", "9053", edits=edits)
    assert results(move, "P5") == ["pass", "pass"]


def test_a_swap_that_older_terms_never_leave_room_for(trade):  # noqa: F811
    """The Foxes only keep their 2029 first when the Herons have none to swap for it."""
    ways = "LKF HCG|RDG PNH,,1-5 1-30|6-30 1-30"
    edits = [
        ("picks.csv", "LKF,2029,1,LKF,,", "LKF,2029,1,,LKF RDG,Goats get it at 6-30"),
        ("picks.csv", "PNH,2029,1,PNH,,", "PNH,2029,1,,HCG PNH,Gulls get it if the Foxes' one lands 1-5"),
        ("linked_firsts.csv", "HCM-2027,", f"LKF-2029 PNH-2029,{ways}\nHCM-2027,"),
    ]
    move = trade("Foxes", "9033, right to swap 2029 firsts", "Herons", "9063", edits=edits)
    assert NEVER_SWAPS in " ".join(unsure(move, "P5")) and "protection" not in " ".join(unsure(move, "P5"))


def test_sending_a_pick_we_cannot_place_may_not_be_enough(trade):  # noqa: F811
    move = trade("Foxes", "2029 first top-5 protected", "Herons", "2033 second", edits=terms(""))
    assert "may never arrive" in " ".join(unsure(move, "X12"))


# Three teams


def circle(trade, pick, landings=LANDS):  # noqa: F811
    """All that moves between the Foxes and the Herons is the pick. The Gulls deal with both."""
    sides = ("Foxes", f"Vanterpool to Gulls, {pick} to Herons")
    sides += ("Gulls", "Cormac Thistlewood to Foxes, 2033 second to Herons", "Herons", "2033 second to Gulls")
    return trade(*sides, edits=terms(landings))


def test_a_pick_that_can_never_arrive_is_no_link(trade):  # noqa: F811
    move = circle(trade, "2029 first top-5 protected")
    touch = check(move, "LKF", "touch")
    assert touch["result"] == "likely broken"
    said = touch["what"] + touch["rests_on"][0]["what"]
    assert "With the Herons, all that moves is a pick that can never arrive" in said
    assert "Three cap guides" in said and "may share one source" in said
    assert move["verdict"] == "likely not legal"


def test_a_pick_that_can_arrive_is_still_judged_as_one_that_might_not(trade):  # noqa: F811
    (doubt,) = check(circle(trade, "2029 first top-3 protected"), "LKF", "touch")["unclear"]
    assert "might not go" in doubt["what"] and doubt["question"] == "T19-pick-that-might-not-go"


def test_a_link_on_a_pick_with_no_landing_places_cant_be_told(trade):  # noqa: F811
    touch = check(circle(trade, "2029 first top-5 protected", ""), "LKF", "touch")
    assert touch["result"] == "unclear" and "may never arrive" in touch["unclear"][0]["what"]


def test_a_pick_that_can_never_arrive_may_not_be_enough_to_send(trade):  # noqa: F811
    move = trade("Foxes", "2029 first top-5 protected", "Herons", "2033 second", edits=terms())
    assert NEVER in " ".join(unsure(move, "X12"))
    move = trade("Foxes", "2029 first top-5 protected, $50,000", "Herons", "2033 second")
    assert "a pick that can never arrive and $50,000 in cash" in " ".join(unsure(move, "X12"))


# The next trade in a row


@pytest.mark.parametrize(("protection", "result"), [("top-3", "unclear"), ("top-2", "pass"), ("top-10", "unclear")])
def test_the_second_trade_knows_where_the_first_one_left_the_pick(plan, trade, protection, result):  # noqa: F811
    """After the first trade the Foxes only keep their 2029 first at 1-3."""
    trade("Foxes", "2033 second", "Herons", "2033 second")
    first = ("trade", "Foxes", "2029 first top-3 protected", "Herons", "2033 second")
    move = plan(first, ("trade", "Foxes", f"2029 first {protection} protected", "Goats", "2033 second"))["moves"][1]
    assert results(move, "P5") == [result]
    assert any("only still has the 2029 first at 1-3" in what for what in unsure(move, "P5")) == (result == "unclear")


def test_a_first_with_an_owner_again_still_decides_who_gets_the_next_one(plan, trade):  # noqa: F811
    """The 2031 first comes back, so it's the Foxes'. The Herons still get the 2032 one only if it lands 1-5, and then
    the Foxes keep the 2031 one."""
    trade("Foxes", "2033 second", "Herons", "2033 second")
    first = ("trade", "Foxes", "2031 first top-5 protected, then 2032 first", "Herons", "2033 second")
    back = ("trade", "Herons", "2031 first from the Foxes", "Foxes", "2030 second")
    third = ("trade", "Foxes", "2031 first top-5 protected", "Goats", "2033 second")
    assert results(plan(first, back, third)["moves"][2], "P1") == ["pass"]


def test_a_swap_in_the_next_trade_is_only_legal_if_both_places_surely_go_together(plan, trade):  # noqa: F811
    """The Gulls only have their own 2028 first when it's better than the Foxes' one, which the Foxes now only still
    have at 2-5. So it lands 1-4, and this protection never lets it go. Our data has each pick's places by itself."""
    trade("Foxes", "2033 second", "Herons", "2033 second")
    first = ("trade", "Foxes", "2028 first from the Foxes top-5 protected", "Herons", "2033 second")
    swap = ("trade", "Gulls", "right to swap 2028 first from the Gulls top-5 protected", "Foxes", "2032 second")
    move = plan(first, swap)["moves"][1]
    assert move["verdict"] == "can't tell" and NOT_SAID in " ".join(unsure(move, "P5", "HCG"))


# The data


@pytest.mark.parametrize(
    ("landings", "problem"),
    [
        ("6-30 1-30", "landings has 1 entry for 2 ways"),
        ("6-30|1-5", "needs the places for each pick"),
        ("6-31 1-30|1-5 1-30", "6-31"),
        ("6-30 1-30|5-1 1-30", "5-1"),
        ("6-30 x|1-5 1-30", "'x'"),
        ("6-30 1-30|1-4 1-30", "landings never has LKF-2029 at 5"),
    ],
)
def test_landing_places_that_cannot_be_right_are_refused(ask, league, trade, landings, problem):  # noqa: F811
    trade("Foxes", "2033 second", "Herons", "2033 second")
    for edit in terms(landings):
        league(*edit)
    assert problem in " ".join(ask("sheet", "Foxes", "--data", league.folder, code=1)["problems"])
