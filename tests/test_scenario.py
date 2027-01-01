"""Several moves in a row: each one is checked against where the earlier ones left the teams (#31)."""

import pytest
from test_signing_own import hold


def verdicts(answer):
    return [move["verdict"] for move in answer["moves"]]


def sheet(answer, team, part="cap_sheets"):
    return next(one for one in answer[part] if one["team"]["id"] == team)


# The Gulls' trade exception has $6,500,000, so it can take in one $4,000,000 player and not a second one
FIRST = ("trade", "Gulls", "2028 second", "Goats", "Osgood Thistlewood")
SECOND = ("trade", "Gulls", "2027 second", "Goats", "Vernon Fairweather")


def test_a_used_exception_is_gone_for_the_next_move(plan):
    assert verdicts(plan(SECOND)) == ["legal"]
    answer = plan(("waive", "Gulls", "9014"), ("waive", "Gulls", "9013"), FIRST, SECOND)
    assert verdicts(answer) == ["legal", "legal", "legal", "not legal"]
    team = next(t for t in answer["moves"][3]["teams"] if t["team"]["id"] == "HCG")
    assert "broken" in team["checks"][0]["result"]


def test_it_stops_at_the_first_move_that_is_not_legal_and_says_which(plan):
    answer = plan(FIRST, ("trade", "Gulls", "9011", "Goats", "9048"), ("waive", "Gulls", "9006"))
    assert verdicts(answer) == ["legal", "not legal"]
    assert answer["scenario"]["moves"] == 3
    assert answer["scenario"]["stopped_at"] == {"move": 2, "why": "not legal"}


def test_a_lock_from_one_move_holds_the_next(plan):
    # Combining locks the Goats under the second apron, $221,686,000. They are at $214,686,001 after it, and
    # $220,750,001 after the taxpayer mid-level. A minimum deal then takes them over the line.
    combine = ("trade", "Goats", "Tobias Larkspur, Abner Whitlock", "Herons", "Pemberton", "--on", "2026-12-26")
    mid_level = ("sign", "Goats", "Dovetail", "6,064,000", "1")
    minimum = ("sign", "Goats", "Applegate", "minimum", "1")
    assert verdicts(plan(minimum)) == ["legal"]
    answer = plan(combine, mid_level, minimum)
    assert verdicts(answer) == ["legal", "legal", "not legal"]
    assert sheet(answer, "RDG")["hard_cap"]["line"] == "second_apron"
    assert sheet(answer, "RDG", "started_from")["hard_cap"]["status"] == "not locked"


# What a trade changes about the player himself


def test_someone_who_just_came_cannot_be_combined_with_others(plan):
    # Rule T13. $12,000,000 and $9,000,000 for $18,000,000 needs the two together
    swap = ("trade", "Goats", "9053", "Gulls", "9006")
    together = ("trade", "Goats", "9006, 9054", "Herons", "9066")
    answer = plan(swap, together)
    assert verdicts(answer) == ["legal", "not legal"]
    wait = next(t for t in answer["moves"][1]["teams"] if t["team"]["id"] == "RDG")["checks"][0]["combine_wait"]
    assert [p["player"] for p in wait["players"]] == ["9006"]
    # He came after December 16, so it's two months, and that is after the deadline
    assert wait["first_day"] == "2027-02-26"


def test_a_team_cannot_get_back_a_player_it_just_traded_away(plan):
    swap = ("trade", "Goats", "9053", "Gulls", "9006")
    answer = plan(swap, ("trade", "Gulls", "9053", "Goats", "9006"))
    assert verdicts(answer) == ["legal", "not legal"]
    broken = [c for t in answer["moves"][1]["teams"] for c in t["checks"] if c["result"] == "broken"]
    assert {(c["rule"], c["player"]) for c in broken if "player" in c} == {("L13", "9053"), ("L13", "9006")}


def test_a_trade_bonus_is_paid_once(plan):
    bonus = (
        "trade_facts.csv",
        "9006,no,0,0,no,none,,none,no,none,none,,,",
        "9006,no,0,10,no,none,,none,no,none,none,30,0,",
    )
    answer = plan(
        ("trade", "Gulls", "9006", "Goats", "9053"),
        ("trade", "Goats", "9006", "Herons", "9067"),
        edits=[bonus],
    )
    first, second = answer["moves"]
    (paid,) = (c for t in first["teams"] for c in t["counts"])
    assert paid["on_new_team"] > paid["on_old_team"] == 12_000_000
    assert [c for t in second["teams"] for c in t["counts"]] == []
    (sent,) = next(t for t in second["teams"] if t["team"]["id"] == "RDG")["sends"]
    assert sent["salary"] == paid["on_new_team"]


