"""Read one file of a league, line by line, and note everything that's wrong with it."""

import csv
import re
from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path
from types import MappingProxyType

from .facts import season_of

NOTHING: Mapping[str, str] = MappingProxyType({})
SEASON = re.compile(r"\d{4}-\d{2}")


class Row:
    """One line of a file. Reading a value that's wrong adds a problem and carries on, so all of them get listed."""

    def __init__(self, cells: dict[str, str], place: str, problems: list[str]):
        self.cells, self.place, self.problems = cells, place, problems

    def bad(self, what: str) -> None:
        self.problems.append(f"{self.place}: {what}")

    def text(self, column: str) -> str:
        if not self.cells[column]:
            self.bad(f"{column} is empty")
        return self.cells[column]

    def empty(self, columns: Collection[str], why: str) -> None:
        if filled := [column for column in columns if self.cells[column]]:
            self.bad(f"{' and '.join(filled)} has to be empty {why}")

    def one_of(self, column: str, allowed: Collection[str]) -> str:
        value = self.cells[column]
        if value not in allowed:
            self.bad(f"{column} is {value!r}. It has to be one of: {', '.join(sorted(allowed))}")
        return value

    def shaped(self, column: str, shape: re.Pattern) -> str:
        value = self.cells[column]
        if not shape.fullmatch(value):
            self.bad(f"{column} is {value!r}, which isn't one of the forms in docs/DATA-FORMAT.md")
        return value

    def number(self, column: str, advice: str) -> int | None:
        value = self.cells[column]
        if value and not re.fullmatch(r"[0-9]+", value):
            self.bad(f"{column} is {value!r}. {advice}")
            return None
        return int(value) if value else None

    def dollars(self, column: str) -> int | None:
        return self.number(column, "Use whole dollars with no commas, or leave it empty if it isn't known")

    def day(self, column: str) -> date | None:
        try:
            return date.fromisoformat(self.cells[column])
        except ValueError:
            self.bad(f"{column} is {self.cells[column]!r}. Write days like 2026-12-26")
            return None

    def season(self, column: str = "season") -> str:
        value = self.cells[column]
        if not SEASON.fullmatch(value) or season_of(date(int(value[:4]), 7, 1)) != value:
            self.bad(f"{column} is {value!r}. Write it as the two years it covers, like the other rows")
        return value

    def known(self, column: str, ids: Collection[str], file: str) -> str:
        value = self.cells[column]
        if value not in ids:
            self.bad(f"{column} {value} isn't in {file}")
        return value


def read_rows(
    folder: Path,
    name: str,
    columns: list[str],
    problems: list[str],
    not_known: Mapping[str, str] = NOTHING,
) -> list[Row]:
    """not_known has the columns this data doesn't have yet, with the cell that says so (changes.py)."""
    if not (folder / name).is_file():
        problems.append(f"{name} is missing")
        return []
    rows = []
    try:
        with (folder / name).open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            has = next(reader, [])
            if sorted(has) != sorted(columns):
                problems.append(f"{name} line 1: needs the columns {', '.join(columns)}. It has {', '.join(has)}")
                return []
            for cells in reader:
                place = f"{name} line {reader.line_num}"
                if len(cells) == len(has):
                    values = dict(zip(has, (cell.strip() for cell in cells), strict=True))
                    rows.append(Row(values | not_known, place, problems))
                elif cells:
                    problems.append(f"{place}: has {len(cells)} cells, not {len(has)}")
    except (csv.Error, UnicodeDecodeError) as error:
        problems.append(f"{name}: can't be read. {error}")
    return rows


def unique(rows: list[Row], *columns: str) -> None:
    """Every row has to differ from the others in these columns."""
    seen: dict[tuple, str] = {}
    for row in rows:
        value = tuple(row.text(column) for column in columns)
        if value in seen:
            row.bad(f"{' '.join(columns)} {' '.join(value)} is already on {seen[value]}")
        seen.setdefault(value, row.place.split(" ", 1)[1])
