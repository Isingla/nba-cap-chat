"""Waiver claims go through the daily job. The new team takes over the whole contract, and his old team owes nothing."""

import json
from datetime import date

import pytest
from test_daily_signings import NOW, day_of, edited, exception, fine, rights, rows, says
from test_daily_signings import start as start  # the fixture

from nba_cap.daily import run
from nba_cap.dates import claim_wait

MINIMUM_PLAYER, WINTERBOURNE = "9073", "9070"  # both on the Herons, for $2,449,421 and $3,612,737


def moved(kind, team, day, player, id_):
    text = f"{team} {'waived' if kind == 'waive' else 'claimed'} him."
    return {"id": id_, "day": day, "kind": kind, "team": team, "player_id": player, "text": text}


def claimed(player=MINIMUM_PLAYER, by="HCG", of="PNH", day="2026-12-29", **more):
    lines = [
        moved("waive", of, "2026-12-28", player, "Waive 11"),
        moved("claim", by, day, player, "AwardedOnWaivers 12"),
    ]
    return day_of(*lines, **{"today": "2026-12-31"} | more)


def test_the_new_team_takes_over_the_contract(start):
    result = fine(run(*claimed(), start, {}))
    assert rows(result, MINIMUM_PLAYER) == [f"HCG,{NOW},9073,active,2449421,0,0,,yes,"]
    # Day 30 is January 28, so he can be traded the day after (T16), and combined from two months on (T13)
    assert rows(result, MINIMUM_PLAYER, "trade_facts.csv") == [
        "9073,yes,0,0,no,2027-01-29,T16,2027-03-01,no,none,none,,,,,"
    ]
    (changed,) = result.report["changed"]
    assert changed["what"] == "The Gulls claimed Montague Saltmarsh off waivers from the Herons"
    # a minimum deal of one or two seasons fits the minimum exception
    for name in ("exceptions.csv", "hard_caps.csv", "free_agents.csv"):
        assert result.files[name] == start[name]
    years, offer = result.report["to_check"]  # nobody in the made-up league knows either
    assert "How long Montague Saltmarsh has been in the league" in years
    assert "If Montague Saltmarsh is a second-round pick who signed" in offer  # rule L14


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('"none, maybe 2027-02-15",', '"2027-01-29, maybe 2027-02-15",T16'),
        ('"2026-12-15, maybe 2027-02-15",T11', '"2027-01-29, maybe 2027-02-15",T16'),
        ('"2027-02-01, maybe 2027-02-15",T11', '"2027-02-01, maybe 2027-02-15",T11'),
        ('"none, maybe 2027-01-15",', "2027-01-29,T16"),  # the wait after the claim is longer anyway
    ],
)
def test_a_trade_day_that_isnt_confirmed_stays_after_a_claim(start, before, after):
    """Rule T11: he came in a sign-and-trade with a big raise, and the claim is of that same contract."""
    start = edited(start, "9073,yes,0,0,no,none,,", f"9073,yes,0,0,no,{before},", "trade_facts.csv")
    (row,) = rows(fine(run(*claimed(), start, {})), MINIMUM_PLAYER, "trade_facts.csv")
    assert row.startswith(f"9073,yes,0,0,no,{after},")


def test_a_claim_ends_the_ban_on_trading_for_him(start):
    """By-law 4.05(b): every team had a chance to claim him."""
    (old,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith(f"{MINIMUM_PLAYER},")]
    cells = old.split(",")
    cells[10] = "LKF"
    start["last_trades.csv"] += f"{MINIMUM_PLAYER},LKF,PNH,2026-08-01,,,made up\n"
    result = fine(run(*claimed(), edited(start, old, ",".join(cells), "trade_facts.csv"), {}))
    assert rows(result, MINIMUM_PLAYER, "trade_facts.csv")[0].split(",")[10] == "none"


