"""Does a news story say outright that a player cleared waivers? Only plain sentences about him count, because most
stories say what happens if he does. One that isn't understood leaves him waiting, which is the safe side."""

import re
import unicodedata
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from .dead_money import DAYS_ON_WAIVERS
from .names import is_named, is_named_without_ending, names_someone_else_with, other_endings, slug, without_ending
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


_WAIVED = r"(?:waive[sd]?|released|cut)"
_HAS = r"(?:have |has |had |also |now |officially |formally |on \w+day )*"
# After one of these, a sentence about a waived player can go on about someone else.
_ON = (
    r"(?:(?!;|, the\b|\b(?:to|for|after|before|by|from|with|who|whose|while|when|as|but|and the"
    r"|waive[sd]?|released|cut|sign(?:s|ed)?|add(?:s|ed)?|claim(?:s|ed)?)\b).)*"
)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("’", "'"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def says_he_cleared(story: dict, name: str, waived: str, others: Sequence[str]) -> bool:
    """story has title, published and text. waived is the day he was. others is every other player we know of: if the
    story names one with his surname too, only a sentence with his full name counts."""
    ends = date.fromisoformat(waived) + timedelta(days=DAYS_ON_WAIVERS)
    day = datetime.fromisoformat(story["published"]).astimezone(NEW_YORK).date()
    full, title, text = _plain(_SUFFIX.sub("", name)), _plain(story["title"]), story["text"]
    if not ends <= day <= ends + timedelta(days=FRESH) or full not in _plain(f"{title} {text}"):
        return False
    first, _, last = full.partition(" ")
    last = last or first
    shared = names_someone_else_with(last, name, others, f"{title}\n{text}")
    first_name = rf"(?:{re.escape(first)} ){'' if shared else '?'}"
    if re.fullmatch(rf"{first_name}{re.escape(last)} Clears Waivers", title, re.I):
        return True
    relatives = {slug(other) for other in others} & set(other_endings(slug(name)))
    did = re.compile(rf"(?<![\w-]){re.escape(last)}(?P<ending> (?:Jr|Sr)\.?| I+V?)?,? {_DID}{_END}")
    for one in (_plain(one) for part in text.split("\n") for one in sentences(part)):
        if hit := did.search(one):
            before = one[: hit.start()].split()
            in_full = before[-1:] == [first]
            other_name = bool(before) and before[-1][0].isupper()
            a_relative = slug(f"{full}{hit['ending'] or ''}") in relatives
            someone_else = a_relative or (not in_full and (shared or other_name))
            if not (someone_else or _NOT_YET.search(one[: hit.start()]) or _ANOTHER_TIME.search(one[hit.end() :])):
                return True
    return False


def may_be_someone_else(story: dict, name: str, teams: Sequence[str]) -> bool:
    """Whether the story could say it about a father, or someone else with his name. name is how a link writes it, with
    his Jr. or III, and teams is what the team that waived him is called. Not being sure only means that he waits."""
    text, short = story["text"], without_ending(name)
    if name == short:
        return False
    if any(is_named(other, text) for other in other_endings(name)):
        return True
    if is_named(name, text):
        # Only in a headline is his ending left out. Anywhere else, the name without it can be his father's.
        return is_named_without_ending(short, text)
    team, his = "|".join(map(re.escape, teams)), rf"(?i:{'[ -]'.join(map(re.escape, short.split('-')))})\b"
    active = rf"\b(?:{team}) {_HAS}(?:{_WAIVED}|requested waivers on) {_ON}\b{his}"
    passive = rf"\b{his}(?:,? who)? (?:was|has been|had been) {_WAIVED} by the (?:[A-Z]\w+ ){{0,2}}(?:{team})\b"
    did = re.compile(f"{active}|{passive}")
    told = [re.sub(r"[.'‘]", "", _plain(one)) for part in text.split("\n") for one in sentences(part)]
    return not any(did.search(one) for one in told)
