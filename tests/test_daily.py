"""A saved day goes through the daily job, and the new data and the report come out. Nothing here goes online.

Expected dollars are worked out by hand from rule S17 and the season's figures: a 9-year veteran's minimum is
$3,524,115 ($3,876,529 from 10 years), his team is charged $2,449,421, and the season has 174 days from October 20.
"""

import json
from datetime import date, timedelta

import pytest
from conftest import LEAGUE

from nba_cap.daily import run

FREE = "https://free.example/cleared"
LOG, NEWS, CAPS = "https://log.example/moves", "https://news.example/saltmarsh", "https://caps.example/herons"
SALTMARSH, WINTERBOURNE, TWO_WAY = "9073", "9070", "9017"  # Herons on the minimum and $3,612,737, and a Gull


@pytest.fixture
def start():
    """The made-up league on December 26, where Saltmarsh's one-year minimum deal isn't guaranteed."""
    files = {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}
    return edited(files, "PNH,2026-27,9073,active,2449421,0,0,,yes", "PNH,2026-27,9073,active,2449421,0,0,,no")


def edited(files, old, new, name="salaries.csv"):
    assert files[name].count(old) == 1
    return files | {name: files[name].replace(old, new)}


def line(id_, day, kind="waive", player=SALTMARSH, team="PNH", text="Pinewood Herons waived him."):
    return {"id": id_, "day": day, "kind": kind, "team": team, "player_id": player, "text": text}


def saved(
    day,
    *log,
    story=None,
    caps=None,
    years=9,
    player=SALTMARSH,
    team="PNH",
    season="2026-27",
    cleared=True,
    days=2,
    **more,
):
    """One saved day. story and caps are the dead money that a news story and Capsheets print. With cleared, another
    story says that everyone waived by then has cleared waivers, so nobody can claim him any more. days is how long
    everyone was on waivers, and None if nobody knows if that was by 5 PM ET."""
    about = {"player_id": player, "team": team, "season": season, "what": "dead money"}
    claims = [about | {"amount": story} | more] if story is not None else []
    rows = [about | {"amount": caps}] if caps is not None else []
    evidence = {
        "log": {"link": LOG, "lines": list(log)},
        "stories": [{"link": NEWS, "claims": claims}] if claims else [],
        "pages": [{"source": "Capsheets", "link": CAPS, "rows": rows}] if rows else [],
    }
    if cleared:
        ended = [
            {"player_id": one["player_id"], "team": one["team"], "season": season}
            | {"what": "cleared waivers", "says": one["day"]}
            for one in log
            if one["kind"] == "waive"
        ]
        evidence["stories"] += [{"link": FREE, "claims": ended}]
    if days is not None:
        evidence["waivers_end"] = [
            {"team": one["team"], "player_id": one["player_id"], "waived": one["day"], "link": LOG}
            | {"ends": (date.fromisoformat(one["day"]) + timedelta(days=days)).isoformat()}
            for one in log
            if one["kind"] == "waive"
        ]
    if years is not None:
        evidence["experience"] = {player: years}
    return day, evidence


def rows(files, player=SALTMARSH):
    """The player's salary rows, without the source, and without just_changed when that's empty."""
    return [
        text.rsplit(",", 1)[0].removesuffix(",")
        for text in files["salaries.csv"].splitlines()
        if text.split(",")[2] == player
    ]


WAIVED = line("Waive 7", "2026-12-28")  # October 20 to December 28 is 70 days, and 2 on waivers
OWED = 1_458_254  # 72 / 174 of $3,524,115
ODD = 1_500_000  # a number that no rule gives


def test_a_waived_player_gets_dead_money_a_record_and_a_report(start):
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{OWED},0,0,,yes,"]
    assert "\n9073," not in result.files["trade_facts.csv"]
    assert json.loads(result.files["league.json"])["as_of"] == "2026-12-28"
    (move,) = json.loads(result.records["2026-12-28"])["moves"]
    assert (move["log"], move["official"]) == (["Waive 7"], [LOG])
    assert move["facts"][0]["sources"] == [NEWS, CAPS, FREE] and move["facts"][0]["checked"] == "2026-12-29"
    (changed,) = result.report["changed"]
    assert changed["what"] == "The Herons waived Montague Saltmarsh"
    assert changed["pay"] == [
        {
            "season": "2026-27",
            "was": 2_449_421,
            "now": OWED,
            "state": "confirmed",
            "source": "news story",
            "at_least": False,
            "notes": [],
        }
    ]
    assert result.report["needs_owner"] == result.report["failed"] == []


