"""How long a waived player is on waivers, for the separate check: two days, or three if he was waived after 5 p.m. ET.

The log has no hours, so this looks for what shows it. It was written without looking at how the job does it.
"""

import re
from collections.abc import Callable

from .plain import Files, after, plain, rows

TWO, THREE = 2, 3
FIVE = "17:00"  # what was done before then counts for that day
LOOK = 6  # days after a waiver that a story can still be about it
LOG_LATE = 3  # days after the team's own story that the log can have a waiver
LOOKED_UP = "waivers_end.csv"  # what people looked up, in the private repo
NOBODY_SAYS = "nobody says if he was waived after 5 p.m. ET, and then his waivers end a day later"
AT_ODDS = "one source says he is on waivers for two days and another says three"
_COUNT = {"two": TWO, "2": TWO, "three": THREE, "3": THREE}
_WAIVERS = re.compile(r"\bwaivers\b", re.I)
_NUMBER = re.compile(
    r"\b(two|three|2|3)\b(?! (?:weeks|months|years|hours|teams|games|players|seasons|other))(?!-)", re.I
)
_BEFORE = re.compile(r"\bon waivers for(?: another| the next)?\W+$", re.I)
_FROM_NOW = (re.compile(r"\b(?:another|the next)\W+$", re.I), re.compile(r"^ more\b", re.I))
_NOT_THIS = re.compile(  # a maybe, or another time
    r"\bor (?:three|3)\b|\bin (?:jan|feb|march|april|may|june|july|aug|sept|oct|nov|dec)[a-z]*\b", re.I
)
_WAIVED = re.compile(r"\b(?:waived?|waives|requested waivers (?:on|for)|placed(?=.* on waivers))\b", re.I)
_MAYBE = re.compile(
    r"\b(?:if|when|should|previously|earlier|reports?|reportedly)\b|\b(?-i:would|could|may|might|will)\b"
    r"|\b(?:plans?|planned|expected)\b|\bto\W*$|^\W*last\b|\b(?:old|former) (?:team|club)$",
    re.I,
)
_BETWEEN = re.compile(r"(?:\s+(?:has|have|also|today|officially))*\s*$", re.I)  # "the team has also waived"
_ELSE = re.compile(  # from here on it's about something else
    r"\b(?:who|whom|whose|to make|to clear|to open)\b|\band (?:has |have )?(?:re-?)?[a-z]+ed\b|, [a-z]+ing\b"
    r"|(?i:(?: and|,)(?: has| have)? (?:re-?)?(?:sign|acquire|add|recall|convert|claim|promote))"
)
_AFTER = re.compile(r"^(?: more| full)?(?: days?)? on waivers\b", re.I)


def in_time(stories: list[dict], line: dict, name: str, said_of: Callable[[str, str], set[str]]) -> list[str]:
    """His own team's stories from that day before 5 p.m. that say it waived him. They show nothing if the log has a
    later day, because then the two don't agree."""
    if "logged" in line:
        return []
    return [
        one["link"]
        for one in stories
        if (one["where"], one["team"], one["day"]) == ("team", line["team"], line["day"])
        and line["player"] in one["players"]
        and one.get("at", FIVE) < FIVE
        and "waive" in said_of(one["sentence"] or one["title"], name)
    ]


def _it_waived(team: str, name: str, sentence: str) -> bool:
    """Does a team's own sentence say that this team waived him? A story on its page can also tell how another team
    once did, or that he "cut the lead". So the team has to come right before the word, and he right after it."""
    him, own = f" {plain(name)} ", rf"(?:{re.escape(team)}|team|club|they)"
    for hit in _WAIVED.finditer(sentence):
        before, whom = sentence[: hit.start()], _ELSE.split(sentence[hit.end() :])[0]
        who = _BETWEEN.sub("", before)
        # "They have signed one player and waived another" has the team further back.
        theirs = re.search(rf"\b{own}$", who, re.I) or re.search(rf"\b{own}\b.*\band$", who, re.I)
        if theirs and him in f" {plain(whom)} " and not _MAYBE.search(who) and not _NOT_THIS.search(whom):
            return True
    passive = re.search(
        rf"^(.*?)\b(?:was|were|been) waived by the (?:\w+ ){{0,2}}(?i:{re.escape(team)})\b(.*)", sentence
    )
    return bool(passive and him in f" {plain(passive[1])} " and not _NOT_THIS.search(passive[2]))