def test_a_claim_the_day_after_the_waiver_was_saved_takes_the_dead_money_back(start):
    _, evidence = claimed()
    first = run("2026-12-28", evidence, start, {})
    assert [row.split(",")[3] for row in rows(first, MINIMUM_PLAYER)] == ["waived"]
    second = fine(run("2026-12-31", evidence, start, first.records))
    at_once = run("2026-12-31", evidence, start, {})
    for name in second.files:
        assert sorted(second.files[name].splitlines()) == sorted(at_once.files[name].splitlines()), name
    assert not run("2026-12-31", evidence, start, second.records).report["changed"]


def test_every_season_moves_with_him(start):
    start = edited(start, f"PNH,{NOW},9070,", f"PNH,2027-28,9070,active,3700000,,,,no,,,made up\nPNH,{NOW},9070,")
    result = fine(run(*claimed(WINTERBOURNE), start, {}))
    assert sorted(rows(result, WINTERBOURNE)) == [
        f"HCG,{NOW},9070,active,3612737,0,0,,yes,",
        "HCG,2027-28,9070,active,3700000,,,,no,",
    ]


def test_a_two_way_player_can_be_claimed(start):
    """It is still the same deal, so it ends when it did, and his years in the league go with him."""
    was = "9017,no,0,0,no,none,,none,no,none,none,,,"
    start = edited(start, f"{was},,", f"{was}2027-28,4,yes", "trade_facts.csv")
    result = fine(run(*claimed("9017", by="PNH", of="HCG"), start, {}))
    assert rows(result, "9017", "trade_facts.csv")[0].endswith(",2027-28,4,yes")
    assert rows(result, "9017") == [f"PNH,{NOW},9017,two-way,,,,,,"]
    assert result.files["exceptions.csv"] == start["exceptions.csv"]
    assert rows(result, "9017", "two_way_seasons.csv") == [f"9017,HCG,{NOW},", f"9017,PNH,{NOW},"]  # rule L19


def test_a_two_way_player_on_waivers_keeps_when_his_deal_ends(start):
    """His waiver goes in one day and the claim another. In between, a team that could claim him needs the end (L19)."""
    was = "9017,no,0,0,no,none,,none,no,none,none,,,"
    start = edited(start, f"{was},,", f"{was}2027-28,4,yes", "trade_facts.csv")
    day, evidence = claimed("9017", by="PNH", of="HCG")
    only_waived = evidence | {"log": evidence["log"] | {"lines": evidence["log"]["lines"][:1]}}
    first = fine(run("2026-12-28", only_waived, start, {}))
    assert f"HCG,{NOW},9017,two-way,,,,,,,,no,0,2027-28," in first.files["on_waivers.csv"]
    second = fine(run(day, evidence, start, first.records))
    assert ",9017," not in second.files["on_waivers.csv"]
    assert rows(second, "9017", "two_way_seasons.csv") == [f"9017,HCG,{NOW},", f"9017,PNH,{NOW},"]


def test_what_paid_for_a_claim_is_being_checked_until_somebody_says(start):
    result = fine(run(*claimed(WINTERBOURNE), start, {}))
    assert "claim Emeric Winterbourne" in exception(result.files, "HCG", "bi-annual")[2]
    big, small = [line for line in result.files["exceptions.csv"].splitlines() if line.startswith(f"HCG,{NOW},trade")]
    assert ",6500000," in big and "still being checked" in big
    assert small in start["exceptions.csv"]  # too small for him
    # Whatever it was, the Gulls are locked under the first apron already
    assert ["How long" in one for one in result.report["to_check"]] == [True, False]


def test_two_sources_say_a_trade_exception_took_him(start):
    said = [says("exception", player=WINTERBOURNE, team="HCG", says="trade")]
    result = fine(run(*claimed(WINTERBOURNE, story=said, caps=said), start, {}))
    big = next(line for line in result.files["exceptions.csv"].splitlines() if line.startswith(f"HCG,{NOW},trade"))
    assert ",2887263," in big and "checked" not in big  # 6,500,000 less 3,612,737
    assert "HCG,2026-27,first apron,S16,Used the trade exception to claim " in result.files["hard_caps.csv"]


