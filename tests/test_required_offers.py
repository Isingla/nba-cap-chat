"""Who signed the one-season offer a team had to make him as a second-round pick (required_offers.csv, rule L14): what
the answers do with it, how the file is read, and how the daily update keeps it (#184).

CBA X 4(d): once he signs it and that team waives him, only that team can give him a two-way deal this season.
Applegate (9102) is the newcomer here, waived on October 30. Winterbourne (9070) has a deal for one season with the
Herons.
"""

import json

import pytest
from conftest import LEAGUE
from test_daily import OWED, SALTMARSH, WAIVED, saved
from test_daily_claims import WINTERBOURNE, claimed, moved
from test_daily_signings import day_of, facts, fine
from test_two_way_signing import broken, free_agent, gone, told

from nba_cap.daily import run
from nba_cap.daily_again import _keep_required_offer
from nba_cap.data import BadData
from nba_cap.records import build, league_of

NAME, MARK = "required_offers.csv", "format-required-offers.txt"
NEWCOMER = free_agent("0", "2026-10-30", "2026-11-01", "1357763")
LINK = "https://news.example/offer"


def signed(team, by="", source=LINK):
    return (NAME, "9015,none,,made up\n", f"9015,none,,made up\n9102,{team},{by},{source}\n")


def waived_by(team, **more):
    return gone(guaranteed=0, team=team, **more)


def asked(sign, team, *edits, seasons=1):
    return sign(team, "Applegate", "two-way", seasons, edits=[NEWCOMER, *edits])


# The answers


def test_only_the_team_that_made_the_offer_can_give_him_a_two_way_deal(sign, words, league):
    assert asked(sign, "Foxes", signed("LKF"), waived_by("LKF"))["verdict"] == "legal"
    move = sign("Gulls", "Applegate", "two-way", 1)
    assert (move["verdict"], broken(move)) == ("not legal", [("L14", "required offer", "broken")])
    assert move["first_day"] is None  # not this season
    said = words("sign", "Gulls", "Applegate", "two-way", 1, "--data", league.folder)
    assert "signed the one-season offer the Foxes had to make him, and they waived him" in said
    assert "Only they can give him a two-way deal until July 1, 2027 (rule L14)" in said


def test_it_says_nothing_about_a_regular_deal(sign):
    edits = [NEWCOMER, signed("LKF"), waived_by("LKF")]
    assert sign("Gulls", "Applegate", "minimum", 1, edits=edits)["verdict"] == "legal"


def test_someone_who_did_not_sign_one_can_go_anywhere(sign):
    move = asked(sign, "Gulls", signed("none"), waived_by("LKF"))
    assert (move["verdict"], move["rests_on"], move["unclear"]) == ("legal", [], [])


def test_not_known_is_likely_and_names_it(sign):
    move = asked(sign, "Gulls", waived_by("LKF"))
    assert move["verdict"] == "likely legal" and "second-round pick" in told(move, "rests_on")[0]


def test_an_empty_team_is_not_known_either(sign):
    assert asked(sign, "Gulls", signed(""), waived_by("LKF"))["verdict"] == "likely legal"


@pytest.mark.parametrize(
    ("offer", "team", "verdict"),
    [("none", "Gulls", "likely legal"), ("LKF", "Gulls", "likely not legal"), ("LKF", "Foxes", "legal")],
)
def test_one_source_makes_it_likely_and_is_named(sign, offer, team, verdict):
    move = asked(sign, team, signed(offer, "Hoops Rumors"), waived_by("LKF"))
    assert move["verdict"] == verdict
    assert [one["figure"]["source"] for one in move["rests_on"]] == ["Hoops Rumors"] * (team == "Gulls")


def test_another_team_waived_him_after_a_claim(sign):
    """The rule's words are about a player whom the team that made the offer waived. It did, but the CBA says nothing
    about a claim, so it isn't firm."""
    edits = [signed("LKF"), ("departures.csv", "RDG,9061,", "LKF,9102,2026-10-24,waived,HCM,no,0,,,,x\nRDG,9061,")]
    edits += [("departures.csv", "RDG,9061,", "HCM,9102,2026-10-30,waived,,no,0,,,,x\nRDG,9061,")]
    move = asked(sign, "Gulls", *edits)
    assert move["verdict"] == "likely not legal" and "claimed him when they waived him" in told(move, "rests_on")[0]
    assert sign("Foxes", "Applegate", "two-way", 1)["verdict"] == "legal"


def test_only_a_team_he_was_traded_to_waived_him(sign):
    """By its words the rule doesn't reach this. That's our reading, so it's likely."""
    traded = ("departures.csv", "RDG,9061,", "LKF,9102,2026-10-24,traded,,no,0,,,,x\nRDG,9061,")
    move = asked(sign, "Gulls", signed("LKF"), traded, waived_by("HCM"))
    assert move["verdict"] == "likely legal" and "the Foxes didn't. Corwin" in told(move, "rests_on")[0]


def test_nobody_says_who_waived_him(sign):
    move = asked(sign, "Gulls", signed("LKF"))
    assert move["verdict"] == "can't tell" and "if the Foxes waived" in str(told(move))


