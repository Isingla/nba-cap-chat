"""Does a news story say outright that a player cleared waivers? Only plain sentences about him count, because most
stories say what happens if he does. One that isn't understood leaves him waiting, which is the safe side."""

import re
import unicodedata
from datetime import date, datetime, timedelta

from .dead_money import DAYS_ON_WAIVERS
from .pages import NEW_YORK
from .team_news import sentences

_SUFFIX = re.compile(r",? (?:Jr\.?|Sr\.?|II|III|IV|V)$")
FRESH = 6  # days after his waivers end. "On Monday" in a later story could be about another time
_NOT_YET = re.compile(
    r"\b(after|once|if|when|until|till|unless|assuming|before|whether|since|because|expect\w*|would|could|might|may|not|never"
    r"|had|nor|neither|unclear|reports?|rumors?)\b",
    re.I,
)
# The rest of the sentence can put it at another time, or take it back.
_ANOTHER_TIME = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Aug|Sept?|Oct|Nov|Dec"
    r"|(?:last|previous|earlier this) (?:season|year|summer|month|fall|spring|winter)|in \d{4}"
    r"|but|unclear|incorrect\w*|wrong|untrue|never)\b"
)
_DID = r"(?:has |have )?(?:now |just |since |also |officially )*(?:cleared (?:waivers|the waiver wire)|went unclaimed)"
_DAY = r"(?:on )?(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|today|tonight|this (?:morning|afternoon|evening))"
_END = rf"(?= (?:earlier )?{_DAY}\b(?! (?:if|unless))| and\b|[.,;!]|$)"


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("’", "'"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def says_he_cleared(story: dict, name: str, waived: str) -> bool:
    """story has title, published and text. waived is the day he was."""
    ends = date.fromisoformat(waived) + timedelta(days=DAYS_ON_WAIVERS)
    day = datetime.fromisoformat(story["published"]).astimezone(NEW_YORK).date()
    full, title, text = _plain(_SUFFIX.sub("", name)), _plain(story["title"]), story["text"]
    if not ends <= day <= ends + timedelta(days=FRESH) or full not in _plain(f"{title} {text}"):
        return False
    first, _, last = full.partition(" ")
    last = last or first
    if re.fullmatch(rf"(?:{re.escape(first)} )?{re.escape(last)} Clears Waivers", title, re.I):
        return True
    did = re.compile(rf"(?<![\w-]){re.escape(last)}(?: (?:Jr|Sr)\.?| I+V?)?,? {_DID}{_END}")
    for one in (_plain(one) for part in text.split("\n") for one in sentences(part)):
        if hit := did.search(one):
            before = one[: hit.start()].split()
            someone_else = before and before[-1][0].isupper() and before[-1] != first
            if not (someone_else or _NOT_YET.search(one[: hit.start()]) or _ANOTHER_TIME.search(one[hit.end() :])):
                return True
    return False
