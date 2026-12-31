"""Later runs look again at amounts that weren't confirmed, and leave out a day that was undone.

Montague Saltmarsh is owed $1,458,254, worked out by hand in test_daily.py. $1,500,000 is a number that doesn't fit.
"""

import json
from dataclasses import replace

import pytest
from test_daily import OWED, WAIVED, line, rows, run, saved, start  # noqa: F401

from nba_cap.daily_again import keep_misses, too_far_off
from nba_cap.data import Salary
from nba_cap.records import league_of

ODD = 1_500_000
PAID = "PNH,2026-27,9073,waived,{},0,0,,yes,{}"


def later(first, start, day="2026-12-30", *log, again=("Waive 7",), **said):  # noqa: F811
    """The next run, with what the sources say by then."""
    day, evidence = saved(day, WAIVED, *log, **said)
    return run(day, evidence | {"again": list(again)}, start, first.records)


@pytest.fixture
def unsure(start):  # noqa: F811
    return run(*saved("2026-12-29", WAIVED, caps=ODD), start, {})


def test_an_amount_that_two_sources_give_later_becomes_confirmed(start, unsure):  # noqa: F811
    assert rows(unsure.files) == [PAID.format(ODD, "Capsheets")]
    result = later(unsure, start, story=OWED, caps=OWED)
    assert rows(result.files) == [PAID.format(OWED, "")]
    (looked,) = result.report["looked_again"]
    assert (looked["what"], looked["settled"]) == ("The Herons waived Montague Saltmarsh", True)
    assert [(pay["now"], pay["state"]) for pay in looked["pay"]] == [(OWED, "confirmed")]
    assert result.report["changed"] == result.report["open"] == []
    assert len(json.loads(result.records["2026-12-28"])["moves"]) == 1


@pytest.mark.parametrize(("first", "written"), [(OWED + 500_000, False), (OWED + 500_001, True)])
def test_a_confirmed_amount_further_off_than_we_allow_for_is_written_down(start, first, written):  # noqa: F811
    result = later(run(*saved("2026-12-29", WAIVED, caps=first), start, {}), start, story=OWED, caps=OWED)
    said = f"Capsheets had ${first:,}, and the confirmed amount is $1,458,254. That is further off than the $500,000 "
    assert any(said in one for one in result.report["to_check"]) == written
    facts = json.loads(result.records["2026-12-28"])["moves"][0]["facts"]
    assert any(said in fact.get("note", "") for fact in facts) == written
    again = later(result, start, "2026-12-31", story=OWED, caps=OWED)
    assert again.records == result.records and again.report["to_check"] == []


def test_cash_that_a_person_added_stays_and_does_not_hold_back_a_better_amount(start, unsure):  # noqa: F811
    moves = json.loads(unsure.records["2026-12-28"])
    about = {"state": "confirmed", "rule": "L11", "sources": ["https://a.test"], "checked": "2026-12-29"}
    cash = {"date": "2026-12-28", "from_team": "PNH", "to_team": "RDG", "amount": 1_000_000, "checking": ""}
    lock = {"team": "PNH", "season": "2026-27", "hard_cap": "second apron", "rule_id": "M4", "cause": "Sent cash"}
    moves["moves"][0]["facts"] += [
        {"file": "cash.csv", "add": cash} | about,
        {"file": "hard_caps.csv", "remove": {"team": "PNH", "season": "2026-27", "hard_cap": "none"}} | about,
        {"file": "hard_caps.csv", "add": lock | {"date": "2026-12-28"}} | about,
    ]
    by_hand = replace(unsure, records=unsure.records | {"2026-12-28": json.dumps(moves)})
    result = later(by_hand, start, story=OWED, caps=OWED)
    assert result.report["failed"] == []
    assert rows(result.files) == [PAID.format(OWED, "")]
    assert "2026-12-28,PNH,RDG,1000000,," in result.files["cash.csv"]
    assert "PNH,2026-27,second apron,M4" in result.files["hard_caps.csv"]


def test_what_is_still_open_is_listed_every_day(start, unsure):  # noqa: F811
    result = later(unsure, start, caps=ODD)
    assert (result.records, result.files) == (unsure.records, unsure.files)  # not even the day it was checked
    assert result.report["looked_again"] == []
    (one,) = result.report["open"]
    assert (one["log"], one["day"]) == (["Waive 7"], "2026-12-28")
    assert one["facts"] == [
        "Montague Saltmarsh's 2026-27 pay from the Herons, $1,500,000 from Capsheets. The pay rules allow $1,458,254 "
        "to $1,458,254"
    ]


def test_a_better_source_replaces_a_weaker_one_and_never_the_other_way(start, unsure):  # noqa: F811
    result = later(unsure, start, story=1_600_000, caps=ODD)
    assert rows(result.files) == [PAID.format(1_600_000, "news story")]
    assert result.report["looked_again"][0]["settled"] is False
    back = later(result, start, "2026-12-31", caps=ODD)  # the story isn't on his page any more
    assert rows(back.files) == rows(result.files) and back.report["looked_again"] == []


def test_a_move_whose_pages_were_not_all_read_is_left_alone(start, unsure):  # noqa: F811
    result = later(unsure, start, again=(), story=OWED, caps=OWED)
    assert result.files == unsure.files and len(result.report["open"]) == 1


