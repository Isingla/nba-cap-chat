"""Extensions go through the daily job. This season stays as it is, and the new seasons are added.

Amounts are worked out by hand. An extension of $15,000,000 with raises of 8% of that pays $16,200,000 and $17,400,000
after it, which is $48,600,000 for three seasons. 140% of the league's estimated average, $15,163,000, is $21,228,200.
"""

import json

import pytest
from test_daily_signings import NOW, day_of, edited, fine, rows, says
from test_daily_signings import start as start  # the fixture

from nba_cap.daily import run

EXPIRING = "9005"  # on the Gulls, for $15,000,000 this season only
THIS = f"HCG,{NOW},{EXPIRING},active,15000000,0,0,,yes,"
SEASONS = ("2027-28", "2028-29", "2029-30", "2030-31")


def extended(player=EXPIRING, kind="Veteran", **more):
    text = f"Harbor City Gulls signed forward Somebody to a {kind} Extension."
    line = {"id": "Signing 21", "day": "2026-12-28", "kind": "signing", "team": "HCG", "player_id": player}
    return day_of(line | {"text": text}, **more)


def pays(*amounts, player=EXPIRING, seasons=SEASONS):
    """What a source prints for each new season."""
    return [says(player=player, team="HCG", season=s, amount=a) for s, a in zip(seasons, amounts, strict=False)]


def total(amount, seasons, **more):
    return says("total", SEASONS[0], EXPIRING, "HCG", amount=amount, seasons=seasons, **more)


def wait(result, player=EXPIRING):
    """The first day he can be traded, and the rule."""
    return rows(result, player, "trade_facts.csv")[0].split(",")[5:7]


def test_two_sources_print_every_season(start):
    printed = pays(15_000_000, 15_700_000)
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    assert rows(result, EXPIRING) == [
        THIS,
        f"HCG,2027-28,{EXPIRING},active,15000000,,,,not reported,",
        f"HCG,2028-29,{EXPIRING},active,15700000,,,,not reported,",
    ]
    (changed,) = result.report["changed"]
    assert changed["what"] == "The Gulls extended Cormac Thistlewood"
    assert [(pay["season"], pay["state"]) for pay in changed["pay"]] == [(s, "confirmed") for s in SEASONS[:2]]
    assert wait(result) == ["none", ""]  # three seasons in all, and raises under 5%


def test_a_split_nobody_printed_is_our_estimate(start):
    said = [total(48_600_000, 3)]
    result = fine(run(*extended(story=said, caps=said), start, {}))
    assert rows(result, EXPIRING) == [THIS] + [
        f"HCG,{season},{EXPIRING},active,{amount},,,,not reported,our estimate,new deal"
        for season, amount in zip(SEASONS, (15_000_000, 16_200_000, 17_400_000), strict=False)
    ]
    assert all(pay["state"] == "being checked" for pay in result.report["changed"][0]["pay"])
    note = result.records["2026-12-28"]
    assert "$48,600,000 over 3 seasons" in note and "nobody printed" in note


def test_a_split_that_does_not_add_up_to_the_total_is_not_confirmed(start):
    printed = [*pays(15_000_000, 15_700_000), total(33_000_000, 2)]
    result = fine(run(*extended(story=printed, caps=printed[:2]), start, {}))
    assert [row.split(",", 9)[9] for row in rows(result, EXPIRING)] == [
        "",
        "news story,new deal",
        "news story,new deal",
    ]
    # a story that rounds is fine: 30.7 million is "$31MM" to the nearest million
    printed[2] = total(31_000_000, 2, rounded_to=1_000_000)
    result = fine(run(*extended(story=printed, caps=printed[:2]), start, {}))
    assert [row.split(",", 9)[9] for row in rows(result, EXPIRING)] == ["", "", ""]


@pytest.mark.parametrize(
    ("amounts", "day"),
    [
        ((15_000_000, 15_700_000, 16_400_000, 17_100_000), "2027-06-28"),  # five seasons with this one
        ((15_000_000, 15_700_000, 16_400_000), "none"),
        ((18_195_600,), "none"),  # 120% of the estimated average, which is more than 120% of his pay
        ((18_195_601,), "2027-06-28"),
        ((15_000_000, 15_750_000), "none"),  # a raise of exactly 5%
        ((15_000_000, 15_750_001), "2027-06-28"),
        ((15_000_000, 14_249_999), "2027-06-28"),  # a cut
        ((21_228_200,), "2027-06-28"),
        ((21_228_201,), "2027-06-28"),  # above 140%, but a supermax is only for the summer
    ],
)
def test_how_long_he_waits_for_a_trade(start, amounts, day):
    printed = pays(*amounts)
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    assert wait(result) == [day, "" if day == "none" else "T12"]


