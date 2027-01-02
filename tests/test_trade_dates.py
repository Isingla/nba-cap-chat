"""Who can be traded, and on which day: rules T10 to T14, T16 and T17, asked through the command line.

The days and answers were worked out from the CBA (Article VII 6(j)(4) and 8(b) to 8(f), Article XI 5(j)) and the
by-laws (4.01 and 5.06). Someone who hadn't seen the code or its answers worked out the same cases, and agreed.
"""

from datetime import date, datetime, timedelta

import pytest
from test_trade import COMBINE, SWAP, broken, check, facts, open_rules, team

NEXT_SEASON = [  # without these rows, both players' deals end this season
    ("salaries.csv", f"{row},2026-27,{player},", f"{row},2027-28,{player},active,{pay},,,,yes,,,made up\n" + now)
    for row, player, pay in (("HCG", "9006", 12000000), ("RDG", "9053", 13000000))
    for now in [f"{row},2026-27,{player},"]
]


@pytest.fixture
def trade(ask, league):
    """Check a trade on a day, after some changes to the made-up league. Its own day is December 26, 2026."""

    def run(*sides, on=None, edits=()):
        for edit in edits:
            league(*edit)
        (move,) = ask("trade", *sides, *(["--on", on] if on else []), "--data", league.folder)["moves"]
        return move

    return run


def waits(move, id_):
    """Each player on this team who can't be traded that day: the rule, and the first day he can be."""
    return {c["player"]: (c["rule"], c["first_day"]) for c in team(move, id_)["checks"] if c["about"] == "trade date"}


# The day a trade is checked on


def test_with_no_date_a_real_trade_is_checked_on_the_day_it_is_entered(ask, league, monkeypatch):
    monkeypatch.setattr("nba_cap.cli.clock", lambda: datetime(2027, 1, 9, 12))
    folder = league("league.json", '"made_up": true', '"made_up": false')
    answer = ask("trade", *SWAP, "--data", folder)
    assert (answer["moves"][0]["day"], answer["data"]["as_of"]) == ("2027-01-09", "2026-12-26")
    assert not answer["moves"][0]["assumes_todays_rosters"]


def test_the_made_up_league_stays_on_its_own_day(ask, monkeypatch):
    monkeypatch.setattr("nba_cap.cli.clock", lambda: datetime(2031, 1, 9, 12))
    assert ask("trade", *SWAP)["moves"][0]["day"] == "2026-12-26"


def test_a_later_day_says_it_assumes_todays_rosters(ask, words):
    assert ask("trade", *SWAP)["moves"][0]["assumes_todays_rosters"] is False
    move = ask("trade", *SWAP, "--on", "2026-12-27")["moves"][0]
    assert (move["verdict"], move["day"], move["assumes_todays_rosters"]) == ("legal", "2026-12-27", True)
    said = words("trade", *SWAP, "--on", "2027-02-01")
    assert "LEGAL, checked as of February 1, 2027" in said
    assert "This assumes today's rosters and contracts stay as they are until then." in said


@pytest.mark.parametrize(
    ("day", "says"),
    [
        ("2027-07-01", "days up to June 30, 2027"),
        ("2026-12-25", "rosters are from December 26, 2026"),
        ("next week", "2027-01-31"),
        ("2027-02-30", "2027-01-31"),
    ],
)
def test_a_day_we_cannot_check_is_refused_with_a_reason(ask, words, day, says):
    answer = ask("trade", *SWAP, "--on", day, code=1)
    assert answer["moves"] == answer["cap_sheets"] == []
    (question,) = answer["questions"]
    assert (question["asked"], question["about"]) == (day, "day") and says in question["problem"]
    assert says in words("trade", *SWAP, "--on", day, code=1)


@pytest.mark.parametrize("day", ["2027-06-29", "2027-06-30"])
def test_june_30_is_still_checked(trade, day):
    assert trade(*SWAP, on=day)["day"] == day