def test_a_confirmed_amount_is_not_looked_at_again(start):  # noqa: F811
    sure = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    result = later(sure, start, story=ODD)
    assert result.files == sure.files and result.report["open"] == []


def test_an_amount_a_later_move_replaced_is_not_open_any_more(start, unsure):  # noqa: F811
    claimed = line("AwardOnWaivers 9", "2026-12-29", "claim", team="HCG", text="Gulls claimed him.")
    result = later(unsure, start, "2026-12-30", claimed)
    assert rows(result.files) == ["HCG,2026-27,9073,active,2449421,0,0,,no,"]
    assert result.report["failed"] == result.report["open"] == []


def test_a_move_that_later_ones_rest_on_goes_to_a_person(start, unsure):  # noqa: F811
    find = {"team": "PNH", "season": "2026-27", "player_id": "9073", "cap_hit": ODD}
    fact = {"file": "salaries.csv", "change": find, "from": {"guaranteed": "yes"}, "to": {"guaranteed": "no"}}
    fact |= {"state": "being checked", "sources": ["https://a.example/b"], "checked": "2026-12-30"}
    unsure.records["2026-12-30"] = json.dumps(
        {"moves": [{"what": "A fix", "official": ["https://a.example/b"], "facts": [fact]}]}
    )
    result = later(unsure, start, "2026-12-31", story=OWED, caps=OWED)
    assert result.records == unsure.records and result.report["failed"] == []
    (said,) = result.report["to_check"]
    assert "The Herons waived Montague Saltmarsh" in said and "a later move rests on what we had" in said


def test_what_is_written_down_stays_when_the_move_is_worked_out_again():
    miss = "Capsheets had $3,000,000, and the confirmed amount is $1,000,000. "
    miss += "That is further off than the $500,000 we allow for"
    pay = {"file": "salaries.csv", "change": {"player_id": "9073", "season": "2026-27"}, "to": {"cap_hit": 1_000_000}}
    new = {"facts": [pay | {"note": "Two sites agree"}, pay | {"change": {"player_id": "9001", "season": "2026-27"}}]}
    keep_misses({"facts": [pay | {"note": f"A note. {miss}"}]}, new)
    keep_misses({"facts": [pay | {"note": miss}]}, new)
    assert [fact.get("note") for fact in new["facts"]] == [f"Two sites agree. {miss}", None]


def test_two_short_deals_with_one_team_are_not_compared(start):  # noqa: F811
    """Nothing says which confirmed amount goes with which old one."""
    deals = [
        Salary("PNH", "2026-27", "9073", "waived", pay, 0, 0, "", "yes", "Capsheets") for pay in (1_000_000, 9_000_000)
    ]
    before = replace(league_of(start), salaries=tuple(deals))
    after = replace(before, salaries=tuple(replace(s, checking="") for s in reversed(deals)))
    assert too_far_off(before, after) == {}
    assert list(too_far_off(replace(before, salaries=(deals[1],)), after)) == []
    one = replace(deals[0], cap_hit=1_600_000, checking="")
    assert list(too_far_off(replace(before, salaries=(deals[0],)), replace(after, salaries=(one,)))) == [
        ("9073", "2026-27")
    ]


def test_a_move_that_was_undone_stays_out(start, unsure):  # noqa: F811
    day, evidence = saved("2026-12-30", WAIVED, caps=ODD)
    result = run(day, evidence, start, {}, {"Waive 7": "2026-12-29"})
    assert (result.files, result.records) == (start, {})
    (said,) = result.report["needs_owner"]
    assert said.startswith("Waive 7, 2026-12-28: Pinewood Herons waived him. It was undone on 2026-12-29")


def test_a_record_by_hand_that_names_a_row_by_a_few_columns_is_listed(start):  # noqa: F811
    find, checked = {"team": "RDG", "amount": "6064000"}, {"sources": ["https://a.example/b"], "checked": "2026-12-28"}
    fact = {"file": "exceptions.csv", "change": find, "from": {"unclear": ""}, "to": {"unclear": "Two sites differ"}}
    note = {
        "what": "A move",
        "official": ["https://a.example/b"],
        "facts": [fact | {"state": "being checked"} | checked],
    }
    result = run(
        *saved("2026-12-29", line("Waive 1", "2026-12-20")), start, {"2026-12-28": json.dumps({"moves": [note]})}
    )
    (one,) = result.report["open"]
    assert one["facts"] == ["The taxpayer mid-level exception of the Goats"]


def test_the_right_amount_can_be_what_he_was_paid_before(start):  # noqa: F811
    old = "PNH,2026-27,9073,active,2449421,0,0,,no"
    start = start | {"salaries.csv": start["salaries.csv"].replace(old, old[:-2] + "yes")}  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, caps=ODD), start, {})
    result = later(first, start, story=2_449_421, caps=2_449_421)
    assert rows(result.files) == [PAID.format(2_449_421, "")] and result.report["open"] == []


def test_years_that_were_missing_can_come_in_later(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, years=None), start, {})
    assert rows(first.files) == [PAID.format(1_013_554, "minimum")]
    result = later(first, start, story=OWED, caps=OWED, years=9)
    assert rows(result.files) == [PAID.format(OWED, "")] and "\n9073,9,," in result.files["free_agents.csv"]
    back = later(first, start, story=OWED, caps=OWED, years=None)
    assert rows(back.files) == [PAID.format(OWED, "")]