def test_a_supermax_waits_a_year(start):
    printed = pays(50_000_000)
    _, evidence = extended(story=printed, caps=printed)
    evidence["log"]["lines"][0]["day"] = "2027-06-20"  # once the season is over
    assert wait(fine(run("2027-06-21", evidence, start, {}))) == ["2028-06-20", "T12"]


def test_a_longer_wait_he_already_had_stays(start):
    start = edited(start, "9005,no,0,0,no,none,,", "9005,no,0,0,no,2027-08-01,T11,", "trade_facts.csv")
    printed = pays(20_000_000)
    assert wait(fine(run(*extended(story=printed, caps=printed), start, {}))) == ["2027-08-01", "T11"]


@pytest.mark.parametrize(
    ("before", "pay", "after"),
    [
        ('"none, maybe 2027-08-01",', 20_000_000, '"2027-06-28, maybe 2027-08-01",T12,'),
        ('"none, maybe 2027-01-15",', 20_000_000, "2027-06-28,T12,"),
        ('"none, maybe 2027-01-15",', 15_000_000, '"none, maybe 2027-01-15",,'),  # too small a raise for a wait
        ('"2027-07-01, maybe 2027-08-01",T11', 20_000_000, '"2027-07-01, maybe 2027-08-01",T11,'),
    ],
)
def test_a_trade_day_that_isnt_confirmed_stays_after_an_extension(start, before, pay, after):
    start = edited(start, "9005,no,0,0,no,none,,", f"9005,no,0,0,no,{before},", "trade_facts.csv")
    printed = pays(pay)
    (row,) = rows(fine(run(*extended(story=printed, caps=printed), start, {})), EXPIRING, "trade_facts.csv")
    assert row.startswith(f"9005,no,0,0,no,{after}")


def test_when_nobody_knows_the_wait_yet_someone_is_asked_to_keep_that_day(start):
    start = edited(start, "9005,no,0,0,no,none,,", '9005,no,0,0,no,"none, maybe 2027-01-15",,', "trade_facts.csv")
    printed = pays(15_000_000, 15_700_000)[1:]  # nobody says what the first season pays
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    assert wait(result) == ["", ""]
    assert any('", maybe 2027-01-15"' in line and "Cormac Thistlewood" in line for line in result.report["to_check"])


def test_someone_is_asked_if_the_extension_has_a_trade_bonus(start):
    printed = pays(15_000_000)
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    (asked,) = [one for one in result.report["to_check"] if "trade bonus" in one]
    assert "Cormac Thistlewood" in asked and "trade_facts.csv" in asked


def test_a_rookie_extension_has_no_wait(start):
    printed = pays(40_000_000, 43_200_000)
    result = fine(run(*extended(kind="Rookie Scale", story=printed, caps=printed), start, {}))
    (row,) = rows(result, EXPIRING, "trade_facts.csv")
    assert row.split(",")[4:7] == ["yes", "none", ""]  # rule L12 instead
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [f"{EXPIRING},2027-28,40000000,83200000,2,,,"]
    (asked,) = [one for one in result.report["to_check"] if "rookie_extensions.csv" in one]
    assert "Cormac Thistlewood" in asked and "trade bonus" in asked


def test_a_rookie_extension_with_only_a_total_says_whose_word_it_is(start):
    said = [total(48_600_000, 3)]
    result = fine(run(*extended(kind="Rookie Scale", story=said, caps=said), start, {}))
    row = f"{EXPIRING},2027-28,15000000,48600000,3,,,our estimate"
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [row]


def test_a_rookie_extension_that_is_only_partly_known_keeps_the_total_open(start):
    printed = pays(40_000_000, 43_200_000)[1:]  # nobody says what the first season pays
    result = fine(run(*extended(kind="Rookie Scale", story=printed, caps=printed), start, {}))
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [f"{EXPIRING},2027-28,,,2,,,nobody yet"]


def by_hand(result, **cells):
    """A person fills in what the job asked about the extension."""
    day = json.loads(result.records["2026-12-28"])
    for fact in day["moves"][0]["facts"]:
        if fact["file"] == "rookie_extensions.csv":
            fact["add"] |= cells
    return {"2026-12-28": json.dumps(day)}


def next_day(records, start, printed, other=()):
    _, evidence = extended(kind="Rookie Scale", story=printed, caps=other or printed)
    return fine(run("2026-12-30", evidence | {"again": ["Signing 21"]}, start, records))


def test_a_later_run_fills_in_what_the_extension_pays(start):
    some = pays(40_000_000, 43_200_000)
    first = fine(run(*extended(kind="Rookie Scale", story=some[1:], caps=some[1:]), start, {}))
    only = [says(player=EXPIRING, team="HCG", season="2028-29", amount=43_200_000)]
    result = next_day(first.records, start, only, some)  # Capsheets has the first season now
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [f"{EXPIRING},2027-28,40000000,83200000,2,,,Capsheets"]
    assert ",40000000," in rows(result, EXPIRING)[1]


