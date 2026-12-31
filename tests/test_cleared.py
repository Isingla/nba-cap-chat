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
    assert says_he_cleared(story(text), "Montague Saltmarsh Jr.", "2026-12-28")


def test_a_headline_counts():
    assert says_he_cleared(story("", "Montague Saltmarsh Clears Waivers"), "Montague Saltmarsh", "2026-12-28")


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
    assert not says_he_cleared(story(text), "Montague Saltmarsh", "2026-12-28")


@pytest.mark.parametrize("published", ["2026-12-29T09:00:00-06:00", "2027-01-08T09:00:00-06:00"])
def test_a_story_from_another_week_does_not(published):
    told = story("Saltmarsh cleared waivers on Wednesday.", published=published)
    assert not says_he_cleared(told, "Montague Saltmarsh", "2026-12-28")
