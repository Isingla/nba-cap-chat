"""What a team owes a waived player isn't confirmed until he has cleared waivers, because a claim makes it $0 (S16).

Montague Saltmarsh is owed $1,458,254, worked out by hand in test_daily.py. The Herons waive him on December 28, so his
waivers end on December 30.
"""

import json

import pytest
from test_daily import CAPS, NEWS, OWED, SALTMARSH, WAIVED, edited, line, rows, run, saved, start  # noqa: F401
from test_daily_again import ODD, later

from nba_cap.data import UNLESS_CLAIMED, UNSURE_UNLESS_CLAIMED, load
from nba_cap.dead_money import NOT_CLEARED
from nba_cap.message import news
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
    assert (fact["state"], fact["sources"]) == ("confirmed", [NEWS, CAPS]) and "note" not in fact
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