def test_nothing_is_left_of_an_injured_player_exception_that_took_him(start):
    """Rule L15. It takes one player, and he is paid $3,612,737 of the $6,000,000."""
    start["exceptions.csv"] += (
        f"HCG,{NOW},disabled player,available,6000000,2027-03-10,,,Only one report,made up,9005\n"
    )
    said = [says("exception", player=WINTERBOURNE, team="HCG", says="disabled player")]
    result = fine(run(*claimed(WINTERBOURNE, story=said, caps=said), start, {}))
    assert exception(result.files, "HCG", "disabled player") == ("used up", "0", "")
    assert next(r for r in result.files["exceptions.csv"].splitlines() if "disabled player,used up" in r).endswith(
        ",9005"
    )


def test_a_claim_after_the_season_locks_the_team_next_season_too(start):
    """Rule L1. The Herons waive him on May 4."""
    said = [says("exception", player=WINTERBOURNE, team="HCG", says="trade")]
    lines = [
        moved("waive", "PNH", "2027-05-04", WINTERBOURNE, "Waive 11"),
        moved("claim", "HCG", "2027-05-05", WINTERBOURNE, "AwardedOnWaivers 12"),
    ]
    start = edited(start, "6500000,2027-02-05", "6500000,2027-07-05", "exceptions.csv")
    result = fine(run(*day_of(*lines, today="2027-05-07", story=said, caps=said), start, {}))
    locks = [line for line in result.files["hard_caps.csv"].splitlines() if ",S16," in line]
    assert [line.split(",")[:3] for line in locks] == [["HCG", s, "first apron"] for s in (NOW, "2027-28")]


def test_pay_set_as_a_share_of_the_cap_moves_with_him(start):
    share = f"PNH,2027-28,9070,active,25%,,,,yes,,,made up\nPNH,{NOW},9070,"
    result = fine(run(*claimed(WINTERBOURNE), edited(start, f"PNH,{NOW},9070,", share), {}))
    assert "HCG,2027-28,9070,active,25%,,,,yes," in rows(result, WINTERBOURNE)


def bigger_mid_level(files, amount):
    old = "PNH,2026-27,full mid-level,available,3000000"
    return edited(files, old, f"PNH,2026-27,full mid-level,available,{amount}", "exceptions.csv")


@pytest.mark.parametrize(("credit", "fits"), [(3_362_737, True), (3_362_736, False)])
def test_he_can_cost_250000_more_than_the_trade_exception(start, credit, fits):
    start = edited(start, f"HCG,{NOW},trade,available,6500000", f"HCG,{NOW},trade,available,{credit}", "exceptions.csv")
    said = [says("exception", player=WINTERBOURNE, team="HCG", says="trade")]
    result = fine(run(*claimed(WINTERBOURNE, story=said, caps=said), start, {}))
    assert (f"HCG,{NOW},trade,used up,0," in result.files["exceptions.csv"]) == fits


def test_the_mid_level_is_the_only_one_that_fits(start):
    # The Gulls' ninth player makes $5,000,000. The Herons could open $4,000,000 of cap room, which isn't enough
    result = fine(run(*claimed("9009", by="PNH", of="HCG"), bigger_mid_level(start, 5_500_000), {}))
    status, left, unclear = exception(result.files, "PNH", "full mid-level")
    assert (status, left) == ("available", "500000") and "still being checked" in unclear
    assert not [line for line in result.files["hard_caps.csv"].splitlines() if line.startswith("PNH")]
    assert "probably used the full mid-level to claim" in result.report["to_check"][0]
    assert rows(result, "9009", "trade_facts.csv")[0].split(",")[5:7] == ["2027-01-29", "T16"]  # later than January 15


