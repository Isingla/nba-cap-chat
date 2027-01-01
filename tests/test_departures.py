"""What a player's contract guaranteed when a team let him go (departures.csv, rule L14): how it is read, and how the
daily update keeps it. What the answers do with it is in test_two_way_signing.py.

On the Herons, Winterbourne (9070) makes $3,612,737 this season, all of it guaranteed.
"""

import json
from dataclasses import replace

import pytest
from conftest import LEAGUE
from test_daily_claims import WINTERBOURNE, claimed, moved
from test_daily_signings import day_of, fine
from test_daily_trades import DAY, WHITLOCK, got, saved

from nba_cap.daily import run
from nba_cap.data import BadData
from nba_cap.departures import leaving
from nba_cap.league_days import OURS, in_writing
from nba_cap.records import build, league_of

NAME = "departures.csv"


@pytest.fixture
def start():
    return {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}


def edited(files, name, old, new):
    assert files[name].count(old) == 1, old
    return files | {name: files[name].replace(old, new)}


def waived(player=WINTERBOURNE, today="2026-12-29"):
    return day_of(moved("waive", "PNH", "2026-12-28", player, "Waive 11"), today=today)


def without(files):
    return {name: text for name, text in files.items() if name not in (NAME, "format-departures.txt")}


def rows(result, player, name):
    """A player's rows without the source."""
    found = [line for line in result.files[name].splitlines() if f",{player}," in line]
    return [line.rpartition(",")[0] for line in found]


def state(result, day="2026-12-28"):
    (move,) = json.loads(result.records[day])["moves"]
    return [(f["state"], f.get("rule")) for f in move["facts"] if f["file"] == NAME]


# The daily update


def test_a_waiver_is_written_down_with_what_the_contract_guaranteed(start):
    result = fine(run(*waived(WINTERBOURNE), start, {}))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,,no,3612737,,,"]
    assert state(result) == [("confirmed", "L14")]
    assert "guaranteed when" not in str(result.report["to_check"])


def test_a_guarantee_nobody_printed_is_asked_about(start):
    start = edited(
        start, "salaries.csv", "PNH,2026-27,9070,active,3612737,0,0,,yes,", "PNH,2026-27,9070,active,3612737,0,0,,,"
    )
    result = fine(run(*waived(WINTERBOURNE), start, {}))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,,no,,0,3612737,"]
    assert "How much Emeric Winterbourne's contract guaranteed when the Herons waived him" in str(
        result.report["to_check"]
    )


def test_a_guarantee_that_rests_on_unconfirmed_pay_says_whose_it_is(start):
    start = edited(
        start,
        "salaries.csv",
        "PNH,2026-27,9070,active,3612737,0,0,,yes,",
        "PNH,2026-27,9070,active,3612737,0,0,,yes,ESPN",
    )
    result = fine(run(*waived(WINTERBOURNE), start, {}))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,,no,3612737,0,,ESPN"]
    assert state(result) == [("being checked", "L14")]


def test_a_claim_keeps_the_row_and_says_who_claimed_him(start):
    """The same whether the job sees the waiver first or both at once."""
    _, evidence = claimed(WINTERBOURNE)
    first = run("2026-12-28", evidence, start, {})
    for records in ({}, first.records):
        result = fine(run("2026-12-31", evidence, start, records))
        assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,HCG,no,3612737,,,"]
        assert rows(result, WINTERBOURNE, "let_go.csv") == []


