"""The days in trade_facts.csv: when a player can be traded (rules T11, T12, T16 and T17), when his pay can be combined
with another's (T13), and the teams that can't trade for him again (L13). Worked out from the CBA's words.

A cell is kept the way the file has it: a day or "none", sometimes with ", maybe" and a later day."""

import calendar
from collections.abc import Collection
from datetime import date, timedelta

NONE = "none"
MAYBE = ", maybe "


def months_on(day: str, months: int) -> str:
    """The same day some months later. A shorter month ends it on its last day."""
    old = date.fromisoformat(day)
    year, month = old.year + (old.month + months - 1) // 12, (old.month + months - 1) % 12 + 1
    return date(year, month, min(old.day, calendar.monthrange(year, month)[1])).isoformat()


def signed(day: str, season: str) -> str:
    """Rules T11 and T17: three months, or December 15 if that's later."""
    return max(months_on(day, 3), f"{season[:4]}-12-15")


def january(season: str) -> str:
    """The day it can be instead, after a big raise with Bird rights."""
    return f"{int(season[:4]) + 1}-01-15"


def claimed(day: str, opens: str) -> str:
    """Rule T16: day 30 is still blocked, and so is everything up to the next business day if it's a weekend or a
    holiday. Between seasons opening night is day 1."""
    last = date.fromisoformat(day) + timedelta(30) if day >= opens else date.fromisoformat(opens) + timedelta(29)
    while last.isoweekday() > 5 or _holiday(last):
        last += timedelta(1)
    return (last + timedelta(1)).isoformat()


def _holiday(day: date) -> bool:
    """A federal holiday. One on a weekend is kept on the Friday before or the Monday after."""
    for kept in (
        day,
        *([day + timedelta(1)] if day.isoweekday() == 5 else [day - timedelta(1)] if day.isoweekday() == 1 else []),
    ):
        if (kept.month, kept.day) in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25)) and (
            kept == day or kept.isoweekday() > 5
        ):
            return True
    week = (day.day - 1) // 7 + 1
    monday = day.isoweekday() == 1 and (
        (day.month, week) in ((1, 3), (2, 3), (9, 1), (10, 2)) or day.month == 5 and day.day > 24
    )
    return monday or day.month == 11 and day.isoweekday() == 4 and week == 4


def combined(day: str, opens: str, deadline: str) -> str:
    """Rule T13: two months after he came. Someone who came by December 16 is free by the day before the deadline."""
    month, year = int(day[5:7]) + 2, int(day[:4])
    year, month = (year + 1, month - 12) if month > 12 else (year, month)
    there = int(day[8:]) <= calendar.monthrange(year, month)[1]
    free = f"{year}-{month:02d}-{day[8:]}" if there else f"{year}-{month + 1:02d}-01"
    eve = (date.fromisoformat(deadline) - timedelta(1)).isoformat()
    return min(free, eve) if day <= f"{opens[:4]}-12-16" else free


def later(cell: str, wait: str) -> tuple[str, bool]:
    """A wait he already had goes on if it's longer. Gives back the cell, and if the new wait is the one that counts."""
    had, _, maybe = cell.partition(MAYBE)
    if had != NONE and had >= wait:
        return cell, False
    return wait + (MAYBE + maybe if maybe > wait else ""), True


def over(cell: str, today: str) -> str:
    """The cell without the days that have passed, because a wait that is over is the same as none."""
    first, _, maybe = cell.partition(MAYBE)
    first = NONE if first != NONE and first <= today else first
    return first + (MAYBE + maybe if maybe > today else "")


def sent_away(cell: str, team: str, day: str, *, rights: bool = False) -> str:
    """traded_away_by once this team has traded him. A team is there once, with its last trade."""
    others = [one for one in cell.split() if one != NONE and one.split(":")[0] != team]
    return " ".join([*others, f"{team}:{day}" + ":rights" * rights])


def let_go(cell: str, senders: Collection[str]) -> str:
    """The same once he is waived. The team that sent him to the one that waived him is free to get him again. For
    the others that isn't clear, so they are marked."""
    left = []
    for one in cell.replace(NONE, "").split():
        team, day, *but = one.split(":")
        if but == ["waived"] or team not in senders:
            left.append(f"{team}:{day}:waived")
    return " ".join(left) or NONE
