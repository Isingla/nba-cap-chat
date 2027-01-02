"""Saved days with a trade go through the daily job. Nothing here goes online.

Expected dollars are worked out by hand from the rules: a team that isn't over the first apron after the trade can take
back 125% plus $250,000 (T1), what it sends beyond what it gets is a trade exception for a year (T3), and a trade bonus
counts by the days left of the season's 174 (T9). The made-up league's teams are HCG Gulls, HCM Miners, LKF Foxes, RDG
Goats and PNH Herons.
"""

import csv
import json

import pytest
from conftest import LEAGUE, NO_CASH_YET

from nba_cap import daily_again
from nba_cap.daily import run

LOG, NEWS = "https://log.example/moves", "https://news.example/trade"
FAIRWEATHER, WHITLOCK, FOX, CHEAP = "9006", "9053", "9037", "9057"  # $12M Gull, $13M Goat, $17M Fox, $2,837,738 Goat
COALBROOK = "9074"  # an exception the Gulls already have is from trading him
PICK = "0"
DAY = "2026-12-28"


@pytest.fixture
def start():
    return {path.name: path.read_text(encoding="utf-8") for path in LEAGUE.iterdir()}


def edited(files, name, old, new):
    assert files[name].count(old) == 1
    return files | {name: files[name].replace(old, new)}


def got(player, giver, team, id_="Trade 5", day=DAY):
    """One line of the log: team got this player or pick from giver."""
    text = f"{team} received {player} from {giver}."
    return {"id": id_, "day": day, "kind": "trade", "team": team, "player_id": player, "text": text, "from": giver}


def exception(team, player, amount):
    return {"player_id": player, "team": team, "season": "2026-27", "what": "trade exception", "amount": amount}


def pay(team, player, amount, season="2026-27"):
    return {"player_id": player, "team": team, "season": season, "what": "salary", "amount": amount}


def pick(team, year, round_, giver, taker):
    return {"what": "pick", "team": team, "year": year, "round": round_, "from": giver, "to": taker}


def saved(*log, story=(), caps=(), day="2026-12-29"):
    """caps is each team's Capsheets page: its exceptions, and the apron it shows. The players who came are on it too,
    or it's a page from before the trade and counts for nothing."""
    caps = dict(caps)
    pages = [
        {"source": "Capsheets", "link": f"https://caps.example/{team}", "team": team, "rows": rows, "locked": locked}
        for team, (rows, locked) in caps.items()
    ]
    stories = [{"link": NEWS, "claims": list(story)}] if story else []
    return day, {"log": {"link": LOG, "lines": list(log)}, "stories": stories, "pages": pages}


def rows(result, name, **where):
    return [row for row in csv.DictReader(result.files[name].splitlines()) if where.items() <= row.items()]


def teams_of(result, player):
    return {row["team"] for row in rows(result, "salaries.csv", player_id=player)}


def new_exceptions(result, team):
    found = rows(result, "exceptions.csv", team=team, exception="trade")
    return {row["detail"]: (row["amount"], row["expires"], bool(row["unclear"])) for row in found}


def facts(result, name, day=DAY):
    (move,) = json.loads(result.records[day])["moves"]
    return [fact for fact in move["facts"] if fact["file"] == name]


def done(result):
    assert result.report["failed"] == result.report["needs_owner"] == []
    (changed,) = result.report["changed"]
    return changed


SWAP = (got(WHITLOCK, "RDG", "HCG"), got(FAIRWEATHER, "HCG", "RDG"))


