"""A player waived after 5 PM ET is on waivers for three days, not two (rule S17, #263).

The Herons waive Montague Saltmarsh on December 28. October 20 to December 28 is 70 days. With two days on waivers he is
owed 72 of the season's 174 days of $3,524,115, which is $1,458,254, and his waivers end on December 30. With three it's
73 days, $1,478,508, and December 31. His own pay was $2,449,421.
"""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from test_daily import (  # noqa: F401
    LOG,
    NEWS,
    OWED,
    SALTMARSH,
    WAIVED,
    edited,
    line,
    rows,
    run,
    saved,
    start,
)
from test_daily_again import later

from nba_cap import waivers_end
from nba_cap.data import UNLESS_CLAIMED, UNSURE_UNLESS_CLAIMED, BadData
from nba_cap.day import Evidence, Line
from nba_cap.facts import HOUR_NOT_KNOWN
from nba_cap.separate_check import hours

LATE = 1_478_508
TWO, THREE = "2026-12-30", "2026-12-31"
PAID = "PNH,2026-27,9073,waived,{},0,0,,{},{}"
HERONS = "https://www.nba.com/pnh/news/saltmarsh"


def free(result, player=SALTMARSH):
    """His row in free_agents.csv: when his waivers end, and what we go by until he has cleared."""
    (row,) = [row for row in result.files["free_agents.csv"].splitlines() if row.startswith(f"{player},")]
    return row.split(",")[4], row


def ended(result):
    (row,) = [row for row in result.files["let_go.csv"].splitlines() if row.startswith(f"PNH,{SALTMARSH},")]
    return row.split(",")[2]


def facts(result, name, day="2026-12-28"):
    moves = json.loads(result.records[day])["moves"]
    return [fact for move in moves for fact in move["facts"] if fact["file"] == name]


def announced(hour, day="2026-12-28"):
    """The Herons' own announcement. hour is in UTC, five hours ahead of New York."""
    moves = [{"kind": "waive", "player": SALTMARSH, "name": "Montague Saltmarsh"}]
    about = {
        "team": "PNH",
        "link": HERONS,
        "title": "Herons waive Montague Saltmarsh",
        "said": ["The Herons have waived him."],
    }
    story = about | {"published": f"{day}T{hour}:00Z", "moves": moves, "changed": None}
    return {"team_news": {"stories": [story], "elsewhere": [], "before": []}}


def says(day, link=NEWS):
    about = {"player_id": SALTMARSH, "team": "PNH", "season": "2026-27", "what": "waivers end", "says": day}
    return {"link": link, "claims": [about]}


# The daily job


def test_three_days_count_everywhere(start):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=LATE, caps=LATE, cleared=False, days=3), start, {})
    assert rows(result.files) == [PAID.format(LATE, UNLESS_CLAIMED, "news story")]
    assert (free(result)[0], ended(result)) == (THREE, THREE) and HOUR_NOT_KNOWN not in free(result)[1]
    assert f"on waivers until {THREE}." in result.records["2026-12-28"] and "5 PM" not in str(result.report)


def test_one_source_and_the_rule_confirm_the_amount_for_three_days(start):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=LATE, days=3), start, {})
    assert rows(result.files) == [PAID.format(LATE, "yes", "")]


@pytest.mark.parametrize(("days", "right", "wrong"), [(3, LATE, OWED), (2, OWED, LATE)])
def test_an_amount_for_the_other_number_of_days_is_not_used(start, days, right, wrong):  # noqa: F811
    """Capsheets counts two days for everyone. Our own number shows then, and it isn't confirmed."""
    result = run(*saved("2026-12-29", WAIVED, caps=wrong, days=days), start, {})
    assert rows(result.files) == [PAID.format(right, "yes", "our estimate")]
    assert f"Capsheets says ${wrong:,}, which is for {5 - days} days on waivers, and he has {days}" in str(
        result.report
    )


def test_no_claim_counts_from_the_third_day(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, story=LATE, caps=LATE, cleared=False, days=3), start, {})
    told = {"story": LATE, "caps": LATE, "cleared": False, "days": 3}
    assert "unless" in rows(later(first, start, "2027-01-01", **told).files)[0]
    assert rows(later(first, start, "2027-01-02", **told).files) == [PAID.format(LATE, "yes", "")]


