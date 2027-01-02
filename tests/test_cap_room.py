"""Exceptions, holds and cap room. The Herons have $160,961,000 of contracts, $4,000,000 under the cap in rule M1.

Expected answers are worked out by hand from the CBA, Article VII 4(d), 4(e), 4(f) and 6(n), by someone who hadn't seen
the code.
"""

import pytest

HOLD = "PNH,2026-27,,none,,,,,,made up"


@pytest.fixture
def herons(ask, league):
    """The Herons' cap sheet after some changes to the made-up league."""

    def run(*edits):
        for edit in edits:
            league(*edit)
        return ask("sheet", "Herons", "--data", league.folder)["cap_sheets"][0]

    return run


PRESEASON = [
    ("league.json", "2026-12-26", "2026-10-19"),
    ("hard_caps.csv", "2026-12-15", "2026-07-15"),  # a trade can't be after the data's own date
]


def room(sheet):
    return sheet["cap_room"]["status"], sheet["cap_room"]["amount"]


def test_each_exception_says_how_much_is_left_and_when_it_runs_out(ask):
    exceptions = ask("sheet", "Gulls")["cap_sheets"][0]["exceptions"]
    assert exceptions["status"] == "known"
    assert [(e["exception"], e["status"], e["amount"], e["expires"]) for e in exceptions["list"]] == [
        ("bi-annual", "available", 5_477_000, "2027-04-11"),
        ("trade", "available", 6_500_000, "2027-02-05"),
        ("trade", "available", 1_200_000, "2027-07-06"),
        ("full mid-level", "used up", 0, "2027-04-11"),
    ]
    assert [e["locks_under"] for e in exceptions["list"]] == ["first_apron", "first_apron", None, "first_apron"]
    assert [e["rule"] for e in exceptions["list"]] == ["S7", "T3", "T3", "S4"]
    assert exceptions["list"][2]["unclear"].startswith("Two reports differ")


def test_an_exception_past_its_last_day_is_gone(ask, league):
    def trades(day):
        folder = league("league.json", trades.day, day)
        trades.day = day
        listed = ask("sheet", "Gulls", "--data", folder)["cap_sheets"][0]["exceptions"]["list"]
        return [e["amount"] for e in listed if e["exception"] == "trade"]

    trades.day = "2026-12-26"
    assert trades("2027-02-05") == [6_500_000, 1_200_000]
    assert trades("2027-02-06") == [1_200_000]


def test_a_team_over_an_apron_cannot_use_what_would_lock_it_there(ask):
    listed = ask("sheet", "Goats")["cap_sheets"][0]["exceptions"]["list"]
    assert {e["exception"]: e["blocked_by"] for e in listed} == {
        "taxpayer mid-level": "second_apron",  # $1 over it
        "trade": "first_apron",
    }
    listed = ask("sheet", "Gulls")["cap_sheets"][0]["exceptions"]["list"]
    assert {e["blocked_by"] for e in listed} == {None}


def test_no_rows_means_we_do_not_know_the_exceptions(ask, league):
    path = league.folder / "exceptions.csv"
    path.write_text("".join(row for row in path.open() if not row.startswith("PNH")))
    sheet = ask("sheet", "Herons", "--data", league.folder)["cap_sheets"][0]
    assert sheet["exceptions"] == {"status": "unknown", "shrunk": False, "list": []}
    assert room(sheet) == ("unknown", None)
    assert sheet["cap_room"]["missing"] == ["exceptions"]


def test_exceptions_that_add_up_to_a_dollar_more_than_the_gap_leave_no_room(herons):
    sheet = herons()
    assert room(sheet) == ("no room", 0)
    assert sheet["cap_room"]["under_cap_by"] == 4_000_000
    assert sheet["cap_room"]["exceptions_count"] == 4_000_001
    assert sheet["cap_room"]["if_given_up"] == 4_000_000


@pytest.mark.parametrize("left", ["1000000", "999999"])
def test_exceptions_that_add_up_to_the_gap_or_less_are_lost_and_the_room_is_real(herons, left):
    sheet = herons(("exceptions.csv", ",1000001,", f",{left},"))
    assert room(sheet) == ("room", 4_000_000)
    assert {e["lost"] for e in sheet["exceptions"]["list"]} == {True}


def test_the_room_mid_level_does_not_use_up_room(herons):
    sheet = herons(
        (
            "exceptions.csv",
            "PNH,2026-27,full mid-level,available,3000000",
            "PNH,2026-27,room mid-level,available,9366000",
        ),
        (
            "exceptions.csv",
            "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,",
            "PNH,2026-27,bi-annual,not available,,,,Used cap room",
        ),
    )
    assert room(sheet) == ("room", 4_000_000)
    assert sheet["exceptions"]["list"][0]["lost"] is False


def test_an_exception_the_league_has_not_granted_does_not_count(herons):
    asked = (
        "PNH,2026-27,bi-annual,not available,,,,Used last season,,made up,\n"
        "PNH,2026-27,disabled player,asked for,9000000,2027-03-10,"
    )
    assert room(herons(("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,", asked))) == (
        "room",
        4_000_000,
    )


