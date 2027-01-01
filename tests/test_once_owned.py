"""Adding protection to another team's pick that a team only has on terms (rule P5, #81).

Two cap guides say a team can do it if it once owned that pick outright and put the protection on it itself. Here the
Gulls got the Herons' 2029 first with nothing attached, and gave the Goats the part at 5-30.
"""

import pytest
from test_trade import team

HERONS_FIRST = "PNH,2029,1"
OWNED = "HCG,,,no,,made up,"
KEPT = "the Goats get it at 5-30. At 1-4 the Gulls keep it"
GULLS, FOXES = "Cormac Thistlewood", "Vanterpool"  # a legal trade by themselves
TO_GOATS = ("trade", "Gulls", "2029 first from the Herons top-4 protected", "Goats", "2030 second")
GUIDES = "cbaguide.com", "sportsbusinessclassroom.com"


@pytest.fixture
def herons_first(league):
    """Set who has the Herons' 2029 first. Every other team's picks from 2029 to 2033 are its own."""

    def run(row):
        path = league.folder / "picks.csv"
        every = [(t, y, r) for t in ("HCG", "HCM", "LKF", "RDG", "PNH") for y in range(2029, 2034) for r in (1, 2)]
        rows = [f"{t},{y},{r},{t},,,no,,made up,\n" for t, y, r in every if f"{t},{y},{r}" != HERONS_FIRST]
        path.write_text(path.read_text() + "".join(rows) + f"{HERONS_FIRST},{row}\n")
        return league.folder

    return run


def open_to(once_owned, teams="HCG RDG"):
    return f",{teams},{KEPT},no,,made up,{once_owned}"


@pytest.fixture
def send(ask, herons_first):
    """The Gulls send their part of the Herons' 2029 first to the Foxes."""

    def run(row, terms="", giver="Gulls"):
        sides = (giver, f"{GULLS}, 2029 first from the Herons{terms}", "Foxes", FOXES)
        (move,) = ask("trade", *sides, "--data", herons_first(row))["moves"]
        return move

    return run


def p5(move, team_id="HCG"):
    """The first one is about the pick itself, and any more are about what comes after it."""
    return next(check for check in team(move, team_id)["checks"] if check.get("rule") == "P5")


def said_by(check):
    return " ".join(filter(None, [check["what"], *(d["what"] for d in [*check["unclear"], *check["rests_on"]])]))


# The five answers in the ticket


@pytest.mark.parametrize(
    ("row", "terms", "verdict", "result"),
    [
        (OWNED, " top-2 protected", "legal", "pass"),
        (open_to("HCG:1-4"), " top-2 protected", "likely legal", "pass"),
        (open_to("none"), " top-2 protected", "likely not legal", "likely broken"),
        (open_to(""), " top-2 protected", "can't tell", "unclear"),
        (open_to("HCG:?"), " top-2 protected", "can't tell", "unclear"),
        (open_to("none"), "", "legal", "pass"),
        (open_to(""), "", "legal", "pass"),
        (open_to("RDG:5-30"), " top-2 protected", "likely not legal", "likely broken"),  # another team did
    ],
)
def test_who_can_add_protection(send, row, terms, verdict, result):
    move = send(row, terms)
    assert (move["verdict"], p5(move)["result"]) == (verdict, result)


def test_likely_legal_says_why_and_whose_word_it_is(words, herons_first):
    sides = ("Gulls", f"{GULLS}, 2029 first from the Herons top-2 protected", "Foxes", FOXES)
    said = words("trade", *sides, "--data", herons_first(open_to("HCG:1-4")))
    assert "as the Gulls did with the 2029 first from the Herons (rule P5)" in said
    assert "two cap guides" in said and "no official text" in said and "one league source" in said
    assert all(guide in said for guide in GUIDES)


def test_not_knowing_says_what_is_missing(send):
    assert "our data doesn't say if it did" in said_by(p5(send(open_to(""), " top-2 protected")))


# Only what the team still has


@pytest.mark.parametrize(
    ("terms", "result"),
    [
        (" top-3 protected", "pass"),
        (" 3-10 protected", "pass"),  # it would go at 1-2
        (" top-4 protected", "unclear"),
        (" top-10 protected", "unclear"),
        (" 5-30 protected", "pass"),  # the part it already sent, which changes nothing
    ],
)
def test_new_protection_has_to_leave_something_to_send(send, terms, result):
    found = p5(send(open_to("HCG:1-4"), terms))
    assert found["result"] == result
    assert result == "pass" or "only still has the 2029 first from the Herons at 1-4" in said_by(found)


@pytest.mark.parametrize("after", ["", ", then 2030 second", ", then $1,000,000"])
def test_a_pick_that_can_never_arrive_cannot_be_judged(send, after):
    found = p5(send(open_to("HCG:1-4"), f" top-4 protected{after}"))
    assert found["result"] == "unclear" and "can never arrive" in said_by(found)


def test_the_new_protection_still_has_to_pass_the_ban(send):
    move = send(open_to("HCG:1-20"), " top-14 protected")
    assert move["verdict"] == "not legal"
    assert {c["rule"] for c in team(move, "HCG")["checks"] if c["result"] == "broken"} == {"P4"}


# The next trade in a row