def test_without_the_hour_everything_that_depends_on_it_is_being_checked(start):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=OWED, days=None), start, {})
    assert rows(result.files) == [PAID.format(OWED, "yes", "news story")]  # the rule can't tell which of the two
    assert free(result)[0] == TWO and facts(result, "free_agents.csv")[0]["state"] == "being checked"
    assert facts(result, "let_go.csv")[0]["state"] == "being checked"
    assert f"It's ${OWED:,}, or ${LATE:,} if he was waived after 5 PM ET" in str(result.report)
    assert any(THREE in one and "waivers_end.csv" in one for one in result.report["to_check"])


def test_his_row_says_that_nobody_knows_the_hour(start):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, cleared=False, days=None), start, {})
    assert HOUR_NOT_KNOWN in free(result)[1]
    assert f"on waivers until {TWO}, or {THREE} if he was waived after 5 PM ET" in result.records["2026-12-28"]
    told = {"story": OWED, "caps": OWED, "cleared": False, "days": None}
    assert HOUR_NOT_KNOWN in free(later(result, start, "2027-01-01", **told))[1]  # a claim can come until the third day
    done = later(result, start, "2027-01-02", **told)
    assert HOUR_NOT_KNOWN not in free(done)[1] and ",yes,none," in free(done)[1]


def test_a_day_that_turns_up_later_moves_everything(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, cleared=False, days=None), start, {})
    result = later(first, start, "2026-12-30", story=LATE, caps=LATE, cleared=False, days=3)
    assert (free(result)[0], ended(result)) == (THREE, THREE) and HOUR_NOT_KNOWN not in free(result)[1]
    assert rows(result.files) == [PAID.format(LATE, UNLESS_CLAIMED, "news story")]


def test_an_amount_for_two_days_goes_once_three_is_known(start):  # noqa: F811
    """Also when no source prints the new one."""
    first = run(*saved("2026-12-29", WAIVED, story=OWED, cleared=False, days=2), start, {})
    result = later(first, start, "2026-12-30", cleared=False, days=3)
    assert free(result)[0] == THREE and rows(result.files)[0].startswith(f"PNH,2026-27,9073,waived,{LATE},")


def test_what_an_announcement_showed_stays_once_it_is_gone(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, story=OWED, caps=OWED, cleared=False, days=None)
    first = run(day, evidence | announced("20:59"), start, {})
    assert free(first)[0] == TWO and HOUR_NOT_KNOWN not in free(first)[1]
    result = later(first, start, "2026-12-30", story=OWED, caps=OWED, cleared=False, days=None)
    assert HOUR_NOT_KNOWN not in free(result)[1]


def test_sources_that_do_not_agree_leave_it_open_until_a_person_settles_it(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, cleared=False, days=None)
    first = run(day, evidence | announced("20:59") | {"stories": [says(THREE)]}, start, {})
    assert waivers_end.DISPUTED in facts(first, "free_agents.csv")[0]["note"] and HOUR_NOT_KNOWN in free(first)[1]
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    only_one = evidence | {"stories": [says(THREE)], "again": ["Waive 7"]}
    second = run(day, only_one, start, first.records)
    assert HOUR_NOT_KNOWN in free(second)[1]
    assert free(later(second, start, "2026-12-31", cleared=False, days=3))[0] == THREE


def test_a_person_s_answer_about_a_buyout_gets_the_new_day(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, cleared=False, days=None), start, {})
    record = json.loads(first.records["2026-12-28"])
    (fact,) = [one for one in record["moves"][0]["facts"] if one["file"] == "let_go.csv"]
    fact["add"] |= {"bought_out": "yes", "stretched": "no", "going_by": "A reporter"}
    kept = replace(first, records={"2026-12-28": json.dumps(record)})
    result = later(kept, start, "2026-12-30", story=LATE, caps=LATE, cleared=False, days=3)
    assert f"PNH,{SALTMARSH},{THREE},no,yes,2026-27,A reporter," in result.files["let_go.csv"]


@pytest.mark.parametrize(("day", "days", "all_of_it"), [(7, 2, False), (7, 3, True), (8, 2, True), (6, 3, False)])
def test_who_is_still_on_waivers_on_january_10_is_paid_for_the_season(start, day, days, all_of_it):  # noqa: F811
    """The third day of a late waiver on January 7 is January 10."""
    gone = line("Waive 7", f"2027-01-0{day}")
    result = run(*saved("2027-01-09", gone, cleared=False, days=days), start, {})
    assert (rows(result.files)[0].split(",")[4] == "2449421") == all_of_it


