"""The form: what someone asked, filled in (docs/CHAT-AI.md). It is defined once, here, and everything hands one over:
the AI, example questions and taps.

FORM is a strict JSON schema, so an AI company can hold its model to it. A new kind of question is one new line in
QUESTION here, and one in form_answers.py that answers it. Names are as typed. Empty text, or 0, is "not said".
"""

from collections.abc import Iterator

TEXT, WHOLE, YES_NO = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}


def _one_of(*words: str) -> dict:
    return {"type": "string", "enum": list(words)}


def _fields(**each: dict) -> dict:
    return {"type": "object", "properties": each, "required": list(each), "additionalProperties": False}


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


# What we don't do. The AI picks one of these and never writes its own
TOPICS = (
    *("extension", "sign_and_trade", "trade_ideas", "signing_ideas", "draft", "stats", "past_moves", "ten_day"),
    *("front_office", "other"),
)
RULES = (
    *("salary_cap", "luxury_tax", "first_apron", "second_apron", "hard_cap", "salary_matching", "combining_salaries"),
    *("trade_exception", "stepien", "pick_protection", "pick_swap", "frozen_pick", "mid_level", "biannual"),
    *("room_exception", "bird_rights", "cap_hold", "restricted_free_agent", "offer_sheet", "minimum", "maximum"),
    *("supermax", "two_way", "waivers", "buyout", "stretch", "dead_money", "no_trade_clause", "trade_bonus"),
    *("cash_in_trades", "trade_deadline", "poison_pill", "extension", "sign_and_trade", "other"),
)
EXCEPTIONS = ("mid_level", "taxpayer_mid_level", "room_mid_level", "biannual")
LEAGUE = ("payroll", "tax", "aprons", "cap_room", "hard_caps", "picks", "players", "contracts", "other")
DEADLINE, AFTER_THE_SEASON = "deadline", "after the season"  # what "when" can be, besides empty and a date

ROUND = _one_of("first", "second")
# What a pick turns into if its protection keeps it
THEN = _fields(what=_one_of("", "first", "second", "cash", "nothing"), year=WHOLE, dollars=WHOLE)
PIECE = {
    "anyOf": [
        _fields(what=_one_of("player"), player=TEXT, option=_one_of("", "picked_up", "turned_down"), to=TEXT),
        _fields(what=_one_of("pick"), year=WHOLE, round=ROUND, of=TEXT, protected=TEXT, then=THEN, to=TEXT),
        _fields(what=_one_of("swap"), year=WHOLE, round=ROUND, to=TEXT),
        _fields(what=_one_of("cash"), dollars=WHOLE, to=TEXT),
        _fields(what=_one_of("draft_rights"), player=TEXT, to=TEXT),
    ]
}
MOVE = {
    "anyOf": [
        _fields(move=_one_of("trade"), sides=_list(_fields(team=TEXT, sends=_list(PIECE))), when=TEXT),
        _fields(
            move=_one_of("sign"),
            team=TEXT,
            player=TEXT,
            pay=_one_of("amount", "minimum", "most", "two_way", *EXCEPTIONS),
            dollars=WHOLE,
            dollars_for=_one_of("one_season", "all_seasons"),
            seasons=WHOLE,
            option=_one_of("none", "player", "team"),
            **{"raise": WHOLE},
            not_guaranteed=_list(WHOLE),
            when=TEXT,
        ),
        _fields(
            move=_one_of("waive"),
            team=TEXT,
            player=TEXT,
            how=_one_of("plain", "stretch", "buyout"),
            gives_back=WHOLE,
            when=TEXT,
        ),
        _fields(move=_one_of("claim"), team=TEXT, player=TEXT, when=TEXT),
        _fields(move=_one_of("reported"), name=TEXT),
    ]
}
QUESTION = {
    "anyOf": [
        _fields(
            kind=_one_of("moves"),
            lined_up=_one_of("new", "add", "change"),
            asks=_one_of("legal", "who_gets_more", "what_it_does"),
            moves=_list(MOVE),
        ),
        _fields(kind=_one_of("team"), teams=_list(TEXT)),
        _fields(kind=_one_of("player"), players=_list(TEXT), asks=_one_of("contract", "can_be_traded", "worth")),
        _fields(kind=_one_of("rule"), rule=_one_of(*RULES)),
        _fields(kind=_one_of("league"), compares=_one_of(*LEAGUE)),
        _fields(kind=_one_of("why")),
        _fields(kind=_one_of("not_done"), topic=_one_of(*TOPICS)),
        _fields(kind=_one_of("off_topic", "trick", "unclear")),
    ]
}
FORM = _fields(questions=_list(QUESTION), left_out=YES_NO)
OUTSIDE = _fields(questions=_list({}), left_out=YES_NO)  # the form without looking inside its questions

KINDS = {"object": (dict, "a group of fields"), "array": (list, "a list"), "string": (str, "text")}
KINDS |= {"integer": (int, "a whole number"), "boolean": (bool, "true or false")}


def wrong_with(value: object, schema: dict, where: str = "") -> Iterator[tuple[str, str]]:
    """Each part of a value that doesn't fit the schema: where it is, in words, and what's wrong with it."""
    if not schema:  # anything fits
        return
    if choices := schema.get("anyOf"):
        tag = next(iter(choices[0]["properties"]))  # the field that says which one it is
        if not isinstance(value, dict):
            yield where, "has to be a group of fields"
            return
        said = value.get(tag)
        known = [word for choice in choices for word in choice["properties"][tag]["enum"]]
        if not isinstance(said, str) or said not in known:
            yield _inside(where, tag), f"has to be one of: {', '.join(known)}" if tag in value else "is missing"
            return
        schema = next(choice for choice in choices if said in choice["properties"][tag]["enum"])
    type_, in_words = KINDS[schema["type"]]
    if not isinstance(value, type_) or type_ is int and isinstance(value, bool):  # in Python true is a number too
        yield where, f"has to be {in_words}"
    elif type_ is dict:
        fields = schema["properties"]
        for name in fields:
            if name in value:
                yield from wrong_with(value[name], fields[name], _inside(where, name))
            else:
                yield _inside(where, name), "is missing"
        for name in value:
            if name not in fields:
                yield _inside(where, in_short(str(name))), "isn't part of this form"
    elif type_ is list:
        for number, item in enumerate(value, 1):
            yield from wrong_with(item, schema["items"], f"{where} {number}")
    elif type_ is str and not value.isascii() and any("\ud800" <= letter <= "\udfff" for letter in value):
        yield where, "has characters we can't read"  # half of one, which can't be printed or saved
    elif (words := schema.get("enum")) and value not in words:
        yield where, f"has to be one of: {', '.join(word or 'empty' for word in words)}"


def _inside(where: str, name: str) -> str:
    return f"{where}, {name}" if where else name


def in_short(typed: str) -> str:
    """Text from a form, short enough to say back."""
    typed = " ".join(typed.encode("utf-8", "replace").decode().split())
    return typed if len(typed) <= 60 else f"{typed[:57]}..."