def test_a_waived_player_can_be_signed_once_he_clears(start):
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    assert f"\n9073,9,,2026-12-28,2026-12-30,2449421,yes,none,{LOG} {FREE}\n" in result.files["free_agents.csv"]
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, years=None), start, {})
    assert f"\n9073,,,2026-12-28,2026-12-30,2449421,yes,none,{LOG} {FREE}\n" in result.files["free_agents.csv"]


def test_the_years_in_our_data_count_when_no_source_has_them(start):
    """They set his dead money too. Without them the least he can count would be all we know."""
    row = "9073,yes,0,0,no,none,,none,no,none,none,,,,"
    start = edited(start, row, f"{row}9", "trade_facts.csv")
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED, years=None), start, {})
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{OWED},0,0,,yes,"]
    assert "\n9073,9,," in result.files["free_agents.csv"]


def test_what_he_was_paid_is_kept_for_a_team_that_claims_him(start):
    """Someone could still claim him, so the contract he had stays in the data next to the dead money."""
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    kept = [line for line in result.files["on_waivers.csv"].splitlines() if ",9073," in line]
    (was,) = [line for line in start["salaries.csv"].splitlines() if ",9073," in line]
    assert kept == [was.rsplit(",", 1)[0] + f",yes,0,,{LOG}"]


def test_pay_that_was_still_being_checked_stays_so_for_a_team_that_claims_him(start):
    was = "PNH,2026-27,9073,active,2449421,0,0,,no,"
    start = edited(start, was + ",", was + "Capsheets,")
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    assert result.report["failed"] == []
    assert f"PNH,2026-27,9073,active,2449421,0,0,,no,Capsheets,,yes,0,,{LOG}" in result.files["on_waivers.csv"]


@pytest.mark.parametrize(("story", "mark"), [(OWED, ""), (None, ",Capsheets,new deal")])
def test_a_new_deal_nobody_confirmed_keeps_its_mark_when_he_is_waived(start, story, mark):
    was = "PNH,2026-27,9073,active,2449421,0,0,,no,"
    start = edited(start, was + ",,", was + "Capsheets,new deal,")
    result = run(*saved("2026-12-29", WAIVED, story=story, caps=OWED if story else ODD), start, {})
    (row,) = rows(result.files)
    assert row.startswith("PNH,2026-27,9073,waived,") and row.endswith(mark or "yes,")
    assert ",no,Capsheets,new deal,yes,0," in result.files["on_waivers.csv"]


def test_a_waiver_right_after_a_trade_keeps_who_traded_him_away(start):
    """The Foxes traded Greywater to the Herons in February. His deal ends this season (rule L13)."""
    waived = line("Waive 8", "2026-12-28", player="9064")
    result = run(*saved("2026-12-29", waived, player="9064"), start, {})
    assert f"9064,LKF,PNH,2026-02-03,2026-12-28,2026-27,{LOG} made up" in result.files["last_trades.csv"]


def test_the_same_day_twice_changes_nothing_the_second_time(start):
    day = saved("2026-12-29", WAIVED, story=OWED)
    first = run(*day, start, {})
    second = run(*day, start, first.records)
    assert (second.records, second.files) == (first.records, first.files)
    assert not any(second.report[part] for part in second.report if part != "day")


@pytest.mark.parametrize(
    ("claims", "pay", "state", "source"),
    [
        ({"story": OWED}, OWED, "confirmed", ""),  # the rules allow only that amount
        ({"caps": OWED}, OWED, "confirmed", ""),
        ({"caps": 1_500_000}, 1_500_000, "being checked", "Capsheets"),
        ({"story": 1_500_000, "caps": OWED}, 1_500_000, "being checked", "news story"),
        ({}, OWED, "being checked", "our estimate"),
        ({"years": None}, 1_013_554, "being checked", "minimum"),  # 72 / 174 of $2,449,421, the least it can be
    ],
)
def test_the_number_that_shows_when_it_is_not_confirmed(start, claims, pay, state, source):
    result = run(*saved("2026-12-29", WAIVED, **claims), start, {})
    assert rows(result.files) == [f"PNH,2026-27,9073,waived,{pay},0,0,,yes,{source}"]
    fact = result.report["changed"][0]["pay"][0]
    assert (fact["now"], fact["state"], fact["at_least"]) == (pay, state, source == "minimum")