def test_without_the_hour_he_may_be_paid_for_the_season(start):  # noqa: F811
    result = run(*saved("2027-01-09", line("Waive 7", "2027-01-07"), cleared=False, days=None), start, {})
    assert "or up to $2,449,421 if he was waived after 5 PM ET" in str(result.report)
    assert rows(result.files)[0].split(",")[8] == UNSURE_UNLESS_CLAIMED


@pytest.mark.parametrize("before", [None, 2])
def test_once_he_is_known_to_be_paid_for_the_season_the_smaller_amount_goes(start, before):  # noqa: F811
    """Capsheets still has 82 days, through January 9."""
    gone, told = line("Waive 7", "2027-01-07"), {"caps": 1_660_790, "cleared": False}
    first = run(*saved("2027-01-08", gone, **told, days=before), start, {})
    assert rows(first.files)[0].split(",")[4] == "1660790"
    day, evidence = saved("2027-01-10", gone, **told, days=3)
    result = run(day, evidence | {"again": ["Waive 7"]}, start, first.records)
    assert rows(result.files)[0].split(",")[4] == "2449421"


@pytest.mark.parametrize("days", [2, 3, None])
def test_a_source_that_is_down_does_not_stop_the_job_for_a_player_who_is_owed_all_of_it(start, days):  # noqa: F811
    """What he counts doesn't change when he is waived, so his record has no amount in it (#263)."""
    start = edited(start, "9073,active,2449421,0,0,,no", "9073,active,2449421,0,0,,yes")  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, story=2_449_421, caps=2_449_421, cleared=False, days=days), start, {})
    (fact,) = [fact for fact in facts(first, "salaries.csv") if "to" in fact]
    assert "cap_hit" not in fact["to"]
    same = later(first, start, "2026-12-30", cleared=False, days=days)
    done = later(same, start, "2027-01-02", cleared=False, days=days)
    assert same.report["failed"] == done.report["failed"] == []
    assert rows(done.files)[0].split(",")[4] == "2449421" and "unless" not in rows(done.files)[0]


# What shows the day


GONE = Line("Waive 7", "2026-12-28", "waive", "PNH", SALTMARSH, "")


def seen(**more):
    return Evidence(**{"log_link": LOG, "lines": (GONE,), "said": {}, "payrolls": {}, "years": {}} | more)


@pytest.mark.parametrize(
    ("hour", "day", "known"),
    [("21:59", "2026-12-28", True), ("22:00", "2026-12-28", False), ("15:00", "2026-12-29", False)],
)
def test_an_announcement_only_shows_that_he_was_in_time(hour, day, known):
    news = announced(hour, day)["team_news"]
    ends = waivers_end.of(GONE, seen(news=news), "2026-12-29")
    assert (ends.first, ends.known) == (TWO, known)


def test_signing_on_the_second_day_shows_it():
    signed = Line("Signing 9", TWO, "signing", "HCG", SALTMARSH, "")
    ends = waivers_end.of(GONE, seen(lines=(GONE, signed)), TWO)
    assert (ends.first, ends.last, ends.links) == (TWO, TWO, (LOG,))
    assert not waivers_end.of(GONE, seen(lines=(GONE, replace(signed, day=THREE))), THREE).known


@pytest.mark.parametrize(
    ("text", "published", "day"),
    [
        ("Saltmarsh spent 11 days on the roster and will be on waivers for three more.", "28", THREE),
        ("Saltmarsh will spend three days on waivers.", "28", THREE),
        ("Saltmarsh will spend two days on waivers.", "28", None),  # anyone writes that before the hour is known
        ("Saltmarsh will spend two days on waivers.", "29", TWO),
        ("Saltmarsh will become a free agent if he goes unclaimed on Thursday.", "28", THREE),
        ("Saltmarsh will become a free agent if he goes unclaimed on Friday.", "28", None),
        ("If Saltmarsh is waived, he would spend three days on waivers.", "28", None),
        ("Saltmarsh will spend three weeks on the injured list.", "28", None),
        ("Winterbourne will spend three days on waivers.", "28", None),
        ("Saltmarsh will spend three days on waivers, or two days on waivers.", "28", None),
        ("He will be on waivers for three more.", "28", None),  # it doesn't say who
    ],
)
def test_a_story_has_to_say_it_outright(text, published, day):
    story = {"title": "Herons Waive Montague Saltmarsh", "published": f"2026-12-{published}T20:00:00-06:00"}
    found = waivers_end.in_story(story | {"text": text}, "Montague Saltmarsh", "2026-12-28", ["Emeric Winterbourne"])
    assert found == day


