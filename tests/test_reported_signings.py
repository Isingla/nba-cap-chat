"""Signings in the news that aren't official yet (#140). The Gulls and Dovetail have agreed on two years, $5,477,000
this season. The Herons and Applegate have agreed on one, and the report doesn't say what he's paid."""

import pytest


def reported(answer):
    return [one["id"] for one in answer["reported"]]


def test_a_player_in_a_reported_signing_is_still_a_free_agent_with_a_note(ask):
    answer = ask("player", "Dovetail")
    (note,) = answer["reported"]
    assert (note["kind"], note["player"]["name"], note["team"]["id"]) == ("sign", "Crispin Dovetail", "HCG")
    assert (note["seasons"], note["salary"]) == (2, 5_477_000)
    assert (note["reported_on"], note["reporter"]) == ("2026-12-25", "Made-up reporter")
    assert note["link"].startswith("https://") and "could change" in note["note"]
    assert answer["players"][0]["contracts"] == []
    assert reported(ask("player", "9103")) == []


def test_the_list_never_changes_a_team(ask, league):
    gulls = ask("sheet", "Gulls", "--data", league.folder)
    (league.folder / "reported_signings.csv").unlink()
    assert ask("sheet", "Gulls", "--data", league.folder) == gulls
    assert ask("player", "Dovetail", "--data", league.folder)["reported"] == []


@pytest.mark.parametrize("name", ["9101", "Dovetail", "9101-gulls"])
def test_it_is_checked_as_a_made_up_signing(ask, name):
    answer = ask("reported", name)
    (move,) = answer["moves"]
    # Rule S7: the Gulls' bi-annual exception is $5,477,000, for two seasons at most
    assert (move["kind"], move["verdict"], move["way"]["rule"]) == ("sign", "legal", "S7")
    assert (move["deal"]["pays"], move["deal"]["seasons"], move["most_offer"]) == (5_477_000, 2, None)
    assert move["reported"]["reporter"] == "Made-up reporter" and "could change" in move["reported"]["note"]
    assert "9101" in [p["player"] for p in answer["cap_sheets"][0]["players"]]
    assert answer["reported"] == []  # the move says it already


def test_pay_the_team_cannot_give_is_not_legal(ask, league):
    league("reported_signings.csv", "9101,HCG,2,5477000", "9101,HCG,2,5477001")
    assert ask("reported", "Dovetail", "--data", league.folder)["moves"][0]["verdict"] == "not legal"


def test_a_minimum_deal_can_be_reported(ask, league):
    league("reported_signings.csv", "9101,HCG,2,5477000", "9101,HCG,2,minimum")
    (move,) = ask("reported", "Dovetail", "--data", league.folder)["moves"]
    assert move["deal"]["at_minimum"] and move["reported"]["salary"] == "minimum"


def test_with_no_pay_reported_it_gives_the_most_the_team_could_offer(ask):
    (move,) = ask("reported", "Applegate")["moves"]
    (typed,) = ask("sign", "Herons", "Applegate", "most", "1")["moves"]
    assert move["reported"]["salary"] is None and move["reported"]["seasons"] == 1
    # Rule M7: the Herons' $4,000,000 of cap room, once they give up two exceptions
    assert move["most_offer"]["salary"] == 4_000_000
    assert move["most_offer"] == typed["most_offer"]


@pytest.mark.parametrize("move", [("sign", "Herons", "Dovetail", "minimum", "1"), ("claim", "Gulls", "Dovetail")])
def test_any_move_with_him_gets_the_note(ask, move):
    assert reported(ask(*move)) == ["9101-gulls"]


def test_it_works_in_a_line_of_moves(plan):
    answer = plan(("waive", "Gulls", "9014"), ("reported", "Dovetail"), ("sign", "Gulls", "9103", "5,477,000", "1"))
    assert [move["verdict"] for move in answer["moves"]] == ["legal", "legal", "not legal"]  # the exception is used
    again = plan(("reported", "Dovetail"), ("reported", "Dovetail"), code=1)
    assert "is under contract" in again["questions"][0]["problem"]


def test_a_later_move_says_that_his_pay_was_not_reported(plan):
    answer = plan(("reported", "Applegate"), ("waive", "Herons", "9073"), ("waive", "Herons", "9072"))
    assert answer["moves"][0]["verdict"] == "legal"
    (on,) = answer["moves"][2]["builds_on"]
    assert (on["move"], on["pay_not_reported"]) == (1, True)


# Inkwell (9054) is on the Goats and in the reported trade with the Herons
BOTH = ("reported_signings.csv", "9102,PNH,1,,", "9054,PNH,1,,")


def test_a_player_in_a_reported_trade_and_a_reported_signing_is_a_question(ask, league):
    league(*BOTH)
    (question,) = ask("reported", "Inkwell", "--data", league.folder, code=1)["questions"]
    assert [one["id"] for one in question["options"]] == ["goats-herons", "9054-herons"]
    assert "out of date" in question["options"][1]["name"] and "out of date" not in question["options"][0]["name"]
    assert ask("reported", "goats-herons", "--data", league.folder)["moves"][0]["kind"] == "trade"