@pytest.mark.parametrize(("hour", "minute", "verdict"), [(14, 59, "legal"), (15, 0, "not legal")])
def test_a_trade_entered_after_the_hour_of_the_deadline_is_too_late(ask, league, monkeypatch, hour, minute, verdict):
    monkeypatch.setattr("nba_cap.cli.clock", lambda: datetime(2027, 2, 11, hour, minute))
    folder = league("league.json", '"made_up": true', '"made_up": false')
    (move,) = ask("trade", *SWAP, "--data", folder)["moves"]
    assert (move["verdict"], move["assumes_todays_rosters"]) == (verdict, False)


def test_old_data_after_june_30_is_refused_even_without_a_day(ask, league, monkeypatch):
    monkeypatch.setattr("nba_cap.cli.clock", lambda: datetime(2027, 7, 1, 12))
    folder = league("league.json", '"made_up": true', '"made_up": false')
    assert "June 30, 2027" in ask("trade", *SWAP, "--data", folder, code=1)["questions"][0]["problem"]


def test_exceptions_and_the_cap_sheet_follow_the_day(ask):
    """The Gulls' $6,500,000 trade exception runs out on February 5, 2027."""
    asked = ("trade", "Gulls", "nothing", "Goats", "9055")
    for day, way, left in [("2027-02-05", ["T3"], True), ("2027-02-06", ["T8"], False)]:
        answer = ask(*asked, "--on", day)
        assert check(answer["moves"][0], "HCG")["way"] == way
        listed = answer["cap_sheets"][0]["exceptions"]["list"]
        assert any(e["expires"] == "2027-02-05" for e in listed) is left


# Waiting after a signing, an extension, a claim or a move from a two-way deal


def day_by_day(limit):
    first = date.fromisoformat(limit)
    return [((first + timedelta(days=d)).isoformat(), d >= 0) for d in (-1, 0, 1)]


@pytest.mark.parametrize(
    ("rule", "first"),
    [("T11", "2027-01-15"), ("T12", "2027-01-08"), ("T17", "2027-01-31")],
)
def test_a_player_who_has_to_wait_cannot_be_traded_until_that_day(trade, rule, first):
    edits = [facts("9053", tradeable_from=first, wait_rule=rule)]
    for day, allowed in day_by_day(first):
        move = trade(*SWAP, on=day, edits=edits)
        edits = ()
        assert move["verdict"] == ("legal" if allowed else "not legal"), day
        assert waits(move, "RDG") == ({} if allowed else {"9053": (rule, first)})
        assert (rule in move["rules"]) is not allowed
        assert move["first_day"] == (
            None if allowed else {"day": first, "verdict": "legal", "because": [], "rule": None, "conditions": []}
        )


@pytest.mark.parametrize(
    ("first", "blocked", "day_30"),
    [
        ("2027-02-04", "2027-02-02", ["2027-02-03"]),  # a Wednesday
        # A last day on a Saturday or Sunday moves to Monday, and we can't see which of the three was the 30th
        ("2027-02-02", "2027-01-29", ["2027-01-30", "2027-01-31", "2027-02-01"]),
    ],
)
def test_on_day_30_after_a_claim_he_likely_cannot_be_traded(trade, words, league, first, blocked, day_30):
    """The by-laws say "for a period of thirty (30) days", and Hoops Rumors frees him on day 30 itself (rule T16)."""
    edits = [facts("9053", tradeable_from=first, wait_rule="T16")]
    assert trade(*SWAP, on=blocked, edits=edits)["verdict"] == "not legal"
    for day in day_30:
        move = trade(*SWAP, on=day)
        assert (move["verdict"], waits(move, "RDG")) == ("likely not legal", {"9053": ("T16", first)})
        assert move["first_day"]["day"] == first
    (fact,) = team(move, "RDG")["rests_on"]
    assert fact["both_sides"]["for"] and "Hoops Rumors" in fact["both_sides"]["against"][0]["text"]
    said = words("trade", *SWAP, "--on", day_30[0], "--data", league.folder)
    assert "LIKELY NOT LEGAL: Abner Whitlock can't be traded until" in said and "\nNOT LEGAL" not in said
    assert "  Against: Hoops Rumors frees a player on day 30 itself" in said
    assert trade(*SWAP, on=first)["verdict"] == "legal"


