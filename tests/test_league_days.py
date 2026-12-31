"""Pay that becomes guaranteed on a known day, and rosters and claims the daily job keeps an eye on.

The day is January 10 for everyone (rule S17). Montague Saltmarsh's deal isn't guaranteed. By hand: waived on January 7
he is owed 82 of 174 days of $3,524,115, which is $1,660,790. From January 8 it's all $2,449,421 his team is charged.
"""

import json

import pytest
from test_daily import LOG, SALTMARSH, WINTERBOURNE, edited, line, rows, run, saved, start  # noqa: F401

QUIET = line("Signing 1", "2026-09-08", "signing", text="Pinewood Herons signed him to a Contract.")
PAY = "PNH,2026-27,9073,active,2449421,0,0,,"


def day(when, *log, **more):
    return saved(when, QUIET, *log, **more)


def with_terms(files, terms):
    return edited(files, PAY + "no", PAY + (f'"{terms}"' if "," in terms else terms))


def guarantee(result, player=SALTMARSH):
    return [row.split(",", 8)[8].rstrip(",").strip('"') for row in rows(result.files, player)]


@pytest.mark.parametrize("terms", ["no", "no, until 2027-01-10", "partly, $500,000, until 2027-01-10", "not reported"])
def test_pay_is_guaranteed_from_january_10_and_not_before(start, terms):  # noqa: F811
    start = with_terms(start, terms)
    before = run(*day("2027-01-09"), start, {})
    assert guarantee(before) == [terms] and before.report["changed"] == [] and before.records == {}
    after = run(*day("2027-01-10"), start, {})
    assert guarantee(after) == ["yes"]
    assert [one["what"] for one in after.report["changed"]] == [
        "Montague Saltmarsh's pay for 2026-27 is now guaranteed"
    ]
    (move,) = json.loads(after.records["2027-01-10"])["moves"]
    assert (move["facts"][0]["rule"], move["facts"][0]["state"]) == ("S17", "confirmed")
    again = run(*day("2027-01-11"), start, after.records)
    assert again.records == after.records and again.report["changed"] == []


def test_a_day_that_was_missed_is_made_up_for(start):  # noqa: F811
    assert "2027-01-10" in run(*day("2027-01-14"), start, {}).records


@pytest.mark.parametrize(
    ("until", "before", "after"),
    [("2026-12-30", "2026-12-29", "2026-12-30"), ("2027-02-01", "2027-01-31", "2027-02-01")],
)
def test_a_deal_with_its_own_date_is_left_to_it(start, until, before, after):  # noqa: F811
    """A later date isn't overruled by January 10."""
    start = with_terms(start, f"partly, $500,000, until {until}")
    assert guarantee(run(*day(before), start, {})) == [f"partly, $500,000, until {until}"]
    result = run(*day(after), start, {})
    assert guarantee(result) == ["yes"] and after in result.records


def test_a_deal_with_its_own_date_never_repeats_a_link_the_job_does_not_read(start):  # noqa: F811
    """Our starting point can cite a site by hand that no record may. His old row keeps the link."""
    ours, other = "https://www.hoopsrumors.com/2026/08/a.html", "https://www.espn.com/nba/story/b"
    terms = '"no, until 2026-12-30"'
    old = next(row for row in start["salaries.csv"].splitlines() if row.startswith(PAY + "no"))
    start = edited(start, old, old.replace(PAY + "no", PAY + terms).replace("made up", f"{ours} {other}"))
    (move,) = json.loads(run(*day("2026-12-30"), start, {}).records["2026-12-30"])["moves"]
    assert ours in move["official"] and other not in json.dumps(move)
    assert move["facts"][0]["state"] == "confirmed" and "starting point" in move["facts"][0]["note"]


def test_only_this_season_and_only_regular_deals_change(start):  # noqa: F811
    result = run(*day("2027-01-10"), start, {})
    changed = set(result.files["salaries.csv"].splitlines()) ^ set(start["salaries.csv"].splitlines())
    assert {row.split(",")[2] for row in changed} == {SALTMARSH} and len(changed) == 2


