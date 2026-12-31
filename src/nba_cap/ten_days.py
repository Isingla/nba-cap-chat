"""How long a 10-day deal lasts: ten days, or until the team has played three games if that is longer (rule L14).

A deal's record says in its note when it ends, by the newest schedule we had. The job compares that with today's.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .facts import figures, season_of

TEN_DAY = "10-Day Contract"
DAYS, GAMES = 10, 3
NO_SCHEDULE = "We couldn't read the team's schedule, so that isn't confirmed"
_ENDS = re.compile(r"It ends on (\d{4}-\d{2}-\d{2})\b")


@dataclass(frozen=True)
class Length:
    """The last day of a 10-day deal, and how we know."""

    ends: str
    days: int
    read: bool  # today's schedule says so
    sure: bool  # a schedule says so, from today or from an earlier run
    without: str  # the last day if a game on the day he signed doesn't count. Empty if that changes nothing
    last_game: bool  # it runs up to the team's last game, so only a hardship deal can be this late
    link: str = ""  # the schedule

    @property
    def over(self) -> str:
        """The first day he isn't on the team any more."""
        return (date.fromisoformat(self.ends) + timedelta(days=1)).isoformat()

    @property
    def note(self) -> str:
        by = f", by {self.link}" if self.link else ""
        return f"It ends on {self.ends}{by}" + ("" if self.sure else f". {NO_SCHEDULE}")


def is_ten_day(text: str) -> bool:
    """The kind of deal at the end of a line. A person can type one without the full stop."""
    return text.removesuffix(".").endswith(f" {TEN_DAY}")


def noted(note: str) -> tuple[str, bool] | None:
    """The end that a record's note gives, and if a schedule said so."""
    found = _ENDS.match(note)
    return (found[1], NO_SCHEDULE not in note) if found else None


def _last_day(signed: str, first: str, games: list[str], season_ends: str) -> str:
    """Ten days, or the day of the third game from first on. With fewer games left it runs to the end of the season."""
    tenth = (date.fromisoformat(signed) + timedelta(days=DAYS - 1)).isoformat()
    left = [day for day in games if day >= first]
    return max(tenth, left[GAMES - 1] if len(left) >= GAMES else season_ends)


def length(signed: str, games: tuple[str, ...] | None, known: tuple[str, bool] | None = None) -> Length:
    """games is every day the team plays, or None if the schedule wasn't read. known is what an earlier run said."""
    amounts = figures(season_of(date.fromisoformat(signed)))
    season_ends = amounts["regular_season_ends"] if amounts else ""
    day_after = (date.fromisoformat(signed) + timedelta(days=1)).isoformat()
    last, without = season_ends, ""
    if games is not None:
        regular = sorted(day for day in games if not season_ends or day <= season_ends)
        last = regular[-1] if regular else season_ends
        ends, without = (_last_day(signed, first, regular, season_ends) for first in (signed, day_after))
    else:
        ends = known[0] if known else (date.fromisoformat(signed) + timedelta(days=DAYS - 1)).isoformat()
    last_game = bool(last) and ends >= last
    if last_game:  # a hardship deal ends with the season (CBA II 9(e)), and another one isn't allowed (9(d))
        ends, without = season_ends, without and min(without, season_ends)
    days = (date.fromisoformat(ends) - date.fromisoformat(signed)).days + 1
    sure = games is not None or bool(known and known[1])
    return Length(ends, days, games is not None, sure, "" if without == ends else without, last_game)