def test_one_source_and_a_rule_name_the_rule(start):
    result = run(*saved("2026-12-29", WAIVED, story=OWED), start, {})
    assert json.loads(result.records["2026-12-28"])["moves"][0]["facts"][0]["rule"] == "S17"


@pytest.mark.parametrize(
    ("signed", "waived", "charge", "owed"),
    [
        # Worked out from the CBA by someone who hadn't seen this code. A rest-of-season deal from November 11 is
        # 152 of 174 days, so his team is charged $2,139,724.
        ("2026-11-11", "2026-12-07", 2_139_724, 646_088),
        ("2026-11-11", "2027-01-07", 2_139_724, 1_336_734),  # clears waivers on January 9
        ("2026-11-11", "2027-01-08", 2_139_724, 2_139_724),  # clears on January 10, so all of it counts
        ("2026-09-08", "2027-01-07", 2_449_421, 1_826_870),  # signed before opening night: 82 days
        ("2026-09-08", "2027-01-08", 2_449_421, 2_449_421),
    ],
)
def test_the_days_that_count(start, signed, waived, charge, owed):
    start = edited(on_december_1(start), "9073,active,2449421", f"9073,active,{charge}")
    log = [line("Signing 5", signed, "signing"), line("Waive 7", waived)]
    result = run(*saved(waived, *log, years=10), start, {"2026-12-01": record_of(log[0])})
    assert paid(result) == [("2026-27", owed)]


def on_december_1(files):
    """The same league earlier in the season. One of its hard caps hadn't happened yet."""
    files = edited(files, '"as_of": "2026-12-26"', '"as_of": "2026-12-01"', "league.json")
    return edited(files, "in a trade,2026-12-15", "in a trade,2026-11-15", "hard_caps.csv")


def record_of(*lines):
    """A record written by hand for moves the job doesn't do itself yet."""
    move = {"what": "A move", "official": [LOG], "facts": []}
    return json.dumps({"moves": [move | {"log": [one["id"]]} for one in lines]})


def paid(result):
    return [(fact["season"], fact["now"]) for fact in result.report["changed"][0]["pay"]]


def test_an_extension_does_not_start_the_days_again(start):
    text = "Pinewood Herons re-signed him to a Veteran Extension."
    signed = line("Signing 5", "2026-12-20", "signing", text=text)
    assert paid(run(*saved("2026-12-29", signed, WAIVED), start, {})) == [("2026-27", OWED)]


GUARANTEED = ("PNH,2026-27,9073,active,2449421,0,0,,no", "PNH,2026-27,9073,active,2449421,0,0,,yes")
WINTER = "PNH,2026-27,9070,active,3612737,0,0,,yes"  # not a minimum deal. 72 / 174 of it is $1,494,926
HIM = line("Waive 7", "2026-12-28", player=WINTERBOURNE)


@pytest.mark.parametrize(
    ("terms", "claims", "pay", "state"),
    [
        ("yes", {}, 3_612_737, "being checked"),  # all of it, unless he gave some up
        ("yes", {"caps": 3_612_737}, 3_612_737, "being checked"),
        ("yes", {"caps": 2_000_000, "story": 2_000_000}, 2_000_000, "confirmed"),  # a buyout
        ("yes", {"caps": 1_000_000, "story": 1_000_000}, 1_000_000, "being checked"),  # less than he already earned
        ('"partly, $1,000,000"', {"caps": 1_494_926}, 1_494_926, "confirmed"),  # he has earned more than that
        ('"partly, $2,000,000, until 2027-01-10"', {}, 2_000_000, "being checked"),
        ("no", {"caps": 1_494_926}, 1_494_926, "confirmed"),
        ('"no, until 2026-12-15"', {}, 3_612_737, "being checked"),  # guaranteed since then
        ("not reported", {}, 3_612_737, "being checked"),
        ("partly", {"caps": 1_494_926}, 1_494_926, "being checked"),
    ],
)
def test_what_the_contract_guarantees(start, terms, claims, pay, state):
    start = edited(start, WINTER, WINTER.removesuffix("yes") + terms)
    fact = run(*saved("2026-12-29", HIM, player=WINTERBOURNE, **claims), start, {}).report["changed"][0]["pay"][0]
    assert (fact["now"], fact["state"]) == (pay, state)


