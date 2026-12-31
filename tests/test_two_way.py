"""Moving a team's own two-way player to a regular deal (rule S18), asked through the command line (#94).

Expected answers are worked out by hand from the CBA, Articles II 11(f) and (g), VII 2(d)(1)(i)(F), 6 and 8(d)(ii).

Vanterpool is on a two-way deal with the Goats and has 2 years in the league. Birdsong is on one with the Gulls, who
have 15 regular players. On December 26 a deal covers 107 of the season's 174 days, so the minimum pays $834,946 with
no years in the league and $1,506,253 with two. The teams are described at the top of test_signing.py.
"""

import pytest
from test_signing import FIRST, HERONS_FULL, OVER_THE_CAP, broken, doubts, goats_at, reasons, result

THIS, NEXT = "2026-27", "2027-28"
FULL = (*HERONS_FULL, "PNH,2026-27,full mid-level,available,15044000")
ON_THE_HERONS = ("salaries.csv", "RDG,2026-27,9062,two-way", "PNH,2026-27,9062,two-way")
TOP_UP = 671_307  # $1,506,253 less $834,946


def facts(player, *, ends="", years="", free=""):
    """His two-way deal's last season, his years in the league, and if he signed that deal as a free agent."""
    was = f"{player},no,0,0,no,none,,none,no,none,none,,,"
    old = {"9017": ",,,", "9062": ",2,,"}[player]
    return ("trade_facts.csv", was + old, f"{was}{ends},{years},{free},")


def birdsong(free, ends=THIS, years=0):
    return facts("9017", ends=ends, years=years, free=free)


def gulls_left(room):
    """The Gulls with that much under the first apron, where they are locked, once he counts for his $834,946."""
    pay = 5_000_000 + 209_015_000 - 201_091_658 - 834_946 - room
    return ("salaries.csv", "HCG,2026-27,9009,active,5000000", f"HCG,2026-27,9009,active,{pay}")


def how(move):
    return move["from_two_way"]["how"]


# Who can do it, and if he has to agree


@pytest.mark.parametrize(
    ("ends", "seasons", "expected", "words_say"),
    [
        (THIS, 1, "option", "He doesn't have to agree"),
        (THIS, 2, "new deal", "he has to agree to it"),
        (NEXT, 2, "option", "He doesn't have to agree"),
        (NEXT, 1, "new deal", "he has to agree to it"),
        ("", 1, "not known", "We don't know when that ends, so we can't say if he has to agree"),
        ("", 2, "not known", "We don't know when that ends, so we can't say if he has to agree"),
    ],
)
def test_the_team_alone_can_only_give_the_minimum_for_what_is_left(
    sign, words, league, ends, seasons, expected, words_say
):
    move = sign("Goats", "9062", "minimum", seasons, edits=[facts("9062", ends=ends, years=2)])
    assert (result(move), how(move)) == (("legal", "S8"), expected)
    said = words("sign", "Goats", "9062", "minimum", seasons, "--data", league.folder)
    assert words_say in said and "(rule S18)" in said and "Lionel Vanterpool from his two-way deal" in said


def test_an_end_only_one_source_has_is_named(sign, words, league):
    move = sign("Goats", "9062", "minimum", 1, edits=[facts("9062", ends=f'"{THIS}, only BALLDONTLIE"', years=2)])
    assert (how(move), move["from_two_way"]["one_source"]) == ("option", "BALLDONTLIE")
    said = words("sign", "Goats", "9062", "minimum", 1, "--data", league.folder)
    assert "The team can likely do this alone" in said and "Only BALLDONTLIE says when his two-way deal ends." in said


@pytest.mark.parametrize("extra", [["--option"], []])
def test_more_money_or_an_option_is_always_a_new_deal(sign, words, league, extra):
    """Whenever his two-way deal ends."""
    league("trade_facts.csv", *facts("9062", ends=f'"{THIS}, only BALLDONTLIE"', years=2)[1:])
    pay = "minimum" if extra else 1_600_000
    move = sign("Goats", "9062", pay, 2, *extra, edits=[goats_at(210_000_000)])
    assert (move["verdict"], how(move)) == ("legal", "new deal")
    said = words("sign", "Goats", "9062", pay, 2, *extra, "--data", league.folder)
    assert "This is a new deal" in said and "BALLDONTLIE" not in said