def test_it_asks_too_when_the_trade_is_the_one_that_is_out_of_date(ask, league):
    league("reported.csv", "RDG,9054,", "RDG,9101,")  # Dovetail was let go since
    (question,) = ask("reported", "Dovetail", "--data", league.folder, code=1)["questions"]
    assert [one["id"] for one in question["options"]] == ["goats-herons", "9101-gulls"]
    assert "out of date" in question["options"][0]["name"]
    assert ask("reported", "9101-gulls", "--data", league.folder)["moves"][0]["kind"] == "sign"


def test_a_trade_cannot_have_a_signings_name(ask, league):
    path = league.folder / "reported.csv"
    path.write_text(path.read_text().replace("goats-herons,", "9101-gulls,"))
    (problem,) = ask("sheet", "Gulls", "--data", league.folder, code=1)["problems"]
    assert problem.startswith("reported_signings.csv line 2") and "Give the trade another one" in problem


def test_one_that_is_out_of_date_gives_no_note_and_says_why(ask, league):
    league("reported_signings.csv", "9102,PNH,1,,", "9053,PNH,1,,")  # he has signed with the Goats
    assert reported(ask("player", "9053", "--data", league.folder)) == []
    for name in ("9053", "9053-herons"):
        (question,) = ask("reported", name, "--data", league.folder, code=1)["questions"]
        assert "is under contract with the Goats now" in question["problem"]


def test_a_player_in_neither_list_is_a_question_with_everything_on_them(ask):
    (question,) = ask("reported", "9103", code=1)["questions"]
    assert "isn't in a trade or signing" in question["problem"]
    assert [one["id"] for one in question["options"]] == ["goats-herons", "9101-gulls", "9102-herons"]


ROW = "9101,HCG,2,5477000,2026-12-25,Made-up reporter,https://example.com/dovetail-gulls"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("player_id,team", "player,team", "needs the columns"),
        (ROW, ROW.replace("9101", "9999"), "player_id 9999 isn't in players.csv"),
        (ROW, ROW.replace("9101", "9102"), "player_id 9102 is already on line 2"),
        (ROW, ROW.replace("HCG", "HCX"), "team HCX isn't in teams.csv"),
        (ROW, ROW.replace("HCG,2", "HCG,"), "seasons is ''"),
        (ROW, ROW.replace("HCG,2", "HCG,6"), "seasons is '6'"),  # rule S10: five at most
        (ROW, ROW.replace("5477000", "$5.5 million"), "salary is '$5.5 million'"),
        (ROW, ROW.replace("5477000", "0"), "salary is 0"),
        (ROW, ROW.replace("2026-12-25", "yesterday"), "reported_on is 'yesterday'"),
        (ROW, ROW.replace("Made-up reporter", ""), "reporter is empty"),
        (ROW, ROW.replace("https", "http"), "starting with https://"),
    ],
)
def test_a_broken_row_stops_the_load_and_names_the_line(ask, league, old, new, problem):
    league("reported_signings.csv", old, new)
    answer = ask("sheet", "Gulls", "--data", league.folder, code=1)
    assert answer["error"] == "bad data"
    assert any(one.startswith("reported_signings.csv") and problem in one for one in answer["problems"]), answer


# In words


def test_the_note_in_words(words):
    said = words("player", "Dovetail")
    assert (
        "On the real rosters Crispin Dovetail has no team. A deal of 2 seasons with the Harbor City Gulls, at "
        "$5,477,000 this season, was reported on December 25, 2026. It isn't official yet, so the details could change."
        in said
    )
    assert "From Made-up reporter: https://example.com/dovetail-gulls" in said
    assert "cap reported 9101-gulls" in said
    assert "The report doesn't say what he's paid" in words("player", "Applegate")


def test_the_check_in_words(words):
    said = words("reported", "Dovetail")
    assert "Reported by Made-up reporter on December 25, 2026: https://example.com/dovetail-gulls" in said
    assert "raises, bonuses or options" in said
    said = words("reported", "Applegate")
    assert "The report doesn't say what he's paid. So this checks the most the team could offer him" in said
    assert "9101-gulls: Crispin Dovetail to the Gulls, reported by Made-up reporter" in words(
        "reported", "9103", code=1
    )


def test_the_moves_after_one_with_no_pay_say_so_in_words(words):
    said = words("scenario", "reported", "Applegate", "then", "waive", "Herons", "9073")
    assert "This builds on move 1, which counts Corwin Applegate at the most the team could pay him" in said
    assert "If it's less, this answer can change" in said
    assert "The end counts Corwin Applegate at the most" in said


def test_a_minimum_deal_in_words(words, league):
    league("reported_signings.csv", "9101,HCG,2,5477000", "9101,HCG,2,minimum")
    assert "with the Harbor City Gulls, at his minimum this season, was" in words(
        "player", "Dovetail", "--data", league.folder
    )
