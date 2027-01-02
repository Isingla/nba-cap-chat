"""What the daily job knows about one day. Each kind of move works from this, and daily.py runs them."""

import csv
import io
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from .data import League, Salary, layout
from .judge import MINIMUM, Claim, Judged
from .ten_days import Length


@dataclass(frozen=True)
class Line:
    """One line of the NBA's log. id is the league's own name for the move, so a trade has several lines with one id."""

    id: str
    day: str
    kind: str
    team: str
    player: str
    text: str
    giver: str = ""  # the team that sent him, or the pick. Only a trade has one
    link: str = ""  # the announcement, for a move the log missed
    logged: str = ""  # the log's day, if he was waived before it


@dataclass(frozen=True)
class Said:
    """A claim and what it's about."""

    player: str
    team: str
    season: str
    what: str
    claim: Claim
    seasons: int = 1  # how many the amount covers, from season on. Only a total covers more than one


@dataclass(frozen=True)
class Term:
    """Something a source says about a deal in words, not dollars, such as the exception that paid for it."""

    player: str
    team: str
    season: str
    what: str
    says: str
    claim: Claim


@dataclass(frozen=True)
class Payroll:
    """The total a site prints for a team's players and dead money, and the rows of it that we could match."""

    source: str
    team: str
    total: int
    rows: tuple[Said, ...]


@dataclass(frozen=True)
class PickSaid:
    """A pick that a story says one team sent another. team is whose pick it was at first."""

    team: str
    year: int
    round: int
    giver: str
    taker: str
    link: str


@dataclass(frozen=True)
class Rosters:
    """Where a site has every player. before is what was already different the last time all rosters were compared."""

    source: str
    rows: tuple[dict[str, str], ...]
    before: frozenset[str]
    stories: dict[str, dict[str, str]]


@dataclass(frozen=True)
class RightsTrade:
    """A trade of a player's draft rights, before he signed. The log and the roster pages leave some out."""

    player: str
    team: str
    traded_to: str
    day: str


@dataclass(frozen=True)
class Evidence:
    log_link: str
    lines: tuple[Line, ...]
    said: tuple[Said, ...]
    payrolls: tuple[Payroll, ...]
    years: dict[str, int]
    terms: tuple[Term, ...] = ()
    picks: tuple[PickSaid, ...] = ()
    locks: tuple[tuple[str, str, str], ...] = ()  # a site, a team, and the apron the site says it is locked under
    rosters: Rosters | None = None
    waivers_end: tuple[dict[str, str], ...] = ()  # what a person looked up, as in waivers_end.csv
    # Each recorded waiver's last day as its record has it: the day, the link, and if it was confirmed.
    recorded_ends: dict[str, tuple[tuple[str, str, bool], ...]] = field(default_factory=dict)
    rights_trades: tuple[RightsTrade, ...] = ()  # each player's in the order they happened
    news: dict = field(default_factory=dict)  # what teams announced, as it was saved
    schedules: dict[str, tuple[str, ...]] = field(default_factory=dict)  # the days each team plays, if it was read
    schedule_links: dict[str, str] = field(default_factory=dict)
    lengths: dict[str, Length] = field(default_factory=dict)  # of each 10-day deal, by the league's name for it


@dataclass(frozen=True)
class Now:
    """The league just before a move, and what the job knows about it."""

    files: dict[str, str]
    league: League
    seen: Evidence
    today: str
    before: Callable[[str], dict[str, str] | None]  # the files without the record of a move, by its name in the log
    recorded: Collection[str]  # the log's names for the moves that are in the records by now
    start: dict[str, str]  # the files before any record
    # the league and a contract, without what January 10 guaranteed (league_days.py)
    in_writing: Callable[[League, Sequence[Salary]], tuple[League, list[Salary]]]

    def rows(self, name: str, **where: str) -> list[dict[str, str]]:
        """The rows of a file that have these values."""
        return rows(self.files, name, **where)

    def years(self, player: str) -> str:
        """His years in the league as our files write them, or else from the day's sources. "" if nobody has them."""
        for name in ("trade_facts.csv", "free_agents.csv"):
            for row in self.rows(name, player_id=player):
                if row["years"]:
                    return row["years"]
        return str(self.seen.years.get(player, ""))

    def sure_years(self, player: str) -> int | None:
        """The same as a number, to work out pay with. If our files only have one source, the day's decide."""
        found = self.years(player)
        return int(found) if found.isdecimal() else self.seen.years.get(player)

    def ask_years(self, name: str) -> str:
        """What a person has to look up when nobody has them."""
        return (
            f"How long {name} has been in the league. Without that, nobody can sign him in our "
            "answers once he is let go (rule S8)"
        )

    def contract(self, player: str) -> list[Salary]:
        """His rows from the team he plays for now, this season's first."""
        league = self.league
        found = [s for s in league.salaries if s.player == player and s.season >= league.season]
        return sorted((s for s in found if s.status != "waived"), key=lambda s: s.season)