def test_when_several_days_apply_the_last_one_is_given(trade):
    edits = [
        facts("9053", tradeable_from="2027-01-15", wait_rule="T11"),
        facts("9006", tradeable_from="2027-01-08", wait_rule="T12"),
    ]
    move = trade(*SWAP, edits=edits)
    assert waits(move, "RDG") | waits(move, "HCG") == {"9053": ("T11", "2027-01-15"), "9006": ("T12", "2027-01-08")}
    assert move["first_day"]["day"] == "2027-01-15"


# He came in a sign-and-trade with a big raise, so sources disagree on December 15 or January 15 (rule T11)

JANUARY = "2027-01-15"


def maybe(first, second=JANUARY, player="9053"):
    return facts(player, tradeable_from=f'"{first}, maybe {second}"', wait_rule="" if first == "none" else "T11")


@pytest.mark.parametrize("first", ["none", "2026-12-15"])
@pytest.mark.parametrize(
    ("day", "verdict"),
    [("2026-12-26", "likely legal"), ("2027-01-14", "likely legal"), ("2027-01-15", "legal"), ("2027-02-01", "legal")],
)
def test_a_second_day_that_isnt_confirmed_makes_it_likely_until_then(trade, first, day, verdict):
    move = trade(*SWAP, on=day, edits=[maybe(first)])
    assert move["verdict"] == verdict and move["first_day"] is None
    named = [(fact["rule"], fact["missing_fact"]) for side in move["teams"] for fact in side["rests_on"]]
    assert named == ([("T11", True)] if verdict == "likely legal" else [])
    assert ("T11" in move["rules"]) is (verdict == "likely legal")


def test_the_doubt_in_words(trade, words, league):
    trade(*SWAP, edits=[maybe("none")])
    said = words("trade", *SWAP, "--data", league.folder)
    assert "LIKELY LEGAL, checked as of December 26, 2026" in said
    assert (
        "This rests on something that isn't confirmed: that Abner Whitlock, who came in a sign-and-trade with a big "
        "raise, can be traded before January 15, 2027 (rule T11)." in said
    )
    for part in ("For: The CBA says", "Against: The January 15 rule", "None was found", "wait until January 15."):
        assert part in said
    assert said.count("This rests on") == 1


def test_until_the_sure_day_he_still_cant_be_traded_and_then_it_is_likely(trade, words, league):
    move = trade(*SWAP, on="2027-01-04", edits=[maybe("2027-01-05")])
    assert move["verdict"] == "not legal" and waits(move, "RDG") == {"9053": ("T11", "2027-01-05")}
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2027-01-05", "likely legal")
    said = words("trade", *SWAP, "--on", "2027-01-04", "--data", league.folder)
    assert "The first day this trade could happen is likely January 5, 2027." in said and "This rests on" not in said


def test_the_doubt_doesnt_soften_a_trade_that_is_out_anyway(trade):
    other = facts("9006", tradeable_from="2027-01-08", wait_rule="T12")
    move = trade(*SWAP, edits=[maybe("none"), other])
    assert move["verdict"] == "not legal"
    assert (move["first_day"]["day"], move["first_day"]["verdict"]) == ("2027-01-08", "likely legal")


def test_the_doubt_doesnt_hide_something_we_dont_know(trade):
    assert trade(*SWAP, edits=[maybe("none"), facts("9006", tradeable_from="")])["verdict"] == "can't tell"


# The trade deadline