def test_what_a_person_filled_in_about_an_extension_stays(start):
    said = [total(48_600_000, 3)]
    first = fine(run(*extended(kind="Rookie Scale", story=said, caps=said), start, {}))
    found = by_hand(first, trade_bonus="15", most_this_season="15000000", first_pay="25%", total="81%")
    result = next_day(found, start, pays(15_000_000, 16_200_000, 17_400_000))
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [f"{EXPIRING},2027-28,25%,81%,3,15,15000000,"]


def test_an_extension_can_be_confirmed_after_he_is_traded(start):
    """The trade uses up its bonus, and says nothing about what it pays."""
    said = [total(48_600_000, 3)]
    first = fine(run(*extended(kind="Rookie Scale", story=said, caps=said), start, {}))
    used = {"file": "rookie_extensions.csv", "change": {"player_id": EXPIRING}, "from": {"trade_bonus": ""}}
    used |= {
        "to": {"trade_bonus": "0"},
        "state": "confirmed",
        "checked": "2026-12-29",
        "rule": "T9",
        "sources": ["https://official.example/log"],
    }
    trade = json.dumps(
        {
            "moves": [
                {
                    "what": "He is traded",
                    "official": ["https://official.example/log"],
                    "log": ["Trade 9"],
                    "facts": [used],
                }
            ]
        }
    )
    result = next_day(first.records | {"2026-12-29": trade}, start, pays(15_000_000, 16_200_000, 17_400_000))
    assert rows(result, EXPIRING, "rookie_extensions.csv") == [f"{EXPIRING},2027-28,15000000,48600000,3,0,,"]


def test_an_extension_can_replace_an_option_nobody_picked_up(start):
    # Nightingale has a $39,600,000 player option for 2028-29
    printed = pays(45_000_000, 46_000_000, player="9002", seasons=SEASONS[1:])
    result = fine(run(*extended("9002", story=printed, caps=printed), start, {}))
    last = rows(result, "9002")[2:]
    assert [row.split(",")[1:8] for row in last] == [
        ["2028-29", "9002", "active", "45000000", "", "", ""],
        ["2029-30", "9002", "active", "46000000", "", "", ""],
    ]
    # the same number again is the option, not a new deal
    printed = pays(39_600_000, 46_000_000, player="9002", seasons=SEASONS[1:])
    result = fine(run(*extended("9002", story=printed, caps=printed), start, {}))
    assert "HCG,2028-29,9002,active,39600000,,,player option,," in result.files["salaries.csv"]


@pytest.mark.parametrize(
    ("day", "why"),
    [
        (extended(), "Nobody says what it pays"),
        (extended("9063", bdl=pays(1, player="9063")), "isn't on that team"),
        (extended("9017", bdl=pays(1, player="9017")), "isn't on that team"),  # a two-way deal can't be extended
    ],
)
def test_extensions_the_job_leaves_to_the_owner(start, day, why):
    result = run(*day, start, {})
    assert why in result.report["needs_owner"][0] and result.files == start


def test_a_dollar_of_rounding_does_not_replace_an_option_season(start):
    old = f"HCG,{NOW},{EXPIRING},active,15000000,0,0,,yes,,,made up"
    option = f"HCG,2027-28,{EXPIRING},active,15500000,,,player option,yes,,,made up"
    start = edited(start, old, f"{old}\n{option}")
    printed = pays(15_500_001, 16_000_000)
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    assert f"HCG,2027-28,{EXPIRING},active,15500000,,,player option,yes," in rows(result, EXPIRING)
    assert len(rows(result, EXPIRING)) == 3


def test_an_extension_from_another_season_goes_to_the_owner(start):
    _, evidence = extended(story=pays(15_000_000), caps=pays(15_000_000))
    evidence["log"]["lines"][0]["day"] = "2027-07-02"
    result = run("2027-07-03", evidence, start, {})
    assert "another season" in result.report["needs_owner"][0] and not result.records


def test_raises_over_8_percent_are_never_confirmed(start):
    printed = pays(15_000_000, 30_000_000)
    result = fine(run(*extended(story=printed, caps=printed), start, {}))
    assert [row.split(",", 9)[9] for row in rows(result, EXPIRING)] == [
        "",
        "news story,new deal",
        "news story,new deal",
    ]
    assert any("8%" in one for one in result.report["to_check"])


def test_a_total_fills_in_the_seasons_after_the_first(start):
    """$15,000,000 with raises of 8% of that is $16,200,000 and $17,400,000."""
    said = [*pays(15_000_000), total(48_600_000, 3)]
    result = fine(run(*extended(story=said, caps=said), start, {}))
    assert [row.split(",")[4] for row in rows(result, EXPIRING)[2:]] == ["16200000", "17400000"]
    assert [row.split(",", 9)[9] for row in rows(result, EXPIRING)] == [
        "",
        "",
        "our estimate,new deal",
        "our estimate,new deal",
    ]