def test_a_claim_our_rules_would_not_allow_is_pointed_out(start):
    result = fine(run(*claimed(WINTERBOURNE, by="RDG"), start, {}))
    assert "our rules say they couldn't" in result.report["to_check"][0]


@pytest.mark.parametrize(
    ("day", "why"),
    [
        (claimed("9002", by="PNH", of="HCG"), "bonuses"),  # they can count for one team and not for the other
        (day_of(moved("claim", "HCG", "2026-12-29", MINIMUM_PLAYER, "AwardedOnWaivers 12")), "waived"),
        (day_of(moved("claim", "HCG", "2026-12-29", "9999", "AwardedOnWaivers 12")), "waived"),
    ],
)
def test_claims_the_job_leaves_to_the_owner(start, day, why):
    result = run(*day, start, {})
    assert why in result.report["needs_owner"][0] and result.files == start


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("RDG:2026-07-10 LKF:2026-08-01", "RDG:2026-07-10:waived"),  # the Foxes sent him to the team that waived him
        ("LKF:2026-08-01", "none"),
        ("RDG:2026-07-10", "RDG:2026-07-10:waived"),
        ("LKF:2026-08-01:waived", "LKF:2026-08-01:waived"),
        ("none", "none"),
    ],
)
def test_the_waiver_changes_who_may_not_trade_for_him(start, before, after):
    (row,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith("9064,")]
    cells = row.split(",")
    changed = ",".join([*cells[:10], before, *cells[11:]])
    _, evidence = claimed("9064", by="HCM")
    result = fine(run("2026-12-31", evidence, edited(start, row, changed, "trade_facts.csv"), {}))
    assert rows(result, "9064", "trade_facts.csv")[0].split(",")[10] == after


def drafted(start, cell, *lines):
    """The same league where the Gulls signed him as a draftee, and what the log says since then."""
    (row,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith("9017,")]
    cells = row.split(",")
    begin = edited(start, row, ",".join([*cells[:10], cell, *cells[11:]]), "trade_facts.csv")
    signed = moved("signing", "HCG", "2026-07-08", "9017", "Signing 1") | {"text": "Signed."}
    return begin, [signed, *lines]


TO_THE_FOXES = moved("trade", "LKF", "2026-08-01", "9017", "Trade 2") | {
    "text": "Lakeport Foxes received Ignatius Birdsong from Harbor City Gulls."
}
THERE_AND_BACK = [
    moved("trade", to, f"2026-{month}-01", "9017", f"Trade {month}") | {"text": "Traded.", "from": giver}
    for giver, to, month in (("RDG", "HCG", "08"), ("HCG", "LKF", "09"), ("LKF", "HCG", "10"))
]
RIGHTS_TWICE = rights(("RDG", "LKF", "2026-06-24"), player="9017")  # and the Foxes sent them on to the Gulls


LATE = "RDG:2026-07-10:waived"

once_he_is_waived = pytest.mark.parametrize(
    ("before", "more", "since", "waived_by", "after"),
    [
        ("RDG:2026-06-24:rights", {}, [], "HCG", "none"),  # the Goats sent his rights to the team that waived him
        ("RDG:2026-06-24:rights LKF:2026-06-24:rights", RIGHTS_TWICE, [], "HCG", "RDG:2026-06-24:waived"),
        # The Gulls signed him and traded him to the Foxes, who waived him. So the Gulls are free and the Goats aren't
        ("RDG:2026-06-24:rights HCG:2026-08-01", {}, [TO_THE_FOXES], "LKF", "RDG:2026-06-24:waived"),
        # The Goats sent him to the Gulls, who traded him, got him back and waived him. It's the by-law's "assignee"
        # that has to waive him, so the Goats are free. The Foxes sent him to the Gulls as well
        ("RDG:2026-08-01 HCG:2026-09-01 LKF:2026-10-01", {}, THERE_AND_BACK, "HCG", "HCG:2026-09-01:waived"),
        ("", {}, [], "HCG", ""),  # nobody has looked, and one waiver doesn't make it none
    ],
)


