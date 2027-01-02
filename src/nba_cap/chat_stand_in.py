"""Reads a typed trade into the form, in place of the AI that comes with #252. It asks nobody: the same message always
gives the same form. It knows one sentence, such as "Can the Gulls trade A to the Goats for B and a 2029 first on
January 15, 2027?". Anything else is "unclear", which is a question back and never a guess.
"""

import re
from datetime import datetime
from decimal import Decimal

from .form import DEADLINE
from .typed import only_a_name, pieces

ASKS = re.compile(
    r"(?:(?:can|could|what if|is it legal if|would it be legal if)\s+)?(?:the\s+)?"
    r"(?P<team>[^\W\d_][\w.' -]{0,40}?)\s+(?:trade|send|deal)s?\s+",
    re.IGNORECASE,
)
ON = re.compile(r"(?:,\s*|\s+)(?:on\s+(\w+\.?\s+\d{1,2},?\s+\d{4}|\d{4}-\d\d-\d\d)|(at the deadline))$", re.IGNORECASE)
DAYS = ("%Y-%m-%d", "%B %d %Y", "%b %d %Y")
ARTICLE = re.compile(r"(?:an?|the|their|its)\s+", re.IGNORECASE)
AND = re.compile(r"\s+(?:and|plus)\s+", re.IGNORECASE)
CASH = re.compile(r"\$(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,3})?)( ?million| ?m)?(?: in)?(?: cash)?", re.IGNORECASE)
PICK = re.compile(
    r"(?P<year>20\d\d) (?P<round>first|second)(?:[ -]round(?: pick)?| pick)?(?P<swap> swap)?"
    r"(?: from (?:the )?(?P<of>[\w .'-]+?))?(?: (?P<protected>top-\d\d?|lottery) protected)?",
    re.IGNORECASE,
)
RIGHTS = re.compile(r"draft rights to (.+)", re.IGNORECASE)
OPTION = re.compile(r" with his option (picked up|turned down)", re.IGNORECASE)
UNCLEAR = {"questions": [{"kind": "unclear"}], "left_out": False}


class _Unread(Exception):
    pass


def read(message: str) -> dict:
    try:
        move = _trade(" ".join(message.split()).rstrip("?!. "))
    except _Unread:
        return UNCLEAR
    return {"questions": [{"kind": "moves", "lined_up": "new", "asks": "legal", "moves": [move]}], "left_out": False}


def _trade(text: str) -> dict:
    when = ""
    if on := ON.search(text):
        when, text = DEADLINE if on[2] else _day(on[1]), text[: on.start()]
    if not (asks := ASKS.match(text)):
        raise _Unread
    gives, found, gets = text[asks.end() :].partition(" for ")
    sends, to, other = gives.rpartition(" to ")
    if not found or not to:
        raise _Unread
    sides = [(asks["team"], sends), (ARTICLE.sub("", other, count=1), gets)]
    return {
        "move": "trade",
        "sides": [{"team": _name(team), "sends": _pieces(typed)} for team, typed in sides],
        "when": when,
    }


def _day(typed: str) -> str:
    for written in DAYS:
        try:
            return datetime.strptime(typed.replace(",", "").replace(".", ""), written).date().isoformat()
        except ValueError:
            continue
    raise _Unread


def _name(typed: str) -> str:
    if not only_a_name(typed.strip()) or typed.strip().isdigit():
        raise _Unread
    return typed.strip()


def _pieces(typed: str) -> list[dict]:
    typed = re.sub(r",? then ", " then ", typed.strip(" ,"), flags=re.IGNORECASE)
    found = [_piece(ARTICLE.sub("", one.strip(), count=1)) for part in pieces(typed) for one in AND.split(part)]
    if not found:
        raise _Unread
    return found


def _piece(typed: str) -> dict:
    typed, _, then = typed.partition(" then ")
    if pick := PICK.fullmatch(typed):
        what = {"year": int(pick["year"]), "round": pick["round"].lower(), "to": ""}
        if pick["swap"]:
            if then or pick["of"] or pick["protected"]:
                raise _Unread
            return {"what": "swap"} | what
        more = {"of": pick["of"] or "", "protected": (pick["protected"] or "").lower(), "then": _then(then)}
        return {"what": "pick"} | what | more
    if then:
        raise _Unread
    if cash := CASH.fullmatch(typed):
        return {"what": "cash", "dollars": _dollars(cash), "to": ""}
    if rights := RIGHTS.fullmatch(typed):
        return {"what": "draft_rights", "player": _name(rights[1]), "to": ""}
    option = OPTION.search(typed)
    name = typed[: option.start()] if option and option.end() == len(typed) else typed
    if re.match(r"(?:future|pick|cash)\b", name, re.IGNORECASE):
        raise _Unread
    said = option[1].lower().replace(" ", "_") if option else ""
    return {"what": "player", "player": _name(name), "option": said, "to": ""}


def _then(typed: str) -> dict:
    nothing = {"what": "", "year": 0, "dollars": 0}
    typed = ARTICLE.sub("", typed.strip(), count=1)
    if not typed:
        return nothing
    if cash := CASH.fullmatch(typed):
        return nothing | {"what": "cash", "dollars": _dollars(cash)}
    pick = PICK.fullmatch(typed)
    if not pick or pick["swap"] or pick["of"] or pick["protected"]:
        raise _Unread
    return nothing | {"what": pick["round"].lower(), "year": int(pick["year"])}


def _dollars(cash: re.Match) -> int:
    amount = Decimal(cash[1].replace(",", "")) * (1_000_000 if cash[2] else 1)
    if amount != int(amount):
        raise _Unread
    return int(amount)
