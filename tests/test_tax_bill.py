"""The luxury tax bill, rule M8. Expected bills are published ones, or worked out by hand from the CBA's rates.

In the made-up league the Goats have been over the tax in 3 of the last 4 seasons, and the Herons never have.
"""

import pytest

HERONS = "9063,active,45000000"  # their total is $160,961,000, so $115,961,000 without him
GOATS = "active,55000000"  # their total is $221,686,001, so $166,686,001 without him


@pytest.fixture
def bill(ask, league):
    """The tax part of the sheet when a team's tax salary is exactly this much."""

    def run(team, tax_salary):
        old, rest = {"Herons": (HERONS, 115_961_000), "Goats": (GOATS, 166_686_001)}[team]
        path = league.folder / "salaries.csv"
        before = path.read_text()
        folder = league("salaries.csv", old, f"{old.rsplit(',', 1)[0]},{tax_salary - rest}")
        sheet = ask("sheet", team, "--data", folder)["cap_sheets"][0]
        path.write_text(before)
        assert sheet["tax_salary"]["amount"] == tax_salary
        return sheet["tax_bill"]

    return run


@pytest.mark.parametrize(
    ("team", "tax_salary", "expected"),
    [
        # Hoops Rumors' own example, August 2026. It starts from $214,279,492 but taxes $1 less of it in the last band.
        ("Herons", 214_279_491, 19_676_219),
        ("Goats", 200_897_322, 1_407_966),  # its example for a repeat payer
        ("Herons", 233_000_000, 108_457_000),  # cbaguide's example, six bands up
    ],
)
def test_published_bills(bill, team, tax_salary, expected):
    assert bill(team, tax_salary)["amount"] == expected


NORMAL, REPEAT = [1, 1.25, 3.5, 4.75, 5.25, 5.75], [3, 3.25, 5.5, 6.75, 7.25, 7.75]


@pytest.mark.parametrize("edge", [0, 1, 2, 3, 4, 5])
@pytest.mark.parametrize(("team", "rates"), [("Herons", NORMAL), ("Goats", REPEAT)])
def test_one_dollar_on_either_side_of_each_band(bill, team, rates, edge):
    """Bands are $6,064,000 wide, from the tax line of $200,428,000. The next rate starts a dollar past the edge."""
    line = 200_428_000 + edge * 6_064_000
    full = [{"rate": rate, "dollars": 6_064_000} for rate in rates[:edge]]
    assert bill(team, line)["bands"] == full
    assert bill(team, line + 1)["bands"] == [*full, {"rate": rates[edge], "dollars": 1}]
    if edge:
        assert bill(team, line - 1)["bands"] == [*full[:-1], {"rate": rates[edge - 1], "dollars": 6_063_999}]
    else:
        assert bill(team, line - 1)["amount"] == 0


@pytest.mark.parametrize(
    ("team", "tax_salary", "expected"),
    [
        # Worked out from the CBA's rates by someone who hadn't seen the code. Cents are rounded.
        ("Herons", 206_492_000, 6_064_000),
        ("Herons", 206_492_001, 6_064_001),
        ("Herons", 212_556_000, 13_644_000),
        ("Herons", 212_556_001, 13_644_004),
        ("Goats", 206_491_999, 18_191_997),
        ("Goats", 206_492_000, 18_192_000),
        ("Goats", 206_492_001, 18_192_003),
        ("Goats", 212_556_000, 37_900_000),
        ("Goats", 212_556_001, 37_900_006),
    ],
)
def test_bills_worked_out_by_hand(bill, team, tax_salary, expected):
    assert bill(team, tax_salary)["amount"] == expected


def test_a_bill_is_always_an_estimate_and_says_which_rate_and_why(ask):
    foxes, goats = (ask("sheet", name)["cap_sheets"][0]["tax_bill"] for name in ("Foxes", "Goats"))
    assert (foxes["estimate"], foxes["rate"], foxes["seasons_over"]) == (True, "normal", ["2025-26", "2023-24"])
    assert (goats["rate"], goats["seasons_over"]) == ("repeat", ["2025-26", "2024-25", "2022-23"])
    assert foxes["amount"] == 9_217_750  # $6,064,000 at $1, then $2,523,000 at $1.25


def test_a_team_under_the_line_owes_nothing(ask):
    bill = ask("sheet", "Gulls")["cap_sheets"][0]["tax_bill"]
    assert (bill["amount"], bill["over_by"], bill["bands"], bill["estimate"]) == (0, 0, [], True)


def test_two_seasons_and_one_unknown_shows_both_bills(ask, league):
    folder = league("tax_history.csv", "LKF,2024-25,no,made up\n", "")
    bill = ask("sheet", "Foxes", "--data", folder)["cap_sheets"][0]["tax_bill"]
    assert (bill["rate"], bill["amount"]) == ("unknown", None)
    assert (bill["if_normal"], bill["if_repeat"]) == (9_217_750, 26_391_750)  # $6,064,000 at $3, the rest at $3.25


def test_an_unknown_season_that_cannot_change_the_rate_is_no_problem(ask, league):
    folder = league("tax_history.csv", "LKF,2023-24,yes,made up\n", "")
    assert ask("sheet", "Foxes", "--data", folder)["cap_sheets"][0]["tax_bill"]["rate"] == "normal"
    folder = league("tax_history.csv", "RDG,2023-24,no,made up\n", "")
    assert ask("sheet", "Goats", "--data", folder)["cap_sheets"][0]["tax_bill"]["rate"] == "repeat"


def test_a_season_five_years_back_does_not_count(ask, league):
    folder = league("tax_history.csv", "LKF,2022-23,no,made up\n", "LKF,2022-23,no,made up\nLKF,2021-22,yes,made up\n")
    assert ask("sheet", "Foxes", "--data", folder)["cap_sheets"][0]["tax_bill"]["rate"] == "normal"


def test_a_missing_salary_leaves_only_the_least_the_bill_can_be(ask, league):
    folder = league("salaries.csv", "HCM,2026-27,9018,active,42000000,", "HCM,2026-27,9018,active,102000000,")
    bill = ask("sheet", "Miners", "--data", folder)["cap_sheets"][0]["tax_bill"]
    # $208,348,263 counted so far: $6,064,000 at $1 and $1,856,263 at $1.25
    assert (bill["amount"], bill["at_least"]) == (None, 8_384_329)
    bill = ask("sheet", "Miners")["cap_sheets"][0]["tax_bill"]
    assert (bill["amount"], bill["at_least"]) == (None, 0)