def test_a_claim_of_someone_the_data_has_no_row_for_adds_it(start):
    _, evidence = claimed(WINTERBOURNE)
    first = run("2026-12-28", evidence, start, {})
    record = json.loads(first.records["2026-12-28"])
    record["moves"][0]["facts"] = [f for f in record["moves"][0]["facts"] if f["file"] != NAME]
    records = {"2026-12-28": json.dumps(record)}
    result = fine(run("2026-12-31", evidence, start, records))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,HCG,no,3612737,,,"]

    row = {"team": "PNH", "player_id": WINTERBOURNE, "day": "2026-12-28", "how": "waived", "claimed_by": ""}
    row |= {"two_way": "no", "guaranteed": "3612737", "at_least": "", "at_most": "", "going_by": ""}
    fact = {"file": NAME, "add": row, "state": "confirmed", "sources": ["https://news.example/w"]}
    fact |= {"checked": "2026-12-29", "rule": "L14"}
    by_hand = {"what": "The row was missing", "official": ["https://news.example/w"], "facts": [fact]}
    result = fine(run("2026-12-31", evidence, start, records | {"2026-12-29": json.dumps({"moves": [by_hand]})}))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,HCG,no,3612737,,,"]


def test_a_two_way_player_has_no_figure(start):
    _, evidence = day_of(moved("waive", "RDG", "2026-12-28", "9062", "Waive 11"), today="2026-12-29")
    result = fine(run("2026-12-29", evidence, start, {}))
    assert rows(result, "9062", NAME) == ["RDG,9062,2026-12-28,waived,,yes,,,,"]


def test_each_player_in_a_trade_is_written_down(start):
    result = run(*saved(got(WHITLOCK, "RDG", "HCM"), got("9023", "HCM", "RDG")), start, {})
    (row,) = rows(result, WHITLOCK, NAME)
    assert row.startswith(f"RDG,{WHITLOCK},{DAY},traded,,no,")
    assert len(rows(result, "9023", NAME)) == 1


def test_what_a_person_looked_up_stays_when_the_move_is_looked_at_again(start):
    """In the job's own record here. Nothing he is owed is settled yet, so the job looks again."""
    start = edited(
        start, "salaries.csv", "PNH,2026-27,9070,active,3612737,0,0,,yes,", "PNH,2026-27,9070,active,3612737,0,0,,,"
    )
    first = run(*waived(WINTERBOURNE), start, {})
    record = json.loads(first.records["2026-12-28"])
    (fact,) = [f for f in record["moves"][0]["facts"] if f["file"] == NAME]
    fact["add"] |= {"guaranteed": 1_000_000, "at_least": "", "at_most": ""}
    day, evidence = waived(WINTERBOURNE, today="2027-01-03")
    result = fine(run(day, evidence | {"again": ["Waive 11"]}, start, {"2026-12-28": json.dumps(record)}))
    assert result.report["looked_again"]
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,,no,1000000,,,"]


def test_a_claim_still_goes_in_after_a_person_filled_it_in(start):
    _, evidence = claimed(WINTERBOURNE)
    first = run("2026-12-28", evidence, start, {})
    row = {"team": "PNH", "player_id": WINTERBOURNE, "day": "2026-12-28", "how": "waived"}
    answer = {"file": NAME, "change": row, "from": {"guaranteed": "3612737"}, "to": {"guaranteed": "3000000"}}
    answer |= {"state": "confirmed", "sources": ["https://news.example/w"], "checked": "2026-12-29", "rule": "L14"}
    move = {"what": "What he was guaranteed", "official": ["https://news.example/w"], "facts": [answer]}
    records = first.records | {"2026-12-29": json.dumps({"moves": [move]})}
    result = fine(run("2026-12-31", evidence, start, records))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,HCG,no,3000000,,,"]


def test_a_claim_finds_the_row_of_a_waiver_the_log_dates_a_day_later(start):
    """An announced waiver goes in under its own day, and the log's line for it can have the next one."""
    _, evidence = claimed(WINTERBOURNE)
    waiver, claim = evidence["log"]["lines"]
    other = moved("waive", "LKF", "2026-12-28", "9036", "Waive 3")
    announced = waiver | {"id": "Announced waive 2026-12-28 PNH 9070", "link": "https://www.nba.com/herons/news/w"}
    only_announced = evidence | {"log": evidence["log"] | {"lines": [other]}, "announced": [announced]}
    first = fine(run("2026-12-29", only_announced, start, {}))
    lines = [other, waiver | {"day": "2026-12-29"}, claim | {"day": "2026-12-31"}]
    later = evidence | {"log": evidence["log"] | {"lines": lines}, "announced": [announced]}
    result = fine(run("2026-12-31", later, start, first.records))
    assert rows(result, WINTERBOURNE, NAME) == ["PNH,9070,2026-12-28,waived,HCG,no,3612737,,,"]