@pytest.mark.parametrize(
    ("row", "why"),
    [
        ("PNH,9073,2026-12-28,2027-01-01,https://x.example/1", "ends has to be 2026-12-30 or 2026-12-31"),
        ("XXX,9073,2026-12-28,2026-12-30,https://x.example/1", "isn't in teams.csv"),
        ("PNH,9073,2026-12-28,2026-12-30,a friend", "link has to be"),
        ("PNH,9073,2026-12-28,2026-12-30,", "fill in"),
        ("PNH,9073,28 December,2026-12-30,https://x.example/1", "line 2"),
    ],
)
def test_a_row_by_hand_has_to_be_right(row, why):
    with pytest.raises(BadData, match=why):
        waivers_end.by_hand("team,player_id,waived,ends,link\n" + row + "\n", ["PNH"])


# What the rules say then

WAITS = "the NBA's log, with no claim on December 26, 2026"


@pytest.mark.parametrize(
    ("day", "known", "verdict"),
    [("28", False, "legal"), ("29", False, "can't tell"), ("29", True, "not legal"), ("30", False, "not legal")],
)
def test_a_claim_on_the_third_day(ask, league, day, known, verdict):
    """The Foxes waived Quimby on December 26."""
    if not known:
        league("free_agents.csv", WAITS, WAITS + HOUR_NOT_KNOWN)
    answer = ask("claim", "Gulls", "Quimby", "--data", league.folder, "--on", f"2026-12-{day}")
    (move,) = answer["moves"]
    assert move["verdict"] == verdict


# What the review of #263 found


@pytest.mark.parametrize(("day", "amount"), [("2026-12-28", OWED), ("2026-12-28", LATE), ("2027-01-07", 1_660_790)])
def test_two_sites_do_not_confirm_an_amount_that_rests_on_the_hour(start, day, amount):  # noqa: F811
    result = run(*saved("2027-01-12", line("Waive 7", day), story=amount, caps=amount, days=None), start, {})
    assert rows(result.files) == [PAID.format(amount, "yes", "news story")]
    assert result.report["changed"][0]["pay"][0]["state"] == "being checked"


def test_an_amount_that_is_right_on_both_days_can_be_confirmed(start):  # noqa: F811
    start = edited(start, "9073,active,2449421,0,0,,no", "9073,active,2449421,0,0,,yes")
    result = run(*saved("2026-12-29", WAIVED, story=2_449_421, caps=2_449_421, days=None), start, {})
    assert rows(result.files) == [PAID.format(2_449_421, "yes", "")]


def test_two_sites_with_a_day_too_few_for_both_confirm_nothing(start):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=1_438_001, caps=1_438_001, days=None), start, {})
    assert result.report["changed"][0]["pay"][0]["state"] == "being checked"


def test_one_story_cannot_confirm_its_own_amount_by_giving_the_day(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, story=LATE, days=None)
    evidence["stories"].append(says(THREE))
    result = run(day, evidence, start, {})
    assert rows(result.files) == [PAID.format(LATE, "yes", "news story")] and free(result)[0] == THREE
    assert facts(result, "let_go.csv")[0]["state"] == facts(result, "free_agents.csv")[0]["state"] == "being checked"
    day, evidence = saved("2026-12-29", WAIVED, story=LATE, caps=LATE, days=None)
    evidence["stories"].append(says(THREE))
    assert rows(run(day, evidence, start, {}).files) == [PAID.format(LATE, "yes", "")]