@pytest.mark.parametrize(("waived", "owed"), [("2027-01-07", 1_660_790), ("2027-01-08", 2_449_421)])
@pytest.mark.parametrize("late", [False, True])
def test_a_waiver_before_the_day_counts_the_same_when_the_log_is_late(start, waived, owed, late):  # noqa: F811
    log = line("Waive 7", waived)
    records = run(*day("2027-01-10"), start, {}).records if late else {}
    result = run(*day("2027-01-11", log), start, records)
    assert result.report["failed"] == [] and result.report["needs_owner"] == []
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{owed},0,0,,yes,our estimate"]


def test_a_player_whose_move_the_job_cannot_do_is_left_alone(start):  # noqa: F811
    log = line("Waive 7", "2027-01-08", team="LKF")
    result = run(*day("2027-01-10", log), start, {})
    assert result.report["needs_owner"] and guarantee(result) == ["no"]


def test_a_late_line_the_job_cannot_do_takes_the_guarantee_back(start):  # noqa: F811
    first = run(*day("2027-01-10"), start, {})
    result = run(*day("2027-01-11", line("Waive 7", "2027-01-08", team="LKF")), start, first.records)
    assert result.report["needs_owner"] and guarantee(result) == ["no"]


@pytest.mark.parametrize("late", [False, True])
def test_a_claim_can_rest_on_the_guarantee(start, late):  # noqa: F811
    """His earlier 10-day deal is looked at in every run. A late line from before the guarantee goes to a person."""
    words = "Lakeport Foxes signed guard Augustin Pemberley to a {} Contract."
    him = {"player": "9105", "years": 5}
    log = [
        line("Signing 11", "2026-12-27", "signing", "9105", "LKF", words.format("10-Day")),
        line("Signing 12", "2027-01-06", "signing", "9105", text=words.format("Rest-of-Season")),
    ]
    records = {}
    waived = line("Waive 13", "2027-02-01", player="9105")
    claimed = line("AwardOnWaivers 14", "2027-02-03", "claim", "9105", "HCM")
    for when, new in (("2027-01-07", []), ("2027-01-10", []), ("2027-02-02", [waived]), ("2027-02-04", [claimed])):
        log += new
        result = run(*day(when, *log, **him), start, records)
        assert result.report["failed"] == result.report["needs_owner"] == [] and result.report["changed"]
        records = result.records
    more = [line("Waive 15", "2027-01-09", player="9105")] if late else []
    after = run(*day("2027-02-05", *log, *more, **him), start, records)
    assert after.report["failed"] == [] and after.records == records
    assert len(after.report["needs_owner"]) == len(more)


def test_a_guarantee_a_person_wrote_down_stays(start):  # noqa: F811
    first = run(*day("2027-01-10"), start, {})
    by_hand = {
        name: text.replace("The daily job wrote this", "Written by hand") for name, text in first.records.items()
    }
    result = run(*day("2027-01-11", line("Waive 7", "2027-01-08", team="LKF")), start, by_hand)
    assert guarantee(result) == ["yes"]


def test_a_date_from_before_our_data_does_not_hold_up_the_others(start):  # noqa: F811
    start = with_terms(start, "no, until 2026-12-20")
    start = edited(start, "PNH,2026-27,9070,active,3612737,0,0,,yes", "PNH,2026-27,9070,active,3612737,0,0,,no")
    result = run(*day("2027-01-10"), start, {})
    assert result.report["failed"] == [] and guarantee(result) == guarantee(result, WINTERBOURNE) == ["yes"]


def test_a_later_season_goes_by_its_own_date_only(start):  # noqa: F811
    old = "HCM,2027-28,9019,active,31500000,0,0,,"
    start = edited(start, old + "yes", old + '"no, until 2027-01-10"')
    result = run(*day("2027-01-10"), start, {})
    assert old + "yes" in result.files["salaries.csv"]


def test_nothing_is_guaranteed_when_the_log_was_not_read(start):  # noqa: F811
    result = run("2027-01-10", {"log": None, "stories": [], "pages": []}, start, {})
    assert result.report["failed"] and guarantee(result) == ["no"]


# Every roster


def rosters(files, *gone, before=(), **moved):
    where = {}
    for row in files["salaries.csv"].splitlines()[1:]:
        team, season, player, status = row.split(",")[:4]
        if season == "2026-27" and status != "waived" and player not in gone:
            where[player] = team
    where |= {id_.removeprefix("_"): team for id_, team in moved.items()}
    players = [{"player_id": id_, "name": f"Player {id_}", "team": team} for id_, team in where.items()]
    return {"source": "BALLDONTLIE", "link": "https://list.example/all", "rows": players, "before": list(before)}