def test_a_bonus_judged_by_the_new_team_is_judged_again_by_the_next(plan, league):
    # Rule M9: the bonus is for 40 wins. The Goats had them last season and the Herons didn't
    with open(league.folder / "team_results.csv", "w") as file:
        file.write("team,season,wins,reached,source\n")
        for team, wins in (("HCG", 20), ("RDG", 50), ("PNH", 20), ("LKF", 20), ("HCM", 20)):
            file.write(f"{team},2025-26,{wins},missed,made up\n")
    with open(league.folder / "bonuses.csv", "w") as file:
        file.write("player_id,season,amount,counts,own_part,team_part,all_known,condition,source\n")
        file.write("9006,2026-27,500000,no,yes,40 wins,yes,40 wins,made up\n")
    answer = plan(
        ("trade", "Gulls", "9006", "Goats", "9053"),
        ("trade", "Goats", "9006", "Herons", "9067"),
        edits=[("salaries.csv", "HCG,2026-27,9006,active,12000000,0,0", "HCG,2026-27,9006,active,12000000,500000,0")],
    )
    pays = [(c["on_old_team"], c["on_new_team"]) for m in answer["moves"] for t in m["teams"] for c in t["counts"]]
    assert pays == [(12_000_000, 12_500_000), (12_500_000, 12_000_000)]


# Moves that aren't sure


NO_SALARY = ("salaries.csv", "RDG,2026-27,9056,active,4000000,", "RDG,2026-27,9056,active,,")
LAST = ("sign", "Herons", "Applegate", "minimum", "1")


def test_it_carries_on_after_a_cant_tell_and_later_answers_say_so(plan):
    answer = plan(SECOND, ("waive", "Gulls", "9014"), LAST, edits=[NO_SALARY])
    assert verdicts(answer) == ["can't tell", "legal", "legal"]
    assert answer["scenario"]["stopped_at"] is None
    for later in answer["moves"][1:]:
        assert later["builds_on"] == [
            {
                "move": 1,
                "verdict": "can't tell",
                "left_out": False,
                "if_pay_is_off": False,
                "pay_not_reported": False,
                "may_lock": None,
            }
        ]
    assert "9056" in [p["player"] for p in sheet(answer, "HCG")["players"]]


def test_later_answers_do_not_mention_moves_that_are_plainly_legal(plan):
    answer = plan(("waive", "Gulls", "9014"), LAST)
    assert [move["builds_on"] for move in answer["moves"]] == [[], []]


def test_a_signing_we_cannot_settle_still_puts_him_on_the_team(plan):
    # Without the exceptions we know, any could pay him this much, and the room mid-level limits them least
    gone = ("exceptions.csv", "PNH,2026-27,full mid-level,available,3000000,2027-04-11,,,,made up,\n", "")
    gone_too = ("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,,,made up,\n", "")
    answer = plan(
        ("sign", "Herons", "Dovetail", "5,000,000", "1"), ("waive", "Herons", "Dovetail"), edits=[gone, gone_too]
    )
    assert verdicts(answer) == ["can't tell", "legal"]
    assert answer["moves"][0]["way"] is None
    assert answer["moves"][0]["counted_as"]["rule"] == "S6"
    assert answer["moves"][1]["builds_on"][0]["left_out"] is False


def test_a_move_we_do_not_check_is_left_out_and_later_answers_say_so(plan):
    answer = plan(("extend", "Larkspur"), LAST)
    assert verdicts(answer) == ["can't tell", "legal"]
    assert answer["moves"][1]["builds_on"] == [
        {
            "move": 1,
            "verdict": "can't tell",
            "left_out": True,
            "if_pay_is_off": False,
            "pay_not_reported": False,
            "may_lock": None,
        }
    ]


# His pay rests on one estimate, so it could be too much for the exception
ESTIMATE = ("salaries.csv", "9055,active,4000000,0,0,,yes,,", "9055,active,4000000,0,0,,yes,our estimate,")