@pytest.mark.parametrize(("says", "guaranteed"), [("yes", "3612737"), ("no", "0")])
def test_what_january_10_guarantees_is_not_in_the_contract(start, says, guaranteed):
    """The job itself turns "no" into "yes" that day, so it knows what the contract said before."""
    old = "PNH,2026-27,9070,active,3612737,0,0,,"
    start = edited(start, "salaries.csv", f"{old}yes,", f"{old}{says},")
    other = moved("waive", "LKF", "2027-01-09", "9036", "Waive 3")
    _, before = day_of(other, today="2027-01-11")
    first = run("2027-01-11", before, start, {})
    assert ",active,3612737,0,0,,yes," in first.files["salaries.csv"]
    _, evidence = day_of(other, moved("waive", "PNH", "2027-01-12", "9070", "Waive 11"), today="2027-01-13")
    result = run("2027-01-13", evidence, start, first.records)
    assert rows(result, WINTERBOURNE, NAME) == [f"PNH,9070,2027-01-12,waived,,no,{guaranteed},,,"]


def test_a_deal_signed_once_all_pay_counts_does_not_say_what_it_guarantees(start):
    """The job writes "yes" for this season on such a deal, because of the day and not because of the contract."""
    add = {"team": "PNH", "season": "2026-27", "player_id": WINTERBOURNE, "status": "active", "guaranteed": "yes"}
    league, records = league_of(start), {}
    (row,) = league.contract_rows(WINTERBOURNE)
    for day, expected in (("2027-01-07", "yes"), ("2027-01-16", "not reported")):
        records[day] = json.dumps({"moves": [{"facts": [{"file": "salaries.csv", "add": add}]}]})
        assert in_writing(start, records, league, [row])[1][0].guaranteed == expected


@pytest.mark.parametrize(
    ("note", "rule", "expected"), [(OURS, "", "no"), ("", "S17", "not reported"), ("", "S10", "yes")]
)
def test_only_what_the_league_guaranteed_is_taken_back(start, note, rule, expected):
    """A person can also find out in January that the contract itself said yes."""
    row = {"team": "PNH", "season": "2026-27", "player_id": WINTERBOURNE, "status": "active"}
    fact = {"file": "salaries.csv", "change": row, "from": {"guaranteed": "no"}, "to": {"guaranteed": "yes"}}
    records = {"2027-01-12": json.dumps({"moves": [{"note": note, "facts": [fact | {"rule": rule}]}]})}
    league = league_of(start)
    (now,) = in_writing(start, records, league, league.contract_rows(WINTERBOURNE))[1]
    assert now.guaranteed == expected


def test_what_a_person_finds_out_after_january_10_counts(start):
    row = {"team": "PNH", "season": "2026-27", "player_id": WINTERBOURNE, "status": "active"}
    partly = "partly, $1,000,000"

    def moves(old, new, note=""):
        fact = {"file": "salaries.csv", "change": row, "from": {"guaranteed": old}, "to": {"guaranteed": new}}
        return json.dumps({"moves": [{"note": note, "facts": [fact]}]})

    records = {"2027-01-10": moves("no", "yes", OURS), "2027-01-11": moves("yes", partly)}
    league = league_of(
        edited(
            start,
            "salaries.csv",
            f"{WINTERBOURNE},active,3612737,0,0,,yes,",
            f'{WINTERBOURNE},active,3612737,0,0,,"{partly}",',
        )
    )
    (now,) = in_writing(start, records, league, league.contract_rows(WINTERBOURNE))[1]
    assert now.guaranteed == partly