def test_a_guaranteed_minimum_deal_never_costs_more_than_the_team_was_charged(start):
    result = run(*saved("2026-12-29", WAIVED), edited(start, *GUARANTEED), {})
    assert paid(result) == [("2026-27", 2_449_421)]


def test_unearned_bonuses_come_off_and_a_top_up_shrinks_with_the_pay(start):
    start = edited(start, WINTER, "PNH,2026-27,9070,active,3612737,500000,174000,,no")
    start = edited(start, "9070,no,0,", "9070,no,612737,", "trade_facts.csv")
    result = run(*saved("2026-12-29", HIM, player=WINTERBOURNE), start, {})
    # 72 / 174 of $3,000,000, and the same share of the $174,000 top-up
    assert rows(result.files, WINTERBOURNE) == ["PNH,2026-27,9070,waived,1241379,0,72000,,yes,our estimate"]


def test_what_his_bonuses_were_for_goes_too(start):
    start = edited(start, WINTER, "PNH,2026-27,9070,active,3612737,500000,0,,yes")
    row = "9070,2026-27,500000,no,yes,round 1,yes,His team makes the playoffs,made up\n"
    start = edited(start, "9002,2026-27,1500000", row + "9002,2026-27,1500000", "bonuses.csv")
    start = edited(
        start,
        "9002,2026-27,1500000",
        row.replace("2026", "2027").replace("-27", "-28") + "9002,2026-27,1500000",
        "bonuses.csv",
    )
    result = run(*saved("2026-12-29", HIM, player=WINTERBOURNE), start, {})
    assert result.report["failed"] == [] and "9070" not in result.files["bonuses.csv"]


def test_later_seasons_keep_only_what_is_guaranteed(start):
    later = "".join(
        f"PNH,{season},9070,active,{pay},,,{option},{sure},,,made up\n"
        for season, pay, option, sure in (
            ("2027-28", 3_700_000, "", "yes"),
            ("2028-29", 3_800_000, "team option", "no"),
            ("2029-30", 3_900_000, "", "no"),
        )
    )
    start = edited(start, WINTER, later + WINTER)
    result = run(*saved("2026-12-29", HIM, player=WINTERBOURNE), start, {})
    assert rows(result.files, WINTERBOURNE) == [
        "PNH,2027-28,9070,waived,3700000,,,,yes,our estimate",
        "PNH,2026-27,9070,waived,3612737,0,0,,yes,our estimate",
    ]
    gone = [fact for fact in result.report["changed"][0]["pay"] if fact["now"] == 0]
    assert [(fact["season"], fact["state"]) for fact in gone] == [("2028-29", "confirmed"), ("2029-30", "confirmed")]


def test_pay_spread_over_later_seasons_gets_a_row_for_each(start):
    day, evidence = saved("2026-12-29", HIM, player=WINTERBOURNE, caps=3_612_737)
    evidence["pages"][0]["rows"].append(evidence["pages"][0]["rows"][0] | {"season": "2027-28", "amount": 400_000})
    result = run(day, evidence, start, {})
    assert "PNH,2027-28,9070,waived,400000,,,,yes,Capsheets" in rows(result.files, WINTERBOURNE)


def test_a_two_way_player_leaves_no_dead_money(start):
    waived = line("Waive 8", "2026-12-28", player=TWO_WAY, team="HCG")
    result = run(*saved("2026-12-29", waived, player=TWO_WAY, team="HCG"), start, {})
    assert rows(result.files, TWO_WAY) == []
    assert result.report["changed"][0]["pay"] == []
    assert f"\n{TWO_WAY},9,,2026-12-28,2026-12-30,two-way,yes,none,{LOG} {FREE}\n" in result.files["free_agents.csv"]