@pytest.mark.parametrize(
    ("move", "edit", "verdict"),
    [
        (FIRST, ESTIMATE, "likely legal"),
        (("sign", "Goats", "Dovetail", "10,000,000", "1"), hold("RDG", "early bird", offer=5_000_000), "we say legal"),
    ],
)
def test_it_carries_on_after_one_that_is_likely_or_our_own_call(plan, move, edit, verdict):
    answer = plan(move, LAST, edits=[edit])
    assert verdicts(answer) == [verdict, "legal"]
    assert [(on["move"], on["verdict"]) for on in answer["moves"][1]["builds_on"]] == [(1, verdict)]


@pytest.mark.parametrize(
    ("thing", "verdict"),
    [("2028 second swap", "likely not legal"), ("2027 second top-40 protected", "we say not legal")],
)
def test_likely_not_legal_and_our_own_no_stop_it_too(plan, thing, verdict):
    # Rule T19: what goes between the Gulls and the Herons may not count as dealing with each other
    gulls = f"9006 to Goats, {thing} to Herons"
    answer = plan(("trade", "Gulls", gulls, "Goats", "9053 to Gulls, 9054 to Herons", "Herons", "9068 to Goats"), LAST)
    assert verdicts(answer) == [verdict]
    assert answer["scenario"]["stopped_at"] == {"move": 1, "why": verdict}


# Waivers, signings and claims


def test_a_player_can_be_waived_then_signed_by_someone_else(plan):
    # Waived on December 26, he's free on December 28. The Herons have $4,000,000 in cap room
    waive, sign = ("waive", "Goats", "9058"), ("sign", "Herons", "9058", "3,950,000", "1", "--on")
    too_soon = plan(waive, (*sign, "2026-12-26"))
    assert verdicts(too_soon) == ["legal", "not legal"]
    answer = plan(waive, (*sign, "2026-12-29"))
    assert verdicts(answer) == ["legal", "legal"]
    assert "9058" in [p["player"] for p in sheet(answer, "PNH")["players"]]


def test_a_claimed_player_leaves_no_dead_money_and_waits(plan):
    claim = ("claim", "Herons", "9058")
    answer = plan(("waive", "Goats", "9058"), claim, ("trade", "Herons", "9058", "Goats", "2028 second"))
    assert verdicts(answer) == ["legal", "legal", "not legal"]
    assert sheet(answer, "RDG")["dead_money"] == sheet(answer, "RDG", "started_from")["dead_money"]
    broken = [c for t in answer["moves"][2]["teams"] for c in t["checks"] if c["result"] == "broken"]
    assert {(c["rule"], c["first_day"]) for c in broken} == {("T16", "2027-01-28")}


def test_a_team_cannot_sign_back_a_player_it_traded_to_the_team_that_waived_him(plan):
    # Rule L13
    answer = plan(
        ("trade", "Goats", "9055", "Gulls", "2028 second"),
        ("waive", "Gulls", "9055"),
        ("sign", "Goats", "9055", "4,000,000", "1", "--on", "2027-01-05"),
    )
    last = answer["moves"][-1]
    assert last["verdict"] == "not legal"
    assert "L13" in [check["rule"] for check in last["checks"] if check["result"] == "broken"]


# Days


def test_a_later_move_is_on_the_day_of_the_one_before_it(plan):
    answer = plan(("waive", "Gulls", "9014", "--on", "2027-01-20"), LAST)
    assert [move["day"] for move in answer["moves"]] == ["2027-01-20", "2027-01-20"]


def test_moves_have_to_be_in_order(plan):
    answer = plan(("waive", "Gulls", "9014", "--on", "2027-01-20"), (*LAST, "--on", "2027-01-10"), code=1)
    assert len(answer["moves"]) == 1
    assert answer["scenario"]["stopped_at"] == {"move": 2, "why": "question"}
    assert "in order" in answer["questions"][0]["problem"]


# The whole line of them


def test_a_team_over_the_roster_limit_has_to_waive_someone_in_the_end(plan):
    extra = ("trade", "Gulls", "2028 second", "Goats", "9055")  # their 16th player
    owes = plan(extra)["scenario"]["still_to_waive"]
    assert [(one["team"]["id"], one["players"]) for one in owes] == [("HCG", 1)]
    assert plan(extra, ("waive", "Gulls", "9014"))["scenario"]["still_to_waive"] == []