@pytest.mark.parametrize(
    ("day", "verdict"),
    [
        ("2027-02-10", "legal"),
        ("2027-02-11", "legal"),
        ("2027-02-12", "not legal"),
        ("2027-04-11", "not legal"),
        ("2027-04-12", "can't tell"),  # nobody has said who is in the playoffs
        ("2027-04-13", "can't tell"),
    ],
)
def test_no_trades_from_the_deadline_until_the_season_ends(trade, day, verdict):
    move = trade(*SWAP, on=day, edits=NEXT_SEASON)
    assert move["verdict"] == verdict
    closed = [c["first_day"] for c in move["checks"] if c["rule"] == "T10" and c["result"] == "broken"]
    assert closed == (["2027-04-12"] if verdict == "not legal" else [])
    if verdict == "not legal":
        assert move["first_day"] == {
            "day": "2027-04-12",
            "verdict": "can't tell",
            "because": [],
            "rule": None,
            "conditions": [],
        }
    assert move["closes_at"] == ("15:00" if day == "2027-02-11" else None)
    if verdict == "can't tell":  # test_trade_after_season.py has the rest
        assert open_rules(move) | open_rules(move, "HCG") | open_rules(move, "RDG") == {"T21"}


@pytest.mark.parametrize(
    ("option", "ends"),
    [(None, True), ("team option", True), ("player option", True), ("mutual option", True)]
    + [("", False), ("player option, picked up", False)],
)
def test_a_deal_that_could_end_this_season_cannot_be_traded_after_the_deadline(trade, option, ends):
    edits = [NEXT_SEASON[0]]
    if option is not None:
        (name, was, row) = NEXT_SEASON[1]
        cell = f'"{option}"' if "," in option else option
        edits.append((name, was, row.replace("13000000,,,,yes", f"13000000,,,{cell},yes")))
    for day in ("2027-02-12", "2027-04-12"):
        move = trade(*SWAP, on=day, edits=edits)
        edits = ()
        assert waits(move, "RDG") == ({"9053": ("T10", None)} if ends else {})
        assert not waits(move, "HCG")
        if ends:
            assert move["verdict"] == "not legal"
            because = [{"player": "9053", "name": "Abner Whitlock", "can_use_option": option is not None}]
            assert move["first_day"] == {
                "day": None,
                "verdict": None,
                "because": because,
                "rule": "T10",
                "conditions": [],
            }
    assert (move["verdict"] == "can't tell") is not ends


@pytest.mark.parametrize(("continues", "first"), [(True, "2027-04-12"), (False, None)])
def test_a_wait_that_ends_after_the_deadline_moves_to_the_end_of_the_season(trade, continues, first):
    """Signed November 20 and free after February 20, when nobody can trade."""
    edits = [facts("9053", tradeable_from="2027-02-20", wait_rule="T11"), *(NEXT_SEASON if continues else ())]
    move = trade(*SWAP, edits=edits)
    assert waits(move, "RDG") == {"9053": ("T11", "2027-02-20")}
    assert move["first_day"]["day"] == first
    assert "T10" in move["rules"]
    assert [p["player"] for p in move["first_day"]["because"]] == ([] if continues else ["9006", "9053"])


def test_a_wait_past_june_30_gives_no_day_we_can_check(trade):
    edits = [facts("9053", tradeable_from="2027-07-08", wait_rule="T12"), *NEXT_SEASON]
    move = trade(*SWAP, edits=edits)
    assert waits(move, "RDG") == {"9053": ("T12", "2027-07-08")}
    assert move["first_day"] == {"day": None, "verdict": None, "because": [], "rule": None, "conditions": []}


def test_how_long_a_two_way_deal_runs_is_not_known(trade):
    sides = ("Gulls", "9006, Ignatius Birdsong", "Goats", "9053")
    move = trade(*sides, on="2027-04-12", edits=NEXT_SEASON)
    (doubt,) = [d for d in team(move, "HCG")["unclear"] if d["rule"] == "T10"]
    assert doubt["missing_fact"] and "Ignatius Birdsong" in doubt["what"]


