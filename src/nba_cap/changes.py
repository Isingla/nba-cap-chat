"""The named changes to the data format, and which of them some data has. docs/DATA-FORMAT.md, "Changing the format".

Each change is one file in format-changes/. Data says that it has one with a file of its own, format-NAME.txt.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "format-changes"
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
MARK = re.compile(rf"format-({NAME})\.txt")
Columns = dict[str, list[str]]  # by file


def mark(name: str) -> str:
    """The file with which data says that it has a change."""
    return f"format-{name}.txt"


@dataclass(frozen=True)
class Change:
    """One change. columns has the cell that says "not known" for each new column, for data that doesn't have it yet.

    both_halves is why data without the change would be read wrong. Such a change has no cells like that. no_verdict is
    why no verdict depends on it. Without that, no verdict is sure on data that doesn't have the change yet.
    """

    name: str
    adds: str
    files: Columns
    columns: dict[str, dict[str, str | None]]
    both_halves: str = ""
    no_verdict: str = ""


@dataclass(frozen=True)
class Layout:
    """What some data's files look like, and what is missing in them because the data is behind.

    columns has the files it has to have. later has the files and columns it doesn't have yet, each with its change.
    """

    columns: Columns
    not_known: dict[str, dict[str, str]] = field(default_factory=dict)
    later_files: dict[str, str] = field(default_factory=dict)
    later_columns: dict[tuple[str, str], str] = field(default_factory=dict)
    not_yet: tuple[Change, ...] = ()

    def why_not(self, file: str, columns: Iterable[str] = ()) -> str:
        """Why the data can't have this file, or these columns in it. Empty if no change is the reason."""
        if file in self.later_files:
            return f"{file} comes with the change {self.later_files[file]}, which this data doesn't have yet"
        late = [
            (column, self.later_columns[file, column]) for column in columns if (file, column) in self.later_columns
        ]
        return ". ".join(
            f"{column} comes with the change {name}, which this data doesn't have yet" for column, name in late
        )


@cache
def _texts(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8", errors="replace") for path in sorted(folder.glob("*.json"))}


def _is_names(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(name, str) and name for name in value)


def _change(file: str, text: str) -> Change:
    """Raises ValueError, which says what is wrong with it."""
    name = file.removesuffix(".json")
    if not re.fullmatch(NAME, name):
        raise ValueError("the name has to be small letters and numbers with - between the words")
    try:
        about = json.loads(text)
    except ValueError as error:
        raise ValueError(f"can't be read. {error}") from None
    if not isinstance(about, dict):
        raise ValueError("has to be one set of names and values in { }")
    if odd := sorted(about.keys() - {"adds", "files", "columns", "both_halves", "without_it"}):
        raise ValueError(f"doesn't know {', '.join(odd)}")
    if not isinstance(about.get("adds"), str) or not about["adds"]:
        raise ValueError("adds has to say what the change adds, in words")
    if ("without_it" in about) == ("both_halves" in about):
        raise ValueError("needs without_it or both_halves, and not both")
    both, without = about.get("both_halves", ""), about.get("without_it")
    if "both_halves" in about and (not isinstance(both, str) or not both):
        raise ValueError("both_halves has to say why data without the change would be read wrong")
    if without is not None:
        ask, says = (without.get("ask"), without.get("says")) if isinstance(without, dict) else (None, None)
        if not (isinstance(ask, list) and ask and all(isinstance(word, str) for word in ask) and says):
            raise ValueError("without_it needs ask, a command as a list of words, and says, what its answer then says")
        if odd := sorted(without.keys() - {"ask", "says", "no_verdict"}):
            raise ValueError(f"without_it doesn't know {', '.join(odd)}")
        if not isinstance(why := without.get("no_verdict", "why"), str) or not why:
            raise ValueError("no_verdict has to say why no verdict depends on what the change adds")
    files, columns = about.get("files", {}), about.get("columns", {})
    if not _is_names(files) or not all(
        isinstance(has, list) and has and all(isinstance(column, str) for column in has) for has in files.values()
    ):
        raise ValueError("files has to have a list of columns for each new file")
    if not _is_names(columns) or not all(_is_names(added) and added for added in columns.values()):
        raise ValueError("columns has to have each file's new columns, each with the cell that says it isn't known")
    for added in columns.values():
        for column, cell in added.items():
            if both and cell is not None:
                raise ValueError(f"{column} has to be null, because data without the change isn't read")
            if not both and not isinstance(cell, str):
                raise ValueError(
                    f"{column} needs the cell that says it isn't known. If there is none, both halves need the change"
                )
    return Change(name, about["adds"], files, columns, both, (without or {}).get("no_verdict", ""))


def _known(base: Columns, problems: list[str]) -> list[Change]:
    """Every change, checked against the format they are added to and against each other."""
    found, new = [], {}
    for file, text in _texts(FOLDER).items():
        try:
            found.append(_change(file, text))
        except ValueError as error:
            problems.append(f"{FOLDER.name}/{file}: {error}")
    has = {file: set(columns) for file, columns in base.items()}
    for change in found:
        for file, columns in change.files.items():
            if file in has:
                problems.append(f"{FOLDER.name}/{change.name}.json: {file} is already in {new.get(file, 'the format')}")
            has.setdefault(file, set()).update(columns)
            new[file] = change.name
    for change in found:
        for file, added in change.columns.items():
            if file not in has:
                problems.append(f"{FOLDER.name}/{change.name}.json: there is no file {file} to add columns to")
            for column in added.keys() & has.get(file, set()):
                there = new.get((file, column)) or new.get(file) or "the format"
                problems.append(f"{FOLDER.name}/{change.name}.json: {column} in {file} is already in {there}")
            has.setdefault(file, set()).update(added)
            new |= {(file, column): change.name for column in added}
    return found


def layout(base: Columns, names: Iterable[str], problems: list[str]) -> Layout:
    """What data with these files has to look like. base is the format without the named changes."""
    known, here = _known(base, problems), set()
    for name in sorted(name for name in names if name.startswith("format-")):
        if not (found := MARK.fullmatch(name)):
            problems.append(f"{name}: the name has to be like {mark('game-results')}")
        elif found[1] not in {change.name for change in known}:
            problems.append(f"{name}: this code doesn't know the change {found[1]}. Get the newest nba-cap-chat first")
        else:
            here.add(found[1])
    made = Layout({file: list(columns) for file, columns in base.items()})
    for change in known:
        if change.name in here:
            made.columns.update({file: list(columns) for file, columns in change.files.items()})
        else:
            made.later_files.update(dict.fromkeys(change.files, change.name))
            if change.both_halves:
                problems.append(
                    f"{mark(change.name)} is missing: this code needs data with the change {change.name}. "
                    f"{change.adds}. {change.both_halves}"
                )
    for change in known:
        for file, added in change.columns.items():
            if change.name not in here:
                made.not_known.setdefault(file, {}).update({column: cell or "" for column, cell in added.items()})
                made.later_columns.update({(file, column): change.name for column in added})
            elif file in made.columns:
                made.columns[file] += added
            elif file in made.later_files:
                needed = made.later_files[file]
                problems.append(f"{mark(change.name)}: it adds to {file}, so it needs the change {needed} too")
    return replace(made, not_yet=tuple(change for change in known if change.name not in here))