@pytest.mark.parametrize("next_deal", ["claim", "signing"])
@once_he_is_waived
def test_who_is_free_to_trade_for_a_draftee_after_a_waiver(start, before, more, since, waived_by, after, next_deal):
    """By-law 4.05(b). A claim and a new deal after the same waiver say the same."""
    if waived_by == "LKF":  # he plays for the Foxes by now
        start = edited(start, "HCG,2026-27,9017,", "LKF,2026-27,9017,")
        start["last_trades.csv"] += "9017,HCG,LKF,2026-08-01,,,made up\n"
    begin, lines = drafted(start, before, *since, moved("waive", waived_by, "2026-12-28", "9017", "Waive 11"))
    lines.append(moved(next_deal, "PNH", "2026-12-30", "9017", "Next 12"))
    if next_deal == "signing":
        lines[-1]["text"] = "Pinewood Herons signed Ignatius Birdsong to a Two-Way Contract."
    today, evidence = day_of(*lines, today="2026-12-31")
    result = fine(run(today, evidence | more, begin, {}))
    assert rows(result, "9017")[-1].startswith("PNH,")
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == after


@once_he_is_waived
def test_the_list_of_free_agents_says_it_from_the_day_he_is_waived(start, before, more, since, waived_by, after):
    """The same teams as once he has signed, so a made-up signing says what a real one would (#139)."""
    if waived_by == "LKF":
        start = edited(start, "HCG,2026-27,9017,", "LKF,2026-27,9017,")
        start["last_trades.csv"] += "9017,HCG,LKF,2026-08-01,,,made up\n"
    begin, lines = drafted(start, before, *since, moved("waive", waived_by, "2026-12-28", "9017", "Waive 11"))
    today, evidence = day_of(*lines, today="2026-12-29")
    waived = fine(run(today, evidence | more, begin, {}))
    assert rows(waived, "9017", "free_agents.csv")[0].split(",")[-1] == after
    signs = moved("signing", "PNH", "2026-12-30", "9017", "Next 12")
    signs["text"] = "Pinewood Herons signed Ignatius Birdsong to a Two-Way Contract."
    signed = fine(run("2026-12-31", day_of(*lines, signs)[1] | more, begin, waived.records))
    assert rows(signed, "9017", "free_agents.csv") == []
    assert rows(signed, "9017", "trade_facts.csv")[0].split(",")[10] == after


@pytest.fixture
def rights_found_later(start):
    """The Gulls waive him, and it looks as if the Goats sent his rights to them. Then a person writes down that the
    Goats sent them to the Foxes. What each later day has, and the first result."""
    waives = moved("waive", "HCG", "2026-12-28", "9017", "Waive 11")
    begin, lines = drafted(start, "RDG:2026-06-24:rights", waives)
    first = fine(run(*day_of(*lines), begin, {}))
    assert rows(first, "9017", "free_agents.csv")[0].split(",")[-1] == "none"
    return begin, lines, first


@pytest.mark.parametrize("day", ["2026-12-30", "2027-01-02"])
def test_looking_again_settles_the_rest_and_asks_about_who_traded_him(rights_found_later, day):
    """On the second day he has cleared waivers. The cell could be a person's, so the job asks and leaves it."""
    begin, lines, first = rights_found_later
    evidence = day_of(*lines)[1] | RIGHTS_TWICE | {"again": ["Waive 11"]}
    result = fine(run(day, evidence, begin, first.records))
    row = rows(result, "9017", "free_agents.csv")[0].split(",")
    assert row[-1] == "none" and (row[-2] == "yes") == (day == "2027-01-02")
    asked = [one for one in result.report["to_check"] if "RDG:2026-06-24:waived" in one]
    assert len(asked) == (day == "2027-01-02")