def compared(start, found, *log):  # noqa: F811
    when, evidence = day("2026-12-29", *log)
    result = run(when, evidence | {"rosters": found}, start, {})
    assert result.report["failed"] == []
    return result.report["rosters"]


def test_a_signing_the_log_missed_is_reported_and_changes_nothing(start):  # noqa: F811
    when, evidence = day("2026-12-29")
    found = rosters(start, before=["9100"], _9100="PNH")
    result = run(when, evidence | {"rosters": found}, start, {})
    assert result.report["rosters"] == ["BALLDONTLIE has Player 9100 on the Herons, and we have him on no team"]
    assert result.files == start and result.records == {}


def test_a_player_nobody_knows_is_reported(start):  # noqa: F811
    found = rosters(start, before=["Newman Unknown"])
    found["rows"].append({"player_id": "", "name": "Newman Unknown", "team": "LKF"})
    assert compared(start, found) == [
        "BALLDONTLIE has Newman Unknown on the Foxes, and his name fits no player we have, or more than one"
    ]


def test_two_way_players_and_rosters_that_match_say_nothing(start):  # noqa: F811
    everyone = [row["player_id"] for row in rosters(start)["rows"]]
    assert "9017" in everyone and compared(start, rosters(start, before=everyone)) == []


def test_a_player_waived_that_day_says_nothing_wherever_the_site_has_him(start):  # noqa: F811
    waived = line("Waive 7", "2026-12-29")
    for found in (rosters(start, before=[SALTMARSH]), rosters(start, SALTMARSH, before=[SALTMARSH])):
        assert compared(start, found, waived) == []


def test_a_10_day_deal_that_just_ended_says_nothing(start):  # noqa: F811
    text = "Pinewood Herons signed guard Augustin Pemberley to a 10-Day Contract."
    signed = line("Signing 11", "2026-12-28", "signing", "9105", text=text)
    records = run(*day("2026-12-29", signed), start, {}).records
    for today, told in (("2027-01-08", 0), ("2027-01-10", 0), ("2027-01-11", 1)):
        found = rosters(start, before=["9105"], _9105="PNH")
        when, evidence = day(today, signed)
        assert len(run(when, evidence | {"rosters": found}, start, records).report["rosters"]) == told


def test_a_waiver_the_log_missed_is_reported_the_second_day(start):  # noqa: F811
    assert compared(start, rosters(start, SALTMARSH)) == []
    assert compared(start, rosters(start, SALTMARSH, before=[SALTMARSH])) == [
        "We have Montague Saltmarsh on the Herons, and BALLDONTLIE has him on no team"
    ]


# Rule T16. Claimed on January 12, a Tuesday: day 30 is Thursday, February 11, and we say February 12.


def claimed_and_traded(traded, claimed="2027-01-12", more=()):
    trade = line("Trade 9", traded, "trade", WINTERBOURNE, "LKF", "Lakeport Foxes received him from Pinewood Herons.")
    return [line("Claim 8", claimed, "claim", WINTERBOURNE), *more, trade | {"from": "PNH"}]


def finds(start, log, when="2027-02-20", records=None):  # noqa: F811
    return [one for one in run(*day(when, *log), start, records or {}).report["to_check"] if "T16" in one]


def test_a_claimed_player_traded_on_day_30_is_a_find(start):  # noqa: F811
    (find,) = finds(start, claimed_and_traded("2027-02-11"))
    assert "30 days after he was claimed, and our first day for him was 2027-02-12" in find


@pytest.mark.parametrize("traded", ["2027-02-12", "2027-02-18"])
def test_a_trade_that_fits_both_readings_is_not_a_find(start, traded):  # noqa: F811
    assert finds(start, claimed_and_traded(traded)) == []


def test_a_player_who_signed_again_since_is_not_a_find(start):  # noqa: F811
    again = [
        line("Waive 9", "2027-01-20", player=WINTERBOURNE),
        line("Signing 9", "2027-01-25", "signing", WINTERBOURNE),
    ]
    assert finds(start, claimed_and_traded("2027-02-11", more=again)) == []


def test_the_watch_ends_once_the_rule_is_confirmed(start, monkeypatch):  # noqa: F811
    monkeypatch.setattr("nba_cap.daily_claims.cite", lambda _: {"not_confirmed": []})
    assert finds(start, claimed_and_traded("2027-02-11")) == []
