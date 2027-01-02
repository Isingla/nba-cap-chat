"""Signings, extensions and claims go through the daily job, and the new data and the report come out.

Expected dollars are worked out by hand from the season's figures: 174 days from October 20 to April 11, and minimums of
$1,357,763, $2,185,116 and $2,449,421 for 0, 1 and 2 years in the league, then $3,524,115 for 9. From December 28 there
are 105 days left. The 10-day amounts, $140,771 and $125,581 with a $15,190 top-up, are ten of the 174 days.
"""

import csv
import io
import json
from datetime import date, timedelta

import pytest
from conftest import LEAGUE

from nba_cap.daily import names_of, run

LOG, NEWS, CAPS, BDL = (f"https://{site}.example/x" for site in ("log", "news", "caps", "bdl"))
FREE, NEW = "9074", "9100"  # Dexter Coalbrook has no team. The other isn't in our data yet
GULL_TWO_WAY = "9017"
ENDS_IN_2028 = "9017,no,0,0,no,none,,none,no,none,none,,,2027-28,"
NOW = "2026-27"
REST = 1_478_099  # 105 / 174 of $2,449,421


@pytest.fixture
def start():
    return {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}


def edited(files, old, new, name="salaries.csv"):
    assert files[name].count(old) == 1
    return files | {name: files[name].replace(old, new)}


def signed(deal, day="2026-12-28", player=FREE, team="PNH", id_="Signing 9", name="Dexter Coalbrook", **more):
    text = f"Pinewood Herons signed guard {name} to a {deal}."
    return {"id": id_, "day": day, "kind": "signing", "team": team, "player_id": player, "text": text} | more


def says(what="salary", season=NOW, player=FREE, team="PNH", **more):
    """One claim or row. A number is an amount, and a text is what the source says."""
    return {"player_id": player, "team": team, "season": season, "what": what} | more


EVERY_OTHER_DAY = [(date(2026, 10, 20) + timedelta(days=n)).isoformat() for n in range(0, 174, 2)] + ["2027-04-11"]


def day_of(*lines, story=(), caps=(), bdl=(), years=None, today="2026-12-29", credits=(), games=EVERY_OTHER_DAY):
    """games is when each team plays. None means that the schedule couldn't be read."""
    pages = [("Capsheets", CAPS, caps), ("BALLDONTLIE", BDL, bdl)]
    evidence = {
        "log": {"link": LOG, "lines": list(lines)},
        "stories": [{"link": NEWS, "claims": [one | {"credits": list(credits)} for one in story]}] if story else [],
        "pages": [{"source": source, "link": link, "rows": list(rows)} for source, link, rows in pages if rows],
        "experience": {} if years is None else {line["player_id"]: years for line in lines},
    }
    if games is not None:
        teams = dict.fromkeys(line["team"] for line in lines)
        evidence["schedules"] = [{"source": "BALLDONTLIE", "link": BDL, "team": t, "games": games} for t in teams]
    return today, evidence


def rows(result, player=FREE, name="salaries.csv"):
    """His rows in a file, without the source, and without just_changed when that's empty."""
    return [
        line.rsplit(",", 1)[0].removesuffix("," * (name == "salaries.csv"))
        for line in result.files[name].splitlines()[1:]
        if player in line.split(",")[: 3 if name == "salaries.csv" else 1]
    ]


def facts(result, day="2026-12-28"):
    return [fact for move in json.loads(result.records[day])["moves"] for fact in move["facts"]]


def fine(result):
    """Nothing went wrong and nobody has to do anything."""
    assert result.report["failed"] == result.report["needs_owner"] == []
    return result