def test_a_team_over_the_cap_has_no_room_whatever_else_is_unknown(ask, league):
    path = league.folder / "exceptions.csv"
    path.write_text(path.read_text().splitlines()[0] + "\n")
    assert room(ask("sheet", "Goats", "--data", league.folder)["cap_sheets"][0]) == ("no room", 0)


def test_a_missing_exception_amount_only_matters_if_it_could_change_the_answer(herons):
    assert room(herons(("exceptions.csv", ",3000000,", ",,"))) == ("unknown", None)
    assert room(herons(("exceptions.csv", ",1000001,", ",4000001,"))) == ("no room", 0)


def test_a_missing_salary_leaves_room_unknown(herons):
    assert room(herons(("salaries.csv", "9069,active,6000000", "9069,active,"))) == ("unknown", None)


def test_unknown_holds_only_matter_if_they_could_change_the_answer(herons):
    sheet = herons(("holds.csv", HOLD + "\n", ""))
    assert sheet["holds"] == {"status": "unknown", "list": []}
    assert room(sheet) == ("no room", 0)  # a hold can only make the gap smaller
    sheet = herons(("exceptions.csv", ",1000001,", ",1000000,"))
    assert room(sheet) == ("unknown", None)
    assert sheet["cap_room"]["missing"] == ["holds"]


@pytest.mark.parametrize(
    ("hold", "amount"),
    [
        ("full bird,10000000,3,0,", 19_000_000),
        ("full bird,30000000,12,0,", 45_000_000),
        ("full bird,45000000,12,0,", 57_736_350),  # 150% is over his maximum
        ("full bird,45000000,6,0,", 47_250_000),  # his maximum is 105% of his last pay if that is more than $41,240,250
        ("full bird,13870000,5,0,", 20_805_000),  # exactly last season's average: 150%
        ("full bird,13869999,5,0,", 26_352_998),  # a dollar less: 190%
        ("rookie deal,7000000,4,0,", 21_000_000),
        ("rookie deal,13870000,4,0,", 34_675_000),
        ("early bird,8000000,5,0,", 10_400_000),
        ("non-bird,8000000,5,0,", 9_600_000),
        ("non-bird,1900000,5,0,", 2_449_421),  # never less than the minimum
        ("minimum,3000000,5,0,", 2_449_421),
        ("minimum,1300000,1,0,", 2_185_116),
        ("two-way,,,0,", 2_185_116),
        ("full bird,2631579,4,9000000,", 9_000_000),  # restricted, with a bigger qualifying offer
        ("early bird,4500000,3,0,4800000", 4_800_000),  # his rookie option was turned down
        ("first-round pick,5000000,,,", 6_000_000),
    ],
)
def test_what_an_unsigned_player_is_held_at(herons, hold, amount):
    sheet = herons(("holds.csv", HOLD, f"PNH,2026-27,9074,{hold},,made up"))
    (held,) = [h["amount"] for h in sheet["holds"]["list"]]
    assert held == amount
    assert sheet["team_salary"]["amount"] == 160_961_000 + amount
    assert sheet["tax_salary"]["amount"] == 160_961_000  # the tax ignores holds


@pytest.mark.parametrize(
    ("day", "amount"),
    [
        ("2027-01-09", 6_000_000),
        ("2027-01-10", 5_965_517),  # 173/174
        ("2027-02-11", 4_862_069),  # 141/174: unlike an exception, it isn't kept whole until the deadline
        ("2027-04-11", 2_827_586),  # 82/174, the last day of the regular season
        ("2027-04-20", 2_827_586),
    ],
)
def test_a_first_round_picks_hold_likely_gets_smaller_from_january_10(herons, words, league, day, amount):
    """120% of a rookie scale amount that "shall be reduced daily" (VII 4(e)(1), VIII 1(b)(i)). The two together are our
    reading, so the whole amount is there too."""
    sheet = herons(
        ("league.json", "2026-12-26", day),
        ("holds.csv", HOLD, "PNH,2026-27,9074,first-round pick,5000000,,,,,made up"),
    )
    (held,) = sheet["holds"]["list"]
    assert (held["amount"], held["if_not_smaller"]) == (amount, None if amount == 6_000_000 else 6_000_000)
    said = words("sheet", "Herons", "--data", league.folder)
    assert ("If not, $6,000,000 (rule M6)" in said) is (amount != 6_000_000)


def test_a_hold_uses_up_room(herons):
    sheet = herons(("holds.csv", HOLD, "PNH,2026-27,9074,minimum,2000000,5,0,,,made up"))
    # $4,000,000 less $2,449,421
    assert sheet["cap_room"]["under_cap_by"] == 1_550_579
    assert room(sheet) == ("no room", 0)
    sheet = herons(
        ("exceptions.csv", ",3000000,", ",550578,"), ("exceptions.csv", ",1000001,", ",1000001,")
    )  # exactly the gap
    assert room(sheet) == ("room", 1_550_579)