@pytest.mark.parametrize("read_again", [True, False])
@pytest.mark.parametrize("before", [2, None])
def test_a_day_a_person_looks_up_after_it_was_settled_still_counts(start, before, read_again):  # noqa: F811
    told = {"story": OWED, "caps": OWED}
    first = run(*saved("2027-01-03", WAIVED, **told, days=before), start, {})
    day, evidence = saved("2027-01-05", WAIVED, **(told if read_again else {}), days=3)
    result = run(day, evidence, start, first.records)
    assert (free(result)[0], ended(result)) == (THREE, THREE)
    assert rows(result.files) == [PAID.format(LATE, "yes", "our estimate")]
    day, evidence = saved("2027-01-06", WAIVED, days=3)
    assert run(day, evidence, start, result.records).records == result.records


def test_it_says_so_when_it_can_not_put_the_new_day_in(start):  # noqa: F811
    """The log can't be matched with the waiver any more."""
    first = run(*saved("2027-01-03", WAIVED, story=OWED, caps=OWED), start, {})
    _, evidence = saved("2027-01-05", WAIVED, days=3)
    evidence["log"]["lines"] = [line("Waive 99", "2026-12-20", player="9001", team="LKF")]
    result = run("2027-01-05", evidence, start, first.records)
    assert any("change his record by hand" in one for one in result.report["to_check"])


