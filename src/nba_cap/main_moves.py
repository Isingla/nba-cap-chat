"""What the practice copy has that the main data doesn't, and what a person changed by hand there.

Each move is compared as a whole. TAKEN remembers the practice copy's version of every move that a person already said
yes to. A move in the main data that isn't that version any more was changed by hand, so it's never written over.
docs/DATA-FORMAT.md, "Real moves for the main data", says what a person sees.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .daily import names_of
from .pages import KINDS

NEW, AGAIN, GONE = "new", "again", "gone"
FEW = 8
Records = dict[str, list[dict]]  # each day's moves


@dataclass(frozen=True)
class Change:
    """One move to put in, replace or take out. old is how the main data has it, with its day."""

    kind: str
    day: str
    move: dict
    old: list[tuple[str, dict]] = field(default_factory=list)


@dataclass
class Found:
    offered: list[Change]
    by_hand: list[Change]  # a person's version stays, and only the difference is shown
    owed: list[Change]  # more has happened to a move that a person changed, such as a claim. Only a person can add that
    taken: dict[str, str]  # what TAKEN says once this is approved


def moves_of(records: dict[str, str]) -> Records:
    return {day: json.loads(text)["moves"] for day, text in sorted(records.items())}


def version(day: str, move: dict) -> str:
    return hashlib.sha256(json.dumps([day, move], sort_keys=True).encode()).hexdigest()[:16]


def names(move: dict) -> list[str]:
    return names_of(move) or [move["what"]]


def compare(main: Records, practice: Records, taken: dict[str, str]) -> Found:
    """taken has the version of each move that was approved, by the move's names."""
    here: dict[str, list[tuple[str, dict]]] = {}
    for day, moves in main.items():
        for move in moves:
            for name in names(move):
                here.setdefault(name, []).append((day, move))
    found, after = Found([], [], [], {}), {}
    for day, moves in practice.items():
        for move in moves:
            now, known = version(day, move), names(move)
            ours = _each([one for name in known for one in here.get(name, [])])
            unmet = _unmet(known, ours, taken)
            after |= dict.fromkeys((name for name in known if name not in unmet), now)
            if [version(*one) for one in ours] == [now]:
                continue
            if not ours and not any(name in taken for name in known):
                found.offered.append(Change(NEW, day, move))
                after |= dict.fromkeys(known, now)
            elif ours and not any(_by_hand(*one, taken) for one in ours):
                found.offered.append(Change(AGAIN, day, move, ours))
                after |= dict.fromkeys(known, now)
            elif unmet:  # named every day, until the main data has it
                found.owed.append(Change(AGAIN, day, move, ours))
            elif any(taken.get(name) != now for name in known):  # shown once, until the practice copy changes again
                found.by_hand.append(Change(AGAIN, day, move, ours))
    for day, moves in main.items():
        for move in moves:
            known = names(move)
            if any(name in taken for name in known) and not any(name in after for name in known):
                gone = Change(GONE, day, move, [(day, move)])
                (found.by_hand if _by_hand(day, move, taken) else found.offered).append(gone)
    found.taken = after
    return found


def _unmet(known: list[str], ours: list[tuple[str, dict]], taken: dict[str, str]) -> set[str]:
    """The names for something that happened after what the main data has. The league's name for a waiver that was
    announced before the log had it isn't one, because it's a waiver too."""
    met = {_kind(name) for _, move in ours for name in names(move)} | {_kind(name) for name in known if name in taken}
    return {name for name in known if _kind(name) not in met}


def _kind(name: str) -> str:
    """Such as waive, claim or trade. A move without a name in the log goes by what it says, and has only that."""
    kind = name.removeprefix("Announced ").split(" ")[0]
    return "claim" if kind.startswith("Award") else KINDS.get(kind, kind.lower())


def _each(pairs: list[tuple[str, dict]]) -> list[tuple[str, dict]]:
    """A move with two names is found twice."""
    return list({id(move): (day, move) for day, move in pairs}.values())


def _by_hand(day: str, move: dict, taken: dict[str, str]) -> bool:
    return version(day, move) not in {taken.get(name) for name in names(move)}


def put_in(
    main: Records, practice: Records, offered: list[Change], fits: Callable[[Records], str]
) -> tuple[Records, list[tuple[Change, str]]]:
    """The main data's moves with these changes, and the changes that had to stay out. fits says why some moves can't be
    built, or nothing if they can."""

    def all_of(changes: list[Change]) -> Records:
        after = main
        for change in changes:
            after = _with(after, change, practice)
        return after

    if not offered or not (why := fits(all_of(offered))):
        return all_of(offered), []
    # One rests on something a person changed. What took the place of one that is gone may be it, so none goes while
    # something stays out.
    left = [(change, "what came in its place doesn't fit") for change in offered if change.kind == GONE]
    some = [change for change in offered if change.kind != GONE]
    # Leave out that one alone if that's enough: some only fit together. Each try builds the league, so not with many.
    for bad in some if 1 < len(some) <= FEW else []:
        rest = [change for change in some if change is not bad]
        if not fits(all_of(rest)):
            return all_of(rest), [*left, (bad, why)]
    kept: list[Change] = []
    waiting = [some]
    while waiting:
        part = waiting.pop()
        if part and (problem := fits(all_of([*kept, *part]))):
            half = len(part) // 2
            if half:
                waiting += [part[half:], part[:half]]
            else:
                left.append((part[0], problem))
        else:
            kept += part
    return all_of(kept), left


def _with(records: Records, change: Change, practice: Records) -> Records:
    gone = {version(*one) for one in change.old}
    places = [n for n, move in enumerate(records.get(change.day, [])) if version(change.day, move) in gone]
    after = {day: [move for move in moves if version(day, move) not in gone] for day, moves in records.items()}
    if change.kind == GONE:
        return after
    moves = after.setdefault(change.day, [])
    moves.insert(places[0] if places else _place(moves, change.move, practice[change.day]), change.move)
    return dict(sorted(after.items()))


def _place(moves: list[dict], move: dict, theirs: list[dict]) -> int:
    """After the move that it follows in the practice copy. Moves that only the main data has keep their places."""
    at = theirs.index(move)
    where = [next((n for n, one in enumerate(moves) if set(names(one)) & set(names(other))), None) for other in theirs]
    before = [n for n in where[:at] if n is not None]
    later = [n for n in where[at + 1 :] if n is not None]
    return max(before) + 1 if before else min(later) if later else len(moves)