def test_a_two_way_deal_of_two_seasons_goes_as_a_whole(start):
    start = edited(start, "HCG,2026-27,9017,", "HCG,2027-28,9017,two-way,,,,,,,,made up\nHCG,2026-27,9017,")
    waived = line("Waive 8", "2026-12-28", player=TWO_WAY, team="HCG")
    result = run(*saved("2026-12-29", waived, player=TWO_WAY, team="HCG"), start, {})
    assert (rows(result.files, TWO_WAY), result.report["failed"]) == ([], [])


def test_two_stories_on_one_site_are_not_two_sources(start):
    day, evidence = saved("2026-12-29", WAIVED, story=OWED)
    copy = evidence["stories"][0]["claims"][0] | {"credits": ["Capsheets"]}
    evidence["stories"].append({"link": NEWS + "-again", "claims": [copy]})
    fact = run(day, evidence, start, {}).report["changed"][0]["pay"][0]
    assert (fact["now"], fact["state"]) == (OWED, "confirmed")  # by the story and the rule
    guaranteed = run(day, evidence, edited(start, *GUARANTEED), {}).report["changed"][0]["pay"][0]
    assert guaranteed["state"] == "being checked"


def test_money_owed_to_a_player_whose_deal_nobody_had_reported_is_a_first_report(start):
    start = edited(start, "9073,active,2449421", "9073,active,")
    result = run(*saved("2026-12-29", WAIVED, caps=ODD), start, {})
    (row,) = rows(result.files)
    assert row.endswith(",yes,Capsheets,new deal")


def test_pay_nobody_knows_shows_the_minimum_for_the_days_so_far(start):
    start = edited(on_december_1(start), "9073,active,2449421", "9073,active,")
    log = [line("Signing 5", "2026-11-11", "signing"), line("Waive 7", "2026-12-07")]
    result = run(*saved("2026-12-07", *log, years=10), start, {"2026-12-01": record_of(log[0])})
    assert paid(result) == [("2026-27", 646_088)]  # 29 of 174 days, the same as when his pay is known
    assert result.report["changed"][0]["pay"][0]["at_least"]


def test_without_knowing_if_it_is_a_minimum_deal_no_rule_settles_it(start):
    start = edited(start, "9073,yes,0,", "9073,,0,", "trade_facts.csv")
    for amount in (1_013_554, OWED):  # what he is owed on an ordinary deal and on a minimum one
        fact = run(*saved("2026-12-29", WAIVED, caps=amount), start, {}).report["changed"][0]["pay"][0]
        assert (fact["now"], fact["state"], fact["notes"]) == (amount, "being checked", [])


def test_without_knowing_his_bonuses_no_rule_settles_it(start):
    start = edited(start, WINTER, WINTER.removesuffix("yes") + "no")
    start = edited(start, "9070,no,0,", "9070,no,,", "trade_facts.csv")
    day = saved("2026-12-29", HIM, player=WINTERBOURNE, caps=1_494_926)
    fact = run(*day, start, {}).report["changed"][0]["pay"][0]
    assert (fact["now"], fact["state"]) == (1_494_926, "being checked")


def test_a_signing_after_the_season_does_not_stop_the_run(start):
    log = [line("Signing 5", "2027-04-12", "signing"), line("Waive 7", "2027-04-20")]
    result = run(*saved("2027-04-20", *log), start, {})
    assert result.report["needs_owner"][0].startswith("Signing 5") and len(result.report["changed"]) == 1


def test_a_second_deal_with_the_same_team_goes_to_the_owner(start):
    start = edited(
        start, "PNH,2026-27,9073,active", "PNH,2026-27,9073,waived,500000,0,0,,yes,,,made up\nPNH,2026-27,9073,active"
    )
    result = run(*saved("2026-12-29", WAIVED, caps=500_000), start, {})
    assert "already have dead money for him" in result.report["needs_owner"][0] and result.files == start
    # Capsheets is right about the first deal, so it isn't ahead of the log
    assert result.report["ahead_of_the_log"] == []


def test_a_player_another_team_claimed_leaves_no_dead_money(start):
    claimed = line("AwardOnWaivers 9", "2026-12-29", "claim", team="HCG", text="Gulls claimed him.")
    result = run(*saved("2026-12-29", WAIVED, claimed), start, {})
    assert rows(result.files) == ["HCG,2026-27,9073,active,2449421,0,0,,no,"]