def test_the_check_of_real_two_way_signings_reads_a_record_without_a_log(tmp_path, monkeypatch):
    """A move that a person wrote down, such as a guarantee, doesn't have to have a line in the log."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "checks"))
    import real_two_way_signings

    (tmp_path / "moves").mkdir()
    (tmp_path / "moves" / "2026-12-28.json").write_text(json.dumps({"moves": [{"what": "By hand", "facts": []}]}))

    class Past:
        def before(self, id_):
            return id_

    assert real_two_way_signings.before(tmp_path, Past(), {"id": "Signing 1"}) == "Signing 1"


# What the second review found


@pytest.mark.parametrize("days", [None, 2, 3])
def test_looking_again_works_when_a_later_season_went_away(start, days):  # noqa: F811
    row = next(one for one in start["salaries.csv"].splitlines() if one.startswith("PNH,2026-27,9073"))
    start = start | {
        "salaries.csv": start["salaries.csv"].rstrip("\n") + "\n" + row.replace("2026-27", "2027-28") + "\n"
    }
    first = run(*saved("2026-12-29", WAIVED, story=OWED, cleared=False, days=days), start, {})
    day, evidence = saved("2026-12-30", WAIVED, story=OWED, cleared=False, days=days)
    again = run(day, evidence | {"again": ["Waive 7"]}, start, first.records)
    assert not again.report["failed"] and len(rows(again.files)) == 1


@pytest.mark.parametrize(
    ("text", "published", "day"),
    [
        ("Saltmarsh will be on waivers for two more days.", "2026-12-29", THREE),
        ("Saltmarsh will spend three more days on waivers.", "2026-12-28", THREE),
        ("Saltmarsh will spend three more days on waivers.", "2026-12-29", None),
        ("Saltmarsh will spend two or three days on waivers.", "2026-12-29", None),
        ("Saltmarsh spent three days on waivers in October.", "2026-12-29", None),
        ("Saltmarsh is one of three on waivers.", "2026-12-29", None),
        ("Saltmarsh is one of the three on waivers.", "2026-12-29", None),
        ("Saltmarsh, one of two players cut, will be on waivers for three days.", "2026-12-28", THREE),
    ],
)
def test_more_days_count_from_the_story(text, published, day):
    story = {"title": "", "text": text, "published": f"{published}T20:00:00Z"}
    assert waivers_end.in_story(story, "Montague Saltmarsh", "2026-12-28", []) == day
    read = {"text": text, "day": published, "players": ["Montague Saltmarsh"]}
    days = hours.counted(read, {"day": "2026-12-28"}, "Montague Saltmarsh")
    assert days == (3 if day else None)


@pytest.mark.parametrize("days", [None, 3])
def test_two_sites_do_not_confirm_an_amount_in_a_range_that_moves_with_the_day(start, days):  # noqa: F811
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, days=days, years=None), start, {})
    assert result.report["changed"][0]["pay"][0]["state"] == "being checked"
    assert any("5 PM" in one for one in result.report["to_check"]) == (days is None)


def test_an_amount_in_a_range_is_not_sure_any_more_once_the_day_moves(start):  # noqa: F811
    told = {"story": OWED, "caps": OWED, "years": None}
    first = run(*saved("2027-01-03", WAIVED, **told, days=2), start, {})
    assert rows(first.files) == [PAID.format(OWED, "yes", "")]
    result = run(*saved("2027-01-05", WAIVED, **told, days=3), start, first.records)
    assert rows(result.files) == [PAID.format(OWED, "yes", "news story")] and free(result)[0] == THREE


def test_a_third_day_that_a_person_wrote_in_the_record_stays(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, cleared=False, days=3), start, {})
    records = {day: re.sub(r"His waivers end on [^\"]*", "By our reading", text) for day, text in first.records.items()}
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    result = run(day, evidence | {"again": ["Waive 7"]}, start, records)
    assert (free(result)[0], ended(result)) == (THREE, THREE) and rows(result.files) == rows(first.files)


def test_a_day_that_was_confirmed_stays_confirmed_without_the_announcement(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, cleared=False, days=None)
    evidence["stories"].append(says(TWO))
    first = run(day, evidence | announced("20:59"), start, {})
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    result = run(day, evidence | {"again": ["Waive 7"]}, start, first.records)
    assert result.records == first.records


def test_sources_that_come_to_disagree_keep_it_open(start):  # noqa: F811
    first = run(*saved("2026-12-29", WAIVED, cleared=False, days=None), start, {})
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    evidence |= announced("20:59") | {"stories": [says(THREE)], "again": ["Waive 7"]}
    second = run(day, evidence, start, first.records)
    day, evidence = saved("2026-12-31", WAIVED, cleared=False, days=None)
    third = run(day, evidence | {"stories": [says(THREE)], "again": ["Waive 7"]}, start, second.records)
    assert free(third)[0] == TWO and HOUR_NOT_KNOWN in free(third)[1]


def test_a_story_that_is_corrected_gives_the_new_day(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, cleared=False, days=None)
    first = run(day, evidence | {"stories": [says(THREE)]}, start, {})
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    result = run(day, evidence | {"stories": [says(TWO)], "again": ["Waive 7"]}, start, first.records)
    assert free(result)[0] == TWO and HOUR_NOT_KNOWN not in free(result)[1] and f"{NEWS}." not in free(result)[1]


def test_a_confirmed_day_stays_so_when_only_the_story_is_left(start):  # noqa: F811
    day, evidence = saved("2026-12-29", WAIVED, cleared=False, days=None)
    first = run(day, evidence | announced("20:59") | {"stories": [says(TWO)]}, start, {})
    day, evidence = saved("2026-12-30", WAIVED, cleared=False, days=None)
    result = run(day, evidence | {"stories": [says(TWO)], "again": ["Waive 7"]}, start, first.records)
    assert facts(first, "let_go.csv")[0]["state"] == facts(result, "let_go.csv")[0]["state"] == "confirmed"


def test_a_person_can_say_later_that_he_was_in_time(start):  # noqa: F811
    start = edited(start, "9073,active,2449421,0,0,,no", "9073,active,2449421,0,0,,yes")
    told = {"story": 2_449_421, "caps": 2_449_421}
    first = run(*saved("2027-01-03", WAIVED, **told, days=None), start, {})
    assert facts(first, "let_go.csv")[0]["state"] == "being checked"
    result = run(*saved("2027-01-05", WAIVED, **told, days=2), start, first.records)
    assert facts(result, "let_go.csv")[0]["state"] == facts(result, "free_agents.csv")[0]["state"] == "confirmed"
    assert not any("by hand" in one for one in result.report["to_check"])


def test_it_does_not_ask_again_after_a_person_changed_the_record(start):  # noqa: F811
    told = {"story": OWED, "caps": OWED}
    first = run(*saved("2027-01-03", WAIVED, **told, days=2), start, {})
    records = {day: json.loads(text) for day, text in first.records.items()}
    for fact in (fact for one in records.values() for move in one["moves"] for fact in move["facts"]):
        if fact["file"] == "free_agents.csv":
            fact["note"] = f"We don't know when he was waived{waivers_end.NOT_KNOWN}{THREE}"
    records = {day: json.dumps(one) for day, one in records.items()}
    result = run(*saved("2027-01-05", WAIVED, **told, days=2), start, records)
    assert not any("by hand" in one for one in result.report["to_check"])