@dataclass(frozen=True)
class Done:
    """What a move comes to: the move for the record, what the report says about it, and what a person has to look at
    although the move itself went in."""

    move: dict
    about: dict
    to_check: list[str] = field(default_factory=list)
    cleared: tuple[str, ...] | None = None  # links that show he cleared waivers. None if we don't know
    waiver: "Waiver | None" = None


@dataclass(frozen=True)
class Waiver:
    """When the waivers of a player who was just waived end, and what that decides."""

    first: str
    last: str  # the same day, if it's known
    links: tuple[str, ...]  # that show it
    # What he counts by the pay rules with two and with three days, if that's one amount.
    this_season: tuple[int | None, int | None]
    day_matters: bool  # does what he counts this season depend on the days?
    confirmed: bool  # is the day confirmed?

    @property
    def known(self) -> bool:
        return self.first == self.last

    def days(self, waived: str) -> int:
        return (date.fromisoformat(self.first) - date.fromisoformat(waived)).days


class AskOwner(Exception):
    """A line of the log that the job can't turn into a change by itself."""


def rows(files: dict[str, str], name: str, **where: str) -> list[dict[str, str]]:
    """The rows of a file that have these values. What the data doesn't have yet is there too, as not known."""
    has = layout(files)
    if name in has.later_files:
        return []
    late = has.not_known.get(name, {})
    found = [row | late for row in csv.DictReader(io.StringIO(files[name], newline=""))]
    return [row for row in found if where.items() <= row.items()]


def without_later(done: "Done", files: dict[str, str]) -> "Done":
    """A move without what the data has no place for yet. What was left out goes to a person, to add it later."""
    has, facts, left = layout(files), [], []
    if not has.not_yet:
        return done
    for fact in done.move["facts"]:
        file = fact["file"]
        late = has.not_known.get(file, {})
        kept = {part: value for part, value in fact.items() if part not in ("add", "change", "from", "to", "remove")}
        for part in fact.keys() - kept.keys():
            kept[part] = {column: value for column, value in fact[part].items() if column not in late}
            if part not in ("add", "to"):
                continue
            for column, value in fact[part].items():
                if column in late and str(value) != late[column]:
                    left.append(f"{has.later_columns[file, column]}: {column} {value} in {file}, {_whose(fact)}")
        if file in has.later_files:
            row = fact.get("add") or fact.get("change", {}) | fact.get("to", {}) or fact["remove"]
            says = ", ".join(f"{column} {value}" for column, value in row.items() if value not in ("", None))
            left.append(f"{has.later_files[file]}: {'take out ' * ('remove' in fact)}{says} in {file}")
        elif kept.get("to", True):  # else nothing is left of the change
            facts.append(kept)
    asks = [f"The data doesn't have the change {one}. Do it once it does" for one in left]
    # The job can't see what is in a file that isn't there, so it can miss a row that this move would change or take out
    for file, name in has.later_files.items():
        asks.append(f"The data doesn't have {file} yet (the change {name}). See what this move does to it once it does")
    return replace(done, move=done.move | {"facts": facts}, to_check=[*done.to_check, *asks])


def _whose(fact: dict) -> str:
    row = fact.get("change") or fact.get("add") or fact.get("remove") or {}
    return " ".join(str(row[column]) for column in ("team", "player_id", "season") if row.get(column)) or "one row"


def pay_report(season: str, was: int | None, judged: Judged) -> dict:
    """What the report says about one player's pay in one season."""
    return {
        "season": season,
        "was": was,
        "now": judged.amount,
        "state": "confirmed" if judged.confirmed else "being checked",
        "source": judged.source,
        "at_least": judged.source == MINIMUM,
        "notes": list(judged.notes),
    }