def then(terms, giver="Gulls", year=2031):
    return ("trade", giver, f"2029 first from the Herons{terms}", "Foxes", f"{year} second")


@pytest.fixture
def in_a_row(plan, herons_first):
    """plan() with the league as it is in this file."""

    def run(*moves, row=OWNED):
        herons_first(row)
        return plan(*moves)

    return run


def verdicts(answer):
    return [move["verdict"] for move in answer["moves"]]


@pytest.mark.parametrize(
    ("moves", "expected"),
    [
        ([TO_GOATS, then(" top-2 protected")], ["legal", "likely legal"]),
        # The Goats only ever had it on terms
        ([TO_GOATS, then(" top-10 protected", "Goats")], ["legal", "likely not legal"]),
        ([TO_GOATS, then("", "Goats")], ["legal", "legal"]),
        # After the second one the Gulls only have it at 1-2
        (
            [TO_GOATS, then(" top-2 protected"), then(" top-1 protected", year=2032)],
            ["legal"] + ["likely legal"] * 2,
        ),
        (
            [TO_GOATS, then(" top-2 protected"), then(" top-2 protected", year=2032)],
            ["legal", "likely legal", "can't tell"],
        ),
        # It sent all it had left
        ([TO_GOATS, then(""), then(" top-2 protected", year=2032)], ["legal", "legal", "not legal"]),
        # The same when its protection is only about the part it sent before
        (
            [TO_GOATS, then(" 5-10 protected"), then(" top-2 protected", year=2032)],
            ["legal", "likely legal", "not legal"],
        ),
        (
            [TO_GOATS, then(" 5-10 protected, then $1,000,000"), then("", year=2032)],
            ["legal", "likely legal", "not legal"],
        ),
        # Swap rights aren't protection, and no source says if they count
        (
            [("trade", "Gulls", "2029 first swap from the Herons", "Goats", "2030 second"), then(" top-2 protected")],
            ["legal", "can't tell"],
        ),
        # Nor if it goes only when another pick stays
        (
            [
                (
                    "trade",
                    "Gulls",
                    "own 2029 first top-4 protected then 2029 first from the Herons",
                    "Goats",
                    "2030 second",
                ),
                then(" top-2 protected"),
            ],
            ["legal", "can't tell"],
        ),
    ],
)
def test_the_next_trade_knows_who_put_the_terms_on(in_a_row, moves, expected):
    assert verdicts(in_a_row(*moves)) == expected


def test_traded_away_whole_and_back_on_terms_does_not_count(in_a_row):
    away = ("trade", "Gulls", "2029 first from the Herons", "Goats", "2030 second")
    back = ("trade", "Goats", "2029 first from the Herons top-4 protected", "Gulls", "2031 second")
    assert verdicts(in_a_row(away, back, then(" top-10 protected"))) == ["legal", "legal", "likely not legal"]


def test_sending_its_part_away_and_getting_it_back_cannot_be_judged(in_a_row):
    """It did own the pick outright and put the first terms on it, so "likely not" would rest on something untrue."""
    back = ("trade", "Foxes", "2029 first from the Herons", "Gulls", "2032 second")
    answer = in_a_row(TO_GOATS, then(""), back, then(" top-2 protected", year=2033))
    assert verdicts(answer) == ["legal", "legal", "legal", "can't tell"]


def test_getting_more_of_it_back_leaves_it_open(in_a_row):
    """The Gulls have it at 1-4 by their own terms, and now elsewhere too by the Goats'. No source covers that."""
    back = ("trade", "Goats", "2029 first from the Herons top-10 protected", "Gulls", "2031 second")
    owned = open_to("HCG:1-4 RDG:5-30", "HCG RDG")
    assert verdicts(in_a_row(back, then(" top-2 protected"), row=owned)) == ["likely legal", "can't tell"]


def test_the_terms_after_it_say_what_each_team_has(in_a_row):
    answer = in_a_row(TO_GOATS, then(" top-2 protected"))
    (gulls,) = [sheet for sheet in answer["cap_sheets"] if sheet["team"]["id"] == "HCG"]
    (pick,) = [p for p in gulls["picks"]["depends"] if (p["from"]["id"], p["year"], p["round"]) == ("PNH", 2029, 1)]
    assert pick["terms"] == (
        "The Goats get it unless it lands 1-4. Then the Gulls keep it. If it would have gone to the Gulls, the Foxes "
        "get it unless it lands 1-2. Then the Gulls keep it."
    )


# The column


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        (open_to("LKF:1-4"), "once_owned names LKF, which can't get the pick"),
        (open_to("PNH:1-4", "HCG PNH"), "for other teams than PNH"),
        (open_to("HCG"), "once_owned is 'HCG'"),
        (open_to("HCG:1-31"), "this round is picks 1 to 30"),
        (open_to("HCG:4-1"), "this round is picks 1 to 30"),
        (open_to("HCG:1-4 HCG:?"), "names a team twice"),
        (OWNED + "none", "once_owned has to be empty when the owner is known"),
    ],
)
def test_a_wrong_cell_is_an_error(ask, herons_first, row, problem):
    problems = ask("sheet", "Gulls", "--data", herons_first(row), code=1)["problems"]
    assert any(problem in one for one in map(str, problems)), problems
