"""Small things every part of the separate check needs."""

import csv
import io
import re
import unicodedata
from collections.abc import Mapping
from datetime import date, timedelta
from functools import lru_cache

Files = Mapping[str, str]


def rows(files: Files, name: str) -> list[dict[str, str]]:
    """A file's rows. They are kept for the next time it's asked for, so nobody may change one."""
    return list(_rows(files.get(name, "")))


@lru_cache(maxsize=64)
def _rows(text: str) -> tuple[dict[str, str], ...]:
    return tuple(csv.DictReader(io.StringIO(text, newline="")))


def plain(name: str) -> str:
    """A name without accents, dots, capitals or an ending such as Jr., so two sites' spellings fit."""
    letters = unicodedata.normalize("NFKD", name.replace("’", "'"))
    words = re.sub(r"[^a-z ]", "", letters.encode("ascii", "ignore").decode().lower().replace("-", " ")).split()
    while len(words) > 2 and words[-1] in ("jr", "sr", "ii", "iii", "iv", "v"):
        words.pop()
    return " ".join(words)


def after(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def apart(one: str, other: str) -> int:
    return abs((date.fromisoformat(one) - date.fromisoformat(other)).days)


def dollars(text: str) -> int | None:
    """None for an empty cell or one in words, which means that nobody knows."""
    return int(text) if re.fullmatch(r"-?\d+", text) else None