def test_a_two_way_deal_changes_the_roster_and_no_team_salary(start):
    result = fine(run(*day_of(signed("Two-Way Contract")), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,two-way,,0,0,,,"]
    # 30 days after he signs (rule T11)
    assert rows(result, name="trade_facts.csv") == ["9074,no,0,0,no,2027-01-27,T11,none,no,none,none,,,,,"]
    (changed,) = result.report["changed"]
    assert changed["what"] == "The Herons signed Dexter Coalbrook to a two-way deal"
    assert changed["pay"] == [] and all(fact["state"] == "confirmed" for fact in facts(result))
    assert rows(result, name="two_way_seasons.csv") == [f"9074,PNH,{NOW},"]  # rule L19


def test_a_player_we_do_not_have_yet_is_added(start):
    line = signed("Two-Way Contract", player=NEW, name="Rupert Ellery Jr.")
    result = fine(run(*day_of(line), start, {}))
    assert result.files["players.csv"].endswith("9100,Rupert Ellery Jr.\n")
    assert rows(result, NEW) == [f"PNH,{NOW},9100,two-way,,0,0,,,"]


def test_the_same_signing_twice_changes_nothing_the_second_time(start):
    day = day_of(signed("Two-Way Contract"))
    first = run(*day, start, {})
    second = run(*day, start, first.records)
    assert (second.records, second.files) == (first.records, first.files)
    assert not any(second.report[part] for part in second.report if part != "day")


def test_a_10_day_deal_counts_for_ten_days(start):
    result = fine(run(*day_of(signed("10-Day Contract"), caps=[says(amount=140_771)], years=4), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,active,140771,0,0,,yes,"]
    assert result.report["changed"][0]["what"] == "The Herons signed Dexter Coalbrook to a 10-day deal"
    (pay,) = result.report["changed"][0]["pay"]
    assert (pay["was"], pay["now"], pay["state"]) == (None, 140_771, "confirmed")


def test_a_new_deal_leaves_nothing_of_an_extension_that_went_with_the_old_one(start):
    """A waiver ends the extension too, and its row stays until he signs somewhere."""
    row = "9039,2027-28,24482759,142000000,5,0,,,made up"
    assert row in start["rookie_extensions.csv"]
    start = {**start, "rookie_extensions.csv": start["rookie_extensions.csv"].replace("9039,", "9074,")}
    result = fine(run(*day_of(signed("10-Day Contract"), caps=[says(amount=140_771)], years=4), start, {}))
    assert rows(result, name="rookie_extensions.csv") == []


def test_a_free_agent_with_one_year_in_the_league_counts_more_for_the_tax(start):
    result = fine(run(*day_of(signed("10-Day Contract"), caps=[says(amount=125_581)], years=1), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,active,125581,0,15190,,yes,"]
    result = fine(run(*day_of(signed("Rest-of-Season Contract"), caps=[says(amount=1_318_604)], years=1), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,active,1318604,0,159495,,not reported,"]


@pytest.mark.parametrize(
    ("years", "claims", "pay", "state", "source"),
    [
        (9, {"caps": REST}, REST, "confirmed", ""),  # his team is charged the two-year minimum on a one-year deal
        (9, {"story": 2_126_621}, 2_126_621, "confirmed", ""),  # and his own on a deal of two seasons
        (9, {"caps": 2_000_000}, 2_000_000, "being checked", "Capsheets"),
        (9, {"caps": 2_000_000, "story": 2_000_000}, 2_000_000, "confirmed", ""),
        (9, {"caps": 1_000_000, "story": 1_000_000}, 1_000_000, "being checked", "news story"),  # under the minimum
        (9, {"bdl": REST}, REST, "being checked", "BALLDONTLIE"),
        (9, {}, REST, "being checked", "minimum"),
        (0, {}, 819_340, "being checked", "minimum"),
        (None, {}, 819_340, "being checked", "minimum"),  # the least anyone can count
        (None, {"caps": REST}, REST, "being checked", "Capsheets"),  # nothing says what his minimum is
    ],
)
def test_a_deal_for_the_rest_of_the_season(start, years, claims, pay, state, source):
    claims = {kind: [says(amount=amount)] for kind, amount in claims.items()}
    result = fine(run(*day_of(signed("Rest-of-Season Contract"), years=years, **claims), start, {}))
    (row,) = rows(result)
    assert row.split(",")[3:5] == ["active", str(pay)] and row.split(",", 9)[9] == (source and f"{source},new deal")
    (fact,) = result.report["changed"][0]["pay"]
    assert (fact["now"], fact["state"], fact["at_least"]) == (pay, state, source == "minimum")
    assert ",2027-03-28,T11,none," in rows(result, name="trade_facts.csv")[0]


# A two-way player moved to a regular deal


def converted(day="2026-12-28"):
    text = "Harbor City Gulls converted the contract of forward Ignatius Birdsong to an NBA Contract."
    return {"id": "ContractConverted 4", "day": day, "kind": "conversion", "team": "HCG", "player_id": "9017"} | {
        "text": text
    }


def test_a_regular_deal_turned_into_a_two_way_one_asks_for_his_season_too(start):
    line = converted() | {"player_id": "9012", "text": converted()["text"].replace("an NBA", "a Two-Way")}
    (asked,) = run(*day_of(line), start, {}).report["needs_owner"]
    assert "handle this kind of deal yet. Add his row in two_way_seasons.csv too (rule L19)" in asked
    assert asked.endswith("if he is new to the league one in required_offers.csv (rule L14)")  # the offer can be turned


@pytest.mark.parametrize("line", [converted(), signed("Rest-of-Season Contract", player="9017", team="HCG")])
def test_a_two_way_player_moved_to_a_regular_deal(start, line):
    """By the team's option, or by signing a new deal. Both wait like a new signing (rule T17), and his two-way deal is
    over, so its last season goes too."""
    start = edited(start, "9017,no,0,0,no,none,,none,no,none,none,,,,", ENDS_IN_2028, "trade_facts.csv")
    claim = says(player="9017", team="HCG", amount=819_340)
    result = fine(run(*day_of(line, caps=[claim], years=0), start, {}))
    # $1,478,099 for two years in the league less his $819,340 also counts for the tax
    assert rows(result, "9017") == [f"HCG,{NOW},9017,active,819340,0,658759,,not reported,"]
    assert rows(result, "9017", "trade_facts.csv") == ["9017,yes,0,0,no,2027-03-28,T17,none,no,none,none,,,,0,"]
    (changed,) = result.report["changed"]
    assert changed["what"] == "The Gulls moved Ignatius Birdsong from a two-way deal to a regular one"
    assert changed["pay"][0]["was"] is None
    assert rows(result, "9017", "two_way_seasons.csv") == [f"9017,HCG,{NOW},"]  # it was in already (rule L19)
    assert "draft rights" in result.report["to_check"][0]  # then he adds nothing for the tax (rule M8)


def test_the_season_of_a_two_way_deal_that_became_a_regular_one_is_added_if_it_was_missing(start):
    begin = edited(start, f"9017,HCG,{NOW},,made up\n", "", "two_way_seasons.csv")
    result = fine(run(*day_of(converted(), caps=[says(player="9017", team="HCG", amount=819_340)], years=0), begin, {}))
    assert rows(result, "9017", "two_way_seasons.csv") == [f"9017,HCG,{NOW},"]


def test_a_regular_deal_adds_no_two_way_season(start):
    result = fine(run(*day_of(signed("10-Day Contract"), caps=[says(amount=140_771)], years=4), start, {}))
    assert rows(result, name="two_way_seasons.csv") == []


@pytest.mark.parametrize(("free", "top_up"), [("yes", 658_759), ("no", 0)])
def test_nobody_is_asked_what_he_adds_for_the_tax_once_we_know_how_he_signed(start, free, top_up):
    """Rule M3: it goes by whether he signed his two-way deal as a free agent."""
    was = "9017,no,0,0,no,none,,none,no,none,none,,,,,"
    begin = edited(start, f"{was},", f"{was}{free},", "trade_facts.csv")
    claim = says(player="9017", team="HCG", amount=819_340)
    result = fine(run(*day_of(converted(), caps=[claim], years=0), begin, {}))
    assert rows(result, "9017") == [f"HCG,{NOW},9017,active,819340,0,{top_up},,not reported,"]
    assert rows(result, "9017", "trade_facts.csv")[0].endswith(",0,")
    assert not any("draft rights" in ask for ask in result.report["to_check"])


# 10-day deals end without a line in the log


def test_a_10_day_deal_that_is_over_stays_as_dead_money(start):
    ten = day_of(signed("10-Day Contract"), caps=[says(amount=140_771)], years=4)
    first = fine(run(*ten, start, {}))
    later = ("2027-01-07", ten[1])
    result = fine(run(*later, start, first.records))  # December 28 to January 6 are ten days
    assert rows(result) == [f"PNH,{NOW},9074,waived,140771,0,0,,yes,"]
    assert f"PNH,{FREE},2027-01-06,no,no,{NOW},," in result.files["let_go.csv"]  # nothing to buy out (rule L9)
    assert rows(result, name="trade_facts.csv") == [] and list(result.records) == ["2026-12-28", "2027-01-07"]
    assert result.report["changed"][0]["what"] == "Dexter Coalbrook's 10-day deal with the Herons ended"
    assert run("2027-01-06", ten[1], start, first.records).report["changed"] == []
    assert run("2027-01-08", ten[1], start, result.records).report["changed"] == []


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (None, "9074,4,,none,,,,none"),
        (
            ("Waive", "HCG"),
            "9074,4,,2026-12-26,2026-12-28,two-way,yes,none",
        ),  # no team owes him anything, so it was a two-way
    ],
)
def test_after_a_10_day_deal_he_can_be_signed_again(start, before, after):
    lines = [signed("10-Day Contract")]
    if before:
        old = {"id": "Waive 2", "day": "2026-12-26", "kind": "waive", "team": "HCG", "player_id": FREE}
        lines.insert(0, old | {"text": "Harbor City Gulls waived guard Dexter Coalbrook."})
        known = {"what": "A two-way player was waived", "log": ["Waive 2"], "official": [LOG], "facts": []}
        records = {"2026-12-26": json.dumps({"moves": [known]})}
    result = fine(run(*day_of(*lines, years=4, today="2027-01-08"), start, records if before else {}))
    assert rows(result, name="free_agents.csv") == [after]


@pytest.mark.parametrize("day", ["2027-01-05", "2027-01-07"])
def test_two_10_day_deals_in_a_row_both_count(start, day):
    lines = [signed("10-Day Contract"), signed("10-Day Contract", day, id_="Signing 12")]
    result = fine(run(*day_of(*lines, years=4, caps=[says(amount=140_771)], today="2027-02-01"), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,waived,140771,0,0,,yes,"] * 2


def test_a_10_day_player_who_stays_for_the_season_has_both_deals(start):
    lines = [signed("10-Day Contract"), signed("Rest-of-Season Contract", "2027-01-07", id_="Signing 12")]
    result = fine(run(*day_of(*lines, years=4, today="2027-01-08"), start, {}))
    # January 7 to April 11 is 95 days: 95 / 174 of $2,449,421
    assert [row.split(",")[3:5] for row in rows(result)] == [["waived", "140771"], ["active", "1337328"]]


def test_a_10_day_player_who_is_waived_goes_to_the_owner(start):
    gone = {"id": "Waive 11", "day": "2026-12-30", "kind": "waive", "text": "Pinewood Herons waived him."}
    lines = [signed("10-Day Contract"), gone | {"team": "PNH", "player_id": FREE}]
    result = run(*day_of(*lines, years=4, today="2026-12-30"), start, {})
    assert "10-day deal" in result.report["needs_owner"][0] and len(result.report["changed"]) == 1


# How long a 10-day deal lasts: ten days, or until the team has played three games if that is longer (rule L14)

# Hoops Rumors' own example: signed February 14, with games that day, the 22nd and the 24th, it lasts 11 days.
MARCH = ["2027-03-02", "2027-03-04", "2027-04-11"]
BREAK = ["2027-02-12", "2027-02-14", "2027-02-22", "2027-02-24", "2027-02-26", "2027-02-28", *MARCH]
ELEVEN = 154_848  # 11 / 174 of $2,449,421


def ten_days(today, games=BREAK, amount=ELEVEN, day="2027-02-14", **more):
    claims = [says(amount=amount)] if amount else ()
    return day_of(signed("10-Day Contract", day), caps=claims, years=4, today=today, games=games, **more)


def ended_on(result):
    """The day of each record that ends a deal."""
    return [d for d, text in result.records.items() for m in json.loads(text)["moves"] if "deal with" in m["what"]]


def test_a_deal_over_the_all_star_break_ends_the_day_of_the_third_game(start):
    first = fine(run(*ten_days("2027-02-15"), start, {}))
    assert rows(first) == [f"PNH,{NOW},9074,active,154848,0,0,,yes,"]
    assert first.report["changed"][0]["pay"][0]["state"] == "confirmed"
    last = fine(run(*ten_days("2027-02-24"), start, first.records))
    assert (last.records, last.report["changed"]) == (first.records, [])  # he can still play that day
    over = fine(run(*ten_days("2027-02-25"), start, last.records))
    assert rows(over) == [f"PNH,{NOW},9074,waived,154848,0,0,,yes,"] and ended_on(over) == ["2027-02-25"]
    assert f"PNH,{FREE},2027-02-24,no,no,{NOW},," in over.files["let_go.csv"]  # that day, not the tenth (rule L9)


def test_a_game_on_the_day_he_signs_is_asked_about_if_it_matters(start):
    """Hoops Rumors left one out for Jaylen Nowell in 2025, who signed after it. The CBA doesn't say."""
    (asked,) = run(*ten_days("2027-02-15"), start, {}).report["to_check"]
    assert "ends on 2027-02-24" in asked and "it's 2027-02-26" in asked
    often = ["2027-02-14", "2027-02-16", "2027-02-18", "2027-02-20", *MARCH]
    usual = run(*ten_days("2027-02-15", often), start, {})
    assert usual.report["to_check"] == []


@pytest.mark.parametrize(
    ("games", "over"),
    [
        (["2027-02-14", "2027-02-16", "2027-02-23", "2027-04-11"], "2027-02-24"),  # the third game is on the tenth day
        (["2027-02-13", "2027-02-22", "2027-02-24", "2027-02-26", "2027-04-11"], "2027-02-27"),  # one before he signed
    ],
)
def test_the_day_he_signs_counts_and_so_does_a_game_that_day(start, games, over):
    result = run(*ten_days("2027-03-05", games, amount=None), start, {})
    assert ended_on(result) == [over]


def test_the_tax_top_up_is_for_the_same_days(start):
    line = signed("10-Day Contract", "2027-02-14")
    day = day_of(line, caps=[says(amount=138_140)], years=1, today="2027-02-15", games=BREAK)
    result = fine(run(*day, start, {}))  # 11 / 174 of $2,185,116, and of the $264,305 up to two years' minimum
    assert rows(result) == [f"PNH,{NOW},9074,active,138140,0,16708,,yes,"]


def test_a_site_that_counts_ten_days_does_not_change_what_he_is_paid(start):
    result = fine(run(*ten_days("2027-02-15", amount=140_771), start, {}))
    assert rows(result) == [f"PNH,{NOW},9074,active,154848,0,0,,yes,minimum,new deal"]
    assert "Capsheets says $140,771" in result.report["changed"][0]["pay"][0]["notes"]


MOVED = ["2027-02-14", "2027-02-22", "2027-02-26", "2027-02-28", *MARCH]  # the game of the 24th is on the 26th


def test_a_game_that_moves_while_the_deal_runs_moves_its_end(start):
    first = fine(run(*ten_days("2027-02-15"), start, {}))
    moved = fine(run(*ten_days("2027-02-20", MOVED), start, first.records))
    assert rows(moved)[0].startswith(f"PNH,{NOW},9074,active,183003,")  # 13 / 174 of $2,449,421
    told, same_day = moved.report["to_check"]
    assert "it's 2027-02-28" in same_day  # if the game on the day he signed doesn't count
    assert "2027-02-24" in told and "2027-02-26" in told and "Dexter Coalbrook" in told
    again = fine(run(*ten_days("2027-02-20", MOVED), start, moved.records))
    assert (again.records, again.report["to_check"]) == (moved.records, [])
    over = fine(run(*ten_days("2027-02-27", MOVED, amount=183_003), start, moved.records))
    assert rows(over)[0].startswith(f"PNH,{NOW},9074,waived,183003,") and ended_on(over) == ["2027-02-27"]


def test_a_game_that_was_put_off_at_the_last_moment_brings_him_back(start):
    """The day the deal ended, the schedule still had the game that wasn't played."""
    over = fine(run(*ten_days("2027-02-25"), start, {}))
    assert ended_on(over) == ["2027-02-25"]
    back = fine(run(*ten_days("2027-02-26", MOVED), start, over.records))
    assert rows(back)[0].startswith(f"PNH,{NOW},9074,active,183003,") and ended_on(back) == []
    assert back.files["let_go.csv"] == start["let_go.csv"]
    assert rows(back, name="free_agents.csv") == [] and "moved from" in back.report["to_check"][0]


def test_an_end_that_moved_after_he_signed_again_goes_to_a_person(start):
    lines = [signed("10-Day Contract", "2027-02-14"), signed("10-Day Contract", "2027-02-25", id_="Signing 12")]
    about = {"years": 4, "caps": [says(amount=ELEVEN)], "today": "2027-02-26"}
    before = run(*day_of(*lines, games=BREAK, **about), start, {})
    after = run(*day_of(*lines, games=MOVED, **about), start, before.records)
    assert after.records == before.records and after.report["failed"] == []
    assert any("A later move rests on" in one for one in after.report["to_check"])


def test_without_the_schedule_it_is_ten_days_and_not_confirmed(start):
    first = fine(run(*ten_days("2027-02-15", None, amount=140_771), start, {}))
    assert rows(first) == [f"PNH,{NOW},9074,active,140771,0,0,,yes,Capsheets,new deal"]
    assert first.report["changed"][0]["pay"][0]["state"] == "being checked"
    assert "schedule" in first.report["to_check"][0]
    over = fine(run(*ten_days("2027-02-24", None), start, first.records))
    assert ended_on(over) == ["2027-02-24"] and "schedule" in over.report["to_check"][0]
    read = fine(run(*ten_days("2027-02-24"), start, over.records))  # then it can be read, and he isn't gone yet
    assert rows(read)[0].startswith(f"PNH,{NOW},9074,active,154848,") and ended_on(read) == []


def test_a_schedule_that_comes_back_confirms_the_ten_days(start):
    first = fine(run(*ten_days("2027-02-15", None, amount=140_771), start, {}))
    today, evidence = ten_days("2027-02-16", EVERY_OTHER_DAY, amount=140_771)
    read = fine(run(today, evidence | {"again": ["Signing 9"]}, start, first.records))
    assert rows(read) == [f"PNH,{NOW},9074,active,140771,0,0,,yes,"] and read.report["open"] == []


def test_the_last_schedule_we_read_counts_when_it_is_down(start):
    first = fine(run(*ten_days("2027-02-15"), start, {}))
    down = fine(run(*ten_days("2027-02-24", None), start, first.records))
    assert down.records == first.records  # we knew that it lasts 11 days
    over = fine(run(*ten_days("2027-02-25", None), start, down.records))
    assert ended_on(over) == ["2027-02-25"] and "schedule" in over.report["to_check"][0]


def test_the_job_asks_about_the_same_day_game_once_the_schedule_is_back(start):
    down = run(*ten_days("2027-02-15", None), start, {})
    back = run(*ten_days("2027-02-16"), start, down.records)
    assert any("it's 2027-02-26" in one for one in back.report["to_check"])


def test_a_site_can_know_better_while_the_schedule_is_down(start):
    result = run(*ten_days("2027-02-15", None), start, {})  # Capsheets has eleven days
    assert rows(result) == [f"PNH,{NOW},9074,active,154848,0,0,,yes,Capsheets,new deal"]


def test_the_rest_of_the_run_goes_by_the_end_we_keep(start):
    """He signed with the Goats the day after, so a game that moved can't have kept him."""
    first = run(*ten_days("2027-02-15"), start, {})
    today, evidence = ten_days("2027-02-26", MOVED)
    goats = signed("Two-Way Contract", "2027-02-25", team="RDG", id_="Signing 12")
    evidence["log"]["lines"].append(goats)
    result = fine(run(today, evidence, start, first.records))
    assert sorted(row.split(",")[:5] for row in rows(result)) == [
        ["PNH", NOW, "9074", "waived", "154848"],
        ["RDG", NOW, "9074", "two-way", ""],
    ]


@pytest.mark.parametrize(
    ("day", "deal"), [("2027-02-24", "10-Day Contract"), ("2027-02-20", "Rest-of-Season Contract")]
)
def test_a_new_deal_before_the_first_is_over_is_asked_about(start, day, deal):
    lines = [signed("10-Day Contract", "2027-02-14"), signed(deal, day, id_="Signing 12")]
    result = run(*day_of(*lines, years=4, today="2027-02-25", games=BREAK), start, {})
    assert any("count twice" in one and "2027-02-24" in one for one in result.report["to_check"])


def test_a_deal_typed_without_a_full_stop_is_a_10_day_deal_too(start):
    today, evidence = ten_days("2027-02-15")
    evidence["log"]["lines"][0]["text"] = "Pinewood Herons signed guard Dexter Coalbrook to a 10-Day Contract"
    assert rows(fine(run(today, evidence, start, {}))) == [f"PNH,{NOW},9074,active,154848,0,0,,yes,"]


def test_an_announced_deal_keeps_its_day_when_the_log_has_another(start):
    id_ = "Announced signing 2027-02-14 PNH 9074 10-Day Contract"
    today, evidence = ten_days("2027-02-15")
    other = signed("Two-Way Contract", player=NEW, name="Rupert Ellery", id_="Signing 1")
    announced = evidence["log"]["lines"][0] | {"id": id_, "link": "https://www.nba.com/x"}
    first = fine(run(today, evidence | {"log": {"link": LOG, "lines": [other]}, "announced": [announced]}, start, {}))
    today, evidence = ten_days("2027-02-16")
    late = signed("10-Day Contract", "2027-02-15")
    later = evidence | {"log": {"link": LOG, "lines": [other, late]}, "announced": [announced]}
    second = fine(run(today, later, start, first.records))
    assert rows(second) == rows(first) and second.report["to_check"] == []


FULL = [f"PNH,{NOW},{9200 + n},active,2449421,0,0,,yes,,,made up" for n in range(15)]


def with_a_full_roster(start):
    people = "".join(f"{9200 + n},Made Up {n}\n" for n in range(15))
    more = {"salaries.csv": "\n".join(FULL) + "\n", "players.csv": people}
    return start | {name: start[name] + text for name, text in more.items()}


@pytest.mark.parametrize("games", [EVERY_OTHER_DAY, None])
def test_a_deal_that_reaches_the_last_game_goes_to_the_owner(start, games):
    """April 2 to 11 is ten days, and the regular season ends April 11 (CBA II 9(d))."""
    result = run(*ten_days("2027-04-03", games, amount=None, day="2027-04-02"), start, {})
    assert "hardship" in result.report["needs_owner"][0] and result.report["changed"] == []


def test_a_deal_that_ends_before_the_last_game_is_fine(start):
    games = [day for day in EVERY_OTHER_DAY]
    fine(run(*ten_days("2027-04-02", games, amount=None, day="2027-04-01"), start, {}))


def test_a_hardship_deal_ends_with_the_season(start):
    """A team with 15 players can only sign one more with a hardship spot. April 5 to 11 is seven days."""
    amount = 98_540  # 7 / 174 of $2,449,421
    full = with_a_full_roster(start)
    result = fine(run(*ten_days("2027-04-06", EVERY_OTHER_DAY, amount=amount, day="2027-04-05"), full, {}))
    assert rows(result) == [f"PNH,{NOW},9074,active,98540,0,0,,yes,"]
    assert "hardship" in result.report["to_check"][0]
    assert not any("2027-04-14" in one for one in result.report["to_check"])
    over = fine(run(*ten_days("2027-04-12", EVERY_OTHER_DAY, amount=amount, day="2027-04-05"), full, result.records))
    assert ended_on(over) == ["2027-04-12"]


def test_a_player_waived_that_day_leaves_room_for_a_normal_deal(start):
    """The log's order within a day doesn't say which came first."""
    today, evidence = ten_days("2027-04-06", EVERY_OTHER_DAY, amount=None, day="2027-04-05")
    gone = {"id": "Waive 3", "day": "2027-04-05", "kind": "waive", "team": "PNH", "player_id": "9200"}
    full = with_a_full_roster(start)
    ours = [row for row in full["salaries.csv"].splitlines() if row.startswith(f"PNH,{NOW},90") and ",active," in row]
    full["salaries.csv"] = "\n".join(row for row in full["salaries.csv"].splitlines() if row not in ours) + "\n"
    evidence["log"]["lines"].append(gone | {"text": "Pinewood Herons waived guard Made Up 0."})
    assert any("hardship" in one for one in run(today, evidence, full, {}).report["needs_owner"])


@pytest.mark.parametrize("bad", ["soon", [{"team": "PNH"}], [{"team": "PNH", "link": BDL, "games": ["February 14"]}]])
def test_a_schedule_that_is_not_written_right_changes_nothing(start, bad):
    today, evidence = ten_days("2027-02-15")
    result = run(today, evidence | {"schedules": bad}, start, {})
    assert "schedule" in result.report["failed"][0] and result.records == {}


# Deals of more than one season


def test_later_seasons_get_their_own_rows(start):
    later = [says(season="2027-28", amount=3_219_451)]
    terms = [
        says("option", "2027-28", says="team option"),
        says("guaranteed", says="no, until 2027-01-10"),
        says("exception", says="minimum"),
    ]
    # Only BALLDONTLIE has the guarantee. It isn't written down, because a waiver would count on it.
    day = day_of(
        signed("Rest-of-Season Contract"), caps=[says(amount=2_126_621)], bdl=[*later, *terms], story=later, years=9
    )
    result = fine(run(*day, start, {}))
    assert rows(result) == [
        f"PNH,{NOW},9074,active,2126621,0,0,,not reported,",
        "PNH,2027-28,9074,active,3219451,,,team option,not reported,news story,new deal",
    ]
    assert result.files["exceptions.csv"] == start["exceptions.csv"]
    assert "BALLDONTLIE says no, until 2027-01-10 (guaranteed)" in " ".join(
        fact.get("note", "") for fact in facts(result)
    )


def test_a_season_nobody_mentions_still_gets_a_row(start):
    later = [says(season="2028-29", amount=3_000_000)]
    result = fine(run(*day_of(signed("Contract"), bdl=later, years=9), start, {}))
    assert "PNH,2027-28,9074,active,,,,,not reported," in rows(result)


# Holds


def held(files, team):
    """The same league where this team still had rights to Coalbrook."""
    old = f"{team},{NOW},,none,,,,,,made up"
    return edited(files, old, f"{team},{NOW},9074,non-bird,5000000,9,0,,,made up", "holds.csv")


@pytest.mark.parametrize("team", ["PNH", "RDG"])  # his new team and another one
def test_signing_ends_the_hold_on_him(start, team):
    result = fine(run(*day_of(signed("Two-Way Contract")), held(start, team), {}))
    assert "9074" not in result.files["holds.csv"]
    assert f"{team},{NOW},,none,,,,,," in result.files["holds.csv"]  # it is known to have none left


# The exception a team used, and the lock that comes with it


def exception(files, team, kind):
    """The row of one exception: status, amount and why it isn't clear."""
    (row,) = [line for line in files["exceptions.csv"].splitlines() if line.startswith(f"{team},{NOW},{kind},")]
    cells = row.split(",")
    return cells[3], cells[4], cells[8]


def deal(amount, team, *sources, kind=None, **more):
    """A deal at that amount in two sources, and what the named ones say paid for it."""
    said = {"story": [says(team=team, amount=amount)], "caps": [says(team=team, amount=amount)]}
    for source in sources:
        said.setdefault(source, []).append(says("exception", team=team, says=kind))
    return day_of(signed("Contract", team=team), years=9, **said, **more)


def test_two_sources_name_the_exception(start):
    result = fine(run(*deal(2_500_000, "PNH", "story", "caps", kind="full mid-level"), start, {}))
    assert exception(result.files, "PNH", "full mid-level") == ("available", "500000", "")
    locks = [line for line in result.files["hard_caps.csv"].splitlines() if line.startswith("PNH")]
    text = "Used the full mid-level to sign Dexter Coalbrook"
    assert [lock.rsplit(",", 1)[0] for lock in locks] == [f"PNH,{NOW},first apron,S4,{text},2026-12-28"]


def test_an_exception_that_is_all_used_is_used_up(start):
    result = fine(run(*deal(3_000_000, "PNH", "story", "caps", kind="full mid-level"), start, {}))
    assert exception(result.files, "PNH", "full mid-level") == ("used up", "0", "")


def test_one_source_is_enough_when_no_other_exception_could_pay(start):
    """The Gulls are over the cap, hold no rights to him, and only have the bi-annual left."""
    result = fine(run(*deal(4_000_000, "HCG", "story", kind="bi-annual"), start, {}))
    assert exception(result.files, "HCG", "bi-annual") == ("available", "1477000", "")
    assert (
        f"HCG,{NOW},first apron,S7,Used the bi-annual to sign Dexter Coalbrook,2026-12-28,"
        in (result.files["hard_caps.csv"])
    )


@pytest.mark.parametrize(("day", "was"), [("2027-01-09", []), ("2027-01-10", [f"HCG,{NOW},bi-annual,5477000"])])
def test_what_an_exception_was_on_january_10_is_kept_when_a_signing_uses_it(start, day, was):
    """From that day it shrinks by what was unused then (rule S12), so $1,477,000 left isn't enough to go by."""
    said = {"story": [says(team="HCG", amount=4_000_000), says("exception", team="HCG", says="bi-annual")]}
    said |= {"caps": [says(team="HCG", amount=4_000_000)], "today": "2027-01-12"}
    result = fine(run(*day_of(signed("Rest-of-Season Contract", day, team="HCG"), **said), start, {}))
    assert exception(result.files, "HCG", "bi-annual") == ("available", "1477000", "")
    kept = result.files["january_10.csv"].splitlines()[1:]
    assert [line.rsplit(",", 1)[0] for line in kept if line.startswith("HCG")] == was


@pytest.mark.parametrize("sources", [["story"], []])
def test_an_exception_one_source_names_or_we_worked_out_is_being_checked(start, sources):
    """One source for a team with two that fit, or no source and only one that fits."""
    team, kind, left = ("PNH", "full mid-level", "2100000") if sources else ("HCG", "bi-annual", "1477000")
    amount = 900_000 if sources else 4_000_000
    result = fine(run(*deal(amount, team, *sources, kind=kind), start, {})) if not sources else None
    if sources:
        result = fine(run(*deal(1_600_000, team, *sources, kind=kind), held(start, "PNH"), {}))
        left = "1400000"
    status, amount, unclear = exception(result.files, team, kind)
    assert (status, amount) == ("available", left) and "Dexter Coalbrook" in unclear
    # A lock can't be marked as unsure, so the Herons only stop showing as having none.
    gone = "PNH,2026-27,none,,,,made up\n" if team == "PNH" else ""
    assert result.files["hard_caps.csv"] == start["hard_caps.csv"].replace(gone, "")
    assert "locked under the first apron" in result.report["to_check"][-1]


def test_an_exception_nobody_names_is_being_checked(start):
    """The Herons could have used either one, so both say so and neither gets smaller."""
    start = edited(
        start, "PNH,2026-27,bi-annual,available,1000001", "PNH,2026-27,bi-annual,available,4000000", "exceptions.csv"
    )
    result = fine(run(*deal(2_500_000, "PNH"), start, {}))
    for kind, amount in (("full mid-level", "3000000"), ("bi-annual", "4000000")):
        status, left, unclear = exception(result.files, "PNH", kind)
        assert (status, left) == ("available", amount) and "Dexter Coalbrook" in unclear
    assert result.files["hard_caps.csv"] == start["hard_caps.csv"].replace("PNH,2026-27,none,,,,made up\n", "")
    assert "could be locked under an apron" in result.report["to_check"][0]


def test_a_veteran_whose_pay_nobody_printed_can_be_on_the_minimum(start):
    """After five years his own minimum is more than the least a deal can count. The Goats can pay nobody more."""
    result = fine(run(*day_of(signed("Contract", team="RDG"), years=5), start, {}))
    assert result.report["to_check"] == []
    assert result.files["exceptions.csv"] == start["exceptions.csv"]


def test_an_exception_of_a_size_nobody_is_sure_of_stays_as_it_was(start):
    old = f"PNH,{NOW},full mid-level,available,3000000,2027-04-11,,,"
    start = edited(start, old, f"{old}Two reports differ", "exceptions.csv")
    result = fine(run(*deal(2_500_000, "PNH", "story", "caps", kind="full mid-level"), start, {}))
    assert exception(result.files, "PNH", "full mid-level") == ("available", "3000000", "Two reports differ")
    assert f"PNH,{NOW},first apron,S4,Used the full mid-level to sign" in result.files["hard_caps.csv"]


def test_a_minimum_deal_uses_no_exception_and_locks_nobody(start):
    result = fine(run(*day_of(signed("Rest-of-Season Contract"), caps=[says(amount=REST)], years=9), start, {}))
    for name in ("exceptions.csv", "hard_caps.csv"):
        assert result.files[name] == start[name]


def test_an_exception_that_cannot_have_paid_for_it_is_not_changed(start):
    result = fine(run(*deal(4_000_000, "PNH", "story", "caps", kind="full mid-level"), start, {}))
    status, left, unclear = exception(result.files, "PNH", "full mid-level")
    assert (status, left) == ("available", "3000000") and unclear
    assert result.report["to_check"]


# Rule S13: a player who was waived this season from a bigger deal than the full mid-level


def from_the_miners(team, pay=REST):
    """The Miners waive one of their best paid players, and another team signs him for the minimum."""
    gone = {"id": "Waive 7", "day": "2026-12-27", "kind": "waive", "text": "Harbor City Miners waived him."}
    back = signed("Rest-of-Season Contract", player="9021", team=team)
    said = [says(player="9021", team=team, amount=pay)] if pay else []
    today, evidence = day_of(gone | {"team": "HCM", "player_id": "9021"}, back, caps=said, years=9)
    ends = {"team": "HCM", "player_id": "9021", "waived": "2026-12-27", "ends": "2026-12-29", "link": NEWS}
    return today, evidence | {"waivers_end": [ends]}


@pytest.mark.parametrize(("pay", "locked"), [(15_200_000, True), (15_044_000, False)])
def test_signing_a_player_waived_from_a_big_deal_locks_the_team(start, pay, locked):
    start = edited(start, "HCM,2026-27,9021,active,18000000", f"HCM,2026-27,9021,active,{pay}")
    result = fine(run(*from_the_miners("PNH"), start, {}))
    lock = f"PNH,{NOW},first apron,S13,Signed "
    assert (lock in result.files["hard_caps.csv"]) == locked
    assert (f"PNH,{NOW},none" in result.files["hard_caps.csv"]) != locked
    assert ["L9" in one for one in result.report["to_check"]] == [True]  # only how the Miners let him go


def test_that_lock_does_not_wait_for_what_he_is_paid(start):
    result = fine(run(*from_the_miners("PNH", pay=None), start, {}))
    assert f"PNH,{NOW},first apron,S13,Signed " in result.files["hard_caps.csv"]
    assert "being checked" in exception(result.files, "PNH", "full mid-level")[2]


def test_a_signing_our_rules_would_not_allow_is_pointed_out(start):
    result = fine(run(*from_the_miners("RDG"), start, {}))  # the Goats are above the first apron
    (check,) = [one for one in result.report["to_check"] if "L9" not in one]
    assert "The Goats signed" in check and "our rules say they couldn't" in check
    assert result.files["hard_caps.csv"] == start["hard_caps.csv"]


def test_who_traded_him_away_comes_from_the_log(start):
    trade = {"id": "Trade 3", "day": "2026-08-01", "kind": "trade", "team": "RDG", "player_id": FREE}
    trade |= {"text": "Ridgemont Goats received guard Dexter Coalbrook from Lakeport Foxes."}
    result = fine(run(*day_of(trade, signed("Two-Way Contract")), start, {}))
    assert rows(result, name="trade_facts.csv")[0].split(",")[10] == "LKF:2026-08-01"


def test_a_waiver_ends_the_ban_on_trading_for_him(start):
    """By-law 4.05(b) lets the team that traded him away trade for him again once he has been through waivers. The ban
    on signing him (4.05(c)) goes by last_trades.csv."""
    trade = {"id": "Trade 3", "day": "2026-08-01", "kind": "trade", "team": "RDG", "player_id": FREE}
    trade |= {"text": "Ridgemont Goats received guard Dexter Coalbrook from Lakeport Foxes."}
    waived = {
        "id": "Waive 4",
        "day": "2026-08-01",
        "kind": "waive",
        "team": "RDG",
        "player_id": FREE,
        "text": "Waived.",
    }
    ten_days = signed("10-Day Contract", "2027-01-06")
    playing = fine(run(*day_of(trade, waived, ten_days, today="2027-01-07"), start, {}))
    assert rows(playing, name="trade_facts.csv")[0].split(",")[10] == "none"


def moved(kind, team, day, text="Waived."):
    return {"id": f"{kind} {day}", "day": day, "kind": kind, "team": team, "player_id": FREE, "text": text}


GOATS_GOT = moved("trade", "RDG", "2026-08-01", "Ridgemont Goats received guard Dexter Coalbrook from Lakeport Foxes.")
GULLS_GOT = moved(
    "trade", "HCG", "2026-09-01", "Harbor City Gulls received guard Dexter Coalbrook from Ridgemont Goats."
)


@pytest.mark.parametrize(
    ("lines", "cell"),
    [
        ([GOATS_GOT, GULLS_GOT], "LKF:2026-08-01 RDG:2026-09-01"),
        ([GULLS_GOT | {"day": "2026-08-01"}, GOATS_GOT], "LKF:2026-08-01 RDG:2026-08-01"),
        # The Goats sent him to the team that waived him, so they are free. For the Foxes the by-law isn't clear
        ([GOATS_GOT, GULLS_GOT, moved("waive", "HCG", "2026-10-01")], "LKF:2026-08-01:waived"),
        ([GOATS_GOT, GULLS_GOT, moved("waive", "HCG", "2026-09-01")], "LKF:2026-08-01:waived"),
        # The log writes "LA Clippers" for the Los Angeles Clippers, so its own code for the team counts
        (
            [GOATS_GOT | {"text": "Received him from LP Foxes.", "from": "LKF"}, GULLS_GOT],
            "LKF:2026-08-01 RDG:2026-09-01",
        ),
        ([GOATS_GOT, moved("waive", "RDG", "2026-08-02"), GULLS_GOT], "RDG:2026-09-01"),
        # The Goats' deal ran out, so it was the Gulls' own deal that they waived. The Foxes didn't send him there
        (
            [GOATS_GOT, moved("signing", "HCG", "2026-09-01", "Signed."), moved("waive", "HCG", "2026-10-01")],
            "LKF:2026-08-01:waived",
        ),
        ([GOATS_GOT | {"day": "2026-06-14"}], "LKF:2026-06-14"),  # the day after last season's last Finals game
        ([GOATS_GOT | {"day": "2026-06-13"}], "none"),
    ],
)
def test_who_may_not_trade_for_him_again(start, lines, cell):
    result = fine(run(*day_of(*lines, signed("Two-Way Contract")), start, {}))
    assert rows(result, name="trade_facts.csv")[0].split(",")[10] == cell


@pytest.mark.parametrize(
    ("cell", "after"),
    [
        ("RDG:2026-06-20", "RDG:2026-06-20"),  # the job only reads the log from July 1, so only our list has this one
        ("none", "none"),
        ("", ""),  # the log can't settle it either, for the same reason
    ],
)
def test_a_free_agent_we_started_with_takes_along_who_traded_him_away(start, cell, after):
    begin = edited(start, "9101,8,9000000,none,,,,none", f"9101,8,9000000,none,,,,{cell}", "free_agents.csv")
    ten_days = signed("10-Day Contract", player="9101")
    again = signed("Two-Way Contract", "2027-01-08", "9101", id_="Signing 10")
    first = fine(run(*day_of(ten_days), begin, {}))
    assert rows(first, "9101", "trade_facts.csv")[0].split(",")[10] == after
    over = fine(run("2027-01-07", day_of(ten_days)[1], begin, first.records))
    assert rows(over, "9101", "free_agents.csv") == [f"9101,8,9000000,none,,,,{after}"]
    last = fine(run("2027-01-09", day_of(ten_days, again)[1], begin, over.records))
    assert rows(last, "9101", "trade_facts.csv")[0].split(",")[10] == after


def crispin(deal, day="2026-12-28", id_="Signing 9"):
    return signed(deal, day, "9101", id_=id_, name="Crispin Dovetail")


@pytest.mark.parametrize(
    "lines",
    [
        [crispin("10-Day Contract"), crispin("10-Day Contract", "2027-01-07", "Signing 10")],
        [crispin("Two-Way Contract"), converted("2027-01-07") | {"player_id": "9101", "team": "PNH"}],
    ],
)
def test_he_takes_it_along_to_a_second_deal_without_being_a_free_agent_in_between(start, lines):
    """The log we read doesn't go back to June, so only his first row among the free agents had it."""
    row = "9101,8,9000000,none,,,,"
    begin = edited(start, f"{row}none", f"{row}RDG:2026-06-20", "free_agents.csv")
    result = fine(run(*day_of(*lines, today="2027-01-08"), begin, {}))
    assert rows(result, "9101", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-20"


def test_a_team_that_sent_only_his_rights_is_not_free_when_another_team_waives_him(start):
    """Nobody held his rights any more when we started, so the Herons, who sign and waive him, never got them."""
    row = "9101,8,9000000,none,,,,"
    begin = edited(start, f"{row}none", f"{row}RDG:2026-06-20:rights", "free_agents.csv")
    waives = moved("waive", "PNH", "2026-12-30") | {"player_id": "9101"}
    result = fine(run(*day_of(crispin("Two-Way Contract"), waives, today="2026-12-31"), begin, {}))
    assert rows(result, "9101", "free_agents.csv")[0].split(",")[-1] == "RDG:2026-06-20:waived"


def test_in_data_from_before_the_list_had_it_the_log_says_who_traded_him_away(start):
    old = list(csv.reader(io.StringIO(start["free_agents.csv"])))
    at, text = old[0].index("traded_away_by"), io.StringIO()
    csv.writer(text, lineterminator="\n").writerows([*row[:at], *row[at + 1 :]] for row in old)
    begin = start | {"free_agents.csv": text.getvalue()}
    del begin["format-free-agent-trades.txt"]
    lines = [GOATS_GOT | {"player_id": "9101"}, crispin("Two-Way Contract")]
    result = fine(run(*day_of(*lines), begin, {}))
    assert rows(result, "9101", "trade_facts.csv")[0].split(",")[10] == "LKF:2026-08-01"


def test_an_empty_cell_does_not_count_while_a_team_holds_his_draft_rights(start):
    """Then the list of draft rights says who sent them, and that is known."""
    start["free_agents.csv"] += "9301,0,,none,,,,,made up\n"
    line = signed("Two-Way Contract", player="9301", name="Caspian Thornquist")
    result = fine(run(*day_of(line), start, {}))
    assert rows(result, "9301", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:rights"


def test_a_waiver_only_our_list_knows_about_ends_the_trade_ban_too(start):
    trade = {"id": "Trade 3", "day": "2026-08-01", "kind": "trade", "team": "LKF", "player_id": "9104"}
    trade |= {"text": "Lakeport Foxes received guard Fergus Quimby from Pinewood Herons."}
    result = fine(run(*day_of(trade, signed("Two-Way Contract", player="9104")), start, {}))
    assert rows(result, "9104", "trade_facts.csv")[0].split(",")[10] == "none"
    assert ",9104," not in result.files["on_waivers.csv"]


@pytest.mark.parametrize(
    ("line", "why"),
    [
        (signed("Rookie Scale Contract"), "kind of deal"),
        (signed("Rest-of-Season Contract", player="9071"), "already plays for the Herons"),
        (signed("Two-Way Contract", player="9017"), "already plays for the Gulls"),
        (signed("Two-Way Contract", player=NEW, text="A new player to a Two-Way Contract."), "kind of deal"),
    ],
)
def test_what_the_job_cannot_work_out_goes_to_the_owner(start, line, why):
    result = run(*day_of(line), start, {})
    assert why in result.report["needs_owner"][0] and result.files == start


def test_a_signing_after_the_season_goes_to_the_owner(start):
    line = signed("Contract", "2027-04-12")
    result = run(*day_of(line, today="2027-04-12"), start, {})
    assert "regular season is over" in result.report["needs_owner"][0]


# Rare cases


def cell(files, name, start):
    """The one row of a file that starts this way."""
    (row,) = [line for line in files[name].splitlines() if line.startswith(start)]
    return row


@pytest.mark.parametrize("deal", ["10-Day Contract", "Rest-of-Season Contract"])
def test_a_new_player_can_sign_any_deal(start, deal):
    result = fine(run(*day_of(signed(deal, player=NEW, name="Rupert Ellery Jr.")), start, {}))
    assert result.files["players.csv"].endswith("9100,Rupert Ellery Jr.\n") and len(rows(result, NEW)) == 1


def test_a_two_way_player_can_be_paid_with_an_exception(start):
    """The Gulls have $5,477,000 of their bi-annual, and he costs $4,000,000 of it."""
    said = [says(player="9017", team="HCG", amount=4_000_000)]
    said += [says("exception", player="9017", team="HCG", says="bi-annual")]
    line = signed("Contract", player="9017", team="HCG")
    result = fine(run(*day_of(line, story=said, caps=said, years=2), start, {}))
    assert exception(result.files, "HCG", "bi-annual") == ("available", "1477000", "")
    unnamed = fine(run(*day_of(line, story=said[:1], caps=said[:1], years=2), start, {}))
    assert "being checked" in exception(unnamed.files, "HCG", "bi-annual")[2]


def test_signing_again_after_a_10_day_deal_is_not_a_failure_later(start):
    ten, again = signed("10-Day Contract"), signed("Rest-of-Season Contract", day="2027-01-10", id_="Signing 10")
    _, evidence = day_of(ten, again, years=4)
    first = fine(run("2027-01-08", evidence, start, {}))
    second = fine(run("2027-01-10", evidence, start, first.records))
    third = fine(run("2027-01-12", evidence, start, second.records))
    assert third.records == second.records
    assert [row.split(",")[3] for row in rows(second)] == ["waived", "active"]


def test_a_team_that_lost_its_mid_level_can_use_the_room_one(start):
    old = f"PNH,{NOW},full mid-level,available,3000000,2027-04-11,,,,"
    start = edited(start, old, f"PNH,{NOW},full mid-level,not available,,,,Lost to cap room,,", "exceptions.csv")
    start = edited(start, f"PNH,{NOW},bi-annual,available,1000001,2027-04-11,,,,made up,\n", "", "exceptions.csv")
    big = "PNH,2026-27,9069,active,6000000"
    start = edited(start, big, big.replace("6000000", "9900000"))  # so there's little room left
    said = [says(amount=3_000_000), says("exception", says="room mid-level")]
    result = fine(run(*day_of(signed("Contract"), story=said, caps=said, years=9), start, {}))
    assert cell(
        result.files, "exceptions.csv", f"PNH,{NOW},room mid-level,available,6366000"
    )  # $9,366,000 less his pay


def test_balldontlie_alone_never_settles_a_hard_cap(start):
    said = [says(season="2027-28", amount=3_619_451), says("exception", says="full mid-level")]
    day = day_of(signed("Contract"), caps=[says(amount=2_126_621)], bdl=said, years=9)
    result = fine(run(*day, start, {}))
    assert "being checked" in exception(result.files, "PNH", "full mid-level")[2]
    assert "first apron" not in "".join(line for line in result.files["hard_caps.csv"].splitlines() if "PNH" in line)


def test_sources_that_differ_on_an_option_are_pointed_out(start):
    pay = [says(amount=2_126_621), says(season="2027-28", amount=3_619_451)]
    one, other = (says("option", "2027-28", says=f"{who} option") for who in ("player", "team"))
    result = fine(run(*day_of(signed("Contract"), story=[*pay, one], caps=[*pay, other], years=9), start, {}))
    assert "Capsheets says team option" in " ".join(result.report["to_check"])


def test_a_day_that_does_not_exist_stops_the_run(start):
    said = [says("guaranteed", says="no, until 2027-02-30")]
    result = run(*day_of(signed("Contract"), bdl=said, years=9), start, {})
    assert result.records == {} and "2027-02-30" in result.report["failed"][0]


def test_his_years_and_last_pay_come_back_after_a_10_day_deal(start):
    """The day it ends has no line in the log, so that day's evidence has nothing about him."""
    _, evidence = day_of(signed("10-Day Contract", player="9102", team="RDG"))
    first = fine(run("2026-12-29", evidence, start, {}))
    result = fine(run("2027-01-07", evidence, start, first.records))
    assert cell(result.files, "free_agents.csv", "9102,").startswith("9102,1,1357763,none,")


def test_a_waived_player_keeps_what_he_was_paid_last_season(start):
    start = edited(
        start,
        "9073,yes,0,0,no,none,,none,no,none,none,,,",
        "9073,yes,0,0,no,none,,none,no,none,none,,2000000,",
        "trade_facts.csv",
    )
    waived = {"id": "Waive 8", "day": "2026-12-28", "kind": "waive", "team": "PNH", "player_id": "9073", "text": "x"}
    result = fine(run(*day_of(waived, years=5), start, {}))
    assert cell(result.files, "free_agents.csv", "9073,").startswith("9073,5,2000000,")


def test_a_signing_brings_his_years_in_the_league(start):
    """Dovetail has 8 on the list of free agents. That one counts, not what the day's sources say."""
    result = fine(run(*day_of(signed("Two-Way Contract", player="9101"), years=5), start, {}))
    assert cell(result.files, "trade_facts.csv", "9101,").split(",")[14] == "8"
    assert result.report["to_check"] == []


def test_years_from_one_source_stay_marked_when_he_signs_and_when_he_is_waived(start):
    start = edited(start, "9101,8,", '9101,"8, only Dunks and Threes",', "free_agents.csv")
    deal = signed("Two-Way Contract", player="9101")
    result = fine(run(*day_of(deal), start, {}))
    assert ',"8, only Dunks and Threes",' in cell(result.files, "trade_facts.csv", "9101,")
    waived = {"id": "Waive 8", "day": "2026-12-29", "kind": "waive", "team": "PNH", "player_id": "9101", "text": "x"}
    result = fine(run(*day_of(deal, waived, today="2026-12-30"), start, {}))
    assert cell(result.files, "free_agents.csv", "9101,").startswith('9101,"8, only Dunks and Threes",')


def test_years_from_one_source_set_his_pay_once_the_day_has_them_too(start):
    """The Goats can only pay him the minimum, and nobody printed how much."""
    marked = edited(start, "9101,8,", '9101,"8, only Dunks and Threes",', "free_agents.csv")

    def pay(files, years):
        return fine(run(*day_of(signed("Contract", team="RDG", player="9101"), years=years), files, {})).report[
            "changed"
        ]

    assert pay(marked, 8) == pay(start, None) != pay(marked, None)


def test_a_signing_of_someone_whose_years_nobody_has_asks_for_them(start):
    result = fine(run(*day_of(signed("Two-Way Contract")), start, {}))
    assert ["has been in the league" in what for what in result.report["to_check"]] == [True]


def test_a_waived_player_takes_his_years_to_the_free_agent_list(start):
    waived = {"id": "Waive 8", "day": "2026-12-28", "kind": "waive", "team": "HCG", "player_id": "9014", "text": "x"}
    result = fine(run(*day_of(waived, years=5), start, {}))
    assert cell(result.files, "free_agents.csv", "9014,").startswith("9014,7,3000000,2026-12-28,2026-12-30,")


def test_raises_that_are_not_allowed_are_never_confirmed(start):
    """From $2,000,000 for 105 of 174 days, which is $3,314,286 for a whole season, to $9,000,000."""
    pay = [says(amount=2_000_000), says(season="2027-28", amount=9_000_000)]
    result = fine(run(*day_of(signed("Contract"), story=pay, caps=pay, years=2), start, {}))
    assert {row.split(",", 9)[9] for row in rows(result)} == {"news story,new deal"}
    assert any("8%" in one for one in result.report["to_check"])


def test_a_total_nobody_split_gives_our_estimate(start):
    """105 of 174 days of S and then 1.08 of S come to $5,200,000, so S is $3,088,898."""
    said = [says("total", amount=5_200_000, seasons=2)]
    result = fine(run(*day_of(signed("Contract"), story=said, caps=said, years=2), start, {}))
    pay = [int(row.split(",")[4]) for row in rows(result)]
    assert sum(pay) == 5_200_000 and abs(pay[1] - 3_336_010) <= 2
    assert all(row.endswith("our estimate,new deal") for row in rows(result))


def test_a_total_and_the_first_season_give_the_rest(start):
    """$1,800,000 for 105 of 174 days is $2,982,857 for a whole season. Raises of 5% of that give the total."""
    said = [says(amount=1_800_000), says("total", amount=8_213_143, seasons=3)]
    result = fine(run(*day_of(signed("Contract"), story=said, caps=said, years=2), start, {}))
    assert [row.split(",")[4] for row in rows(result)] == ["1800000", "3132000", "3281143"]


def test_bird_rights_and_a_big_raise_mean_a_wait_until_january_15(start):
    """Signed in October, so three months is over by then. He made $1,000,000 last season."""
    start = held(start, "PNH")
    start = edited(start, '"as_of": "2026-12-26"', '"as_of": "2026-10-01"', "league.json")
    for name in ("hard_caps.csv", "trade_facts.csv"):
        kept = [line for line in start[name].splitlines(keepends=True) if "2026-1" not in line]
        start = start | {name: "".join(kept)}
    start = edited(start, "9106,12,", "9074,9,1000000,none,,,,none,made up\n9106,12,", "free_agents.csv")
    said = [says(amount=4_000_000), says("exception", says="bird rights")]
    line = signed("Contract", day="2026-10-02")
    result = fine(run(*day_of(line, story=said, caps=said, years=9, today="2026-10-03"), start, {}))
    assert rows(result, name="trade_facts.csv")[0].split(",")[5:7] == ["2027-01-15", "T11"]
    result = fine(run(*day_of(line, story=said[:1], caps=said[:1], years=9, today="2026-10-03"), start, {}))
    assert rows(result, name="trade_facts.csv")[0].split(",")[5:7] == ["", ""]
    assert any("20%" in one for one in result.report["to_check"])


@pytest.mark.parametrize(
    ("pays", "last", "won", "wait", "asked"),
    [
        (57_736_350, "48000000", True, ["2027-10-02", "T12"], False),
        (49_488_300, "48000000", True, ["2027-01-02", "T11"], False),  # what nine years give anyone
        (52_500_000, "50000000", True, ["2027-01-02", "T11"], False),  # 105% of his last pay
        (52_500_000, "", True, ["", ""], True),  # it could be 105% of that too
        (57_000_000, "48000000", False, ["2027-01-02", "T11"], True),  # then something here is wrong
        (None, "48000000", True, ["", ""], True),
    ],
)
def test_a_deal_that_awards_made_bigger_means_a_wait_of_a_year(start, pays, last, won, wait, asked):
    """Signed in October with nine years in the league, after he was MVP (CBA VII 8(f)(ii))."""
    start = edited(held(start, "PNH"), "9074,non-bird", "9074,full bird", "holds.csv")
    start = edited(start, '"as_of": "2026-12-26"', '"as_of": "2026-10-01"', "league.json")
    for name in ("hard_caps.csv", "trade_facts.csv"):
        kept = [line for line in start[name].splitlines(keepends=True) if "2026-1" not in line]
        start = start | {name: "".join(kept)}
    start = edited(start, "9106,12,", f"9074,9,{last},none,,,,none,made up\n9106,12,", "free_agents.csv")
    start = edited(start, "9101,yes,", "9074,yes,made up\n9101,yes,", "team_changes.csv")
    if won:
        start = edited(start, "2025-26,MVP,9033", "2025-26,MVP,9074", "awards.csv")
    said = [says(amount=pays)] if pays else []
    line = signed("Contract", day="2026-10-02")
    result = fine(run(*day_of(line, story=said, caps=said, years=9, today="2026-10-03"), start, {}))
    assert rows(result, name="trade_facts.csv")[0].split(",")[5:7] == wait
    assert any("rule T12" in one for one in result.report["to_check"]) == asked


def test_a_new_deal_ends_the_trade_that_came_before_it(start):
    """The Foxes traded Coalbrook to the Herons in February and that deal ran out. The Herons waiving him from this new
    one doesn't stop the Foxes (rule L13)."""
    start = edited(start, "9064,LKF,PNH", "9074,LKF,PNH,2026-02-03,,,made up\n9064,LKF,PNH", "last_trades.csv")
    result = fine(run(*day_of(signed("Two-Way Contract")), start, {}))
    assert "\n9074," not in result.files["last_trades.csv"] and "\n9064," in result.files["last_trades.csv"]


def test_the_end_of_a_10_day_deal_that_was_undone_stays_out(start):
    day = day_of(signed("10-Day Contract"), caps=[says(amount=140_771)], years=4, today="2027-01-08")
    ended = run(*day, start, {})
    (move,) = json.loads(ended.records["2027-01-07"])["moves"]
    left = {day: text for day, text in ended.records.items() if day != "2027-01-07"}
    again = run(*day, start, left, dict.fromkeys(names_of(move), "2027-01-08"))
    assert again.records == left and again.report["failed"] == again.report["needs_owner"] == []


def test_a_season_nobody_can_price_is_still_open(start):
    """The total doesn't fit the first season, so the later ones have no amount at all."""
    said = [says(amount=1_800_000), says("total", amount=30_000_000, seasons=3)]
    result = fine(run(*day_of(signed("Contract"), story=said, caps=said, years=2), start, {}))
    blank = [row for row in rows(result) if row.split(",")[4] == ""]
    told = [fact for fact in result.report["open"][0]["facts"] if "no amount yet" in fact]
    assert len(told) == len(blank) > 0


def test_draft_rights_the_log_leaves_out_stay_when_a_two_way_deal_becomes_a_regular_one(start):
    (row,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith("9017,")]
    cells = row.split(",")
    changed = ",".join([*cells[:10], "RDG:2026-06-24:rights LKF:2026-08-01", *cells[11:]])
    trade = moved("trade", "HCG", "2026-08-01", "Harbor City Gulls received Ignatius Birdsong from Lakeport Foxes.")
    day = day_of(trade | {"player_id": "9017"}, converted())
    result = fine(run(*day, edited(start, row, changed, "trade_facts.csv"), {}))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:rights LKF:2026-08-01"


@pytest.mark.parametrize(
    ("cell", "waived_by", "after"),
    [
        ("PNH:2026-06-24", "LKF", "PNH:2026-06-24:waived"),  # the job reads the log from July 1, so it can't see June
        ("PNH:2026-06-24:rights", "LKF", "PNH:2026-06-24:waived"),
        ("PNH:2026-06-24:rights", "HCG", "none"),  # they sent his rights to the team that waived him
        ("PNH:2026-06-24", "", "PNH:2026-06-24"),
    ],
)
def test_trades_the_log_leaves_out_still_count_when_he_signs_again(start, cell, waived_by, after):
    """The Gulls had him first. If the Foxes waived him, the Gulls traded him there, so they are free."""
    (row,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith("9017,")]
    cells = row.split(",")
    begin = edited(start, row, ",".join([*cells[:10], cell, *cells[11:]]), "trade_facts.csv")
    begin["last_trades.csv"] += "9017,PNH,HCG,2026-06-24,,,made up\n"
    signs = moved("signing", "HCG", "2026-07-08", "Signed.")
    traded = moved("trade", "LKF", "2026-08-01", "Lakeport Foxes received Ignatius Birdsong from Harbor City Gulls.")
    lines = [signs, *([traded] if waived_by == "LKF" else [])]
    if waived_by:
        lines += [moved("waive", waived_by, "2026-12-20")]
    lines = [line | {"player_id": "9017"} for line in lines]
    result = fine(run(*day_of(*lines, converted()), begin, {}))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == after


def test_what_a_person_filled_in_stays_when_a_two_way_deal_becomes_a_regular_one(start):
    """We started without knowing who traded him away. Then somebody looked it up."""
    begin = edited(
        start, "9017,no,0,0,no,none,,none,no,none,none,", "9017,no,0,0,no,none,,none,no,none,,", "trade_facts.csv"
    )
    fact = {"file": "trade_facts.csv", "change": {"player_id": "9017"}, "from": {"traded_away_by": ""}}
    fact |= {"to": {"traded_away_by": "RDG:2026-06-24:rights"}, "state": "confirmed", "rule": "L13"}
    fact |= {"sources": ["https://a.example/1", "https://b.example/2"], "checked": "2026-12-27"}
    move = {"what": "Who traded him away", "official": ["https://a.example/1"], "facts": [fact]}
    records = {"2026-12-27": json.dumps({"moves": [move]})}
    result = fine(run(*day_of(converted()), begin, records))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:rights"


def rights(*trades, player=NEW):
    """Trades of a player's draft rights, as a person wrote them down. The log and the roster pages leave them out."""
    keys = ("team", "traded_to", "day")
    return {"rights_trades": [{"player_id": player} | dict(zip(keys, trade, strict=True)) for trade in trades]}


DRAFT_NIGHT = (("HCG", "LKF", "2026-06-24"), ("LKF", "PNH", "2026-06-24"))


def test_every_team_that_sent_his_draft_rights_is_named_when_a_draftee_signs(start):
    today, evidence = day_of(signed("Two-Way Contract", player=NEW, name="Rupert Ellery Jr."))
    result = fine(run(today, evidence | rights(*DRAFT_NIGHT), start, {}))
    (row,) = rows(result, NEW, "trade_facts.csv")
    assert row.split(",")[10] == "HCG:2026-06-24:rights LKF:2026-06-24:rights"  # not the Herons, who have him


@pytest.mark.parametrize(
    ("trades", "after"),
    [
        (DRAFT_NIGHT, "HCG:2026-06-24:waived"),  # only the Foxes sent his rights to the team that waived him
        ((("HCG", "LKF", "2026-06-13"), DRAFT_NIGHT[1]), "none"),  # the last Finals game was that day
    ],
)
def test_draft_rights_count_when_a_draftee_was_waived_and_signs_again(start, trades, after):
    first = moved("signing", "PNH", "2026-07-08", "Signed.") | {"player_id": NEW}
    waived = moved("waive", "PNH", "2026-12-20") | {"player_id": NEW}
    again = signed("Two-Way Contract", player=NEW, name="Rupert Ellery Jr.", team="RDG", id_="Signing 10")
    today, evidence = day_of(first, waived, again)
    result = fine(run(today, evidence | rights(*trades), start, {}))
    assert rows(result, NEW, "trade_facts.csv")[0].split(",")[10] == after


def test_who_got_his_rights_first_counts_for_a_player_we_started_with(start):
    """The Goats sent his rights to the Foxes, who sent them to the Gulls. Then the Gulls waived him."""
    (row,) = [line for line in start["trade_facts.csv"].splitlines() if line.startswith("9017,")]
    cells = row.split(",")
    both = ",".join([*cells[:10], "RDG:2026-06-24:rights LKF:2026-06-24:rights", *cells[11:]])
    lines = [moved("signing", "HCG", "2026-07-08", "Signed."), moved("waive", "HCG", "2026-12-20"), converted()]
    today, evidence = day_of(*[line | {"player_id": "9017"} for line in lines])
    begin = edited(start, row, both, "trade_facts.csv")
    trade = rights(("RDG", "LKF", "2026-06-24"), player="9017")
    result = fine(run(today, evidence | trade, begin, {}))
    assert rows(result, "9017", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:waived"


@pytest.mark.parametrize("wrong", [{"day": "June 24"}, {"team": ""}, {"traded_to": None}])
def test_a_rights_trade_that_is_not_written_right_stops_the_run(start, wrong):
    today, evidence = day_of(signed("Two-Way Contract"))
    trade = rights(DRAFT_NIGHT[0])["rights_trades"][0] | wrong
    result = run(today, evidence | {"rights_trades": [trade]}, start, {})
    assert "a trade of draft rights needs" in result.report["failed"][0] and not result.records


HIS_ROW = "9301,PNH,2024,40,2026-06-24,,,RDG:2026-06-24:rights,made up"


@pytest.mark.parametrize("listed", [True, False])
def test_a_draftee_from_an_older_draft_who_signs_leaves_the_draft_rights_list(start, listed):
    """The Goats sent his rights to the Herons on draft night. A person wrote that in his row, or in the list too."""
    today, evidence = day_of(signed("Two-Way Contract", player="9301", name="Caspian Thornquist"))
    told = rights(("RDG", "PNH", "2026-06-24"), player="9301") if listed else {}
    result = fine(run(today, evidence | told, start, {}))
    assert not rows(result, "9301", "draft_rights.csv") and HIS_ROW in start["draft_rights.csv"]
    assert rows(result, "9301", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:rights"


def test_every_team_in_his_row_is_named_in_order(start):
    chain = HIS_ROW.replace("RDG:2026-06-24", "HCG:2026-06-20:rights RDG:2026-06-24")
    today, evidence = day_of(signed("Two-Way Contract", player="9301", name="Caspian Thornquist"))
    result = fine(run(today, evidence, edited(start, HIS_ROW, chain, "draft_rights.csv"), {}))
    assert rows(result, "9301", "trade_facts.csv")[0].split(",")[10] == "HCG:2026-06-20:rights RDG:2026-06-24:rights"


def test_who_sent_his_rights_is_kept_when_his_two_way_deal_becomes_a_regular_one(start):
    """His row in draft_rights.csv went when he signed."""
    today, evidence = day_of(signed("Two-Way Contract", player="9301", name="Caspian Thornquist"))
    first = fine(run(today, evidence, start, {}))
    text = "Pinewood Herons converted the contract of forward Caspian Thornquist to an NBA Contract."
    change = {"id": "ContractConverted 5", "day": "2026-12-29", "kind": "conversion", "team": "PNH"}
    both = [
        signed("Two-Way Contract", player="9301", name="Caspian Thornquist"),
        change | {"player_id": "9301", "text": text},
    ]
    claim = says(player="9301", amount=819_340)
    result = fine(run(*day_of(*both, caps=[claim], years=0, today="2026-12-30"), start, first.records))
    assert rows(result, "9301", "trade_facts.csv")[0].split(",")[10] == "RDG:2026-06-24:rights"


def test_a_team_that_did_not_have_his_rights_signing_him_is_asked_about(start):
    line = signed("Two-Way Contract", player="9301", name="Caspian Thornquist", team="HCG")
    asked = run(*day_of(line), start, {}).report["to_check"]
    assert any("We had his draft rights with the Pinewood Herons" in ask or "with the Herons" in ask for ask in asked)