FOR_A_PICK = (got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG"))


GOATS_GOT = pay("RDG", FAIRWEATHER, 12_000_000)
LEFT = {"RDG": ([GOATS_GOT, exception("RDG", WHITLOCK, 1_000_000)], "none")}


def test_a_two_team_trade(start):
    result = run(*saved(*SWAP, caps=LEFT), start, {})
    changed = done(result)
    assert changed["what"] == (
        "In a trade, the Gulls sent Jasper Fairweather to the Goats, and the Goats sent Abner Whitlock to the Gulls"
    )
    assert sorted(changed["teams"]) == ["HCG", "RDG"]
    assert (teams_of(result, FAIRWEATHER), teams_of(result, WHITLOCK)) == ({"RDG"}, {"HCG"})
    # The Goats sent $1,000,000 more than they got.
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("1000000", "2027-12-28", False)
    # The Gulls took back more than they sent.
    lock = rows(result, "hard_caps.csv", team="HCG", rule_id="T1")
    assert [(row["hard_cap"], row["date"]) for row in lock] == [("first apron", DAY)]
    for player, giver in ((FAIRWEATHER, "HCG"), (WHITLOCK, "RDG")):
        (row,) = rows(result, "trade_facts.csv", player_id=player)
        assert (row["traded_away_by"], row["combine_from"]) == (f"{giver}:{DAY}", "2027-02-28")
    (move,) = json.loads(result.records[DAY])["moves"]
    assert move["log"] == ["Trade 5"] and {fact["state"] for fact in move["facts"]} == {"confirmed"}


def test_after_the_regular_season_the_lock_is_there_for_next_season_too(start):
    """Rule L1. The Gulls need the bigger matching rule, as above."""
    start = edited(start, "league.json", "2026-12-26", "2027-05-03")
    for row in ("HCG,2026-27,9006,active,12000000", "RDG,2026-27,9053,active,13000000"):
        later = row.replace("2026-27", "2027-28") + ",0,0,,yes,,,made up\n"
        start = edited(start, "salaries.csv", row, later + row)
    start["postseason.csv"] += "".join(f"{team},2026-27,missed,,,,made up\n" for team in ("HCG", "RDG"))
    day = "2027-05-04"
    log = got(WHITLOCK, "RDG", "HCG", day=day), got(FAIRWEATHER, "HCG", "RDG", day=day)
    result = run(*saved(*log, caps=LEFT, day="2027-05-05"), start, {})
    done(result)
    locks = [(r["season"], r["hard_cap"], r["date"]) for r in rows(result, "hard_caps.csv", team="HCG", rule_id="T1")]
    assert locks == [("2026-27", "first apron", day), ("2027-28", "first apron", day)]


def test_the_last_trade_is_the_one_that_brought_him_here(start):
    start["last_trades.csv"] += f"{FAIRWEATHER},PNH,HCG,2026-02-01,,,made up\n{FAIRWEATHER},LKF,RDG,2026-01-20,"
    start["last_trades.csv"] += "2026-01-25,2026-27,made up\n"
    found = rows(run(*saved(*SWAP), start, {}), "last_trades.csv", player_id=FAIRWEATHER)
    assert [(row["team"], row["traded_to"], row["day"], row["waived"]) for row in found] == [
        ("LKF", "RDG", "2026-01-20", "2026-01-25"),  # that team waived him, so it still counts
        ("HCG", "RDG", DAY, ""),
    ]


def injured(start, player, amount=6_000_000, status="available"):
    """The Goats have an injured player exception. Rule L15."""
    row = f"RDG,2026-27,disabled player,{status},{amount},2027-03-10,,,,made up,{player}\n"
    return start | {"exceptions.csv": start["exceptions.csv"] + row}


def his_exception(result):
    (row,) = rows(result, "exceptions.csv", team="RDG", exception="disabled player")
    return row["status"], row["amount"], row["detail"], row["unclear"]


@pytest.mark.parametrize("status", ["available", "asked for"])
def test_trading_the_injured_player_ends_the_exception_for_him(start, status):
    """$6,000,000 is too little for Fairweather, so they didn't use it."""
    result = run(*saved(*SWAP, caps=LEFT), injured(start, WHITLOCK, status=status), {})
    done(result)
    assert his_exception(result) == ("not available", "", "Lost when Abner Whitlock was traded", "")
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("1000000", "2027-12-28", False)


@pytest.mark.parametrize(("pay", "sure"), [(3_290_000, True), (3_455_517, False)])
def test_room_that_needs_a_smaller_hold_is_for_a_person(start, pay, sure):
    """Rule M6. With the pick's whole hold of $960,000 the Herons can take $3,290,000 on February 8."""
    start = edited(start, "league.json", "2026-12-26", "2027-02-07")
    start = edited(start, "salaries.csv", "RDG,2026-27,9055,active,4000000", f"RDG,2026-27,9055,active,{pay}")
    held = "PNH,2026-27,9074,first-round pick,800000,,,,,made up"
    start = edited(start, "holds.csv", "PNH,2026-27,,none,,,,,,made up", held)
    log = got("9055", "RDG", "PNH", day="2027-02-08"), got(PICK, "PNH", "RDG", day="2027-02-08")
    result = run(*saved(*log, day="2027-02-09"), start, {})
    found = rows(result, "exceptions.csv", team="PNH", exception="full mid-level")
    assert [(row["status"], bool(row["unclear"])) for row in found] == [
        ("not available", False) if sure else ("available", True)
    ]


def test_one_that_took_a_player_in_is_used_up_whole(start):
    """Fairweather goes into it, so the Goats keep all of Whitlock's $13,000,000, as the site prints."""
    caps = {"RDG": ([GOATS_GOT, exception("RDG", WHITLOCK, 13_000_000)], "none")}
    result = run(*saved(*SWAP, caps=caps), injured(start, CHEAP, 12_500_000), {})
    done(result)
    assert his_exception(result) == ("used up", "0", "", "")
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"][0] == "13000000"


def test_one_that_the_team_did_not_use_stays_as_it_was(start):
    result = run(*saved(*SWAP, caps=LEFT), injured(start, CHEAP, 12_500_000), {})
    done(result)
    assert his_exception(result) == ("available", "12500000", "", "")


def test_nobody_can_count_on_it_while_we_do_not_know_who_it_is_for(start):
    result = run(*saved(*SWAP, caps=LEFT), injured(start, ""), {})
    done(result)
    status, amount, _, unclear = his_exception(result)
    assert (status, amount) == ("available", "6000000") and "doesn't say who that is" in unclear
    again = run(*saved(*SWAP, caps=LEFT), injured(start, ""), result.records)
    assert again.records == result.records


def test_it_is_gone_too_if_it_could_have_been_used_in_the_trade_he_left_in(start):
    """Nobody has settled if that's allowed. Either way nothing is left of it."""
    result = run(*saved(*SWAP), injured(start, WHITLOCK, 12_500_000), {})
    done(result)
    assert his_exception(result)[0::3] == ("not available", "")


def test_a_team_with_two_of_them_loses_the_right_one(start):
    start = injured(injured(start, CHEAP, 12_500_000), WHITLOCK)
    result = run(*saved(*SWAP, caps=LEFT), start, {})
    done(result)
    found = rows(result, "exceptions.csv", team="RDG", exception="disabled player")
    assert [(row["status"], row["injured_player"]) for row in found] == [
        ("available", CHEAP),
        ("not available", WHITLOCK),
    ]


def test_an_injured_player_exception_he_does_not_fit_in_leaves_no_doubt_about_another_one(start):
    """Cheap is paid $2,837,738, so he only fits in the Gulls' $6,500,000. They have one for an injured player too."""
    row = "HCG,2026-27,disabled player,available,1000000,2027-03-10,,,,made up,9009\n"
    start = start | {"exceptions.csv": start["exceptions.csv"] + row}
    result = run(*saved(*FOR_A_PICK), start, {})
    without = run(
        *saved(got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG")),
        start | {"exceptions.csv": start["exceptions.csv"].replace(row, "")},
        {},
    )
    assert new_exceptions(result, "HCG") == new_exceptions(without, "HCG")


def test_whose_exception_was_used_is_not_known_so_what_he_leaves_is_not_either(start):
    row = "RDG,2026-27,disabled player,used up,0,2027-03-10,,,,made up,\n"
    result = run(*saved(*FOR_A_PICK), start | {"exceptions.csv": start["exceptions.csv"] + row}, {})
    (made,) = [
        row
        for text, row in new_exceptions(result, "RDG").items()
        if text.startswith("Made by trading Cormac Quillfeather")
    ]
    assert made[2]


def test_one_that_may_be_used_up_is_gone_with_the_injured_player(start):
    """What he leaves isn't sure: nothing, if the team did use it."""
    row = f"RDG,2026-27,disabled player,used up,0,2027-03-10,,,It may not be used,made up,{CHEAP}\n"
    result = run(*saved(*FOR_A_PICK), start | {"exceptions.csv": start["exceptions.csv"] + row}, {})
    (found,) = rows(result, "exceptions.csv", team="RDG", exception="disabled player")
    assert (found["status"], found["unclear"]) == ("used up", "")
    (made,) = [
        row
        for text, row in new_exceptions(result, "RDG").items()
        if text.startswith("Made by trading Cormac Quillfeather")
    ]
    assert made[2]


def test_a_person_looks_if_his_pay_may_bring_nobody_back(start):
    row = "RDG,2026-27,disabled player,used up,0,2027-03-10,,,,made up,\n"
    result = run(*saved(*SWAP), start | {"exceptions.csv": start["exceptions.csv"] + row}, {})
    assert any("How the salaries match for the Goats" in line for line in result.report["to_check"])


def test_a_record_from_before_the_injured_player_was_in_it_is_the_same():
    old = {"file": "exceptions.csv", "add": {"team": "RDG", "amount": 5}, "state": "confirmed"}
    new = old | {"add": {"team": "RDG", "amount": 5, "injured_player": ""}}
    open_ = {"file": "exceptions.csv", "add": {"team": "HCG", "amount": 7}, "state": daily_again.CHECKING}
    settled = open_ | {"state": "confirmed"}
    assert daily_again._better({"facts": [old, open_]}, {"facts": [new, settled]})


def test_an_exception_no_site_shows_yet_is_our_estimate(start):
    result = run(*saved(*SWAP), start, {})
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("1000000", "2027-12-28", True)
    others = [fact for fact in json.loads(result.records[DAY])["moves"][0]["facts"] if "add" not in fact]
    assert {fact["state"] for fact in others} == {"confirmed"}  # so nothing else waits for it


def test_the_same_day_twice_changes_nothing_the_second_time(start):
    first = run(*saved(*SWAP), start, {})
    second = run(*saved(*SWAP), start, first.records)
    assert (second.records, second.files) == (first.records, first.files)
    assert second.report["changed"] == second.report["needs_owner"] == second.report["failed"] == []


def test_undoing_it_gives_the_old_data_back(start):
    records = run(*saved(*SWAP), start, {}).records
    records[DAY] = json.dumps({"moves": []})
    result = run(*saved(got(WHITLOCK, "RDG", "HCG", day="2026-11-01")), start, records)
    assert (teams_of(result, FAIRWEATHER), teams_of(result, WHITLOCK)) == ({"HCG"}, {"RDG"})


def test_a_three_team_trade_is_one_trade(start):
    log = got(FAIRWEATHER, "HCG", "RDG"), got(WHITLOCK, "RDG", "LKF"), got(FOX, "LKF", "HCG")
    caps = LEFT | {"LKF": ([pay("LKF", WHITLOCK, 13_000_000), exception("LKF", FOX, 4_000_000)], "first apron")}
    result = run(*saved(*log, caps=caps), start, {})
    assert sorted(done(result)["teams"]) == ["HCG", "LKF", "RDG"]
    assert [teams_of(result, player) for player in (FAIRWEATHER, WHITLOCK, FOX)] == [{"RDG"}, {"LKF"}, {"HCG"}]
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to LKF"][0] == "1000000"
    (made,) = [text for text in new_exceptions(result, "LKF") if text.endswith("to HCG")]
    assert new_exceptions(result, "LKF")[made] == ("4000000", "2027-12-28", False)
    assert rows(result, "hard_caps.csv", team="HCG", rule_id="T1")


def test_a_trade_with_a_pick_the_log_does_not_name(start):
    caps = {
        "HCG": ([pay("HCG", CHEAP, 2_837_738), exception("HCG", COALBROOK, 3_662_262)], "first apron"),
        "RDG": ([pay("RDG", WHITLOCK, 13_000_000), exception("RDG", CHEAP, 2_837_738)], "none"),
    }
    result = run(*saved(got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG"), caps=caps), start, {})
    changed = done(result)
    # The player's side is settled. The Gulls' $6,500,000 exception paid for his $2,837,738.
    assert teams_of(result, CHEAP) == {"HCG"}
    assert new_exceptions(result, "HCG")["Made by trading Dexter Coalbrook"] == ("3662262", "2027-02-05", False)
    assert new_exceptions(result, "RDG")[made_by(result, CHEAP, "HCG")] == ("2837738", "2027-12-28", False)
    assert rows(result, "hard_caps.csv", team="HCG", rule_id="T3")
    # Every pick the Gulls could have sent is open, and none is on two teams.
    (second,) = rows(result, "picks.csv", team="HCG", year="2027", round="2")
    assert (second["owner"], second["could_go_to"]) == ("", "HCG RDG")
    assert "Gulls" in second["unclear"] and "Goats" in second["unclear"]
    assert not [row for row in rows(result, "picks.csv") if row["owner"] and row["could_go_to"]]
    assert rows(result, "picks.csv", team="HCG", year="2027", round="1")[0]["owner"] == "RDG"  # not theirs to send
    assert any("draft consideration" in one and "swap" in one for one in result.report["to_check"])
    assert any(part["state"] == "being checked" for part in changed["parts"])


def made_by(result, player, to):
    (row,) = rows(result, "players.csv", player_id=player)
    return f"Made by trading {row['name']} to {to}"


def test_a_pick_that_a_story_names_is_the_only_one_open(start):
    log = got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG")
    result = run(*saved(*log, story=[pick("HCG", 2027, 2, "HCG", "RDG")]), start, {})
    done(result)
    before = {(r["team"], r["year"], r["round"]): r for r in csv.DictReader(start["picks.csv"].splitlines())}
    moved = [r for r in rows(result, "picks.csv") if r["owner"] != before[r["team"], r["year"], r["round"]]["owner"]]
    assert [(r["team"], r["year"], r["round"], r["could_go_to"]) for r in moved] == [("HCG", "2027", "2", "HCG RDG")]
    assert facts(result, "picks.csv")[0]["sources"] == [NEWS]


def test_who_put_the_terms_on_a_traded_pick_is_not_known_until_someone_reads_them(start):
    """Rule P5 asks that before a team adds protection. Before the trade we knew that nobody had."""
    log = got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG")
    result = run(*saved(*log, story=[pick("HCG", 2028, 1, "HCG", "RDG")]), start, {})
    done(result)
    (change,) = facts(result, "picks.csv")
    assert (change["from"]["once_owned"], change["to"]["once_owned"]) == ("none", "")
    assert rows(result, "picks.csv", team="HCG", year="2028", round="1")[0]["once_owned"] == ""
    assert any("once_owned in picks.csv" in one for one in result.report["to_check"])


def test_a_record_from_before_the_column_still_gets_its_amounts_confirmed():
    """Only once_owned is new in the pick's change. It says nobody has read the terms, as the record did already."""
    row = {"team": "HCM", "year": 2027, "round": 1}
    was = {
        "file": "picks.csv",
        "change": row,
        "from": {"unclear": ""},
        "to": {"unclear": "why"},
        "state": daily_again.CHECKING,
    }
    now = was | {"from": {"unclear": "", "once_owned": "none"}, "to": {"unclear": "why", "once_owned": ""}}
    made = {"file": "exceptions.csv", "add": {"team": "RDG", "amount": 2837738}}
    old = {"facts": [was, made | {"state": daily_again.CHECKING}]}
    assert daily_again._better(old, {"facts": [now, made | {"state": "confirmed"}]})
    filled = {"facts": [now | {"to": {"unclear": "why", "once_owned": "RDG:1-16"}}, old["facts"][1]]}
    assert not daily_again._better(filled, {"facts": [now, made | {"state": "confirmed"}]})  # a person's answer stays
    other = now | {"change": row | {"team": "HCG"}}
    assert not daily_again._better(old, {"facts": [now, other, made | {"state": "confirmed"}]})


def test_a_named_pick_the_team_does_not_have_is_not_believed(start):
    log = got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG")
    result = run(*saved(*log, story=[pick("RDG", 2027, 2, "HCG", "RDG")]), start, {})
    assert any("our data doesn't give them" in one for one in result.report["to_check"])


def test_an_open_first_that_moves_drops_its_linked_row(start):
    log = got(CHEAP, "RDG", "HCG"), got(PICK, "HCG", "RDG")
    result = run(*saved(*log), start, {})
    assert "HCG-2028 LKF-2028" in start["linked_firsts.csv"]
    assert "HCG-2028 LKF-2028" not in result.files["linked_firsts.csv"]


@pytest.fixture
def bonus(start):
    """Fairweather's trade bonus is 10% of his $12,000,000."""
    return edited(start, "trade_facts.csv", "9006,no,0,0,", "9006,no,0,10,")


# December 28 leaves 105 of 174 days, so all of it is 10% x $12,000,000 x 105/174 = $724,138
FULL = 12_724_138


def test_a_trade_bonus_counts_by_the_days_left(bonus):
    result = run(*saved(*SWAP), bonus, {})
    (row,) = rows(result, "salaries.csv", player_id=FAIRWEATHER)
    assert (row["team"], row["cap_hit"], row["checking"]) == ("RDG", str(FULL), "our estimate")
    (shown,) = done(result)["pay"]
    assert (shown["was"], shown["now"], shown["state"]) == (12_000_000, FULL, "being checked")
    assert rows(result, "trade_facts.csv", player_id=FAIRWEATHER)[0]["trade_bonus"] == "0"  # used up
    # What the Goats have left over depends on his pay, so it waits too.
    amount, _, unclear = new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"]
    assert unclear and amount == str(13_000_000 - FULL)
    # Where he plays doesn't wait.
    assert facts(result, "salaries.csv")[0]["state"] == "confirmed"


def test_two_sites_can_show_that_he_gave_some_of_it_up(bonus):
    paid = pay("RDG", FAIRWEATHER, 12_300_000)
    left = exception("RDG", WHITLOCK, 700_000)
    result = run(*saved(*SWAP, story=[paid], caps={"RDG": ([paid, left], "none")}), bonus, {})
    (row,) = rows(result, "salaries.csv", player_id=FAIRWEATHER)
    assert (row["cap_hit"], row["checking"]) == ("12300000", "")
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("700000", "2027-12-28", False)


@pytest.mark.parametrize("now", [13_360_345, 15_905_172])
def test_his_new_pay_can_show_that_the_old_amount_was_off(bonus, now):
    """He was really paid $12,600,000 or $15,000,000, so with 105/174 of 10% that's what he counts for. The second is
    further off than we allow for, and two sources that agree still settle it."""
    files = edited(bonus, "salaries.csv", "9006,active,12000000,0,0,,yes,,", "9006,active,12000000,0,0,,yes,Capsheets,")
    paid = pay("RDG", FAIRWEATHER, now)
    result = run(*saved(*SWAP, story=[paid], caps={"RDG": ([paid], "none")}), files, {})
    (row,) = rows(result, "salaries.csv", player_id=FAIRWEATHER)
    assert (row["cap_hit"], row["checking"]) == (str(now), "")


@pytest.mark.parametrize(("percent", "mark"), [("10", "trade bonus"), ("", "trade bonus"), ("0", "new deal")])
def test_pay_after_a_trade_bonus_is_marked_until_it_is_confirmed(start, percent, mark):
    """Only Capsheets has his new pay. Without a trade bonus he keeps the mark of the deal he had just signed."""
    files = edited(start, "trade_facts.csv", "9006,no,0,0,", f"9006,no,0,{percent},")
    old = "9006,active,12000000,0,0,,yes,,"
    files = edited(files, "salaries.csv", old + ",", old[:-1] + "Capsheets,new deal,")
    paid = pay("RDG", FAIRWEATHER, 12_300_000)
    one = run(*saved(*SWAP, caps={"RDG": ([paid], "none")}), files, {})
    (row,) = rows(one, "salaries.csv", player_id=FAIRWEATHER)
    assert (row["team"], row["checking"], row["just_changed"]) == ("RDG", "Capsheets", mark)
    two = run(*saved(*SWAP, story=[paid], caps={"RDG": ([paid], "none")}), files, {})
    (row,) = rows(two, "salaries.csv", player_id=FAIRWEATHER)
    assert bool(row["just_changed"]) == bool(row["checking"]) and (percent == "0" or not row["checking"])


@pytest.mark.parametrize(("now", "settled"), [(12_500_000, True), (12_300_000, True), (12_600_000, False)])
def test_a_trade_bonus_with_a_limit_in_dollars(start, now, settled):
    """10% is $724,138, but his deal says $500,000 at most. He can give some of it up, and never gets more."""
    files = edited(start, "trade_facts.csv", "9006,no,0,0,", '9006,no,0,"10, up to 500000",')
    paid = pay("RDG", FAIRWEATHER, now)
    result = run(*saved(*SWAP, story=[paid], caps={"RDG": ([paid], "none")}), files, {})
    (row,) = rows(result, "salaries.csv", player_id=FAIRWEATHER)
    assert (row["cap_hit"] == str(now), row["checking"] == "") == (True, settled)
    assert rows(result, "trade_facts.csv", player_id=FAIRWEATHER)[0]["trade_bonus"] == "0"


def test_his_next_season_is_settled_once_this_one_is(bonus):
    """With $10,000,000 more next season his bonus is 10% of that plus the $7,241,379 left now. Half counts in each."""
    row = "HCG,2026-27,9006,active,12000000,0,0,,yes,,,made up\n"
    files = edited(bonus, "salaries.csv", row, row + "HCG,2027-28,9006,active,10000000,,,,yes,,,made up\n")
    paid = pay("RDG", FAIRWEATHER, 12_862_069)
    for story, checking in (([paid], ""), ([], "our estimate")):
        result = run(*saved(*SWAP, story=story, caps={"RDG": ([paid], "none")}), files, {})
        (later,) = rows(result, "salaries.csv", player_id=FAIRWEATHER, season="2027-28")
        assert (later["team"], later["cap_hit"], later["checking"]) == ("RDG", "10862069", checking)


def test_pay_above_his_whole_trade_bonus_is_not_confirmed(bonus):
    paid = pay("RDG", FAIRWEATHER, 13_500_000)
    result = run(*saved(*SWAP, story=[paid], caps={"RDG": ([paid], "none")}), bonus, {})
    assert rows(result, "salaries.csv", player_id=FAIRWEATHER)[0]["checking"]


def test_an_exception_a_site_prints_differently_is_not_confirmed(start):
    caps = {"RDG": ([GOATS_GOT, exception("RDG", WHITLOCK, 900_000)], "none")}
    result = run(*saved(*SWAP, caps=caps), start, {})
    amount, _, unclear = new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"]
    assert unclear and amount == "900000"
    (fact,) = facts(result, "exceptions.csv")
    assert fact["state"] == "being checked"


def test_a_page_from_before_the_trade_does_not_count(start):
    """Capsheets still has the Gulls' whole exception, and the player they got isn't on its page yet."""
    caps = {"HCG": ([pay("HCG", FAIRWEATHER, 12_000_000), exception("HCG", COALBROOK, 6_500_000)], "first apron")}
    result = run(*saved(got(CHEAP, "RDG", "HCG"), caps=caps), start, {})
    assert new_exceptions(result, "HCG")["Made by trading Dexter Coalbrook"] == ("3662262", "2027-02-05", True)


def test_a_site_that_has_more_in_another_exception_changes_nothing(start):
    """It disagreed with us before the trade, and a trade never adds to an old exception."""
    rows_ = [GOATS_GOT, exception("RDG", "9075", 2_500_000)]
    before = new_exceptions(run(*saved(*SWAP), start, {}), "RDG")
    after = new_exceptions(run(*saved(*SWAP, caps={"RDG": (rows_, "none")}), start, {}), "RDG")
    name = "Made by trading Ulysses Thornbury"
    assert after[name] == before[name] == ("2000000", "2027-01-20", False)


def test_an_exception_named_after_the_player_they_got_is_understood(start):
    """Capsheets once named one after the wrong player in the trade."""
    caps = {"RDG": ([GOATS_GOT, exception("RDG", FAIRWEATHER, 1_000_000)], "none")}
    result = run(*saved(*SWAP, caps=caps), start, {})
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("1000000", "2027-12-28", False)


@pytest.mark.parametrize(("day", "was"), [("2027-01-09", []), ("2027-01-10", ["5477000"])])
def test_what_an_exception_was_on_january_10_is_kept_when_a_trade_uses_it(start, day, was):
    """It shrinks by what was unused that day (S12). The Gulls take a $2,837,738 Goat into their
    $5,477,000 bi-annual exception, the only one left."""
    lines = start["exceptions.csv"].splitlines(keepends=True)
    start |= {"exceptions.csv": "".join(line for line in lines if not line.startswith("HCG,2026-27,trade"))}
    result = run(*saved(got(CHEAP, "RDG", "HCG", day=day), day=day), start, {})
    done(result)
    left = rows(result, "exceptions.csv", team="HCG", exception="bi-annual")
    assert [row["amount"] for row in left] == ["2639262"]
    kept = rows(result, "january_10.csv", team="HCG", exception="bi-annual")
    assert [row["amount"] for row in kept] == was


def test_a_lock_that_a_site_shows_differently_is_for_a_person_to_check(start):
    """The log never shows cash, and sending any locks a team under the second apron."""
    result = run(*saved(*SWAP, caps={"RDG": ([], "second apron")}), start, {})
    assert (
        "Capsheets has the Goats locked under the second apron, and we have them not locked under an apron"
        in result.report["locks"]
    )


@pytest.fixture
def unlocked(start):
    """The Gulls have no hard cap yet."""
    old = "HCG,2026-27,first apron,S4,Used the full mid-level to sign a free agent,2026-07-06,made up"
    return edited(start, "hard_caps.csv", old, "HCG,2026-27,none,,,,made up")


def test_a_team_that_was_not_locked_loses_that_row(unlocked):
    unclear = [line for line in unlocked["exceptions.csv"].splitlines() if "Ansel Rookwood" in line]
    files = edited(unlocked, "exceptions.csv", unclear[0] + "\n", "")  # or it might have been used in place of T1
    result = run(*saved(*SWAP), files, {})
    done(result)
    assert [(r["hard_cap"], r["rule_id"]) for r in rows(result, "hard_caps.csv", team="HCG")] == [("first apron", "T1")]


def test_a_trade_our_rules_call_not_legal_still_moves_the_players(start):
    """The Goats are over the first apron and take back $4,000,000 more. The league decides, so our data is wrong."""
    result = run(*saved(got(FOX, "LKF", "RDG"), got(WHITLOCK, "RDG", "LKF")), start, {})
    done(result)
    assert (teams_of(result, FOX), teams_of(result, WHITLOCK)) == ({"RDG"}, {"LKF"})
    assert any("couldn't do it (matching)" in one for one in result.report["to_check"])
    # It may have used their old trade exception, so that one isn't certain either.
    assert new_exceptions(result, "RDG")["Made by trading Ulysses Thornbury"][2]


@pytest.mark.parametrize(
    ("log", "why"),
    [
        ([got("9999", "RDG", "HCG")], "isn't in players.csv"),
        ([got(FAIRWEATHER, "RDG", "LKF")], "isn't on the Goats in our data"),
        ([got(FAIRWEATHER, "", "LKF")], "doesn't say which team sent what"),
        ([got(FAIRWEATHER, "HCG", "XXX")], "isn't in teams.csv"),
    ],
)
def test_a_trade_that_does_not_fit_our_data_goes_to_the_owner(start, log, why):
    result = run(*saved(*log), start, {})
    assert result.records == {} and result.report["changed"] == []
    assert why in result.report["needs_owner"][0]


def test_a_team_that_sent_nothing_in_the_log_may_have_sent_cash(start):
    result = run(*saved(got(CHEAP, "RDG", "HCG")), start, {})
    done(result)
    assert any("Gulls sent" in one and "cash" in one for one in result.report["to_check"])


def test_a_two_way_player_only_changes_teams(start):
    """The log has him with Whitlock's trade. He has no salary, so he makes no exception and never waits."""
    result = run(*saved(*SWAP, got("9017", "HCG", "RDG")), start, {})
    done(result)
    (row,) = rows(result, "salaries.csv", player_id="9017", season="2026-27")
    assert (row["team"], row["status"]) == ("RDG", "two-way")
    assert rows(result, "trade_facts.csv", player_id="9017") == [] or (
        rows(result, "trade_facts.csv", player_id="9017")[0]["combine_from"] == "none"
    )
    seasons = rows(result, "two_way_seasons.csv", player_id="9017")
    assert [(row["team"], row["season"], row["going_by"]) for row in seasons] == [  # rule L19
        ("HCG", "2026-27", ""),
        ("RDG", "2026-27", ""),
    ]
    assert not rows(result, "two_way_seasons.csv", player_id=SWAP[0]["player_id"])


def test_a_team_with_two_trade_exceptions_of_enough_size_waits(start):
    """Two could have paid for him, so no rule says which one did."""
    old = "HCG,2026-27,trade,available,6500000,2027-02-05,first apron,Made by trading Dexter Coalbrook,,made up,\n"
    second = old.replace("6500000", "6000000").replace("Dexter Coalbrook", "Edmund Nightingale")
    files = edited(start, "exceptions.csv", old, old + second)
    result = run(*saved(got(CHEAP, "RDG", "HCG")), files, {})
    done(result)
    changed = [f for f in facts(result, "exceptions.csv") if "change" in f]
    assert changed and all(fact["state"] == "being checked" for fact in changed)


def test_a_lock_that_is_not_sure_is_never_saved_as_one(unlocked):
    """An exception of disputed size could have been used in place of rule T1. So we don't know if they are locked."""
    result = run(*saved(*SWAP), unlocked, {})
    done(result)
    assert rows(result, "hard_caps.csv", team="HCG") == []
    assert any("The Gulls are probably locked under the first apron" in one for one in result.report["to_check"])


def test_a_lock_that_unconfirmed_pay_could_bring_is_asked_about(unlocked):
    """$12.9M for $13M brings the Gulls no lock by our number. If Whitlock is paid more they need the bigger matching
    rule (T1), which does."""
    old = "9053,active,13000000,0,0,,yes,,"
    files = edited(unlocked, "salaries.csv", old, old[:-1] + "Capsheets,")
    files = edited(files, "salaries.csv", "9006,active,12000000", "9006,active,12900000")
    result = run(*saved(*SWAP), files, {})
    assert rows(result, "hard_caps.csv", team="HCG") == []
    assert any("The Gulls could be locked under the first apron" in one for one in result.report["to_check"])


def test_a_lock_the_teams_page_does_not_show_is_not_confirmed(unlocked):
    unclear = [line for line in unlocked["exceptions.csv"].splitlines() if "Ansel Rookwood" in line]
    files = edited(unlocked, "exceptions.csv", unclear[0] + "\n", "")
    caps = {"HCG": ([pay("HCG", WHITLOCK, 13_000_000)], "none")}
    assert rows(run(*saved(*SWAP, caps=caps), files, {}), "hard_caps.csv", team="HCG") == []


def test_the_team_that_sends_a_trade_bonus_does_not_wait_for_it(start):
    """It counts only for his new team. The Goats send a 10% trade bonus and get less back, so they keep $1,000,000."""
    files = edited(start, "trade_facts.csv", "9053,no,0,0,", "9053,no,0,10,")
    result = run(*saved(*SWAP, caps=LEFT), files, {})
    assert new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"] == ("1000000", "2027-12-28", False)


def test_a_team_whose_exceptions_we_do_not_know_stays_that_way(start):
    ours = [line for line in start["exceptions.csv"].splitlines(keepends=True) if not line.startswith("RDG,")]
    result = run(*saved(*SWAP), start | {"exceptions.csv": "".join(ours)}, {})
    done(result)
    assert rows(result, "exceptions.csv", team="RDG") == []
    assert any("we don't know their other exceptions" in one for one in result.report["to_check"])


def test_who_traded_him_away_stays_unknown_if_it_was(start):
    old = "9006,no,0,0,no,none,,none,no,none,none,"
    files = edited(start, "trade_facts.csv", old, "9006,no,0,0,no,none,,none,no,none,,")
    result = run(*saved(*SWAP), files, {})
    done(result)
    assert rows(result, "trade_facts.csv", player_id=FAIRWEATHER)[0]["traded_away_by"] == ""
    assert any("we don't know who else did" in one for one in result.report["to_check"])


def test_trade_9_comes_before_trade_10(start):
    """The Goats got Fairweather in one and sent him on in the other, on the same day."""
    log = got(FAIRWEATHER, "RDG", "LKF", "Trade 10"), got(FAIRWEATHER, "HCG", "RDG", "Trade 9")
    result = run(*saved(*log), start, {})
    assert result.report["needs_owner"] == [] and teams_of(result, FAIRWEATHER) == {"LKF"}


@pytest.mark.parametrize(
    ("day", "until"),
    [
        ("2026-12-16", "2027-02-10"),  # free the day before the deadline, not two months on
        ("2026-12-17", "2027-02-17"),
        ("2026-12-31", "2027-03-01"),  # there is no February 31
    ],
)
def test_when_they_can_be_combined_with_others(start, day, until):
    files = {name: text.replace('"as_of": "2026-12-26"', '"as_of": "2026-12-15"') for name, text in start.items()}
    log = [one | {"day": day} for one in SWAP]
    result = run(*saved(*log, day="2027-01-02"), files, {})
    assert rows(result, "trade_facts.csv", player_id=FAIRWEATHER)[0]["combine_from"] == until


@pytest.mark.parametrize(
    ("day", "text"),
    [("2027-02-20", "it couldn't be done that day (T10)"), ("2027-06-20", "also needs a row for next season")],
)
def test_a_trade_on_an_odd_day_goes_in_with_a_warning(start, day, text):
    result = run(*saved(*[one | {"day": day} for one in SWAP], day="2027-06-25"), start, {})
    done(result)
    assert any(text in one for one in result.report["to_check"])


def test_a_trade_dated_in_the_july_freeze_goes_in_with_a_warning(start):
    files = {name: text.replace('"as_of": "2026-12-26"', '"as_of": "2026-07-01"') for name, text in start.items()}
    for day in ("2026-12-15", "2026-07-06", "2026-07-10", "2026-07-08"):
        files["hard_caps.csv"] = files["hard_caps.csv"].replace(day, "2026-07-01")
    for name, day, earlier in NO_CASH_YET:
        files[name] = files[name].replace(day, earlier)
    result = run(*saved(*[one | {"day": "2026-07-03"} for one in SWAP], day="2026-07-04"), files, {})
    done(result)
    assert any("it couldn't be done that day (L17)" in one for one in result.report["to_check"])


def test_next_seasons_bonuses_stay_what_they_were_before_the_new_team_judged_them(start):
    """Nobody has reported them, so they go by this season's $2,000,000 (rule L1), and $1,500,000 of that moves (M9)."""
    files = edited(start, "salaries.csv", "2027-28,9002,active,37800000,0,", "2027-28,9002,active,37800000,,")
    result = run(*saved(got("9002", "HCG", "HCM")), files, {})
    assert result.report["failed"] == result.report["needs_owner"] == []
    now, later = rows(result, "salaries.csv", player_id="9002")[:2]
    assert (now["unlikely_bonus"], later["unlikely_bonus"], later["cap_hit"]) == ("500000", "2000000", "37800000")


def test_a_lock_that_isnt_sure_is_asked_about_when_only_this_season_has_one(unlocked):
    """The same trade in June. The Gulls have been locked since July, but not for next season (rule L1)."""
    locked = "HCG,2026-27,first apron,S4,Used the full mid-level,2026-07-08,made up\n"
    files = edited(unlocked, "hard_caps.csv", "HCG,2026-27,none,,,,made up\n", locked)
    files = edited(files, "salaries.csv", "9053,active,13000000,0,0,,yes,,", "9053,active,13000000,0,0,,yes,Capsheets,")
    result = run(*saved(*[one | {"day": "2027-06-20"} for one in SWAP], day="2027-06-25"), files, {})
    done(result)
    assert any("The Gulls are probably locked under the first apron" in one for one in result.report["to_check"])


def test_the_new_teams_season_decides_his_bonuses(start):
    """The Miners reached the Finals last season and the Gulls didn't, so $1,500,000 more is likely now (M9)."""
    result = run(*saved(got("9002", "HCG", "HCM")), start, {})
    assert result.report["failed"] == result.report["needs_owner"] == []
    finals, defense = rows(result, "bonuses.csv", player_id="9002")
    assert (finals["counts"], defense["counts"]) == ("yes", "no")
    old = next(r for r in csv.DictReader(start["salaries.csv"].splitlines()) if r["player_id"] == "9002")
    (row,) = rows(result, "salaries.csv", player_id="9002", season="2026-27")
    assert int(row["cap_hit"]) - int(old["cap_hit"]) == 1_500_000 and row["unlikely_bonus"] == "500000"
    assert rows(result, "trade_facts.csv", player_id="9002")[0]["likely_bonus"] == "1500000"


def test_pay_we_do_not_know_does_not_hold_up_the_trade_or_his_bonuses(start):
    files = edited(start, "salaries.csv", "HCG,2026-27,9002,active,36000000,", "HCG,2026-27,9002,active,,")
    result = run(*saved(got("9002", "HCG", "HCM")), files, {})
    assert result.report["failed"] == result.report["needs_owner"] == []
    (row,) = rows(result, "salaries.csv", player_id="9002", season="2026-27")
    assert (row["team"], row["cap_hit"], row["unlikely_bonus"]) == ("HCM", "", "500000")


def test_two_bonuses_that_look_the_same_go_to_the_owner(start):
    row = "9002,2026-27,1500000,no,yes,finals,yes,His team reaches the Finals,made up\n"
    files = edited(start, "bonuses.csv", row, row + row)
    files = edited(files, "salaries.csv", "9002,active,36000000,2000000", "9002,active,36000000,3500000")
    result = run(*saved(got("9002", "HCG", "HCM")), files, {})
    assert "look the same" in result.report["needs_owner"][0]


def test_every_player_and_pick_is_on_one_team(start):
    result = run(*saved(*SWAP, got(PICK, "HCG", "RDG"), got("9017", "HCG", "RDG")), start, {})
    playing = {}
    for row in rows(result, "salaries.csv"):
        if row["status"] != "waived":
            playing.setdefault((row["player_id"], row["season"]), []).append(row["team"])
    assert all(len(teams) == 1 for teams in playing.values())
    picks = rows(result, "picks.csv")
    assert len(picks) == len({(row["team"], row["year"], row["round"]) for row in picks})
    assert all(bool(row["owner"]) != bool(row["unclear"] or row["could_go_to"]) for row in picks)


def looked_again(start, before, after):
    """What a trade comes to on the next day, when the Goats' page has another exception on it."""
    rows_ = [GOATS_GOT, *([exception("RDG", WHITLOCK, before)] if before else [])]
    first = run(*saved(*SWAP, caps={"RDG": (rows_, "none")}), start, {})
    rows_ = [GOATS_GOT, *([exception("RDG", WHITLOCK, after)] if after else [])]
    day, evidence = saved(*SWAP, caps={"RDG": (rows_, "none")}, day="2026-12-30")
    result = run(day, evidence | {"again": ["Trade 5"]}, start, first.records)
    return first, result, new_exceptions(result, "RDG")["Made by trading Abner Whitlock to HCG"]


def test_a_later_run_settles_an_exception(start):
    first, result, left = looked_again(start, None, 1_000_000)
    assert [one["facts"] for one in first.report["open"]] != [] and left == ("1000000", "2027-12-28", False)
    assert result.report["open"] == [] and result.report["looked_again"][0]["settled"]


def test_a_later_run_never_trades_an_exception_from_a_site_for_our_estimate(start):
    first, result, left = looked_again(start, 1_500_000, None)
    assert left == ("1500000", "2027-12-28", True) and result.records == first.records


def test_picks_that_are_still_open_are_counted(start):
    drafts = got(PICK, "HCG", "RDG")
    report = run(*saved(*SWAP, drafts, caps=LEFT), start, {}).report
    assert report["open"][0]["picks"] > 1


def test_a_team_that_may_be_locked_is_still_open(unlocked):
    result = run(*saved(*SWAP), unlocked, {})
    said = " ".join(fact for one in result.report["open"] for fact in one["facts"])
    assert ("locked under an apron" in said) == (not rows(result, "hard_caps.csv", team="HCG", season="2026-27"))


def test_a_match_that_rests_on_a_disputed_exception_is_for_a_person_to_check(start):
    """The Gulls can only take him in with an exception that sources disagree on, so nothing is taken off it."""
    row = "HCG,2026-27,trade,available,6500000,2027-02-05,first apron,Made by trading Dexter Coalbrook,"
    files = edited(start, "exceptions.csv", row, f'{row}"One report says $400,000 more"')
    files = edited(files, "salaries.csv", f"{CHEAP},active,2837738", f"{CHEAP},active,6000000")
    result = run(*saved(got(CHEAP, "RDG", "HCG"), got("9012", "HCG", "RDG")), files, {})
    (left,) = rows(result, "exceptions.csv", team="HCG", detail="Made by trading Dexter Coalbrook")
    assert left["amount"] != "500000" and left["unclear"]


def test_a_real_trade_our_unconfirmed_figure_rules_out_says_which_figure_to_check(start):
    files = edited(
        start, "salaries.csv", f"{FOX},active,17000000,0,0,,yes,,", f"{FOX},active,17000000,0,0,,yes,Capsheets,"
    )
    result = run(*saved(got(FOX, "LKF", "RDG"), got(WHITLOCK, "RDG", "LKF")), files, {})
    (said,) = [one for one in result.report["to_check"] if "couldn't do it (matching)" in one]
    assert "Look first at whether" in said and "'s salary is right" in said


def test_a_person_is_asked_to_add_draft_rights_that_moved(start):
    result = run(*saved(*SWAP, caps=LEFT), start, {})
    assert any("draft rights" in one and "draft_rights.csv" in one for one in result.report["to_check"])


def test_a_trade_bonus_in_a_new_extension_is_used_up_and_someone_is_asked_about_it(start):
    """Silverthorn of the Foxes is paid $8,000,000, which is 120% of his rookie scale amount here."""
    row = "9039,2027-28,24482759,142000000,5,0,,,made up"
    start = edited(
        start, "rookie_extensions.csv", row, '9039,2027-28,24482759,142000000,5,"15, up to 900000",8000000,,made up'
    )
    log = got("9039", "LKF", "RDG"), got("9051", "RDG", "LKF")
    result = run(*saved(*log), start, {})
    assert [one["trade_bonus"] for one in rows(result, "rookie_extensions.csv", player_id="9039")] == ["0"]
    assert any("new extension came to" in one for one in result.report["to_check"])
    assert teams_of(result, "9039") == {"RDG"}


def test_no_bonus_that_only_one_source_says_is_settled_by_the_trade_and_someone_is_asked(start):
    row = "9039,2027-28,24482759,142000000,5,0,,,made up"
    start = edited(
        start, "rookie_extensions.csv", row, '9039,2027-28,24482759,142000000,5,"0, only Hoops Rumors",,,made up'
    )
    log = got("9039", "LKF", "RDG"), got("9051", "RDG", "LKF")
    result = run(*saved(*log), start, {})
    assert [one["trade_bonus"] for one in rows(result, "rookie_extensions.csv", player_id="9039")] == ["0"]
    assert any("Only Hoops Rumors says" in one for one in result.report["to_check"])
    (now,) = rows(result, "salaries.csv", player_id="9039", season="2026-27")
    assert (now["cap_hit"], now["checking"]) == ("8000000", "")


def test_what_is_left_after_a_player_with_a_new_extension_is_what_two_sites_print(start):
    """$55,000,000 for him makes an exception of $30,000,000 by his average or $47,000,000 by his pay."""
    log = got("9039", "LKF", "RDG"), got("9048", "RDG", "LKF")
    printed = exception("RDG", "9048", 47_000_000)
    came = pay("RDG", "9039", 8_000_000)
    result = run(*saved(*log, story=[printed], caps={"RDG": ([came, printed], "none")}), start, {})
    (made,) = [found for text, found in new_exceptions(result, "RDG").items() if "to LKF" in text]
    assert made == ("47000000", "2027-12-28", False)
    result = run(*saved(*log), start, {})
    (made,) = [found for text, found in new_exceptions(result, "RDG").items() if "to LKF" in text]
    assert made[0] == "30000000" and made[2]
    result = run(*saved(*log, caps={"RDG": ([came, exception("RDG", "9048", 30_000_000)], "none")}), start, {})
    (made,) = [found for text, found in new_exceptions(result, "RDG").items() if "to LKF" in text]
    assert made[2]  # one site, and our own amount is a guess


def test_pay_from_one_page_after_a_trade_with_a_bonus_in_the_extension_can_be_any_amount(start):
    row = "9039,2027-28,24482759,142000000,5,0,,,made up"
    start = edited(start, "rookie_extensions.csv", row, "9039,2027-28,24482759,142000000,5,15,9000000,,made up")
    log = got("9039", "LKF", "RDG"), got("9051", "RDG", "LKF")
    result = run(*saved(*log, caps={"RDG": ([pay("RDG", "9039", 8_600_000)], "none")}), start, {})
    (now,) = rows(result, "salaries.csv", player_id="9039", season="2026-27")
    assert (now["cap_hit"], now["checking"], now["just_changed"]) == ("8600000", "Capsheets", "trade bonus")
