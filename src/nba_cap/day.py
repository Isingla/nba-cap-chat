"""What the daily job knows about one day. Each kind of move works from this, and daily.py runs them."""

from dataclasses import dataclass

from .judge import Claim


@dataclass(frozen=True)
class Line:
    """One line of the NBA's log. id is the league's own name for the move, so a trade has several lines with one id."""

    id: str
    day: str
    kind: str
    team: str
    player: str
    text: str


@dataclass(frozen=True)
class Said:
    """A claim and what it's about."""

    player: str
    team: str
    season: str
    what: str
    claim: Claim


@dataclass(frozen=True)
class Payroll:
    """The total a site prints for a team's players and dead money, and the rows of it that we could match."""

    source: str
    team: str
    total: int
    rows: tuple[Said, ...]


@dataclass(frozen=True)
class Evidence:
    log_link: str
    lines: tuple[Line, ...]
    said: tuple[Said, ...]
    payrolls: tuple[Payroll, ...]
    years: dict[str, int]


class AskOwner(Exception):
    """A line of the log that the job can't turn into a change by itself."""