def test_what_a_person_put_right_in_his_row_stays_when_it_is_looked_at_again(rights_found_later):
    begin, lines, first = rights_found_later
    records = {
        day: text.replace('"traded_away_by": "none"', f'"traded_away_by": "{LATE}"')
        for day, text in first.records.items()
    }
    assert records != first.records
    evidence = day_of(*lines)[1] | {"again": ["Waive 11"]}
    result = fine(run("2027-01-02", evidence, begin, records))
    assert rows(result, "9017", "free_agents.csv")[0].split(",")[-2:] == ["yes", LATE]


def test_a_rights_trade_found_after_the_waiver_counts_when_he_signs_and_a_person_is_told(rights_found_later):
    begin, lines, first = rights_found_later
    signs = moved("signing", "PNH", "2026-12-30", "9017", "Next 12")
    signs["text"] = "Pinewood Herons signed Ignatius Birdsong to a Two-Way Contract."
    result = fine(run("2026-12-31", day_of(*lines, signs)[1] | RIGHTS_TWICE, begin, first.records))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:waived"
    assert any("Who traded Ignatius Birdsong away this season" in one for one in result.report["to_check"])


def test_a_team_the_log_calls_something_else_is_free_too(start):
    """The league writes "LA Clippers" for the Los Angeles Clippers. The log's own code for the team settles it."""
    traded = TO_THE_FOXES | {"day": "2026-12-28", "from": "HCG"}
    traded["text"] = "Lakeport Foxes received Ignatius Birdsong from HC Gulls."
    waived = moved("waive", "LKF", "2026-12-28", "9017", "Waive 11")
    begin, lines = drafted(start, "RDG:2026-06-24:rights", traded, waived)
    lines.append(moved("claim", "PNH", "2026-12-30", "9017", "AwardedOnWaivers 12"))
    result = fine(run(*day_of(*lines, today="2026-12-31"), begin, {}))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:waived"


def test_a_trade_only_a_person_wrote_down_counts_for_a_claim(start):
    """The log missed it, so it's only in the records."""
    begin, lines = drafted(start, "none")
    traded = TO_THE_FOXES | {"day": "2026-12-28", "from": "HCG"}
    records = run(*day_of(*lines, traded, today="2026-12-28"), begin, {}).records
    lines.append(moved("waive", "LKF", "2026-12-29", "9017", "Waive 11"))
    lines.append(moved("claim", "PNH", "2026-12-31", "9017", "AwardedOnWaivers 12"))
    result = fine(run(*day_of(*lines, today="2026-12-31"), begin, records))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "none"


def test_the_old_contract_is_off_waivers_once_he_is_claimed(start):
    for today in ("2026-12-28", "2026-12-31"):
        _, evidence = claimed("9064", by="HCM")
        first = run(today, evidence, start, {})
        assert (",9064," in first.files["on_waivers.csv"]) == (today == "2026-12-28")
        assert "9064,LKF,PNH,2026-02-03,2026-12-28,2026-27," in first.files["last_trades.csv"]
    second = run("2026-12-31", evidence, start, run("2026-12-28", evidence, start, {}).records)
    assert ",9064," not in second.files["on_waivers.csv"]


def test_a_claimed_player_was_not_bought_out_or_stretched(start):
    """His old team owes him nothing, and his deal goes on, so nothing keeps it from getting him back (rule L9)."""
    _, evidence = claimed("9064", by="HCM")
    first = run("2026-12-28", evidence, start, {})
    assert "PNH,9064,2026-12-30,,,2026-27,," in first.files["let_go.csv"]
    for records in ({}, first.records):
        assert ",9064," not in run("2026-12-31", evidence, start, records).files["let_go.csv"]


