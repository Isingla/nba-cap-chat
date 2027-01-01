"""Which draft picks a team owns, owes, or could end up with. The made-up league has 2027 and 2028 for five teams."""

from conftest import NO_CASH_YET


def picks(sheet, part):
    return [(p["year"], p["round"], p["from"]["id"]) for p in sheet["picks"][part]]


def test_what_a_team_owns_and_owes(ask):
    gulls = ask("sheet", "Gulls")["cap_sheets"][0]
    assert picks(gulls, "owns") == [(2027, 2, "HCG"), (2028, 2, "HCG"), (2028, 2, "HCM")]
    assert picks(gulls, "owes") == [(2027, 1, "HCG")]
    assert gulls["picks"]["owes"][0]["owner"] == {"id": "RDG", "name": "Ridgemont Goats"}
    goats = ask("sheet", "Goats")["cap_sheets"][0]
    assert picks(goats, "owns") == [
        (2027, 1, "RDG"),
        (2027, 1, "HCG"),
        (2027, 2, "RDG"),
        (2028, 1, "RDG"),
        (2028, 2, "RDG"),
    ]


def test_a_pick_that_depends_on_where_it_lands_shows_for_every_team_that_could_get_it(ask):
    for team in ("Gulls", "Foxes"):
        sheet = ask("sheet", team)["cap_sheets"][0]
        assert (2028, 1, "HCG") in picks(sheet, "depends") and (2028, 1, "LKF") in picks(sheet, "depends")
    pick = next(p for p in sheet["picks"]["depends"] if p["year"] == 2027)
    assert pick["terms"] == "Foxes get it at 6-30. Miners keep it at 1-5"
    assert [team["id"] for team in pick["could_go_to"]] == ["HCM", "LKF"]
    assert pick["owner"] is None


def test_a_pick_with_an_unclear_owner_says_so_and_why(ask):
    for team in ("Miners", "Goats"):
        sheet = ask("sheet", team)["cap_sheets"][0]
        (pick,) = sheet["picks"]["unclear"]
        assert (pick["year"], pick["from"]["id"], pick["owner"]) == (2028, "PNH", None)
        assert pick["why_unclear"] == "One report says the Miners get it, another says the Goats"
        assert (2028, 1, "PNH") not in picks(sheet, "owns") + picks(sheet, "depends")


def test_a_pick_sent_away_for_certain_is_owed_even_if_nobody_knows_who_gets_it(ask):
    herons = ask("sheet", "Herons")["cap_sheets"][0]
    (pick,) = herons["picks"]["owes"]
    assert (pick["year"], pick["round"], pick["owner"]) == (2028, 1, None)
    assert pick["why_unclear"]


def test_frozen_and_taken_away_picks(ask):
    goats = ask("sheet", "Goats")["cap_sheets"][0]
    assert [(p["year"], p["round"]) for p in goats["picks"]["owns"] if p["frozen"]] == [(2028, 1)]
    assert "P3" in ask("sheet", "Goats")["rules"]
    foxes = ask("sheet", "Foxes")["cap_sheets"][0]
    assert picks(foxes, "taken_away") == [(2027, 2, "LKF")]
    assert (2027, 2, "LKF") not in picks(foxes, "owns") + picks(foxes, "owes")


def test_a_draft_that_is_over_is_left_out(ask, league):
    league("league.json", "2026-12-26", "2026-07-20")
    text = (league.folder / "picks.csv").read_text()
    first = "".join(f"{t},2026,{r},{t},,,no,,made up,\n" for t in ("HCG", "HCM", "LKF", "RDG", "PNH") for r in (1, 2))
    (league.folder / "picks.csv").write_text(text.rstrip("\n") + "\n" + first)
    for edit in NO_CASH_YET:
        league(*edit)
    folder = league("hard_caps.csv", "2026-12-15", "2026-07-15")
    years = {p["year"] for p in ask("sheet", "Goats", "--data", folder)["cap_sheets"][0]["picks"]["owns"]}
    assert years == {2027, 2028}


def test_missing_pick_data_is_not_the_same_as_no_picks(ask, words, league):
    for path in (league.folder / "picks.csv", league.folder / "linked_firsts.csv"):
        path.write_text(path.read_text().splitlines()[0] + "\n")
    assert ask("sheet", "Herons", "--data", league.folder)["cap_sheets"][0]["picks"]["status"] == "unknown"
    assert "We don't know which draft picks this team has." in words("sheet", "Herons", "--data", league.folder)


def test_a_draft_that_is_missing_is_refused(words, league):
    path = league.folder / "picks.csv"
    path.write_text("".join(row for row in path.open() if ",2027," not in row))
    assert "2027 has no row for" in words("sheet", "Herons", "--data", league.folder, code=1)
