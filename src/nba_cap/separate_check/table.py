"""What both sides of a comparison are: the job's files, and the rows that say how each fact came out."""

from dataclasses import dataclass, field

from .plain import Files, rows
from .work import GOES

SAME, DIFFERENT, ONLY_JOB, ONLY_CHECK = "same", "different", "only the job has it", "only the check has it"
BY_A_PERSON = "a person added it"  # how the note of a move starts that the job didn't do by itself
ASKED = "asked a person"  # what the job did with a move that it left to one
CHECKING, NOT_CHECKED, PERSON = "being checked", "not checked", "for a person"
STATUSES = (SAME, DIFFERENT, ONLY_JOB, ONLY_CHECK, CHECKING, NOT_CHECKED, PERSON)


@dataclass(frozen=True)
class Job:
    """What the daily job has. recorded is the league's name for each move in its records, with the record's day."""

    files: Files
    recorded: dict[str, str]
    asked: tuple[str, ...] = ()  # moves it left to a person, as its last report says it
    log: str = ""  # the league's log as it was when the job last ran
    day: str = ""  # the day it last ran


@dataclass
class Table:
    season: str
    start: Files
    job: Job
    where: dict[str, object] = field(default_factory=dict)  # which team the check has each player who moved on
    open_picks: list[dict] = field(default_factory=list)  # the ones a trade can have moved without naming them
    by_hand: frozenset[tuple] = frozenset()  # the facts that only hold if a move a person added was made
    found: list[dict] = field(default_factory=list)

    def add(self, about: list, name: str, status: str, job: object, check: object, note: str = "", *, serious=False):
        if tuple(about) in self.by_hand and status == SAME:
            status, note = PERSON, "the two have the same, but only a person says that he made this move"
        row = {"about": about, "name": name, "status": status, "job": job, "check": check, "note": note}
        self.found.append(row | {"serious": serious})


def team_of(files: Files, player: str, season: str) -> str:
    mine = [row for row in rows(files, "salaries.csv") if (row["player_id"], row["season"]) == (player, season)]
    here = [row for row in mine if row["status"] != "waived"]
    return (
        " and ".join(f"{row['team']}, {'two-way' if row['status'] == 'two-way' else 'regular'}" for row in here) or GOES
    )