def test_a_claim_still_goes_in_after_someone_said_how_he_was_let_go(start):
    """The answer is about a waiver that didn't end his deal, so it goes with it (rule L9)."""
    _, evidence = claimed("9064", by="HCM")
    (day, text), *_ = run("2026-12-28", evidence, start, {}).records.items()
    fact = {"file": "let_go.csv", "change": {"team": "PNH", "player_id": "9064", "ended": "2026-12-30"}}
    fact |= {"from": {"bought_out": "", "stretched": ""}, "to": {"bought_out": "no", "stretched": "no"}}
    fact |= {"state": "confirmed", "sources": ["https://a.example/1", "https://b.example/2"], "checked": day}
    answer = {"what": "He was only waived", "official": ["https://a.example/1"], "facts": [fact]}
    records = {day: json.dumps({"moves": [*json.loads(text)["moves"], answer]})}
    result = fine(run("2026-12-31", evidence, start, records))
    assert ",9064," not in result.files["let_go.csv"] and "HCM,2026-27,9064,active" in result.files["salaries.csv"]


def test_the_record_names_both_lines_of_the_log(start):
    result = run(*claimed(), start, {})
    assert set(result.records) == {"2026-12-29"}
    (move,) = json.loads(result.records["2026-12-29"])["moves"]
    assert move["log"] == ["Waive 11", "AwardedOnWaivers 12"]


def test_a_claim_after_a_later_waiver_is_not_the_first_ones(start):
    """Nobody claimed him the first time. Then he signed elsewhere, was waived again and was claimed."""
    lines = [
        moved("waive", "PNH", "2026-12-26", MINIMUM_PLAYER, "Waive 11"),
        moved("signing", "HCG", "2026-12-28", MINIMUM_PLAYER, "Signing 12"),
        moved("waive", "HCG", "2026-12-29", MINIMUM_PLAYER, "Waive 13"),
        moved("claim", "RDG", "2026-12-31", MINIMUM_PLAYER, "AwardedOnWaivers 14"),
    ]
    lines[1]["text"] = "Harbor City Gulls signed guard Montague Saltmarsh to a Rest-of-Season Contract."
    result = fine(run(*day_of(*lines, years=9, today="2026-12-31"), start, {}))
    teams = [row.split(",")[:4:3] for row in rows(result, MINIMUM_PLAYER)]
    assert sorted(teams) == [["PNH", "waived"], ["RDG", "active"]]


def test_someone_claimed_with_cap_room_can_be_combined_at_once(start):
    """Rule T13. Two sources say the Herons used the $4,000,000 of room they can open."""
    start = edited(start, "9005,active,15000000", "9005,active,3600000")
    said = [says("exception", player="9005", says="cap room")]
    result = fine(run(*claimed("9005", by="PNH", of="HCG", story=said, caps=said), start, {}))
    assert rows(result, "9005", "trade_facts.csv")[0].split(",")[7] == "none"


@pytest.mark.parametrize(
    ("pay", "sources", "sure"),
    [(3_000_000, 2, True), (3_030_000, 1, True), (3_044_000, 2, True), (3_044_000, 1, False)],
)
def test_cap_room_that_needs_a_smaller_hold_takes_two_sources(start, pay, sources, sure):
    """Rule M6. The Herons can open $4,000,000 less a pick's hold of $960,000, so $3,040,000. It's more if that hold has
    got smaller since January 10, and only we say it has."""
    start = edited(start, "9005,active,15000000", f"9005,active,{pay}")
    held = f"PNH,{NOW},9074,first-round pick,800000,,,,,made up"
    start = edited(start, f"PNH,{NOW},,none,,,,,,made up", held, "holds.csv")
    start = edited(start, "2026-12-26", "2027-01-20", "league.json")
    said = [says("exception", player="9005", says="cap room")]
    lines = [
        moved("waive", "HCG", "2027-01-23", "9005", "Waive 11"),
        moved("claim", "PNH", "2027-01-25", "9005", "A 12"),
    ]
    more = {"caps": said} if sources == 1 else {"caps": said, "story": said}
    result = run(*day_of(*lines, today="2027-01-27", **more), start, {})
    (mid,) = [r for r in result.files["exceptions.csv"].splitlines() if r.startswith(f"PNH,{NOW},full mid-level")]
    assert mid.split(",")[3] == "not available"
    (move,) = [m for m in json.loads(result.records["2027-01-25"])["moves"]]
    (fact,) = [f for f in move["facts"] if f["file"] == "exceptions.csv" and "full mid-level" in str(f)]
    assert fact["state"] == ("confirmed" if sure else "being checked")