def test_the_same_moves_give_the_same_answer_and_change_nothing(plan, league):
    before = {path.name: path.read_bytes() for path in league.folder.iterdir()}
    moves = FIRST, ("waive", "Gulls", "9014"), LAST
    assert plan(*moves) == plan(*moves)
    assert {path.name: path.read_bytes() for path in league.folder.iterdir()} == before


def test_every_player_is_on_one_team_afterwards(plan):
    answer = plan(
        ("trade", "Goats", "9053", "Gulls", "9006"),
        ("trade", "Goats", "9054", "Herons", "9068"),
        ("trade", "Gulls", "9007, 2028 second", "Herons", "9054"),
    )
    assert verdicts(answer) == ["legal"] * 3
    now = {p["player"]: one["team"]["id"] for one in answer["cap_sheets"] for p in one["players"]}
    assert (now["9053"], now["9006"], now["9054"], now["9068"], now["9007"]) == ("HCG", "RDG", "HCG", "RDG", "PNH")
    for part in ("started_from", "cap_sheets"):
        assert sorted(one["team"]["id"] for one in answer[part]) == ["HCG", "PNH", "RDG"]
    count = [sum(len(one["players"]) for one in answer[part]) for part in ("started_from", "cap_sheets")]
    assert count[0] == count[1] == sum(len({p["player"] for p in one["players"]}) for one in answer["cap_sheets"])


def test_a_pick_can_move_on_but_not_twice_from_the_same_team(plan):
    first = ("trade", "Gulls", "2028 second", "Goats", "9055")
    on = ("trade", "Goats", "9058, 2028 second from the Gulls", "Herons", "9071")
    again = ("trade", "Gulls", "9012, 2028 second from the Gulls", "Herons", "9071")
    assert verdicts(plan(first, on)) == ["legal", "legal"]
    assert verdicts(plan(first, again)) == ["legal", "not legal"]


# Trades that were reported and aren't official yet. The Goats send 9054 for 9068 and a second


def reported(answer):
    return [one["id"] for one in answer["reported"]]


@pytest.mark.parametrize("who", ["9054", "9068"])
def test_a_player_in_a_reported_trade_is_on_his_current_team_with_a_note(ask, who):
    answer = ask("player", who)
    (note,) = answer["reported"]
    assert (note["reported_on"], note["reporter"]) == ("2026-12-25", "Made-up reporter")
    assert note["link"].startswith("https://") and "could change" in note["note"]
    (his,) = [move for move in note["players"] if move["player"] == who]
    assert answer["players"][0]["contracts"][0]["team"] == his["from"] != his["to"]
    assert reported(ask("player", "9053")) == []


@pytest.mark.parametrize(
    "move",
    [("trade", "Goats", "9054", "Gulls", "9007"), ("waive", "Goats", "9054"), ("claim", "Gulls", "9054")],
)
def test_a_move_with_him_gets_the_note_too(ask, move):
    assert reported(ask(*move)) == ["goats-herons"]


@pytest.mark.parametrize("name", ["9054", "Fennimore", "goats-herons"])
def test_a_reported_trade_is_added_as_a_made_up_move(ask, name):
    answer = ask("reported", name)
    (move,) = answer["moves"]
    assert (move["kind"], move["verdict"]) == ("trade", "legal")
    assert move["reported"]["reporter"] == "Made-up reporter" and "could change" in move["reported"]["note"]
    assert "9054" in [p["player"] for p in sheet(answer, "PNH")["players"]]
    assert answer["reported"] == []  # the move says it already


def test_people_can_build_on_a_reported_trade(plan):
    answer = plan(("reported", "9054"), ("trade", "Herons", "9054", "Gulls", "9007"))
    assert verdicts(answer) == ["legal", "legal"]
    assert plan(("reported", "9054"), ("reported", "9054"), code=1)["questions"]  # he is on the Herons by then


def test_a_player_in_no_reported_trade_is_a_question(ask):
    (question,) = ask("reported", "9053", code=1)["questions"]
    assert "isn't in a trade" in question["problem"]
    assert "goats-herons" in [one["id"] for one in question["options"]]