def announced_earlier(
    stories: list[dict],
    line: dict,
    log: list[dict],
    name: str,
    team: str,
    text_of: Callable[[dict], list[str]],
) -> tuple[str, str] | None:
    """The day and the link of his team's own story that it waived him, if that is from before the log's day. Such a
    story can be about a trade, with the waiver further down. If the log has more about him since, it can be
    about another waiver. With a story on the log's day as well, the log isn't late."""
    more = [one for one in log if one["player"] == line["player"] and one["id"] != line["id"]]

    def says_so(story: dict) -> bool:
        words = "\n".join([story["title"], *text_of(story)])
        # A capital letter and a full stop is an initial, such as A.J.
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])(?<![A-Z]\.\s)|\n", words)
        return any(_it_waived(team.split()[-1], name, one) for one in sentences)

    found = [
        story
        for story in sorted(stories, key=lambda one: one["day"])
        if (story["where"], story["team"]) == ("team", line["team"])
        and after(line["day"], -LOG_LATE) <= story["day"] <= line["day"]
        and not any(story["day"] < one["day"] <= line["day"] for one in more)
        and not any((one["day"], one["kind"]) == (story["day"], "waive") for one in more)
        and says_so(story)
    ]
    return (found[0]["day"], found[0]["link"]) if found and found[-1]["day"] < line["day"] else None


def counted(story: dict, line: dict, name: str) -> int | None:
    """The days on waivers that a story on his own Hoops Rumors page counts. "Two" is what anyone writes before the hour
    is known, so on the day itself only "three" says something."""
    if not line["day"] <= story["day"] <= after(line["day"], LOOK):
        return None
    last, found = plain(name).split()[-1], set()
    for sentence in re.split(r"(?<=[.!?])\s+", story["text"]):
        if not _WAIVERS.search(sentence) or last not in plain(sentence).split():
            continue
        if any(plain(other).split()[-1] in plain(sentence).split() for other in story["players"] if other != name):
            continue
        if _NOT_THIS.search(sentence):
            continue
        for number in _NUMBER.finditer(sentence):
            left, right = sentence[: number.start()], sentence[number.end() :]
            if re.search(r"\b(?:of|among)(?: the)? $", left, re.I):  # "one of three on waivers" counts players
                continue
            if _BEFORE.search(left) or _AFTER.search(right):
                # "Two more days" is from the day of the story, and the others from the day he was waived.
                from_now = _FROM_NOW[0].search(left) or _FROM_NOW[1].search(right)
                ends = after(story["day"] if from_now else line["day"], _COUNT[number[1].lower()])
                found.add(next((days for days in (TWO, THREE) if after(line["day"], days) == ends), 0))
    if len(found) != 1 or 0 in found or found == {TWO} and story["day"] == line["day"]:
        return None
    return found.pop()


def days_on_waivers(start: Files, read: dict, line: dict) -> tuple[int | None, str]:
    """The days, and what shows them. None if nothing does, and then why."""
    for row in rows(start, LOOKED_UP):
        if (row["team"], row["player_id"], row["waived"]) == (line["team"], line["player"], line["day"]):
            days = next((days for days in (TWO, THREE) if after(line["day"], days) == row["ends"]), None)
            return (
                days,
                f"a person looked it up: {row['link']}" if days else f"{LOOKED_UP} has a day that can't be right",
            )
    shown = [(days, link) for days, link in read.get("hours", {}).get(line["id"], [])]
    second = after(line["day"], TWO)
    if any((one["player"], one["kind"], one["day"]) == (line["player"], "signing", second) for one in read["log"]):
        shown.append((TWO, "he signed on the second day, by the NBA's log"))
    if not shown:
        return None, NOBODY_SAYS
    return (None, AT_ODDS) if len({days for days, _ in shown}) > 1 else tuple(shown[0])