def test_a_second_waiver_in_a_week_has_its_own_row(start):
    """The row of the first one is close by, but the job sees the second one and the claim together."""
    evidence = claimed(WINTERBOURNE)[1]
    start = start | {NAME: start[NAME] + f"PNH,{WINTERBOURNE},2026-12-26,waived,,no,0,,,,made up\n"}
    result = fine(run("2026-12-31", evidence, start, {}))
    assert [row.partition(",2026-12-")[2] for row in rows(result, WINTERBOURNE, NAME)] == [
        "26,waived,,no,0,,,",
        "28,waived,HCG,no,3612737,,,",
    ]


def test_bonuses_he_could_earn_are_not_guaranteed(start):
    league = league_of(start)
    row = replace(league.contract_rows(WINTERBOURNE)[0], guaranteed="yes", checking="")
    facts = league.trade_facts | {WINTERBOURNE: replace(league.trade_facts[WINTERBOURNE], likely_bonus=12_737)}
    league = replace(league, trade_facts=facts, bonuses=())
    assert leaving(league, [row], "waived").guaranteed == 3_600_000


def test_data_without_the_file_still_gets_the_move_and_a_person_is_told(start):
    for evidence in (waived(WINTERBOURNE), claimed(WINTERBOURNE)):
        result = fine(run(*evidence, without(start), {}))
        assert NAME not in result.files
        assert any(NAME in one and "3612737" in one for one in result.report["to_check"])


# Reading the file


@pytest.mark.parametrize(
    ("row", "why"),
    [
        ("HCG,9102,2026-10-30,cut,,no,0,,,,x", "how"),
        ("HCG,9102,2026-10-30,waived,,no,5,1,9,,x", "when guaranteed is confirmed"),
        ("HCG,9102,2026-10-30,waived,,no,5,7,9,ESPN,x", "from at_least to at_most"),
        ("HCG,9102,2026-10-30,waived,,no,,9,7,,x", "from at_least to at_most"),
        ("HCG,9102,2026-10-30,waived,,no,,,,ESPN,x", "there is no amount"),
        ("HCG,9102,2026-10-30,traded,RDG,no,0,,,,x", "claimed_by is for a player who was waived"),
        ("HCG,9102,2026-10-30,waived,HCG,no,0,,,,x", "the team that waived him"),
        ("HCG,9102,2026-10-30,waived,ZZZ,no,0,,,,x", "teams.csv"),
        ("HCG,9999,2026-10-30,waived,,no,0,,,,x", "players.csv"),
        ("HCG,9102,2026-10-30,waived,,,0,,,,x", "two_way"),
        ("HCG,9102,2026-10-30,waived,,no,0,,,,", "source"),
        ("RDG,9061,2026-08-30,waived,,no,0,,,,x", "already on line 2"),
    ],
)
def test_a_row_that_cannot_be_right_is_refused(start, row, why):
    with pytest.raises(BadData) as error:
        league_of(start | {NAME: f"{start[NAME]}{row}\n"})
    assert any(NAME in one and why in one for one in error.value.problems), error.value.problems


@pytest.mark.parametrize(("by", "state"), [("", "being checked"), ("ESPN", "confirmed")])
def test_a_record_says_whose_word_it_is_only_while_it_is_checked(start, by, state):
    cells = f"HCG,9102,2026-12-27,waived,,no,5,,,{by}".split(",")
    row = dict(zip(start[NAME].splitlines()[0].split(",")[:-1], cells, strict=True))
    fact = {"file": NAME, "add": row, "state": state, "checked": "2026-12-28"}
    fact["sources"] = ["https://a.example/x", "https://b.example/x"]
    move = {"what": "x", "official": ["https://a.example/x"], "facts": [fact]}
    with pytest.raises(BadData, match="going_by"):
        build(start, {"2026-12-27": json.dumps({"moves": [move]})})