GOATS_ROW = "goats-herons,2026-12-25,RDG,9054,"
HERONS_ROW = 'goats-herons,2026-12-25,PNH,"9068, 2028 second",'


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("trade,reported_on,team", "trade,day,team", "needs the columns"),
        (GOATS_ROW, "goats-herons,2026-12-25,RDX,9054,", "team RDX isn't in teams.csv"),
        (GOATS_ROW, "goats-herons,2026-12-25,RDG,9999,", "9999"),
        (GOATS_ROW, "goats-herons,2026-12-25,RDG,Inkwell,", "Inkwell isn't a player's id"),
        (GOATS_ROW, "goats-herons,yesterday,RDG,9054,", "reported_on is 'yesterday'"),
        (GOATS_ROW, "goats-herons,2026-12-24,RDG,9054,", "reported_on isn't the same"),
        (GOATS_ROW, "goats-herons,2026-12-25,RDG,,", "sends is empty"),
        (GOATS_ROW, "goats-herons,2026-12-25,PNH,9068,", "same team twice"),
        (GOATS_ROW, "another,2026-12-25,RDG,9054,", "has one team"),
        (HERONS_ROW, 'goats-herons,2026-12-25,PNH,"9068, 2028 thing",', "2028 thing"),
        (HERONS_ROW, 'goats-herons,2026-12-25,PNH,"2028 second, 2028 second",', "same pick in it twice"),
        (HERONS_ROW, 'goats-herons,2026-12-25,PNH,"9068, $1.5",', "whole dollars"),
        (HERONS_ROW + "Made-up reporter,https", HERONS_ROW + "Made-up reporter,http", "starting with https://"),
        (HERONS_ROW + "Made-up reporter", HERONS_ROW, "reporter is empty"),
    ],
)
def test_a_broken_list_of_reported_trades_stops_the_load(ask, league, old, new, problem):
    league("reported.csv", old, new)
    answer = ask("sheet", "Gulls", "--data", league.folder, code=1)
    assert answer["error"] == "bad data"
    assert any(one.startswith("reported.csv") and problem in one for one in answer["problems"]), answer["problems"]


def test_the_list_can_be_missing(ask, league):
    (league.folder / "reported.csv").unlink()
    assert ask("player", "9054", "--data", league.folder)["reported"] == []


def test_one_that_no_longer_fits_the_rosters_does_not_stop_anything(ask, league):
    # As it is once the trade is official and nobody has taken it off the list yet
    league("reported.csv", GOATS_ROW, "goats-herons,2026-12-25,RDG,9067,")
    assert ask("player", "9068", "--data", league.folder)["reported"] == []
    (question,) = ask("reported", "goats-herons", "--data", league.folder, code=1)["questions"]
    assert "Barnaby Stonebridge is not on the Goats" in question["problem"]


# In words


@pytest.fixture
def say(words, league):
    def run(*moves, code=0):
        typed = [word for i, move in enumerate(moves) for word in (["then"] * bool(i) + [*move])]
        return words("scenario", *typed, "--data", league.folder, code=code)

    return run


def test_it_says_where_it_stopped_and_what_each_move_builds_on(say, league):
    league(*NO_SALARY)
    said = say(SECOND, LAST, ("trade", "Gulls", "9011", "Goats", "9048"), LAST)
    assert "4 moves in a row. It stops at move 3, because it's not legal. Move 4 wasn't checked." in said
    assert "MOVE 1 OF 4\nCAN'T TELL" in said
    assert 'This builds on move 1, which is only "can\'t tell". If that changes, so can this.' in said


def test_it_shows_each_teams_end_beside_its_start(say):
    said = say(("trade", "Gulls", "2028 second", "Goats", "9055"), LAST)
    gulls = said[said.index("Harbor City Gulls   ") :].split("\n\n")[0]
    rows = {line[:42].strip(): line[42:].split("  ") for line in gulls.splitlines()}
    assert [part.strip() for part in rows["Team salary"] if part] == ["$198,000,000", "$202,000,000"]
    assert [part.strip() for part in rows["Second apron"] if part] == ["under by $20,594,342", "under by $16,594,342"]
    assert "Came: Osgood Thistlewood" in gulls and "Still has to waive 1 player (rule T15)" in gulls
    assert "The real rosters stay as they are." in said


def test_one_move_reads_as_it_did_before(words):
    assert "MOVE 1" not in words("waive", "Gulls", "9014")