def test_a_restricted_players_offer_counts_toward_the_aprons_but_his_hold_does_not(herons):
    sheet = herons(("holds.csv", HOLD, "PNH,2026-27,9074,full bird,10000000,4,9000000,,,made up"))
    assert sheet["team_salary"]["amount"] == 179_961_000
    assert sheet["apron_salary"]["amount"] == 169_961_000


def test_a_hold_with_a_missing_fact_is_missing_not_zero(herons):
    sheet = herons(("holds.csv", HOLD, "PNH,2026-27,9074,full bird,,4,0,,,made up"))
    assert sheet["team_salary"]["amount"] is None
    assert {"player": "9074", "name": "Dexter Coalbrook", "fact": "hold"} in sheet["team_salary"]["missing"]
    assert sheet["tax_salary"]["amount"] == 160_961_000


def test_empty_spots_count_only_until_the_day_before_the_season(herons):
    # 11 players, so one spot short of 12: $1,357,763
    assert herons(*PRESEASON)["team_salary"]["amount"] == 162_318_763
    assert herons()["empty_spots"] == {"count": 1, "amount": 1_357_763, "rule": "M6"}
    sheet = herons(("league.json", "2026-10-19", "2026-10-20"))
    assert sheet["team_salary"]["amount"] == 160_961_000
    assert sheet["empty_spots"]["count"] == 0


def test_a_hold_fills_an_empty_spot(herons):
    sheet = herons(*PRESEASON, ("holds.csv", HOLD, "PNH,2026-27,9074,two-way,,,0,,,made up"))
    assert sheet["empty_spots"]["count"] == 0


def test_after_the_trade_deadline_exceptions_lose_every_day_since_january_10(herons):
    """February 12 is day 34 of 174 from January 10. 34/174 of $3,000,000 is $586,207, and of $1,000,001 is $195,402."""
    sheet = herons(("league.json", "2026-12-26", "2027-02-11"))
    assert room(sheet) == ("no room", 0)
    assert sheet["exceptions"]["shrunk"] is False
    sheet = herons(("league.json", "2027-02-11", "2027-02-12"))
    assert [e["amount"] for e in sheet["exceptions"]["list"]] == [2_413_793, 804_599]
    assert sheet["exceptions"]["shrunk"] is True
    assert room(sheet) == ("room", 4_000_000)  # what is left is less than the gap now, so the team loses it
    assert sheet["warnings"] == []  # nothing is wrong with the data
    sheet = herons(("exceptions.csv", ",1000001,", ",1000000,"))
    assert room(sheet) == ("room", 4_000_000)
    assert [e["lost"] for e in sheet["exceptions"]["list"]] == [True, True]


def test_a_trade_exception_never_shrinks_so_it_can_settle_it_after_the_deadline(herons):
    trade = "PNH,2026-27,trade,available,4000001,2027-07-06,none,Made by trading Dexter Coalbrook"
    sheet = herons(
        ("league.json", "2026-12-26", "2027-02-12"),
        ("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,", trade),
    )
    assert room(sheet) == ("no room", 0)


def test_the_room_mid_level_shrinks_too(herons):
    sheet = herons(
        ("league.json", "2026-12-26", "2027-02-12"),
        ("exceptions.csv", "PNH,2026-27,full mid-level", "PNH,2026-27,room mid-level"),
        ("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001", "PNH,2026-27,bi-annual,used up,0"),
    )
    assert sheet["exceptions"]["shrunk"] is True
    assert room(sheet) == ("room", 4_000_000)


@pytest.mark.parametrize(
    "disputed",
    [
        "available,1000001,2027-04-11,,,Two reports differ",
        "used up,0,2027-04-11,,,Reports disagree",
        "not available,,,,Used last season,Reports disagree",
    ],
)
def test_a_disputed_exception_only_matters_if_it_could_change_the_answer(herons, disputed):
    was = "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,,"
    sheet = herons(("exceptions.csv", was, f"PNH,2026-27,bi-annual,{disputed}"))
    assert room(sheet) == ("unknown", None)
    assert sheet["cap_room"]["missing"] == ["disputed exceptions"]
    assert room(herons(("exceptions.csv", ",3000000,", ",4000001,"))) == ("no room", 0)


def test_last_seasons_exceptions_and_holds_do_not_carry_over(herons):
    sheet = herons(
        ("holds.csv", HOLD, HOLD.replace("2026-27", "2025-26")),
        ("exceptions.csv", "PNH,2026-27,full mid-level", "PNH,2025-26,full mid-level"),
        ("exceptions.csv", "PNH,2026-27,bi-annual", "PNH,2025-26,bi-annual"),
    )
    assert sheet["holds"]["status"] == sheet["exceptions"]["status"] == "unknown"
    assert room(sheet) == ("unknown", None)
    assert sheet["cap_room"]["missing"] == ["holds", "exceptions"]


def test_unknown_holds_could_also_change_the_apron_total(ask, league):
    folder = league("holds.csv", "RDG,2026-27,,none,,,,,,made up\n", "")
    (unknown, *_) = ask("sheet", "Goats", "--data", folder)["cap_sheets"][0]["not_counted_yet"]
    assert unknown["changes"] == ["team_salary", "apron_salary"]
