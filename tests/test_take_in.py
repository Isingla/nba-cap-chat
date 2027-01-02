"""The most a team can take in for what it sends, by any rule, and never over a line it's held to.

The amounts in MOST are worked out by hand from the CBA, Article VII 6(j)(1), 6(j)(3) and 2(e)(4), with the 2026-27
aprons of $209,015,000 and $221,686,000.
"""

import pytest
from test_how_sure import TAXPAYER

M = 1_000_000
FIRST, SECOND = "first_apron", "second_apron"
FIRST_LOCK = "first apron,S4,Used the full mid-level,2026-07-08"
SECOND_LOCK = "second apron,T4,Combined two players in one trade,2026-07-08"
MOST = [  # apron salary before, what it sends, how many it gets, its lock, the most, the line that holds it, a new lock
    (190 * M, [4 * M], 1, None, 8_250_000, None, FIRST),  # twice as much and $250,000
    (190 * M, [20 * M], 1, None, 29_096_000, None, FIRST),  # $9,096,000 more
    (190 * M, [40 * M], 1, None, 50_250_000, None, FIRST),  # 125% and $250,000
    (190 * M, [20 * M, 20 * M], 1, None, 50_250_000, None, FIRST),  # the same for two players together
    (205 * M, [20 * M], 1, None, 24_015_000, FIRST, FIRST),  # $29,096,000 would end over the first apron
    (209_015_000, [20 * M], 1, None, 20 * M, None, None),
    (209_015_001, [20 * M], 1, None, 20 * M, None, None),  # over the first apron, so nothing extra
    (208_900_000, [20 * M], 1, None, 20_115_000, FIRST, None),  # less than the $250,000 before it's over
    (230 * M, [20 * M], 1, None, 20 * M, None, None),
    (221_686_001, [12 * M, 8 * M], 1, None, 19_999_999, SECOND, SECOND),  # together only up to the second apron
    (233 * M, [12 * M, 8 * M], 1, None, 12 * M, None, None),  # so far over it that only one of them counts
    (230 * M, [12 * M, 8 * M], 2, None, 20 * M, None, None),  # one for each
    (190 * M, [20 * M], 1, FIRST_LOCK, 29_096_000, None, FIRST),
    (207 * M, [20 * M], 1, FIRST_LOCK, 22_015_000, FIRST, FIRST),
    (221 * M, [10 * M, 8 * M], 2, SECOND_LOCK, 18 * M, None, None),
]


@pytest.mark.parametrize(("before", "sends", "count", "lock", "most", "held_by", "locks"), MOST)
def test_the_most_is_legal_and_a_dollar_more_is_not(one_side, before, sends, count, lock, most, held_by, locks):
    def gets(pays):
        return one_side(before, sends, pays, **({"lock": lock} if lock else {}))

    found = gets([M] * count)["most_it_can_take_in"]
    assert (found["amount"], found["held_by"], found["at_least"], found["sure"]) == (most, held_by, False, True)
    assert (found["locks_under"]) == locks
    exact = [most] if count == 1 else sorted(sends, reverse=True)
    assert sum(exact) == most
    assert not gets(exact)["broken"] and one_side.move["verdict"] == "legal"
    for i in range(count):
        assert gets([pay + (at == i) for at, pay in enumerate(exact)])["broken"]
        assert one_side.move["verdict"] == "not legal"


@pytest.fixture
def again(one_side, league, ask):
    """Ask the same trade once more after a change. It gives the most the Goats can take in."""

    def run():
        (move,) = ask("trade", *one_side.sides, "--data", league.folder)["moves"]
        return next(team for team in move["teams"] if team["team"]["id"] == "RDG")["most_it_can_take_in"]

    return run


def test_players_on_minimum_deals_come_on_top(one_side, league, again):
    """The Goats get someone on a minimum deal, who needs no matching (T7), and one who does."""
    one_side(230 * M, [20 * M], [10 * M, 2_449_421])
    league("trade_facts.csv", "9064,no,", "9064,yes,")
    found = again()
    assert (found["amount"], found["on_minimum_deals"]) == (22_449_421, 2_449_421)


def test_a_trade_exception_is_used_too(one_side, league, again):
    """$20,000,000 brings back $20,000,000 over the apron, and a second player fits in a $5,000,000 trade exception."""
    one_side(212 * M, [20 * M], [M, M])
    with (league.folder / "exceptions.csv").open("a") as file:
        file.write("RDG,2026-27,trade,available,5000000,2027-12-01,none,Made by trading someone,,made up,\n")
    found = again()
    assert (found["amount"], found["held_by"]) == (25 * M, None)
    pieces = [(piece["rule"], piece["players"], piece["most"]) for piece in found["pieces"]]
    assert sorted(pieces) == [("T2", 1, 20 * M), ("T3", 1, 5 * M)]


def test_what_it_sends_resting_on_one_source_makes_the_most_unsure(one_side):
    found = one_side(230 * M, [20 * M], [10 * M], checking=(9048,))["most_it_can_take_in"]
    assert (found["amount"], found["sure"]) == (20 * M, False)
    # the pay of whoever it gets has no part in the most
    found = one_side(230 * M, [20 * M], [10 * M], checking=(9063,))["most_it_can_take_in"]
    assert (found["amount"], found["sure"]) == (20 * M, True)


def test_no_most_if_nobody_has_to_be_matched(ask):
    """And none if no amount would do: the Goats send no salary and have nothing else to take him in with."""
    (move,) = ask("trade", "Gulls", "9006", "Goats", "2028 second")["moves"]
    assert [team["most_it_can_take_in"] for team in move["teams"]] == [None, None]


def test_our_own_call_is_never_a_sure_most(one_side):
    """Two groups, each with $250,000 on top (T5). One group only gets it once, and that much is sure."""
    found = one_side(200 * M, [10 * M] * 4, [20_250_000] * 2, lock=TAXPAYER)["most_it_can_take_in"]
    assert one_side.move["verdict"] == "we say legal" and found["sure"] is False
