"""Which sentences say that a player cleared waivers. He was waived on December 28, so they end on December 30."""

import pytest

from nba_cap.cleared import says_he_cleared


def story(text, title="Montague Saltmarsh Notes", published="2026-12-31T09:00:00-06:00"):
    return {"title": title, "text": f"The Herons cut Montague Saltmarsh.\n{text}", "published": published}


@pytest.mark.parametrize(
    "text",
    [
        "Saltmarsh cleared waivers on Wednesday.",
        "Montague Saltmarsh has cleared waivers and is now an unrestricted free agent.",
        "Saltmarsh officially cleared waivers today, a source says.",
        "The veteran forward Saltmarsh went unclaimed.",
        "Saltmarsh cleared waivers on Wednesday, a source tells the paper.",
    ],
)
def test_a_plain_sentence_counts(text):
    assert says_he_cleared(story(text), "Montague Saltmarsh Jr.", "2026-12-28", [])


def test_a_headline_counts():
    assert says_he_cleared(story("", "Montague Saltmarsh Clears Waivers"), "Montague Saltmarsh", "2026-12-28", [])


@pytest.mark.parametrize(
    "text",
    [
        "If Saltmarsh clears waivers, he will be a free agent.",
        "He'll be a free agent once Saltmarsh has cleared waivers.",
        "The Gulls plan to sign him after Saltmarsh cleared waivers.",
        "Saltmarsh hasn't cleared waivers.",
        "Saltmarsh has not cleared waivers.",
        "Saltmarsh cleared waivers in July and then signed with the Herons.",
        "Saltmarsh cleared waivers last season.",
        "Basil Saltmarsh cleared waivers on Wednesday.",
        "Birdsong cleared waivers on Wednesday.",
        "Reports that Saltmarsh cleared waivers are wrong.",
        "Had Montague Saltmarsh cleared waivers, he would have been free to sign.",
        "Neither Birdsong nor Saltmarsh cleared waivers.",
        "The forward Saltmarsh cleared waivers and signed with the Herons in November.",
        "Saltmarsh cleared waivers, but the league says that was wrong.",
    ],
)
def test_anything_less_does_not(text):
    assert not says_he_cleared(story(text), "Montague Saltmarsh", "2026-12-28", [])


@pytest.mark.parametrize("published", ["2026-12-29T09:00:00-06:00", "2027-01-08T09:00:00-06:00"])
def test_a_story_from_another_week_does_not(published):
    told = story("Saltmarsh cleared waivers on Wednesday.", published=published)
    assert not says_he_cleared(told, "Montague Saltmarsh", "2026-12-28", [])


CUT = "The Miners waived Abner Applewhite. The Goats cut Bo Applewhite."
ABNER, BO = "Abner Applewhite", "Bo Applewhite"


def clears(text, name, others, title="Waiver Notes"):
    told = {"title": title, "text": text, "published": "2026-12-31T09:00:00-06:00"}
    return says_he_cleared(told, name, "2026-12-28", others)


@pytest.mark.parametrize("name, other", [(ABNER, BO), (BO, ABNER), (ABNER, "bo-applewhite")])
def test_a_surname_two_players_in_the_story_have_clears_neither(name, other):
    """The league's log is where some names come from, and it writes them as in a link."""
    assert not clears(f"{CUT} Applewhite cleared waivers on Wednesday.", name, [other, "Crispin Birdsong"])
    assert not clears(CUT, name, [other], title="Applewhite Clears Waivers")


def test_the_full_name_still_clears_the_right_one():
    text = f"{CUT} Bo Applewhite cleared waivers on Wednesday."
    assert clears(text, BO, [ABNER]) and not clears(text, ABNER, [BO])
    assert clears(CUT, BO, [ABNER], title="Bo Applewhite Clears Waivers")
    assert not clears(CUT, ABNER, [BO], title="Bo Applewhite Clears Waivers")


