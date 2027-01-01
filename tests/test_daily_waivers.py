"""What a team owes a waived player isn't confirmed until he has cleared waivers, because a claim makes it $0 (S16).

Montague Saltmarsh is owed $1,458,254, worked out by hand in test_daily.py. The Herons waive him on December 28, so his
waivers end on December 30.
"""

import csv
import io
import json

import pytest
from test_daily import (  # noqa: F401
    CAPS,
    FREE,
    NEWS,
    OWED,
    SALTMARSH,
    TWO_WAY,
    WAIVED,
    edited,
    line,
    rows,
    run,
    saved,
    start,
)
from test_daily_again import ODD, later

from nba_cap.data import UNLESS_CLAIMED, UNSURE_UNLESS_CLAIMED, BadData, load
from nba_cap.dead_money import NOT_CLEARED
from nba_cap.message import news
from nba_cap.records import build
from nba_cap.unconfirmed import salary_ranges

WAITING = f"PNH,2026-27,9073,waived,{OWED},0,0,,{UNLESS_CLAIMED},news story"
CLEARED = f"PNH,2026-27,9073,waived,{OWED},0,0,,yes,"
SIGNED = line("Signing 12", "2026-12-31", "signing", team="HCG", text="Gulls signed him to a Rest-of-Season Contract.")
CLAIMED = line("AwardedOnWaivers 12", "2026-12-30", "claim", team="HCG", text="Gulls claimed him.")


@pytest.fixture
def waiting(start):  # noqa: F811
    return run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, cleared=False), start, {})


def test_two_sites_do_not_confirm_it_while_he_can_be_claimed(waiting):
    assert rows(waiting.files) == [WAITING]
    (fact,) = [one for one in json.loads(waiting.records["2026-12-28"])["moves"][0]["facts"] if "from" in one]
    assert (fact["state"], fact["sources"]) == ("being checked", [NEWS, CAPS])
    (changed,) = waiting.report["changed"]
    assert (changed["pay"][0]["now"], changed["pay"][0]["state"]) == (OWED, "being checked")
    assert NOT_CLEARED in waiting.report["open"][0]["facts"][0]