def test_picks_cannot_be_traded_after_the_deadline_either(trade):
    move = trade("Gulls", "2029 first", "Goats", "2029 second", on="2027-03-01")
    assert (move["verdict"], [c["rule"] for c in move["checks"]]) == ("not legal", ["T10"])


# Two months before a player can be combined with others
ROOM = [  # so that the Foxes, who take back $1,000,000 more, stay under the line they are locked under
    ("salaries.csv", "LKF,2026-27,9034,active,40000000", "LKF,2026-27,9034,active,38000000"),
]


def test_a_recent_arrival_cannot_be_combined_until_his_day(trade):
    """Larkspur and Inkwell are needed together. Neither covers the $24,000,000 player alone."""
    edits = [
        *ROOM,
        facts("9052", combine_from="2027-02-03"),
    ]
    for day, allowed in day_by_day("2027-02-03"):
        move = trade(*COMBINE, on=day, edits=edits)
        edits = ()
        assert (move["verdict"], check(move, "RDG")["result"]) == (
            ("legal", "pass") if allowed else ("not legal", "broken")
        )
        if not allowed:
            assert check(move, "RDG")["combine_wait"] == {
                "rule": "T13",
                "first_day": "2027-02-03",
                "players": [{"player": "9052", "name": "Tobias Larkspur", "first_day": "2027-02-03"}],
            }
            assert move["first_day"] == {
                "day": "2027-02-03",
                "verdict": "legal",
                "because": [],
                "rule": None,
                "conditions": [],
            }
            assert "T13" in move["rules"]


def test_two_recent_arrivals_need_the_later_day(trade):
    edits = [
        *ROOM,
        facts("9052", combine_from="2027-01-20"),
        facts("9054", combine_from="2027-02-03"),
    ]
    assert check(trade(*COMBINE, edits=edits), "RDG")["combine_wait"]["first_day"] == "2027-02-03"


def test_waiting_to_be_combined_is_not_blamed_when_the_salaries_would_not_match_anyway(trade):
    """$10,000,000 more puts the Goats over the second apron, so they can't combine anybody."""
    over = ("salaries.csv", "RDG,2026-27,9050,active,35000000", "RDG,2026-27,9050,active,45000000")
    move = trade(*COMBINE, edits=[*ROOM, over, facts("9052", combine_from="2027-02-03")])
    assert broken(move, "RDG") and check(move, "RDG")["combine_wait"] is None
    assert move["first_day"] is None and "T13" in move["rules"]


def test_a_missing_day_to_be_combined_gives_cant_tell(trade):
    edits = [
        *ROOM,
        facts("9052", combine_from=""),
    ]
    move = trade(*COMBINE, edits=edits)
    assert (move["verdict"], open_rules(move, "RDG")) == ("can't tell", {"T13"})


# Players who can say no


def test_a_player_who_can_block_a_trade_makes_it_legal_on_that_condition(trade, words, league):
    move = trade(*SWAP, edits=[facts("9053", can_veto="yes")])
    assert move["verdict"] == "legal"
    assert move["conditions"] == [{"rule": "T14", "player": "9053", "name": "Abner Whitlock", "what": "agrees to it"}]
    assert "T14" in move["rules"]
    said = words("trade", *SWAP, "--data", league.folder)
    assert "LEGAL, if Abner Whitlock agrees to it (rule T14), checked as of December 26, 2026" in said


def test_two_players_who_can_block_it_are_both_named(words, league):
    for player in ("9006", "9053"):
        league(*facts(player, can_veto="yes"))
    said = words("trade", *SWAP, "--data", league.folder)
    assert "LEGAL, if Jasper Fairweather and Abner Whitlock agree to it (rule T14), checked" in said


def test_a_player_who_can_block_it_does_not_hide_a_broken_rule(words, league):
    folder = league(*facts("9053", can_veto="yes", tradeable_from="2027-01-15", wait_rule="T11"))
    said = words("trade", *SWAP, "--data", folder)
    assert "NOT LEGAL, checked" in said
    assert "Abner Whitlock would also have to agree to it (rule T14)." in said


