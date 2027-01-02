"""The reason for a trade's verdict in a few words, and when a player it moves can be combined with others again.

Each amount and day is worked out by hand. The limits are from the CBA, Article VII 6(j)(1), (3) and (4) and 2(e)(4).
"""

import re

import pytest
from test_take_in import FIRST_LOCK, M
from test_trade import COMBINE, SWAP, facts
from test_trade_dates import ROOM, day_by_day
from test_trade_picks import trade  # noqa: F401

WHITLOCK_AT_33 = ("salaries.csv", "RDG,2026-27,9053,active,13000000", "RDG,2026-27,9053,active,33000000")
WAIT = facts("9053", tradeable_from="2027-01-15", wait_rule="T11")


def texts(move):
    return [one["text"] for one in (move["reason"], *move["reason"]["others"])]


@pytest.mark.parametrize(
    ("gets", "text", "amount"),
    [  # $20,000,000 brings back $29,096,000 at most, with $9,096,000 added
        (31_196_000, "Goats take back $2.10M too much", 2_100_000),
        (31_196_001, "Goats take back $2.11M too much", 2_100_001),  # rounded up: $2.10M less isn't enough
        (29_096_001, "Goats take back $1 too much", 1),
        (29_097_001, "Goats take back $2K too much", 1_001),
        (30_095_500, "Goats take back $1.00M too much", 999_500),  # never $1000K
    ],
)
def test_too_much_salary_says_how_much_and_rounds_up(one_side, gets, text, amount):
    one_side(190 * M, [20 * M], [gets])
    reason = one_side.move["reason"]
    assert one_side.move["verdict"] == "not legal"
    assert (reason["text"], reason["amount"], reason["team"]) == (text, amount, "RDG")
    assert re.fullmatch(r"T\d", reason["rule"])


def test_under_a_lock_the_line_is_what_makes_it_too_much(one_side):
    # $207,000,000 less $20,000,000 and $22,115,000 more is $100,000 over the first apron of $209,015,000
    one_side(207 * M, [20 * M], [22_115_000], lock=FIRST_LOCK)
    assert one_side.move["reason"]["text"] == "Goats take back $100K too much"


def test_over_a_line_says_which_one_and_by_how_much(trade):  # noqa: F811
    """The Gulls are locked under the first apron, $7,923,342 over where they are now. They take on $21,000,000 more."""
    reason = trade(*SWAP, edits=[WHITLOCK_AT_33])["reason"]
    assert (reason["text"], reason["amount"]) == ("Gulls would be $13.08M over the 1st apron", 13_076_658)
    assert (reason["rule"], reason["team"]) == ("M4", "HCG")


def test_combining_over_the_second_apron_says_so(one_side):
    # Together they would do, and the team ends $3,314,000 over it
    one_side(225 * M, [12 * M, 8 * M], [20 * M])
    assert texts(one_side.move)[0] == "Goats can't combine salaries while over the 2nd apron"


def test_a_wait_comes_after_what_time_does_not_fix(trade):  # noqa: F811
    edits = [WAIT, WHITLOCK_AT_33]
    move = trade(*SWAP, edits=edits)
    assert move["verdict"] == "not legal"
    first, *others = texts(move)
    assert first == "Gulls would be $13.08M over the 1st apron"
    assert "Abner Whitlock can't be traded until January 15, 2027" in others


def test_a_pick_it_cannot_send_is_still_listed_behind_the_money(trade):  # noqa: F811
    edits = [WHITLOCK_AT_33]
    first, *others = texts(trade("Gulls", "9006, 2034 second", "Goats", "9053", edits=edits))
    assert first == "Gulls would be $13.08M over the 1st apron" and others[0] == "A 2034 pick is too far away"


def test_a_day_nobody_can_trade_on_comes_first(trade):  # noqa: F811
    move = trade(*SWAP, on="2027-03-01", edits=[WAIT])
    assert texts(move)[0] == "The trade deadline has passed"