def test_a_record_made_before_he_clears_waivers_says_so(start):
    note = "He is on waivers until 2026-12-30. If a team claims him, his old team owes nothing"
    for day, says in (("2026-12-29", note), ("2026-12-31", None)):
        (move,) = json.loads(run(*saved(day, WAIVED), start, {}).records["2026-12-28"])["moves"]
        assert move.get("note") == says


def test_a_bonus_in_a_later_season_comes_off_too(start):
    start = edited(start, WINTER, "PNH,2027-28,9070,active,3700000,,,,yes,,,made up\n" + WINTER)
    row = "9070,2027-28,500000,yes,yes,round 1,yes,His team makes the playoffs,made up\n"
    start = edited(start, "9002,2026-27,1500000", row + "9002,2026-27,1500000", "bonuses.csv")
    result = run(*saved("2026-12-29", HIM, player=WINTERBOURNE), start, {})
    assert ("2027-28", 3_200_000) in paid(result)


def test_a_player_waived_on_a_salary_site_but_not_in_the_log_stays(start):
    result = run(*saved("2026-12-29", line("Waive 8", "2026-12-28", player=TWO_WAY, team="HCG"), caps=OWED), start, {})
    assert rows(result.files) == rows(start)
    assert result.report["ahead_of_the_log"] == ["Capsheets shows dead money for Montague Saltmarsh on the Herons"]


def test_a_page_that_still_shows_him_as_active_says_nothing_about_dead_money(start):
    day, evidence = saved("2026-12-29", WAIVED, caps=2_449_421)
    evidence["pages"][0]["rows"][0]["what"] = "salary"
    fact = run(day, evidence, start, {}).report["changed"][0]["pay"][0]
    assert (fact["now"], fact["source"]) == (OWED, "our estimate")


def test_dead_money_from_another_team_is_not_mixed_in(start):
    day, evidence = saved("2026-12-29", WAIVED, story=OWED, caps=3_333_333)
    evidence["pages"][0]["rows"][0]["team"] = "RDG"
    assert paid(run(day, evidence, start, {})) == [("2026-27", OWED)]


def test_a_move_it_cannot_do_yet_goes_to_the_owner(start):
    signed = line("Signing 9", "2026-12-28", "signing", player="9074", team="HCG", text="Gulls signed him.")
    nobody = line("Waive 8", "2026-12-28", player="1", team="HCG", text="Gulls waived a stranger.")
    elsewhere = line("Waive 9", "2026-12-28", team="HCG", text="Gulls waived Saltmarsh.")
    result = run(*saved("2026-12-29", signed, nobody, elsewhere), start, {})
    assert (result.files, result.records) == (start, {})
    assert result.report["needs_owner"] == [
        "Signing 9, 2026-12-28: Gulls signed him. The job doesn't handle this kind of deal yet",
        "Waive 8, 2026-12-28: Gulls waived a stranger. He isn't in players.csv",
        "Waive 9, 2026-12-28: Gulls waived Saltmarsh. He isn't on that team in our data",
    ]


def test_a_day_that_already_has_a_record_keeps_it(start):
    records = {"2026-12-28": record_of(line("Signing 1", "2026-12-28"))}
    result = run(*saved("2026-12-29", WAIVED, story=OWED), start, records)
    assert [move["log"] for move in json.loads(result.records["2026-12-28"])["moves"]] == [["Signing 1"], ["Waive 7"]]