def test_no_other_team_can_sign_him(sign, ask, words):
    for typed in (["minimum", 1], ["50,000,000", 4], []):
        move = sign("Herons", "9062", *typed)
        assert (move["verdict"], broken(move)) == ("not legal", {("S18", "another team's")})
        rule = ask("sign", "Herons", "9062", *typed)["rules"]["S18"]
        assert rule["kind"] == "signing" and rule["link"].startswith("https://")
        assert "on a two-way deal with the Ridgemont Goats, so only they can" in words("sign", "Herons", "9062", *typed)


def test_a_player_on_a_regular_deal_still_cannot_be_signed(sign):
    (question,) = sign("Goats", "9053", "minimum", 1, code=1)
    assert question["problem"] == "is under contract, so he can't be signed"


# What the deal can be


def test_four_years_with_the_full_mid_level_bring_the_first_apron_lock(sign):
    edits = [ON_THE_HERONS, OVER_THE_CAP, FULL]
    move = sign("Herons", "9062", 15_044_000, 4, edits=edits)
    assert (result(move), how(move)) == (("legal", "S4"), "new deal")
    assert (move["lock"]["line"], move["lock"]["rule"]) == (FIRST, "S4")
    assert (move["deal"]["counts"], move["way"]["left"]) == (15_044_000, 0)
    assert reasons(sign("Herons", "9062", 15_044_001, 4), "S4")["too much"] == 1


def test_three_years_at_the_minimum_is_not_legal(sign):
    move = sign("Goats", "9062", "minimum", 3)
    assert result(move) == ("not legal", None)
    assert reasons(move, "S8")["too long"] == 1


def test_he_is_paid_for_the_days_left_counting_the_day_itself(sign):
    """From February 1 to April 11 is 70 of the 174 days: $2,449,421 x 70 / 174. One day later it is 69."""
    for day, pay in (("2027-02-01", 985_399), ("2027-02-02", 971_322)):
        move = sign("Goats", "9062", "minimum", 1, "--on", day)
        assert (move["deal"]["pays"], move["deal"]["counts"], move["verdict"]) == (pay, pay, "legal")


def test_the_last_day_is_the_last_day_of_the_regular_season(sign, words):
    typed = "Goats", "9062", "minimum", 1, "--on"
    assert sign(*typed, "2027-04-11")["verdict"] == "legal"
    assert "last day to sign, and only until the team's last game starts (rule S15)" in words(
        *("sign", *typed), "2027-04-11"
    )
    move = sign(*typed, "2027-04-12")
    assert move["verdict"] == "not legal" and "S15" in {rule for rule, _ in broken(move)}


def test_the_most_a_team_can_offer_him(sign):
    move = sign("Herons", "9062", "most", 4, edits=[ON_THE_HERONS, OVER_THE_CAP, FULL])
    assert (move["verdict"], move["deal"]["pays"], how(move)) == ("legal", 15_044_000, "new deal")


# The roster


def test_a_team_with_15_players_has_to_waive_someone_and_gets_its_two_way_spot_back(sign, words, league):
    move = sign("Gulls", "9017", "minimum", 1, edits=[birdsong("no")])
    assert move["verdict"] == "legal"
    assert (move["after"]["players"], move["after"]["two_way"]) == (16, 0)
    assert "waive" in words("sign", "Gulls", "9017", "minimum", 1, "--data", league.folder)


def test_after_waiving_someone_he_takes_the_15th_spot(plan):
    answer = plan(("waive", "Gulls", "9013"), ("sign", "Gulls", "9017", "minimum", "1"), edits=[birdsong("no")])
    move, sheet = answer["moves"][1], next(s for s in answer["cap_sheets"] if s["team"]["id"] == "HCG")
    assert (move["verdict"], move["after"]["players"], move["after"]["two_way"]) == ("legal", 15, 0)
    assert "9017" in [p["player"] for p in sheet["players"]] and not sheet["two_way"]


# Tax and aprons


@pytest.mark.parametrize(("free", "top_up", "maybe"), [("yes", TOP_UP, 0), ("no", 0, 0), ("", 0, TOP_UP)])
def test_the_top_up_depends_on_how_he_signed_his_two_way_deal(sign, words, league, free, top_up, maybe):
    move = sign("Gulls", "9017", "minimum", 1, edits=[birdsong(free)])
    deal = move["deal"]
    assert (deal["counts"], deal["top_up"], deal["maybe_top_up"]) == (834_946, top_up, maybe)
    assert move["verdict"] == "legal"
    said = words("sign", "Gulls", "9017", "minimum", 1, "--data", league.folder)
    assert ("We don't know which (rule M3)" in said) is bool(maybe)
    assert (f"${TOP_UP:,}" in said) is (free != "no")


