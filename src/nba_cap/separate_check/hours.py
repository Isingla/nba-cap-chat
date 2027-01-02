"""How long a waived player is on waivers, for the separate check: two days, or three if he was waived after 5 p.m. ET.

The log has no hours, so this looks for what shows it. It was written without looking at how the job does it.
"""

import re
from collections.abc import Callable

from .plain import Files, after, plain, rows

TWO, THREE = 2, 3
FIVE = "17:00"  # what was done before then counts for that day
LOOK = 6  # days after a waiver that a story can still be about it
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
_AFTER = re.compile(r"^(?: more| full)?(?: days?)? on waivers\b", re.I)


def in_time(stories: list[dict], line: dict, name: str, said_of: Callable[[str, str], set[str]]) -> list[str]:
    """His own team's stories from that day before 5 p.m. that say it waived him."""
    return [
        one["link"]
        for one in stories
        if (one["where"], one["team"], one["day"]) == ("team", line["team"], line["day"])
        and line["player"] in one["players"]
        and one.get("at", FIVE) < FIVE
        and "waive" in said_of(one["sentence"] or one["title"], name)
    ]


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
