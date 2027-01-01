"""Answer a filled-in form (form.py). It has no rules of its own: the numbers come from the engine's front door."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from .data import League
from .engine import about_data, answer
from .form import AFTER_THE_SEASON, EXCEPTIONS, OUTSIDE, wrong_with
from .form import QUESTION as SHAPE
from .form_moves import Reader
from .words import in_words, question_in_words

MOST_QUESTIONS, MOST_MOVES = 3, 10  # docs/CHAT-AI.md, "Reading a question"
MOST_MISFITS = 5  # enough to see what's wrong with a form

ANSWERED, QUESTION, NOT_YET = "answered", "question", "not in this version yet"
NOT_DONE, OFF_TOPIC, TRICK = "we don't do this", "off topic", "trick"

# What each topic of "not in this version yet" is, in plain words
NOT_YET_TOPICS = {
    "team": "where a team stands",
    "player": "a player's contract, or if he can be traded",
    "rule": "what a cap rule means",
    "league": "comparing all teams or players",
    "why": "why an answer came out that way",
    "who_gets_more": "who gets more out of a trade",
    "waive": "waiving a player",
    "claim": "claiming a player off waivers",
    "exception": "signing a player with one exception that was named",
    "after_the_season": "moves after the season",
}


@dataclass(frozen=True)
class _Asked:
    league: League
    all_ways: bool
    clock: datetime | None


def answer_form(league: League, form: object, *, all_ways: bool = False, clock: datetime | None = None) -> dict:
    """Answer each question on a form, in the order asked. A form that doesn't fit is a question back, never an error.

    Each one in "answers" has the same fields:
    kind is the question's kind on the form, or None if we can't read that.
    result is "answered", "question" (something has to be cleared up first), "not in this version yet", "we don't do
    this", "off topic" or "trick".
    topic says what it is that we don't answer yet or don't do, from a fixed list, and is None otherwise.
    questions says what has to be cleared up, in the same shape as answer() gives.
    answer is what answer() gives for the moves, or None if none were checked. It's the same as for the typed command.
    assumed is what we filled in because the form left it open: {"move": 1, "what": "team", "used": ...}, where what is
    "team", "seasons" or "salary" (this season's pay, from a total for the whole deal).
    left_out is True if there was more than we answer: three questions, and ten moves in each.
    """
    if wrong := [*wrong_with(form, OUTSIDE)]:
        return {"data": about_data(league), "answers": [_back(None, _misfits(wrong))], "left_out": False}
    asked, left_out = form["questions"], form["left_out"] or len(form["questions"]) > MOST_QUESTIONS
    answers = []
    for question in asked[:MOST_QUESTIONS]:
        question, cut = _first_moves(question)
        left_out = left_out or cut
        answers.append(_one(_Asked(league, all_ways, clock), question))
    if not asked:
        answers = [_back(None, [_question("the form", "has no question in it")])]
    return {"data": about_data(league), "answers": answers, "left_out": left_out}


def _first_moves(question: object) -> tuple[object, bool]:
    """The question with the moves we run, and whether it had more."""
    moves = question.get("moves") if isinstance(question, dict) else None
    if not isinstance(moves, list) or len(moves) <= MOST_MOVES:
        return question, False
    return question | {"moves": moves[:MOST_MOVES]}, True


def _one(asked: _Asked, question: object) -> dict:
    if wrong := [*wrong_with(question, SHAPE)]:
        kind = question.get("kind") if isinstance(question, dict) else None
        return _back(kind if isinstance(kind, str) and kind in ANSWER else None, _misfits(wrong))
    return ANSWER[question["kind"]](asked, question)


def _moves(asked: _Asked, question: dict) -> dict:
    moves = question["moves"]
    if not moves:
        return _back("moves", [_question("the question", "has no move in it")])
    if question["lined_up"] != "new":  # building on an earlier answer comes with #253
        return _back("moves", [_question("the question", "goes on from an earlier move, and there is none here")])
    for move in moves:
        if topic := _not_yet(move):
            return _result("moves", NOT_YET, topic)
    read = Reader()
    got = answer(asked.league, moves=moves, all_ways=asked.all_ways, clock=asked.clock, read=read)
    result, topic = QUESTION if got["questions"] else ANSWERED, None
    if result == ANSWERED and question["asks"] == "who_gets_more":  # the verdict still comes with it
        result, topic = NOT_YET, "who_gets_more"
    return _result("moves", result, topic, answer=got, questions=got["questions"], assumed=read.assumed)


def _not_yet(move: dict) -> str | None:
    """The topic of a move this version doesn't check."""
    if move["move"] in ("waive", "claim"):
        return move["move"]
    if move.get("when", "").strip() == AFTER_THE_SEASON:
        return "after_the_season"
    return "exception" if move.get("pay") in EXCEPTIONS else None


def _later(asked: _Asked, question: dict) -> dict:
    return _result(question["kind"], NOT_YET, question["kind"])


def _not_done(asked: _Asked, question: dict) -> dict:
    return _result("not_done", NOT_DONE, question["topic"])


def _unclear(asked: _Asked, question: dict) -> dict:
    problem = "isn't clear. Say which teams and players you mean, and what they do"
    return _back("unclear", [_question("the question", problem)])


# How each kind of question is answered. A new kind is one line here and one in form.py, and one in NOT_YET_TOPICS if it
# can be asked before it's answered
ANSWER: dict[str, Callable[[_Asked, dict], dict]] = {
    "moves": _moves,
    "team": _later,
    "player": _later,
    "rule": _later,
    "league": _later,
    "why": _later,
    "not_done": _not_done,
    "off_topic": lambda asked, question: _result("off_topic", OFF_TOPIC),
    "trick": lambda asked, question: _result("trick", TRICK),
    "unclear": _unclear,
}


def _result(kind: str | None, result: str, topic: str | None = None, **more: object) -> dict:
    return {"kind": kind, "result": result, "topic": topic, "questions": [], "answer": None, "assumed": []} | more


def _back(kind: str | None, questions: list[dict]) -> dict:
    return _result(kind, QUESTION, questions=questions)


def _question(asked: str, problem: str) -> dict:
    return {"asked": asked, "about": "form", "problem": problem, "options": [], "likeliest": None}


def _misfits(wrong: list[tuple[str, str]]) -> list[dict]:
    return [_question(where or "the form", problem) for where, problem in wrong[:MOST_MISFITS]]


def in_form_words(result: dict) -> str:
    """The answers in words, for the command line."""
    said = []
    for number, one in enumerate(result["answers"], 1):
        if len(result["answers"]) > 1:
            said += [f"Question {number}", ""]
        said += _in_words(one)
    if result["left_out"]:
        said.append(
            f"There was more than we answer at once: {MOST_QUESTIONS} questions, with {MOST_MOVES} moves in each."
        )
    return "\n".join(said).rstrip()


def _in_words(one: dict) -> list[str]:
    said = []
    if one["result"] == NOT_YET:
        said = [f"Not in this version yet: {NOT_YET_TOPICS[one['topic']]}.", ""]
    elif one["result"] == NOT_DONE:
        said = [f"We don't do this: {one['topic'].replace('_', ' ')}.", ""]
    elif one["result"] in (OFF_TOPIC, TRICK):
        said = ["We only answer questions about NBA teams, trades and signings.", ""]
    said += [f"We filled in: {_filled_in(filled)}." for filled in one["assumed"]] + [""] * bool(one["assumed"])
    if one["answer"]:
        return [*said, in_words(one["answer"]), ""]
    return said + [line for question in one["questions"] for line in [*question_in_words(question), ""]]


def _filled_in(filled: dict) -> str:
    what, used = filled["what"], filled["used"]
    if what == "team":
        return f"the {used['name']}, because that's who has him"
    if what == "salary":
        return f"${used:,} this season, from the total for the whole deal"
    return f"{used} season{'s' * (used != 1)}, because nobody said how many"