def test_not_confirmed_is_said_with_the_reason(one_side):
    # His pay rests on one source, and 10% less could still be too much or not
    one_side(190 * M, [20 * M], [30 * M], checking=(9063,))
    assert one_side.move["verdict"] == "likely not legal"
    assert one_side.move["reason"]["text"] == "Goats take back $904K too much, but that isn't confirmed"
    one_side(190 * M, [20 * M], [28 * M], checking=(9063,))
    assert one_side.move["verdict"] == "likely legal"
    assert one_side.move["reason"]["text"].startswith("Not confirmed: ")
    assert one_side.move["reason"]["text"].endswith("'s salary")


@pytest.mark.parametrize(
    ("sides", "edits", "verdict", "text"),
    [
        (SWAP, [], "legal", "The salaries fit the rules for both teams"),
        (
            ("Gulls", "9006, 2029 second", "Goats", "9053"),
            [],
            "legal",
            "The salaries and picks fit the rules for both teams",
        ),
        (
            SWAP,
            [facts("9053", can_veto="yes")],
            "legal",
            "Only if Abner Whitlock agrees to it",
        ),
        (
            SWAP,
            [("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,partly")],
            "can't tell",
            "Jasper Fairweather counts for less, because his pay isn't fully guaranteed",
        ),
        (
            COMBINE,
            [*ROOM, facts("9052", combine_from="")],
            "can't tell",
            "We don't know whether Tobias Larkspur joined too recently to be combined with others",
        ),
        (
            COMBINE,
            [*ROOM, facts("9052", combine_from="2027-02-03")],
            "not legal",
            "Tobias Larkspur can't be combined with another player until February 3, 2027",
        ),
        (
            ("Foxes", "2029 first", "Herons", "$1,000,000, 2030 first swap"),
            [],
            "we say legal",
            "It rests on our own call on one unclear rule",
        ),
        (
            ("Foxes", "2029 first", "Herons", "$1,000,000"),
            [],
            "not legal",
            "Foxes give up a first and only get cash for it",
        ),
    ],
)
def test_every_verdict_has_its_reason(trade, sides, edits, verdict, text):  # noqa: F811
    move = trade(*sides, edits=edits)
    assert (move["verdict"], texts(move)[0]) == (verdict, text)


def test_the_command_line_shows_it_under_the_verdict(words):
    said = words("trade", *SWAP)
    assert "  In short: The salaries fit the rules for both teams." in said


LOCK = ("hard_caps.csv", "in a trade,2026-12-15", "in a trade,2026-11-01")


def early(day):
    """The data is from that day, and a lock that came after it has an earlier one."""
    return [("league.json", '"2026-12-26"', f'"{day}"'), LOCK]


# When someone a team just got can be combined with another player (T13)


@pytest.mark.parametrize(
    ("day", "first"),
    [  # two months on. Someone who came by December 16 is free the day before the February 11 deadline at the latest
        ("2026-11-20", "2027-01-20"),
        ("2026-12-10", "2027-02-10"),
        ("2026-12-16", "2027-02-10"),
        ("2026-12-17", "2027-02-17"),
        ("2026-12-31", "2027-03-01"),  # there is no February 31
    ],
)
def test_the_day_he_can_be_combined(trade, day, first):  # noqa: F811
    move = trade(*SWAP, on=day, edits=early(day))
    found = [player["combine"] for team in move["teams"] for player in team["gets"]]
    assert found == [{"rule": "T13", "first_day": first, "sure": True}] * 2
    assert "T13" in move["rules"]