@pytest.mark.parametrize(
    ("free", "room", "verdict"),
    [
        ("yes", TOP_UP, "legal"),
        ("yes", TOP_UP - 1, "not legal"),
        ("no", 0, "legal"),
        ("no", -1, "not legal"),
        ("", TOP_UP, "legal"),
        ("", TOP_UP - 1, "can't tell"),
        ("", -1, "not legal"),
    ],
)
def test_the_top_up_counts_for_a_hard_cap(sign, free, room, verdict):
    move = sign("Gulls", "9017", "minimum", 1, edits=[birdsong(free), gulls_left(room)])
    assert move["verdict"] == verdict
    assert doubts(move) == ({"M3"} if verdict == "can't tell" else set())


# What comes after


def test_a_trade_afterwards_says_the_first_day_he_can_go(plan):
    """Rule T17: three months, which is later than December 15."""
    move = ("sign", "Goats", "9062", "minimum", "2")
    for day, first in (("2027-01-15", "2027-04-15"), ("2026-12-26", "2027-03-26")):
        answer = plan((*move, "--on", day), ("trade", "Goats", "9062", "Herons", "2028 second", "--on", "2027-02-10"))
        goats = next(t for t in answer["moves"][1]["teams"] if t["team"]["id"] == "RDG")
        (wait,) = [c for c in goats["checks"] if c.get("rule") == "T17"]
        assert (answer["moves"][1]["verdict"], wait["result"], wait["first_day"]) == ("not legal", "broken", first)


def test_a_later_move_only_doubts_what_an_unknown_top_up_can_change(plan):
    """The Gulls have over $7,000,000 left under the first apron, and it can't add that much."""
    moves = ("waive", "Gulls", "9013"), ("sign", "Gulls", "9017", "minimum", "1")
    answer = plan(*moves, ("sign", "Gulls", "Dovetail", "minimum", "1"), edits=[birdsong("")])
    assert answer["moves"][2]["verdict"] == "legal"


def test_waiving_him_afterwards_goes_by_the_day_he_moved(plan):
    """In a buyout he keeps at least one day on the team and two on waivers: three of 174 days of $2,449,421."""
    answer = plan(("sign", "Goats", "9062", "minimum", "1"), ("waive", "Goats", "9062"))
    assert answer["moves"][1]["dead_money"][0]["least"] == 42_231


@pytest.mark.parametrize(("seasons", "unsure"), [("1", True), ("2", False)])
def test_a_one_season_deal_may_give_him_a_veto(plan, seasons, unsure):
    """Rule T14: it does if he was with the team last season too, and nobody has said if he was."""
    trade = ("trade", "Goats", "9062", "Herons", "2028 second", "--on", "2027-02-10")
    answer = plan(("sign", "Goats", "9062", "minimum", seasons), trade)
    assert ("T14" in str(answer["moves"][1])) is unsure


def test_no_bird_rights_even_if_we_do_not_know_the_teams_holds(sign, words, league):
    move = sign("Goats", "9062", 20_000_000, 2, edits=[("holds.csv", "RDG,2026-27,,none,,,,,,made up\n", "")])
    assert (move["verdict"], doubts(move)) == ("not legal", set())
    said = words("sign", "Goats", "9062", 20_000_000, 2, "--data", league.folder)
    assert "no Bird rights to use while his two-way deal runs. That is our reading" in said


def test_a_reported_move_is_checked_the_same_way(ask, league):
    with (league.folder / "reported_signings.csv").open("a") as file:
        head = (league.folder / "reported_signings.csv").read_text().splitlines()
        row = dict(zip(head[0].split(","), head[1].split(","), strict=False))
        row |= {"player_id": "9062", "team": "RDG", "seasons": "2", "salary": ""}
        file.write(",".join(row.values()) + "\n")
    answer = ask("reported", "9062", "--data", league.folder)
    (move,) = answer["moves"]
    assert (move["kind"], move["verdict"], move["from_two_way"]["rule"]) == ("sign", "legal", "S18")


# The data


@pytest.mark.parametrize(
    ("free", "player"),
    [("maybe", "9062"), ("yes", "9053")],
)
def test_the_column_only_takes_yes_or_no_for_a_two_way_player(words, league, free, player):
    path = league.folder / "trade_facts.csv"
    lines = path.read_text().splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.startswith(f"{player},"))
    cells = lines[at].split(",")
    cells[lines[0].split(",").index("two_way_free_agent")] = free
    lines[at] = ",".join(cells)
    path.write_text("".join(lines))
    said = words("sheet", "Goats", "--data", league.folder, code=1)
    assert "trade_facts.csv" in said and "two_way_free_agent" in said