@pytest.mark.parametrize("day", ["2026-12-30", "2026-12-31"])
def test_the_day_his_waivers_end_is_not_enough(start, waiting, day):  # noqa: F811
    result = later(waiting, start, day, story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == [WAITING] and result.records == waiting.records


def test_no_claim_two_days_after_his_waivers_end_confirms_it(start, waiting):  # noqa: F811
    result = later(waiting, start, "2027-01-01", story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == [CLEARED] and result.report["looked_again"][0]["settled"]


def test_a_claim_that_shows_up_after_that_still_counts(start, waiting):  # noqa: F811
    settled = later(waiting, start, "2027-01-01", story=OWED, caps=OWED, cleared=False)
    result = later(settled, start, "2027-01-05", CLAIMED, story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == ["HCG,2026-27,9073,active,2449421,0,0,,no,"] and result.report["failed"] == []


def test_an_amount_nobody_confirmed_stays_open_once_he_cleared(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {})
    result = later(first, start, "2027-01-01", caps=ODD, cleared=False)
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{ODD},0,0,,yes,Capsheets"]
    assert not result.report["looked_again"][0]["settled"]


def test_a_source_that_says_he_cleared_confirms_it(start, waiting):  # noqa: F811
    result = later(waiting, start, "2026-12-31", story=OWED, caps=OWED)
    assert rows(result.files) == [CLEARED]
    (looked,) = result.report["looked_again"]
    assert looked["settled"] and result.report["open"] == []


def test_signing_as_a_free_agent_confirms_it(start, waiting):  # noqa: F811
    result = later(waiting, start, "2026-12-31", SIGNED, story=OWED, caps=OWED, cleared=False)
    assert CLEARED in rows(result.files)
    assert result.report["looked_again"][0]["settled"]


def test_a_source_about_an_older_waiver_does_not(start):  # noqa: F811
    day, evidence = saved("2026-12-31", WAIVED, story=OWED, caps=OWED)
    evidence["stories"][-1]["claims"][0]["says"] = "2026-08-01"
    assert rows(run(day, evidence, start, {}).files) == [WAITING]


def test_a_claim_moves_the_whole_contract_and_leaves_nothing(start, waiting):  # noqa: F811
    result = later(waiting, start, "2026-12-31", CLAIMED, story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == ["HCG,2026-27,9073,active,2449421,0,0,,no,"]
    assert result.report["failed"] == []


def test_what_a_person_wrote_about_a_buyout_stays(start, waiting):  # noqa: F811
    """The answer is in the job's own record this time, which the later run makes again."""
    record = json.loads(waiting.records["2026-12-28"])
    (fact,) = [one for one in record["moves"][0]["facts"] if one["file"] == "let_go.csv"]
    fact["add"] |= {"bought_out": "yes", "stretched": "no", "going_by": "A reporter"}
    fact |= {"state": "being checked", "sources": [NEWS]}
    day, evidence = saved("2026-12-31", WAIVED, story=OWED, caps=OWED)
    again = {"again": ["Waive 7"]}
    result = run(day, evidence | again, start, {"2026-12-28": json.dumps(record)})
    assert rows(result.files) == [CLEARED]
    assert f"PNH,{SALTMARSH},2026-12-30,no,yes,2026-27,A reporter," in result.files["let_go.csv"]


def test_it_stays_settled_when_only_one_of_the_two_sources_is_read_again(start):  # noqa: F811
    """No rule gives this amount, and the live job can't read an amount out of a story. A person did that."""
    start = edited(start, "PNH,2026-27,9073,active,2449421,0,0,,no", "PNH,2026-27,9073,active,2449421,0,0,,yes")
    first = run(*saved("2026-12-29", WAIVED, story=ODD, caps=ODD, cleared=False), start, {})
    assert rows(first.files) == [WAITING.replace(str(OWED), str(ODD))]
    same = later(first, start, "2026-12-30", caps=ODD, cleared=False)
    assert same.records == first.records
    result = later(same, start, "2026-12-31", caps=ODD)
    assert rows(result.files) == [CLEARED.replace(str(OWED), str(ODD))]
    (fact,) = [one for one in json.loads(result.records["2026-12-28"])["moves"][0]["facts"] if "from" in one]
    assert (fact["state"], fact["sources"]) == ("confirmed", [NEWS, CAPS, FREE]) and "note" not in fact
    assert result.report["looked_again"][0]["pay"][0]["state"] == "confirmed" and result.report["open"] == []


def test_nothing_owed_has_nothing_to_wait_for(start):  # noqa: F811
    start = edited(start, "9073,active,2449421,0,0,,no", "9073,active,0,0,0,,no")
    result = run(*saved("2026-12-29", WAIVED, cleared=False), start, {})
    assert "unless" not in result.files["salaries.csv"]


def test_the_message_says_what_we_wait_for(waiting):
    ((_, (changed,)), *_), told = news(waiting.report, {})
    assert changed.endswith(f"$1,458,254, still being checked, from a news story. {NOT_CLEARED}")
    later_on = waiting.report | {"day": "2027-01-01", "changed": []}
    ((title, (asked,)),), _ = news(later_on, told)
    assert title == "Needs you" and NOT_CLEARED in asked


# What an answer makes of it


def league_with(waiting, owed, says, tmp_path):
    """The league with this much owed to him by the Herons."""
    row = WAITING.replace(str(OWED), str(owed)).replace(UNLESS_CLAIMED, says)
    text = waiting.files["salaries.csv"].replace(WAITING, row)
    for name, held in (waiting.files | {"salaries.csv": text}).items():
        (tmp_path / name).write_text(held)
    return load(tmp_path)


@pytest.mark.parametrize(
    ("says", "down", "up"),
    [(UNLESS_CLAIMED, 6_000_000, 0), (UNSURE_UNLESS_CLAIMED, 6_000_000, 600_000), ("yes", 600_000, 600_000)],
)
def test_nothing_is_always_tried_and_more_only_if_the_amount_is_unsure(waiting, tmp_path, says, down, up):
    league = league_with(waiting, 6_000_000, says, tmp_path)
    (dead,) = [one for one in league.salaries if one.player == SALTMARSH]
    (found,) = salary_ranges(league, dead)
    assert (found.down, found.up) == (down, up)


# Once he has cleared, he never stays waiting, whatever the sources still say

FULL = ("PNH,2026-27,9073,active,2449421,0,0,,no", "PNH,2026-27,9073,active,2449421,0,0,,yes")
OTHER = 1_600_000


@pytest.mark.parametrize(
    ("first", "then", "left"),
    [
        ({"story": ODD, "caps": ODD}, {"caps": OTHER}, f"{ODD},0,0,,yes,"),
        ({"story": ODD, "caps": ODD}, {}, f"{ODD},0,0,,yes,"),
        ({"caps": ODD}, {}, f"{ODD},0,0,,yes,Capsheets"),
        ({"caps": ODD}, {"caps": OTHER}, f"{OTHER},0,0,,yes,Capsheets"),
    ],
)
def test_he_stops_waiting_when_the_sources_say_less_or_something_else(start, first, then, left):  # noqa: F811
    start = edited(start, *FULL)
    before = run(*saved("2026-12-29", WAIVED, **first, cleared=False), start, {})
    result = later(before, start, "2027-01-05", **then)
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{left}"] and result.report["failed"] == []
    (fact,) = [one for one in json.loads(result.records["2026-12-28"])["moves"][0]["facts"] if "from" in one]
    assert NOT_CLEARED not in fact.get("note", "") and FREE in fact["sources"] or then.get("caps") and "caps" in first
    (looked,) = result.report["looked_again"]
    assert looked["pay"][0]["now"] == int(left.split(",")[0]) and looked["settled"] == left.endswith(",")


def test_pay_that_was_unsure_before_he_was_waived_can_be_confirmed(start):  # noqa: F811
    """The row had this source before, so the waiver's record doesn't change that cell."""
    checked = "PNH,2026-27,9073,active,2449421,0,0,,no,Capsheets"
    start = edited(start, "PNH,2026-27,9073,active,2449421,0,0,,no,", checked)
    before = run(*saved("2026-12-29", WAIVED, caps=OWED, cleared=False), start, {})
    assert rows(before.files) == [WAITING.replace("news story", "Capsheets")]
    result = later(before, start, "2027-01-01", cleared=False)
    assert rows(result.files) == [CLEARED] and result.report["failed"] == result.report["open"] == []


def test_a_better_amount_goes_in_while_he_waits_even_for_a_new_deal(start):  # noqa: F811
    mark = "PNH,2026-27,9073,active,2449421,0,0,,no,Capsheets,new deal"
    start = edited(start, "PNH,2026-27,9073,active,2449421,0,0,,no,,", mark)
    before = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {})
    result = later(before, start, "2026-12-30", story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == [WAITING]


@pytest.mark.parametrize(("then", "told"), [({"caps": ODD}, False), ({"story": OWED, "caps": OWED}, True)])
def test_the_message_leaves_out_an_amount_that_is_as_unsure_as_it_was(start, then, told):  # noqa: F811
    before = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {})
    result = later(before, start, "2026-12-31", **then)
    assert [one["only_cleared"] for one in result.report["looked_again"]] == [not told]
    assert any(title == "What changed" for title, _ in news(result.report, {})[0]) == told


def test_a_later_season_that_gets_confirmed_is_still_told(start):  # noqa: F811
    report = {"looked_again": [{"what": "He was waived", "pay": [], "settled": False, "only_cleared": False}]}
    whole = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {}).report
    ((title, (first, *_)), *_), _ = news(whole | report | {"changed": []}, {})
    assert title == "What changed" and first.startswith("New number")


def test_a_top_up_that_goes_with_a_claim_opens_no_cap_room(waiting, tmp_path):
    text = waiting.files["salaries.csv"].replace(WAITING, WAITING.replace(f"{OWED},0,0", f"{OWED},0,500000"))
    for name, held in (waiting.files | {"salaries.csv": text}).items():
        (tmp_path / name).write_text(held)
    league = load(tmp_path)
    (found,) = salary_ranges(league, next(one for one in league.salaries if one.player == SALTMARSH))
    assert (found.down, found.room) == (OWED + 500_000, OWED)


# The list of players who can be signed says it too, because a claimed player isn't a free agent (#160)

NO_CLAIM = "the NBA's log, with no claim on December 29, 2026"
TWO_WAY_WAIVED = line("Waive 8", "2026-12-28", player=TWO_WAY, team="HCG")


def free_row(result, player=SALTMARSH):
    found = csv.DictReader(io.StringIO(result.files["free_agents.csv"]))
    return next((row for row in found if row["player_id"] == player), None)


def free_fact(result):
    (fact,) = [
        fact
        for fact in json.loads(result.records["2026-12-28"])["moves"][0]["facts"]
        if fact["file"] == "free_agents.csv"
    ]
    return fact


@pytest.fixture
def two_way_waiting(start):  # noqa: F811
    return run(*saved("2026-12-29", TWO_WAY_WAIVED, player=TWO_WAY, team="HCG", cleared=False), start, {})


def two_way_later(before, start, day, *log, **more):  # noqa: F811
    evidence = saved(day, TWO_WAY_WAIVED, *log, player=TWO_WAY, team="HCG", **more)[1]
    return run(day, evidence | {"again": ["Waive 8"]}, start, before.records)


@pytest.mark.parametrize("day", ["2026-12-30", "2026-12-31"])
def test_his_row_says_what_we_go_by_until_he_has_cleared(start, waiting, day):  # noqa: F811
    assert free_row(waiting)["cleared"] == NO_CLAIM and free_fact(waiting)["state"] == "being checked"
    result = later(waiting, start, day, story=OWED, caps=OWED, cleared=False)
    assert free_row(result)["cleared"] == NO_CLAIM and result.report["looked_again"] == []


def test_his_row_is_confirmed_by_the_same_test_as_the_money(start, waiting):  # noqa: F811
    quiet = later(waiting, start, "2027-01-01", story=OWED, caps=OWED, cleared=False)
    assert (free_row(quiet)["cleared"], free_fact(quiet)["state"]) == ("yes", "confirmed")
    told = later(waiting, start, "2026-12-31", story=OWED, caps=OWED)
    assert free_row(told)["cleared"] == "yes" and FREE in free_fact(told)["sources"]
    signed = later(waiting, start, "2026-12-31", SIGNED, story=OWED, caps=OWED, cleared=False)
    assert free_row(signed)["cleared"] == "yes" and signed.report["failed"] == []  # a person adds this kind of deal


def test_it_settles_while_his_pay_stays_open(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {})
    result = later(first, start, "2027-01-01", caps=ODD, cleared=False)
    assert free_row(result)["cleared"] == "yes" and len(result.report["open"]) == 1


def test_a_better_amount_still_goes_in_after_a_story_that_he_cleared_is_gone(start):  # noqa: F811
    told = run(*saved("2026-12-30", WAIVED, caps=ODD), start, {})
    assert free_row(told)["cleared"] == "yes"
    result = later(told, start, "2026-12-31", story=OWED, caps=OWED, cleared=False)
    assert free_row(result)["cleared"] == "yes" and result.report["failed"] == []


def test_a_person_s_links_stay_when_he_clears(start, waiting):  # noqa: F811
    moves = json.loads(waiting.records["2026-12-28"])
    (fact,) = [fact for fact in moves["moves"][0]["facts"] if fact["file"] == "free_agents.csv"]
    fact["sources"] = ["https://years.example/saltmarsh"]
    day, evidence = saved("2027-01-01", WAIVED, story=OWED, caps=OWED, cleared=False)
    result = run(day, evidence | {"again": ["Waive 7"]}, start, {"2026-12-28": json.dumps(moves)})
    assert free_row(result)["cleared"] == "yes"
    assert free_row(result)["source"].split()[0] == "https://years.example/saltmarsh"


def test_a_cell_that_a_person_filled_in_does_not_keep_it_open(start, two_way_waiting):  # noqa: F811
    moves = json.loads(two_way_waiting.records["2026-12-28"])
    (fact,) = [fact for fact in moves["moves"][0]["facts"] if fact["file"] == "free_agents.csv"]
    assert fact["add"]["pay_last_season"] == ""
    fact["add"]["pay_last_season"] = 636435
    day, evidence = saved("2027-01-01", TWO_WAY_WAIVED, player=TWO_WAY, team="HCG", cleared=False)
    result = run(day, evidence | {"again": ["Waive 8"]}, start, {"2026-12-28": json.dumps(moves)})
    assert (free_row(result, TWO_WAY)["cleared"], free_row(result, TWO_WAY)["pay_last_season"]) == ("yes", "636435")


def test_years_that_turn_up_while_he_waits_go_in(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, caps=ODD, years=None, cleared=False), start, {})
    assert free_row(first)["years"] == ""
    result = later(first, start, "2026-12-30", story=OWED, caps=OWED, cleared=False)
    assert (free_row(result)["years"], free_row(result)["cleared"]) == ("9", NO_CLAIM)


def test_a_two_way_player_waits_too(start, two_way_waiting):  # noqa: F811
    assert free_row(two_way_waiting, TWO_WAY)["cleared"] == NO_CLAIM
    (opened,) = two_way_waiting.report["open"]
    assert len(opened["facts"]) == 1 and "cleared waivers" in opened["facts"][0]
    soon = two_way_later(two_way_waiting, start, "2026-12-31", cleared=False)
    assert soon.records == two_way_waiting.records
    result = two_way_later(two_way_waiting, start, "2027-01-01", cleared=False)
    assert free_row(result, TWO_WAY)["cleared"] == "yes" and result.report["open"] == []
    ((title, (first,)),), _ = news(result.report, {})
    assert title == "What changed" and first.startswith("Now confirmed:") and first.endswith("He cleared waivers")


def test_a_claimed_two_way_player_leaves_the_list(start, two_way_waiting):  # noqa: F811
    claimed = line("AwardedOnWaivers 12", "2026-12-30", "claim", player=TWO_WAY, team="PNH", text="Herons claimed him.")
    result = two_way_later(two_way_waiting, start, "2026-12-31", claimed, cleared=False)
    assert free_row(result, TWO_WAY) is None and result.report["failed"] == []


@pytest.mark.parametrize("cleared", [NO_CLAIM, ""])
def test_a_record_cannot_call_it_confirmed_and_open(waiting, start, cleared):  # noqa: F811
    text = waiting.records["2026-12-28"]
    moves = json.loads(text)
    for fact in moves["moves"][0]["facts"]:
        if fact["file"] == "free_agents.csv":
            fact["state"] = "confirmed"
            fact["add"]["cleared"] = cleared
    with pytest.raises(BadData, match="cleared has to be yes"):
        build(start, {"2026-12-28": json.dumps(moves)})


def test_data_without_the_column_still_gets_better_amounts(start):  # noqa: F811
    """The daily job can run before the data has the change. Then the row has nothing to settle."""
    old = list(csv.DictReader(io.StringIO(start["free_agents.csv"])))
    kept = [column for column in old[0] if column != "cleared"]
    text = io.StringIO()
    writer = csv.DictWriter(text, kept, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(old)
    start = start | {"free_agents.csv": text.getvalue()}
    del start["format-cleared-waivers.txt"]
    first = run(*saved("2026-12-29", WAIVED, caps=ODD, cleared=False), start, {})
    assert first.report["failed"] == [] and "cleared" not in free_row(first)
    assert any("cleared-waivers" in one for one in first.report["to_check"])
    result = later(first, start, "2026-12-30", story=OWED, caps=OWED, cleared=False)
    assert rows(result.files) == [WAITING] and result.report["failed"] == []
    done = later(result, start, "2027-01-01", story=OWED, caps=OWED, cleared=False)
    assert rows(done.files) == [CLEARED] and done.report["open"] == []
