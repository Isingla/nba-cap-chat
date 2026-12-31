"""Our own calls on unclear rules: "we say legal" and "we say not legal". They are in rules/rules.json, never in code.

The code only knows the name of a question, such as "T5-two-groups". The list says which way the evidence leans, and a
lean does nothing until Ishaan has agreed to it. checks/rules.py refuses one whose blind second check doesn't agree.
"""

from .data import League
from .facts import questions

LEGAL, NOT_LEGAL = "legal", "not legal"


def lean(question: str | None) -> dict | None:
    """The lean on this question if it is switched on, and the second check leans the same way."""
    found = questions().get(question)
    agrees = found and found["second_check"]["leans"] == found["leans"]
    return found if agrees and found["agreed"] else None


def settled(league: League, question: str) -> str | None:
    """How to take this question now: LEGAL, NOT_LEGAL, or None while it is open."""
    return lean(question)["leans"] if question in league.leaning else None


def plain(question: str) -> dict:
    found = lean(question)
    kept = {key: found[key] for key in ("rule", "question", "leans", "for", "against", "would_settle", "second_check")}
    return {"id": question} | kept