def test_moves_before_the_starting_point_or_after_the_saved_day_are_left_alone(start):
    old, future = line("Waive 1", "2026-12-20"), line("Waive 9", "2026-12-30")
    result = run(*saved("2026-12-29", old, future), start, {})
    assert result.files == start and result.report["needs_owner"] == []


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"log": None}, "the NBA's log wasn't read"),
        ({"log": {"link": LOG, "lines": []}}, "the NBA's log is empty"),
        ({"log": {"link": LOG, "lines": [{"id": "Waive 7"}]}}, "log line 1 needs"),
        ({"log": {"link": LOG, "lines": [WAIVED | {"day": "yesterday"}]}}, "log line 1: day is 'yesterday'"),
        ({"log": {"link": LOG, "lines": [WAIVED | {"day": "20261228"}]}}, "log line 1: day is '20261228'"),
        ({"pages": [{"source": "Spotrac", "link": CAPS, "rows": []}]}, "source is 'Spotrac'"),
        ({"pages": [{"source": "Capsheets", "link": CAPS, "rows": [{"amount": 1}]}]}, "Capsheets row 1 needs"),
        ({"stories": [{"link": NEWS, "claims": [{"amount": "lots"}]}]}, "claim 1 needs"),
        ({"stories": "none"}, "stories has to be a list"),
        ({"experience": {SALTMARSH: "ten"}}, "experience has to be whole years"),
    ],
)
def test_evidence_that_was_not_read_properly_changes_nothing(start, change, says):
    day, evidence = saved("2026-12-29", WAIVED, story=OWED)
    result = run(day, evidence | change, start, {})
    assert (result.files, result.records) == (start, {})
    assert says in result.report["failed"][0] and result.report["changed"] == []


def test_a_change_that_breaks_the_data_is_not_saved(start):
    records = {"2026-12-28": record_of(line("Signing 1", "2026-12-28")), "2026-12-30": "{"}
    result = run(*saved("2026-12-31", WAIVED), start, records)
    assert result.records == records and result.files is None
    assert "2026-12-30.json: can't be read" in result.report["failed"][0]


def payroll(total, *amounts, team="PNH"):
    """A Capsheets page with a total. amounts are (player, amount)."""
    rows = [
        {"player_id": player, "team": team, "season": "2026-27", "what": "salary", "amount": amount}
        for player, amount in amounts
    ]
    return {"source": "Capsheets", "link": CAPS, "team": team, "total": total, "rows": rows}


def herons(files):
    """Every Heron who counts this season, with his amount."""
    rows = [text.split(",") for text in files["salaries.csv"].splitlines()]
    return [(row[2], int(row[4])) for row in rows if row[:2] == ["PNH", "2026-27"] and row[3] != "two-way"]


def with_page(page):
    day, evidence = saved("2026-12-29", line("Signing 5", "2026-09-08", "signing"))
    return day, evidence | {"pages": [page]}


def test_a_payroll_that_matches_says_nothing(start):
    amounts = herons(start)
    total = sum(amount for _, amount in amounts)
    for off in (0, 3, -3):  # a site's rows can each round by a dollar
        assert run(*with_page(payroll(total + off, *amounts)), start, {}).report["payrolls"] == []


def test_a_payroll_that_differs_names_the_players(start):
    amounts = dict(herons(start))
    total = sum(amounts.values())
    gone = amounts.pop(SALTMARSH)
    amounts[WINTERBOURNE] += 400
    amounts["9001"] = 91_000
    page = payroll(total - gone + 91_400, *amounts.items())
    result = run(*with_page(page), start, {})
    (said,) = result.report["payrolls"]
    assert said.startswith("Capsheets has the Herons at $158,602,979, which is $2,358,021 less than ours: ")
    assert "it has Abner Applewhite at $91,000 and we don't have him there" in said
    assert "we have Montague Saltmarsh at $2,449,421 and couldn't find him on its page" in said
    assert "it has Emeric Winterbourne at $3,613,137 and we have $3,612,737" in said
    assert result.files["salaries.csv"] == start["salaries.csv"]  # a warning changes nothing


def test_a_payroll_is_compared_after_the_days_moves(start):
    amounts = dict(herons(start)) | {SALTMARSH: OWED}
    day, evidence = saved("2026-12-29", WAIVED, caps=OWED)
    evidence["pages"].append(payroll(sum(amounts.values()), *amounts.items()))
    assert run(day, evidence, start, {}).report["payrolls"] == []


def test_what_could_not_be_read_or_matched_reaches_the_report(start):
    trouble = {"not_read": ["Capsheets is down"], "unmatched": ["A name"]}
    day, evidence = saved("2026-12-29", WAIVED)
    report = run(day, evidence | trouble, start, {}).report
    assert (report["not_read"], report["unmatched"]) == (["Capsheets is down"], ["A name"])
    report = run(day, trouble | {"log": None}, start, {}).report
    assert report["not_read"] == ["Capsheets is down"] and report["failed"]