def test_after_a_matched_offer_he_cannot_go_to_the_team_that_made_it_even_if_he_agrees(trade):
    edits = [facts("9053", can_veto="yes", cannot_go_to="HCG")]
    move = trade(*SWAP, edits=edits)
    assert (move["verdict"], waits(move, "RDG")) == ("not legal", {"9053": ("T14", None)})
    assert (
        move["first_day"] == {"day": None, "verdict": None, "because": [], "rule": None, "conditions": []}
        and not move["conditions"]
    )
    move = trade("Herons", "9068", "Goats", "9053")
    assert (move["verdict"], len(move["conditions"])) == ("legal", 1)


MATCHED = facts("9053", can_veto="yes", cannot_go_to="PNH")
FIRST_TRADE = ("trade", "Gulls", "9006", "Goats", "9053", "--on", "2026-12-28")
SECOND_TRADE = ("trade", "Gulls", "9053", "Goats", "9006", "--on", "2026-12-29")


def test_after_a_match_and_one_trade_he_likely_does_not_have_to_agree_to_the_next(plan, words, league):
    """ "the ROFR Team may not trade the Restricted Free Agent ... without the player's consent" (XI 5(j))."""
    away = ("trade", "Gulls", "9053", "Foxes", "9037", "--on", "2026-12-29")
    first, second = plan(FIRST_TRADE, away, edits=[MATCHED])["moves"]
    assert (first["verdict"], [c["rule"] for c in first["conditions"]]) == ("legal", ["T14"])
    assert (second["verdict"], second["conditions"]) == ("likely legal", []), broken(second, "HCG")
    (fact,) = [f for f in team(second, "HCG")["rests_on"] if f["rule"] == "T14"]
    assert fact["both_sides"]["for"] and fact["both_sides"]["against"]
    said = words("scenario", *FIRST_TRADE, "then", *away, "--data", league.folder)
    assert "his old team matched an offer to him and has traded him since" in said


def test_after_that_trade_he_still_cannot_go_to_the_team_that_made_the_offer(plan):
    away = ("trade", "Gulls", "9053", "Herons", "2028 second", "--on", "2026-12-29")
    (_, second) = plan(FIRST_TRADE, away, edits=[MATCHED])["moves"]
    assert (second["verdict"], waits(second, "HCG")["9053"]) == ("not legal", ("T14", None))


def test_a_trade_before_his_team_matched_changes_nothing(trade, league):
    with (league.folder / "last_trades.csv").open("a") as file:
        file.write("9053,LKF,RDG,2026-02-01,,,made up\n")
    move = trade(*SWAP, edits=[MATCHED])
    assert (move["verdict"], [c["rule"] for c in move["conditions"]]) == ("legal", ["T14"])


def test_not_knowing_which_team_he_cannot_go_to_gives_cant_tell(trade):
    move = trade(*SWAP, edits=[facts("9053", can_veto="yes", cannot_go_to="")])
    assert (move["verdict"], open_rules(move, "RDG")) == ("can't tell", {"T14"})


def test_a_second_wait_that_only_matters_later_moves_the_first_day(trade):
    """Until January 10 an exception takes the $24,000,000 player, so nobody is combined. By January 15 it's gone."""
    row = "RDG,2026-27,trade,available,2000000,2027-01-20,first apron,Made by trading Ulysses Thornbury,,made up,\n"
    big = row.replace("2000000,2027-01-20,first apron", "24000000,2027-01-10,none")
    both = facts("9052", tradeable_from="2027-01-15", wait_rule="T11", combine_from="2027-02-03")
    move = trade(*COMBINE, edits=[*ROOM, ("exceptions.csv", row, row + big), both])
    assert check(move, "RDG")["result"] == "pass" and move["verdict"] == "not legal"
    assert move["first_day"] == {"day": "2027-02-03", "verdict": "legal", "because": [], "rule": None, "conditions": []}


