"""Trades in the news as agreed that aren't official yet. They never change a roster: a person can ask to see one, and
then it's a made-up move like any other. The list is optional and is kept by hand (docs/DATA-FORMAT.md).
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .data import League
from .names import find
from .parcels import Deal
from .rows import Row, read_rows
from .typed import DRAFT_OVER, NOT_ON, SEVERAL, known_names, pieces, read_trade

FILE = "reported.csv"
COLUMNS = ["trade", "reported_on", "team", "sends", "reporter", "link"]
SAME = ("reported_on", "reporter", "link")  # the same on every row of a trade
NOTE = "It was reported and isn't official yet, so the details could change"


@dataclass(frozen=True)
class Reported:
    """sends is each team and what it sends, typed as in a trade but with ids. deal is None if that no longer fits the
    rosters, because a player has moved since or the draft of a pick is over. Then why says what doesn't fit."""

    id: str
    day: date
    reporter: str
    link: str
    sends: tuple[tuple[str, tuple[str, ...]], ...]
    deal: Deal | None
    why: str = ""

    @property
    def players(self) -> set[str]:
        return {player for parcel in self.deal.parcels for player in parcel.players} if self.deal else set()


def read(folder: Path, league: League, problems: list[str]) -> tuple[Reported, ...]:
    """The list, or nothing if there is no such file. Anything wrong in it is a problem, as in every other file."""
    if not (folder / FILE).exists():
        return ()
    trades: dict[str, list[Row]] = {}
    for row in read_rows(folder, FILE, COLUMNS, problems):
        trades.setdefault(row.text("trade"), []).append(row)
    return tuple(_read_one(league, id_, rows) for id_, rows in trades.items())


def _read_one(league: League, id_: str, rows: list[Row]) -> Reported:
    first, sound = rows[0], True
    for row in rows:
        had = len(row.problems)
        row.known("team", league.teams, "teams.csv")
        row.text("sends")
        row.text("reporter")
        row.day("reported_on")
        if not row.cells["link"].startswith("https://"):
            row.bad("link has to be the report's own page, starting with https://")
        for column in SAME:
            if row.cells[column] != first.cells[column]:
                row.bad(f"{column} isn't the same as on the first row of trade {id_}")
        sound = sound and len(row.problems) == had
    if len(rows) < 2:
        first.bad(f"trade {id_} has one team. Add a row for each team in it, with nothing in sends if it sends none")
        sound = False
    sends = tuple((row.cells["team"], tuple(pieces(row.cells["sends"]))) for row in rows)
    deal, why = _deal(league, id_, sends, first) if sound else (None, "")
    day = date.fromisoformat(first.cells["reported_on"]) if sound else league.as_of
    return Reported(id_, day, first.cells["reporter"], first.cells["link"], sends, deal, why)


def _deal(league: League, id_: str, sends: tuple, first: Row) -> tuple[Deal | None, str]:
    """Read it the way a person's trade is read, but with ids only, so that a name can't come to fit someone else."""
    questions: list[dict] = []

    def exact(typed: str, about: str, names: dict[str, list[str]]) -> list[str]:
        if typed in names:
            return [typed]
        questions.append({"asked": typed, "problem": f"isn't a {about}'s id"})
        return []

    deal = read_trade(league, sends, exact, questions, *known_names(league))
    moved = any(q["problem"].startswith(NOT_ON) for q in questions)
    past = [q for q in questions if _is_past(q["problem"], moved)]
    for question in questions:
        if question not in past:
            first.bad(f"trade {id_}: {question['asked']} {question['problem']}")
    return deal, "; ".join(f"{_name(league, q['asked'])} is {q['problem'].removeprefix('is ')}" for q in past)


def _is_past(problem: str, moved: bool) -> bool:
    """Whether the world moved on, and not the person who keeps the list made a mistake. moved is whether a player in
    the trade has changed teams: then its picks may have too, and "2028 second" can come to fit several."""
    return problem.startswith(NOT_ON) or DRAFT_OVER in problem or moved and SEVERAL in problem


def _name(league: League, asked: str) -> str:
    return league.players[asked].name if asked in league.players else asked


def look_up(league: League, typed: str, pick, questions: list[dict]) -> Reported | None:
    """The one a person means by its id or by a player in it. None if that has to be cleared up. questions says why."""
    listed = {one.id: one for one in league.reported}
    if one := listed.get(typed):
        return one
    involved = {player: [league.players[player].name] for one in league.reported for player in one.players}
    found = pick(typed, "player", involved) if find(typed, involved)[0] else []
    those = [one for one in league.reported if one.players & set(found)]
    if len(those) == 1:
        return those[0]
    if those or not find(typed, involved)[0]:
        problem = (
            "is in several trades that were reported" if those else "isn't in a trade on our list of reported ones"
        )
        options = [{"id": one.id, "name": _teams(league, one)} for one in those or league.reported]
        questions.append({"asked": typed, "about": "reported trade", "problem": problem, "options": options})
    return None


def _teams(league: League, one: Reported) -> str:
    names = [league.teams[team].name for team, _ in one.sends]
    return f"{', '.join(names[:-1])} and {names[-1]}, reported by {one.reporter}"


def in_plain(league: League, one: Reported) -> dict:
    """The report in plain data. players are the ones on the move, with the team each one is on and would go to."""
    about = {"trade": one.id, "reported_on": one.day.isoformat(), "reporter": one.reporter, "link": one.link}

    def team(id_: str) -> dict:
        return {"id": id_, "name": league.teams[id_].full_name}

    parcels = one.deal.parcels if one.deal else ()
    moving = [
        {"player": player, "name": league.players[player].name, "from": team(p.giver), "to": team(p.taker)}
        for p in parcels
        for player in p.players
    ]
    return about | {"teams": [team(id_) for id_, _ in one.sends], "players": moving, "note": NOTE}


def about(league: League, players: Collection[str], added: Collection[str]) -> list[dict]:
    """The reported trades those players are in, without the ones that were added as a move."""
    asked = set(players)
    return [in_plain(league, one) for one in league.reported if one.id not in added and one.players & asked]