@pytest.mark.parametrize(("pay", "asks"), [(500_000, False), (650_000, True), (900_000, False)])
def test_cap_room_is_settled_when_the_team_could_also_give_up_rights(start, pay, asks):
    """The Herons can open $4,000,000 less $960,000 for a pick and $2,400,000 for a free agent, so $640,000 if they
    keep his rights. Either way the mid-level is gone, and only whether they still hold his rights is a question."""
    start = edited(start, "9005,active,15000000", f"9005,active,{pay}")
    held = f"PNH,{NOW},9074,first-round pick,800000,,,,,made up\nPNH,{NOW},9102,non-bird,2000000,1,0,,,made up"
    start = edited(start, f"PNH,{NOW},,none,,,,,,made up", held, "holds.csv")
    start = edited(start, "2026-12-26", "2027-01-20", "league.json")
    said = [says("exception", player="9005", says="cap room")]
    lines = [
        moved("waive", "HCG", "2027-01-23", "9005", "Waive 11"),
        moved("claim", "PNH", "2027-01-25", "9005", "A 12"),
    ]
    result = run(*day_of(*lines, today="2027-01-27", caps=said, story=said), start, {})
    (mid,) = [r for r in result.files["exceptions.csv"].splitlines() if r.startswith(f"PNH,{NOW},full mid-level")]
    assert mid.split(",")[3] == "not available"
    assert any("may have had to give up its rights" in line for line in result.report["to_check"]) == asks


def test_a_person_is_asked_when_what_the_stories_name_does_not_fit(start):
    """The Herons can only have used cap room, because $3,600,000 is more than their bi-annual exception could hold."""
    start = edited(start, "9005,active,15000000", "9005,active,3600000")
    said = [says("exception", player="9005", says="bi-annual")]
    result = fine(run(*claimed("9005", by="PNH", of="HCG", story=said, caps=said), start, {}))
    assert any("by our data that doesn't fit" in line for line in result.report["to_check"])


def test_a_trade_exception_that_locks_under_the_second_apron_is_no_use_above_it(start):
    """The Goats are over the second apron, so one from a sign-and-trade can't bring them Winterbourne."""
    old = f"RDG,{NOW},trade,available,2000000,2027-01-20,first apron"
    start = edited(start, old, f"RDG,{NOW},trade,available,4000000,2027-01-20,second apron", "exceptions.csv")
    result = fine(run(*claimed(WINTERBOURNE, by="RDG"), start, {}))
    assert "our rules say they couldn't" in result.report["to_check"][0]
    assert result.files["exceptions.csv"] == start["exceptions.csv"]


def test_new_years_day_can_be_a_holiday_in_december():
    """January 1, 2028 is a Saturday, so December 31 is the holiday. Day 30 then moves on to Monday, January 3."""
    amounts = {"regular_season_starts": "2027-10-19"}
    assert claim_wait(date(2027, 12, 1), amounts) == date(2028, 1, 4)


def test_a_claimed_player_keeps_the_years_only_the_day_knew(start):
    result = fine(run(*claimed(years=5), start, {}))
    assert rows(result, MINIMUM_PLAYER, "trade_facts.csv")[0].split(",")[-2] == "5"
    assert not result.report["to_check"]