@pytest.mark.parametrize(("day", "result"), [("2027-04-11", "waive first"), ("2027-04-12", "unclear")])
def test_after_the_season_a_team_can_have_more_players(trade, day, result):
    move = trade("Gulls", "Quillfeather", "Goats", "Abner Whitlock, Jasper Copperfield", on=day)
    assert check(move, "HCG", "roster")["result"] == result


def test_the_first_day_has_its_own_roster_limit(trade, words, league):
    """In October a team can have 21 players. By the first day this could happen, the most is 15."""
    edits = [("hard_caps.csv", "2026-12-15", "2026-09-15"), ("league.json", "2026-12-26", "2026-10-01")]
    edits.append(facts("9053", tradeable_from="2026-12-15", wait_rule="T11"))
    sides = ("Gulls", "Quillfeather", "Goats", "Abner Whitlock, Jasper Copperfield")
    move = trade(*sides, edits=edits)
    assert (move["conditions"], move["first_day"]["day"], move["first_day"]["verdict"]) == ([], "2026-12-15", "legal")
    assert [(c["team"], c["players"]) for c in move["first_day"]["conditions"]] == [("HCG", 1)]
    assert "T15" in move["rules"]
    said = words("trade", *sides, "--data", league.folder)
    assert "December 15, 2026, if the Gulls first waive a player they aren't trading (rule T15)." in said


# In words


def test_waits_in_words(words, league):
    folder = league(*facts("9053", tradeable_from="2027-01-15", wait_rule="T11"))
    said = words("trade", *SWAP, "--data", folder)
    assert "NOT LEGAL: Abner Whitlock can't be traded until January 15, 2027 (rule T11)." in said
    assert "The first day this trade could happen is January 15, 2027." in said
    assert "T11 Waiting time after signing (trade date, not fully confirmed) https://" in said
    said = words("trade", "Gulls", "9010", "Goats", "9053", "--data", folder)  # the money doesn't work either
    assert "The dates allow it from January 15, 2027, but it still wouldn't be legal then." in said


def test_the_deadline_in_words(words, league):
    assert "Trades close at 3 p.m. ET that day (rule T10)." in words("trade", *SWAP, "--on", "2027-02-11")
    said = words("trade", *SWAP, "--on", "2027-02-12")
    assert "NOT LEGAL: the trade deadline has passed, and trades open again on April 12, 2027 (rule T10)." in said
    assert "NOT LEGAL: Abner Whitlock's deal ends this season or could, so he can't be traded after the" in said
    assert (
        "It can't happen this season, because Jasper Fairweather's and Abner Whitlock's deals could end with it" in said
    )
    for edit in NEXT_SEASON:
        league(*edit)
    said = words("trade", *SWAP, "--on", "2027-02-12", "--data", league.folder)
    assert "The dates allow it from April 12, 2027, but we can't tell if it would be legal then." in said
    folder = league(*facts("9053", tradeable_from="2027-02-20", wait_rule="T11"))
    said = words("trade", *SWAP, "--data", folder)
    assert "Trades are closed from the deadline until then (rule T10)." in said


def test_a_player_who_cannot_be_combined_yet_in_words(words, league):
    for edit in ROOM:
        league(*edit)
    folder = league(*facts("9052", combine_from="2027-02-03"))
    said = words("trade", *COMBINE, "--data", folder)
    assert "a player here can't be combined with others yet" in said
    assert "Tobias Larkspur can't be combined with other players until February 3, 2027 (rule T13)." in said
    assert "depends on what is unclear" not in said
    league(facts("9052", combine_from="2027-02-03")[0], *facts("9052", combine_from="2027-02-03")[:0:-1])
    folder = league(*facts("9052", combine_from=""))
    said = words("trade", "Goats", "9052, 9054", "Herons", "9064", "--data", folder)
    assert "NOT LEGAL" in said and "can't be combined with others yet" not in said