def test_it_is_over_the_next_season(sign):
    """Waived on June 20, in the season before."""
    edits = [free_agent("0", "2026-06-20", "2026-06-22", "1357763"), signed("LKF")]
    assert sign("Gulls", "Applegate", "two-way", 1, edits=edits)["verdict"] == "legal"


def test_a_made_up_waiver_in_a_scenario_counts(plan, league):
    league(NAME, "9015,none,,made up", "9015,HCG,,made up")
    league("salaries.csv", "9015,active,1357763,0,1091658,,yes,", "9015,active,1357763,0,1091658,,no,")
    for team, verdict in (("Herons", "not legal"), ("Gulls", "legal")):
        again = "sign", team, "9015", "two-way", "1", "--on", "2026-12-29", "--data", str(league.folder)
        assert plan(("waive", "Gulls", "9015"), again)["moves"][1]["verdict"] == verdict


# Reading the file


@pytest.fixture
def start():
    return {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}


@pytest.mark.parametrize(
    ("row", "why"),
    [
        ("9999,none,,x", "players.csv"),
        ("9102,ZZZ,,x", "teams.csv"),
        ("9102,none,,", "source"),
        ("9102,,ESPN,x", "team is empty"),
        ("9015,none,,x", "already on line 2"),
    ],
)
def test_a_row_that_cannot_be_right_is_refused(start, row, why):
    with pytest.raises(BadData) as error:
        league_of(start | {NAME: f"{start[NAME]}{row}\n"})
    assert any(NAME in one and why in one for one in error.value.problems), error.value.problems


@pytest.mark.parametrize(("by", "state"), [("", "being checked"), ("ESPN", "confirmed")])
def test_a_record_says_whose_word_it_is_only_while_it_is_checked(start, by, state):
    fact = {"file": NAME, "add": {"player_id": "9102", "team": "none", "going_by": by}, "state": state}
    fact |= {"checked": "2026-12-28", "sources": ["https://a.example/x", "https://b.example/x"]}
    move = {"what": "x", "official": ["https://a.example/x"], "facts": [fact]}
    with pytest.raises(BadData, match="going_by"):
        build(start, {"2026-12-27": json.dumps({"moves": [move]})})


# The daily update


def waived(player=WINTERBOURNE, today="2026-12-29"):
    return day_of(moved("waive", "PNH", "2026-12-28", player, "Waive 11"), today=today)


def new_here(files, years="0", player=WINTERBOURNE):
    """The same league, with his years in it."""
    lines = files["trade_facts.csv"].splitlines()
    at = lines[0].split(",").index("years")
    for i, line in enumerate(lines):
        if line.startswith(f"{player},"):
            cells = line.split(",")
            cells[at] = years
            lines[i] = ",".join(cells)
    return files | {"trade_facts.csv": "\n".join(lines) + "\n"}


def rows(result, player=WINTERBOURNE):
    return [line for line in result.files[NAME].splitlines() if line.startswith(f"{player},")]


def asks(result):
    return [one for one in result.report["to_check"] if NAME in one]


def longer(files, checking="", player=WINTERBOURNE):
    """With a second season on his deal."""
    row = f"PNH,2027-28,{player},active,3800000,,,,no,{checking},,made up\n"
    return files | {"salaries.csv": files["salaries.csv"] + row}


def test_a_person_is_asked_about_a_newcomer_on_a_deal_for_one_season(start):
    for evidence in (waived(), claimed(WINTERBOURNE)):
        result = fine(run(*evidence, new_here(start), {}))
        assert rows(result) == [] and len(asks(result)) == 1
        assert "If Emeric Winterbourne is a second-round pick who signed" in asks(result)[0]


def test_what_the_data_already_says_stays(start):
    start = new_here(start) | {NAME: f"{start[NAME]}{WINTERBOURNE},PNH,,made up\n"}
    for evidence in (waived(), claimed(WINTERBOURNE)):
        result = fine(run(*evidence, start, {}))
        assert rows(result) == [f"{WINTERBOURNE},PNH,,made up"] and asks(result) == []


def test_someone_who_has_been_in_the_league_cannot_have_signed_one(start):
    result = fine(run(*waived(), new_here(start, "3"), {}))
    assert rows(result) == [] and asks(result) == []


@pytest.mark.parametrize(("checking", "state"), [("", "confirmed"), ("ESPN", "being checked")])
def test_a_longer_deal_was_not_that_offer(start, checking, state):
    """The offer has a term of one season (CBA I 1(ddd))."""
    for evidence in (waived(), claimed(WINTERBOURNE)):
        result = fine(run(*evidence, longer(new_here(start), checking), {}))
        assert [row.split(",")[1:3] for row in rows(result)] == [["none", checking]] and asks(result) == []
        assert [fact["state"] for fact in facts(result, max(result.records)) if fact["file"] == NAME] == [state]