def test_a_question_comes_after_the_moves_that_were_checked(say):
    said = say(("waive", "Gulls", "9014"), ("waive", "Gulls", "Nobody"), code=1)
    assert "It stops at move 2, because something in it has to be cleared up first." in said
    assert said.index("LEGAL") < said.index('No player is called "Nobody"') < said.index("Start")


def test_a_reported_trade_in_words(words):
    said = words("player", "9054")
    assert "Reported, not official yet" in said and "https://example.com/goats-herons" in said
    assert "cap reported goats-herons" in said
    assert "Reported by Made-up reporter on December 25, 2026" in words("reported", "9054")
    assert "goats-herons: Goats and Herons" in words("reported", "9053", code=1)


def test_the_way_an_unsettled_signing_counts_is_said(words, league):
    league("exceptions.csv", "PNH,2026-27,full mid-level,available,3000000,2027-04-11,,,,made up,\n", "")
    league("exceptions.csv", "PNH,2026-27,bi-annual,available,1000001,2027-04-11,,,,made up,\n", "")
    move = ("sign", "Herons", "Dovetail", "5,000,000", "1")
    said = words("scenario", *move, "then", "waive", "Herons", "9073", "--data", league.folder)
    assert "The next moves count Crispin Dovetail as paid with its room mid-level exception (rule S6)." in said
    assert "The next moves" not in words(*move, "--data", league.folder)


@pytest.mark.parametrize("move", [("trade", "Herons", "9054", "Gulls", "9007"), ("waive", "Herons", "9054")])
def test_someone_who_thinks_the_reported_trade_happened_gets_the_note(ask, move):
    answer = ask(*move, code=1)
    assert answer["questions"] and reported(answer) == ["goats-herons"]


def test_a_pick_that_moved_with_the_trade_does_not_stop_anything(ask, league):
    # The Herons get two more 2028 seconds, so once the trade is official "2028 second" fits either of those
    league("picks.csv", "LKF,2028,2,LKF,", "LKF,2028,2,PNH,")
    league("picks.csv", "RDG,2028,2,RDG,", "RDG,2028,2,PNH,")
    assert reported(ask("player", "9054", "--data", league.folder)) == ["goats-herons"]
    league("picks.csv", "PNH,2028,2,PNH,", "PNH,2028,2,RDG,")
    league("salaries.csv", "PNH,2026-27,9068", "PNX,2026-27,9068")
    league("salaries.csv", "RDG,2026-27,9054", "PNH,2026-27,9054")
    league("salaries.csv", "PNX,2026-27,9068", "RDG,2026-27,9068")
    assert reported(ask("player", "9054", "--data", league.folder)) == []


def test_a_draft_that_is_over_does_not_stop_anything_either(ask, league):
    league(
        "reported.csv", HERONS_ROW, 'goats-herons,2026-12-25,PNH,"9068, 2026 first top-4 protected; then 2028 second",'
    )
    assert reported(ask("player", "9054", "--data", league.folder)) == []


def test_the_days_of_the_start_and_the_end_are_said_when_they_differ(say):
    said = say(("waive", "Gulls", "9014"), ("waive", "Gulls", "9013", "--on", "2027-04-20"))
    assert "Start is December 26, 2026 and end is April 20, 2027" in said
    assert "Start is December" not in say(("waive", "Gulls", "9014"), ("waive", "Gulls", "9013"))


@pytest.mark.parametrize(("second", "verdict"), [("$495,000", "legal"), ("$495,001", "not legal")])
def test_a_second_trade_counts_the_cash_the_first_one_sent(plan, second, verdict):
    # A team can send $8,495,000 in a season (rule L11), so $8,000,000 leaves $495,000
    first = ("trade", "Gulls", "$8,000,000", "Goats", "2029 second")
    answer = plan(first, ("trade", "Gulls", second, "Herons", "2028 second"))
    (gulls,) = [t for t in answer["moves"][1]["teams"] if t["team"]["id"] == "HCG"]
    (cash,) = [c for c in gulls["checks"] if c["about"] == "cash"]
    assert (answer["moves"][1]["verdict"], cash["left"]) == (verdict, 495_000)
    alone = plan(("trade", "Gulls", second, "Herons", "2028 second"), ("waive", "Goats", "9054"))
    assert alone["moves"][0]["verdict"] == "legal"
