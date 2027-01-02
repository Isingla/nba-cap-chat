"""A message from the page, and what goes back: the steps while it works, then the answer. The form is read by someone
else (today a stand-in, later an AI), and the engine's front door works it out. Nothing is decided here."""

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from .chat_stand_in import read
from .data import League
from .form_answers import answer_form

MOST_LETTERS = 500  # docs/CHAT-AI.md
# Questions the page types by itself. tests/test_chat.py makes sure that each one is answered
EXAMPLES: list[str] = json.loads(Path(__file__).with_name("chat_examples.json").read_text(encoding="utf-8"))


def reply(league: League, message: str, now: datetime) -> Iterator[dict]:
    """Each step as it starts, {"step": "Checking the trade"}, and last {"answer": ...} with answer_form()'s answer."""
    if len(message) > MOST_LETTERS:
        raise ValueError(f"a message can have {MOST_LETTERS} letters")
    yield {"step": "Reading the question"}
    form = read(message)
    if any(question["kind"] == "moves" for question in form["questions"]):
        yield {"step": "Checking the trade"}
    yield {"answer": answer_form(league, form, clock=now)}


def start(league: League) -> dict:
    """What the page needs before anything is asked. The examples are about the made-up teams."""
    return {
        "data": {"as_of": league.as_of.isoformat(), "made_up": league.made_up},
        "examples": EXAMPLES if league.made_up else [],
        "most_letters": MOST_LETTERS,
    }