def test_a_two_way_deal_was_not_that_offer_unless_he_was_waived_before(start):
    """The offer has to pay at least the minimum, and a two-way deal pays half."""
    two_way = "9062"  # on the Goats
    start = new_here(start, player=two_way)
    evidence = day_of(moved("waive", "RDG", "2026-12-28", two_way, "Waive 11"))
    result = fine(run(*evidence, start, {}))
    assert [row.split(",")[1] for row in rows(result, two_way)] == ["none"] and asks(result) == []
    before = start["departures.csv"] + f"LKF,{two_way},2026-10-15,waived,,no,0,,,,made up\n"
    result = fine(run(*evidence, start | {"departures.csv": before}, {}))
    assert rows(result, two_way) == [] and len(asks(result)) == 1


def test_the_answer_of_a_person_stays_when_the_job_looks_again(start):
    """The waiver is looked at again until he has cleared. The answer is in a move of its own, and once the
    job knows he is new it could work one out too."""
    start, pay = longer(start, player=SALTMARSH), {"story": OWED, "caps": OWED, "cleared": False}
    first = run(*saved("2026-12-29", WAIVED, years=None, **pay), start, {})
    assert len(asks(first)) == 1
    fact = {"file": NAME, "add": {"player_id": SALTMARSH, "team": "PNH", "going_by": ""}, "state": "confirmed"}
    fact |= {"sources": [LINK, "https://log.example/x"], "checked": "2026-12-30"}
    move = {"what": "He signed his required offer", "official": [LINK], "facts": [fact]}
    records = first.records | {"2026-12-29": json.dumps({"moves": [move]})}
    day, evidence = saved("2027-01-01", WAIVED, years=0, **pay)
    again = fine(run(day, evidence | {"again": ["Waive 7"]}, start, records))
    assert [line.split(",")[1] for line in rows(again, SALTMARSH)] == ["PNH"]
    assert again.report["looked_again"][0]["settled"]


def test_a_row_nobody_could_fill_in_stays(start):
    """An empty team is allowed, and the job doesn't add a second row for him."""
    start = longer(new_here(start)) | {NAME: f"{start[NAME]}{WINTERBOURNE},,,made up\n"}
    for evidence in (waived(), claimed(WINTERBOURNE)):
        result = fine(run(*evidence, start, {}))
        assert rows(result) == [f"{WINTERBOURNE},,,made up"] and asks(result) == []


def test_a_deal_that_was_turned_into_a_two_way_deal_can_have_been_the_offer(start):
    line = moved("conversion", "RDG", "2026-10-15", "9062", "ContractConverted 3")
    line["text"] = "RDG converted the contract of him to a Two-Way Contract."
    day, evidence = day_of(line, moved("waive", "RDG", "2026-12-28", "9062", "Waive 11"))
    result = fine(run(day, evidence, new_here(start, player="9062"), {}))
    assert rows(result, "9062") == [] and len(asks(result)) == 1


def test_a_claim_still_goes_in_after_a_person_confirmed_the_row(start):
    start = longer(new_here(start), "ESPN")
    first = fine(run(*waived(), start, {}))
    fact = {
        "file": NAME,
        "change": {"player_id": WINTERBOURNE},
        "from": {"going_by": "ESPN"},
        "to": {"going_by": ""},
        "state": "confirmed",
    }
    fact |= {"sources": [LINK, "https://log.example/x"], "checked": "2026-12-29"}
    move = {"what": "He has a second season", "official": [LINK], "facts": [fact]}
    records = first.records | {"2026-12-29": json.dumps({"moves": [move]})}
    result = fine(run(*claimed(WINTERBOURNE, day="2026-12-30"), start, records))
    assert f"HCG,2026-27,{WINTERBOURNE},active" in result.files["salaries.csv"] and len(rows(result)) == 1


@pytest.mark.parametrize(("before", "now", "kept"), [("ESPN", "", ""), ("", "ESPN", ""), ("ESPN", "BBRef", "ESPN")])
def test_only_a_confirmed_row_takes_the_place_of_an_unsure_one(before, now, kept):
    def move(by):
        add = {"player_id": "9070", "team": "none", "going_by": by}
        return {"facts": [{"file": NAME, "add": add, "state": "being checked" if by else "confirmed"}]}

    new = move(now)
    _keep_required_offer(move(before), new, {})
    assert [fact["add"]["going_by"] for fact in new["facts"]] == [kept]


def test_a_row_that_a_person_changed_since_stays():
    """Else that change would have no row to fit, and the waiver could never be settled."""
    add = {"player_id": "9070", "team": "none", "going_by": "ESPN"}
    old = {"facts": [{"file": NAME, "add": add, "state": "being checked"}]}
    new = {"facts": [{"file": NAME, "add": add | {"going_by": ""}, "state": "confirmed"}]}
    answer = {"file": NAME, "change": {"player_id": "9070"}, "from": {"going_by": "ESPN"}, "to": {"going_by": ""}}
    _keep_required_offer(old, new, {"2026-12-30": json.dumps({"moves": [{"facts": [answer]}]})})
    assert new["facts"] == old["facts"]


def test_data_without_the_file_still_gets_the_move_and_a_person_is_told(start):
    behind = {name: text for name, text in new_here(start).items() if name not in (NAME, MARK)}
    result = fine(run(*waived(), behind, {}))
    assert NAME not in result.files and asks(result)