@pytest.mark.parametrize(
    "text, other",
    [
        ("The Goats cut Abner Applewhite. The Miners cut Ron Applewhite.", "Ronald Applewhite"),
        ("The Goats cut Abner Applewhite. The Miners cut Ronald Applewhite.", "Ron Applewhite"),
        ("The Goats cut Abner Applewhite. Bo Applewhite's deal ended too.", "Bo Applewhite"),
        ("The Goats cut Abner Applewhite. The Miners cut A.J. Applewhite.", "AJ Applewhite"),
        ("The Goats cut Abner Applewhite, and the Miners cut Abner Applewhite Jr. too.", "Abner Applewhite Jr."),
        ("The Goats cut Bo and Abner Applewhite. Bo is a guard, and Abner Applewhite a center.", BO),
        ("Guards Bo and Abner Applewhite were cut. Abner Applewhite is a center.", BO),
        ("The Goats cut Bo/Abner Applewhite. Abner Applewhite is a center.", BO),
        ("The Goats cut Bo & Abner Applewhite. Abner Applewhite is a center.", BO),
        ("The Goats cut Abner Applewhite. The Miners cut Ty Applewhite.", "Tyler Applewhite"),
        ("The Goats cut Abner Applewhite. The Miners cut Karl-Otto Applewhite.", "Karl-Otto Applewhite"),
    ],
)
def test_the_other_one_can_be_written_another_way(text, other):
    assert not clears(f"{text} Applewhite cleared waivers on Wednesday.", ABNER, [other])
    assert clears(f"{text} Abner Applewhite cleared waivers on Wednesday.", ABNER, [other])


def test_a_longer_surname_that_ends_the_same_way():
    text = "The Goats cut Bo Silva. The Miners cut Tristan da Silva. Tristan da Silva cleared waivers on Wednesday."
    assert not clears(text, "Bo Silva", ["Tristan da Silva"])


def test_a_son_who_cleared_does_not_clear_his_father():
    text = "The Goats cut Abner Applewhite. Abner Applewhite Jr. cleared waivers on Wednesday."
    assert not clears(text, ABNER, ["Abner Applewhite Jr."])
    assert clears(text, ABNER, [BO])  # our data just leaves out his Jr.


@pytest.mark.parametrize(
    "text, others",
    [
        ("The Goats cut Abner Applewhite.", [BO]),  # he isn't in the story
        ("The Goats cut Abner Applewhite, Keith Applewhite of the Herald writes.", [BO]),  # not a player
        ("The Goats cut Abner Applewhite and Bo Birdsong.", [BO, "Bo Birdsong"]),
        ("The Goats cut Abner Applewhite, and head coach Mike Applewhite was sorry.", ["Mikel Applewhite Jr."]),
        ("The Goats cut Abner Applewhite. Birdsong and Applewhite are free.", ["Andre Applewhite"]),
        ("The Goats cut Abner Applewhite. When will Applewhite sign?", ["Will Applewhite"]),
        ("The Goats cut Abner Applewhite. Both Applewhite and Birdsong are free.", [BO]),
        ("The Goats cut Abner Applewhite. Boston's Applewhite is free.", [BO]),
        ("The Goats cut Abner Applewhite. The Miners cut Bo Finney-Applewhite.", ["bo-finney-applewhite"]),
        ("The Goats cut Abner Applewhite to keep Bo.", [BO]),  # the next sentence starts with the surname
        ("The Goats cut Abner Applewhite. The Miners cut Bo Finney-Applewhite.", ["Bo Finney-Applewhite"]),
    ],
)
def test_nobody_else_with_his_surname_changes_nothing(text, others):
    assert clears(f"{text} Applewhite cleared waivers on Wednesday.", ABNER, others)


def test_a_headline_does_not_run_on_into_the_story():
    assert clears("Applewhite cleared waivers. Abner Applewhite is free.", ABNER, [BO], title="Notes: Birdsong, Bo")


def test_and_in_a_headline_is_not_short_for_andre():
    text = "The Goats cut Abner Applewhite. Applewhite cleared waivers."
    assert clears(text, ABNER, ["Andre Applewhite"], title="Goats Waive Birdsong And Applewhite")


@pytest.mark.parametrize("both", ["Bo and Abner", "Bo And Abner", "Bo & Abner"])
def test_a_headline_can_name_both(both):
    text = "Abner Applewhite is a guard. Applewhite cleared waivers on Wednesday."
    assert not clears(text, ABNER, [BO], title=f"Goats Waive {both} Applewhite")


def test_a_surname_of_two_words_with_or_without_its_hyphen():
    text = "The Goats cut Abner Jackson-Davis. The Miners cut Bo Jackson Davis. Jackson-Davis cleared waivers."
    assert not clears(text, "Abner Jackson-Davis", ["Bo Jackson-Davis"])