@pytest.mark.parametrize(("day", "first"), [("2026-11-20", "2027-01-20"), ("2026-12-16", "2027-02-10")])
def test_he_can_be_combined_from_that_day_and_not_before(plan, day, first):
    """$12,000,000 and $9,000,000 for $18,000,000 needs the two together."""
    swap, together = ("trade", "Goats", "9053", "Gulls", "9006"), ("trade", "Goats", "9006, 9054", "Herons", "9066")
    edits = early(day)
    for later, allowed in day_by_day(first):
        answer = plan(swap, (*together, "--on", later), edits=edits)
        edits = ()
        came, then = answer["moves"]
        goats = next(team for team in came["teams"] if team["team"]["id"] == "RDG")
        assert goats["gets"][0]["combine"]["first_day"] == first
        assert then["verdict"] == ("legal" if allowed else "not legal"), later
        if not allowed:
            assert texts(then)[0].startswith("Jasper Fairweather can't be combined with another player until ")


def test_someone_who_comes_with_cap_room_can_be_combined_at_once(trade, words):  # noqa: F811
    sides = ("Gulls", "9006 to Goats", "Goats", "9053 to Herons", "Herons", "9067 to Gulls")
    move = trade(*sides, on="2027-01-15")
    herons = next(team for team in move["teams"] if team["team"]["id"] == "PNH")
    assert herons["checks"][0]["way"] == ["T6"]
    assert herons["gets"][0]["combine"] == {"rule": "T13", "first_day": None, "sure": True}
    said = words("trade", *sides, "--on", "2027-01-15")
    assert (
        "Abner Whitlock can be combined with other players in a trade at once, because he comes with cap room" in said
    )
    assert "Jasper Fairweather can't be combined with other players in a trade until March 15, 2027 (rule T13)." in said


def test_no_combine_day_if_the_trade_is_not_legal_or_for_a_two_way_player(trade):  # noqa: F811
    edits = [WHITLOCK_AT_33]
    move = trade(*SWAP, edits=edits)
    assert [player["combine"] for team in move["teams"] for player in team["gets"]] == [None, None]


# What fresh readers of the code found


def test_the_player_who_waits_is_the_one_whose_day_it_is(trade):  # noqa: F811
    """The later one isn't needed, so the trade fits on the first one's day."""
    first, later = "2027-01-20", "2027-02-03"
    sides = ("Goats", "9052, 9054, 9055", "Foxes", "9036, 9042")
    edits = [*ROOM, facts("9052", combine_from=first), facts("9055", combine_from=later)]
    move = trade(*sides, edits=edits)
    goats = next(team for team in move["teams"] if team["team"]["id"] == "RDG")
    wait = goats["checks"][0]["combine_wait"]
    named = {player["first_day"]: player["name"] for player in wait["players"]}
    assert f"{named[wait['first_day']]} can't be combined with another player until" in " ".join(texts(move))


@pytest.mark.parametrize("name", ["Jasper Fairweather Jr.", "J. J. Fairweather"])
def test_a_period_in_a_name_cuts_nothing_off(trade, name):  # noqa: F811
    partly = ("salaries.csv", "9006,active,12000000,0,0,,yes", "9006,active,12000000,0,0,,partly")
    move = trade(*SWAP, edits=[("players.csv", "Jasper Fairweather", name), partly])
    assert texts(move)[0] == f"{name} counts for less, because his pay isn't fully guaranteed"


def test_no_amount_if_we_do_not_know_how_much_too_much(ask):
    (move,) = ask("trade", "Miners", "9020", "Foxes", "9047")["moves"]
    assert "Foxes take back too much salary" in texts(move)
    assert not [text for text in texts(move) if "$0" in text]


def test_the_split_shown_adds_up_to_the_most(ask, words):
    """Each rule's own limit would add up to more than the Foxes' hard spending limit allows."""
    sides = ("trade", "Herons", "9063, 9069", "Foxes", "9046, 9041")
    (move,) = ask(*sides)["moves"]
    foxes = next(team for team in move["teams"] if team["team"]["id"] == "LKF")["most_it_can_take_in"]
    assert foxes["held_by"] == "first_apron"
    assert sum(piece["pay"] for piece in foxes["pieces"]) + foxes["on_minimum_deals"] == foxes["amount"]
    assert "One way to split that: " in words(*sides)