def test_a_waived_player_whose_trades_nobody_knows_is_something_to_check(start):
    (row,) = [one for one in start["trade_facts.csv"].splitlines() if one.startswith("9073,")]
    cells = row.split(",")
    column = start["trade_facts.csv"].splitlines()[0].split(",").index("traded_away_by")
    unknown = ",".join([*cells[:column], "", *cells[column + 1 :]])
    start = edited(start, row, unknown, "trade_facts.csv")
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    assert any("L13" in one for one in result.report["to_check"])


# How he was let go (rule L9)


def test_a_waiver_asks_whether_he_was_bought_out_or_stretched(start, tmp_path, ask):
    """The log doesn't say. He clears waivers two days later, and until someone answers his team can't tell."""
    result = run(*saved("2026-12-29", WAIVED, story=OWED, caps=OWED), start, {})
    assert f"PNH,{SALTMARSH},2026-12-30,,,2026-27,,{LOG}" in result.files["let_go.csv"]
    (asked,) = [one for one in result.report["to_check"] if "L9" in one]
    assert "Did the Herons buy Montague Saltmarsh out, or stretch what they owe him?" in asked
    for name, text in result.files.items():
        (tmp_path / name).write_text(text)
    (move,) = ask("sign", "Herons", SALTMARSH, "minimum", 1, "--on", "2026-12-31", "--data", tmp_path)["moves"]
    assert (move["verdict"], [d["rule"] for d in move["unclear"] if d["rule"] == "L9"]) == ("can't tell", ["L9"])


def answered(state, going_by, **more):
    """A person's answer to that question, as a move in a record."""
    fact = {"file": "let_go.csv", "change": {"team": "PNH", "player_id": SALTMARSH, "ended": "2026-12-30"}}
    fact |= {"from": {"bought_out": "", "stretched": ""}, "to": {"bought_out": "yes", "stretched": "no"}}
    if going_by:
        fact["from"]["going_by"], fact["to"]["going_by"] = "", going_by
    fact |= {"state": state, "sources": [NEWS, CAPS], "checked": "2026-12-30"} | more
    return {"what": "The Herons bought Montague Saltmarsh out", "official": [NEWS], "facts": [fact]}


def test_the_answer_can_be_added_later_and_stays(start):
    """The pay is still being checked, so the job looks at the waiver again the next day, and leaves the answer be."""
    first = run(*saved("2026-12-29", WAIVED, caps=1_500_000), start, {})
    moves = json.loads(first.records["2026-12-28"])["moves"]
    records = {"2026-12-28": json.dumps({"moves": [*moves, answered("being checked", "A reporter")]})}
    day, evidence = saved("2026-12-30", WAIVED, story=OWED, caps=OWED)
    again = run(day, evidence | {"again": ["Waive 7"]}, start, records)
    assert again.report["failed"] == []
    assert f"PNH,{SALTMARSH},2026-12-30,no,yes,2026-27,A reporter," in again.files["let_go.csv"]
    assert f"PNH,2026-27,{SALTMARSH},waived,{OWED}" in again.files["salaries.csv"]


@pytest.mark.parametrize(("state", "going_by"), [("being checked", ""), ("confirmed", "A reporter")])
def test_an_answer_says_whose_word_it_is_only_while_it_is_being_checked(start, state, going_by):
    first = run(*saved("2026-12-29", WAIVED), start, {})
    moves = json.loads(first.records["2026-12-28"])["moves"]
    records = {"2026-12-28": json.dumps({"moves": [*moves, answered(state, going_by)]})}
    assert "going_by has to" in run(*saved("2026-12-29"), start, records).report["failed"][0]


def test_an_option_nobody_had_used_is_marked_as_one(start):
    later = "PNH,2027-28,9070,active,3700000,,,team option,no,,,made up\n"
    result = run(*saved("2026-12-29", HIM, player=WINTERBOURNE), edited(start, WINTER, later + WINTER), {})
    assert 'PNH,9070,2026-12-30,,,"2027-28, an unused option",,' in result.files["let_go.csv"]


def test_a_two_way_player_leaves_nothing_to_ask(start):
    result = run(*saved("2026-12-29", line("Waive 8", "2026-12-28", team="HCG", player=TWO_WAY)), start, {})
    assert result.files["let_go.csv"] == start["let_go.csv"]
    assert result.report["changed"] and not any("L9" in one for one in result.report["to_check"])
