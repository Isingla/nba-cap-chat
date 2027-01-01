"""Trades and signings in the news as agreed that aren't official yet. They never change a roster: a person can
ask to see one, and then it's a made-up move like any other. Both lists are optional and kept by hand
(docs/DATA-FORMAT.md).
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import draft_rights, two_way
from .data import League
from .names import find, slug
from .own import LONGER
from .parcels import Deal
from .rows import Row, read_rows, unique
from .signing import MINIMUM
from .typed import DRAFT_OVER, HAS_SIGNED, NOT_ON, PICK, RIGHTS, SEVERAL, known_names, pieces, read_trade

FILE = "reported.csv"
COLUMNS = ["trade", "reported_on", "team", "sends", "reporter", "link"]
SAME = ("reported_on", "reporter", "link")  # the same on every row of a trade
SIGNINGS = "reported_signings.csv"
SIGNING_COLUMNS = ["player_id", "team", "seasons", "salary", "reported_on", "reporter", "link"]
PAY = "Use whole dollars with no commas, or minimum, or leave it empty if the report doesn't say"
NOTE = "It was reported and isn't official yet, so the details could change"


@dataclass(frozen=True)
class Reported:
    """sends is each team and what it sends, typed as in a trade but with ids. deal is None if that no longer fits the
    rosters, because a player has moved since or the draft of a pick is over. Then why says what doesn't fit. named is
    every player in it, whether it still fits or not."""

    id: str
    day: date
    reporter: str
    link: str
    sends: tuple[tuple[str, tuple[str, ...]], ...]
    deal: Deal | None
    named: frozenset[str]
    why: str = ""

    @property
    def players(self) -> set[str]:
        return {player for parcel in self.deal.parcels for player in parcel.players} if self.deal else set()

    @property
    def move(self) -> dict:
        """The made-up move that it is, for the front door."""
        return {"kind": "trade", "sends": self.sends}


@dataclass(frozen=True)
class ReportedSigning:
    """salary is this season's pay, MINIMUM, or None if the report doesn't say. why is empty, or says why the signing is
    out of date."""

    id: str
    day: date
    reporter: str
    link: str
    player: str
    team: str
    seasons: int
    salary: int | str | None
    why: str = ""

    @property
    def named(self) -> set[str]:
        return {self.player}

    @property
    def players(self) -> set[str]:
        return set() if self.why else {self.player}

    @property
    def move(self) -> dict:
        """The made-up move that it is. With no pay reported that's the most the team can offer, and never a guess."""
        salary = "most" if self.salary is None else self.salary
        return {"kind": "sign", "team": self.team, "player": self.player, "salary": salary, "seasons": self.seasons}


def read_signings(folder: Path, league: League, problems: list[str]) -> tuple[ReportedSigning, ...]:
    """The list of signings, or nothing if there is no such file."""
    if not (folder / SIGNINGS).exists():
        return ()
    rows = read_rows(folder, SIGNINGS, SIGNING_COLUMNS, problems)
    unique(rows, "player_id")
    return tuple(one for row in rows if (one := _read_signing(league, row)))


def _read_signing(league: League, row: Row) -> ReportedSigning | None:
    had = len(row.problems)
    player = row.known("player_id", league.players, "players.csv")
    team = row.known("team", league.teams, "teams.csv")
    seasons = row.one_of("seasons", [str(n) for n in range(1, LONGER + 1)])
    salary = MINIMUM if row.cells["salary"] == MINIMUM else row.number("salary", PAY)
    if salary == 0:
        row.bad("salary is 0. Leave it empty if the report doesn't say what he's paid")
    day = _read_source(row)
    if len(row.problems) > had:
        return None
    id_ = f"{player}-{slug(league.teams[team].name)}"
    if id_ in {one.id for one in league.reported}:
        row.bad(f"a trade in {FILE} is called {id_}, which is this signing's name. Give the trade another one")
        return None
    contract = league.contract(player)
    why = (
        f"{league.players[player].name} is under contract with the {league.teams[contract.team].name} now"
        if contract and (contract.team, contract.status) != (team, "two-way")  # rule S18
        else ""
    )
    return ReportedSigning(id_, day, row.cells["reporter"], row.cells["link"], player, team, int(seasons), salary, why)


def _read_source(row: Row) -> date | None:
    """Who reported it, where and when. Returns the day."""
    row.text("reporter")
    if not row.cells["link"].startswith("https://"):
        row.bad("link has to be the report's own page, starting with https://")
    return row.day("reported_on")


def read(folder: Path, league: League, problems: list[str]) -> tuple[Reported, ...]:
    """The list of trades, or nothing if there is no such file. Anything wrong in either list is a problem, as in every
    other file."""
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
        _read_source(row)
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
    return Reported(id_, day, first.cells["reporter"], first.cells["link"], sends, deal, _named(league, sends), why)


def _named(league: League, sends: tuple) -> frozenset[str]:
    """The players in it. A pick starts with its year, which must not be taken for a player's id."""
    typed = [piece for _, sent in sends for piece in sent if not PICK.search(piece)]
    rights = [word for _, sent in sends for piece in sent if RIGHTS.search(piece) for word in piece.split()]
    return frozenset(id_ for id_ in [*(piece.split()[0] for piece in typed), *rights] if id_ in league.players)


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
    why = [f"{_name(league, q['asked'])} is {q['problem'].removeprefix('is ')}" for q in past]
    for giver, _, asset in draft_rights.sent(deal) if deal else ():
        if not asset.player:
            continue
        if not any(asset.player in piece.split() for _, sent in sends for piece in sent):
            first.bad(f"trade {id_}: write the draft rights to {asset.name} with his id")
        if (team := league.draft_rights[asset.player].team) != giver:
            why.append(f"{asset.name}'s draft rights are with the {league.teams[team].name} now")
    return deal, "; ".join(why)


def _is_past(problem: str, moved: bool) -> bool:
    """Whether the world moved on, and not the person who keeps the list made a mistake. moved is whether a player in
    the trade has changed teams: then its picks may have too, and "2028 second" can come to fit several."""
    return problem.startswith(NOT_ON) or DRAFT_OVER in problem or HAS_SIGNED in problem or moved and SEVERAL in problem


def _name(league: League, asked: str) -> str:
    return league.players[asked].name if asked in league.players else asked


def _all(league: League) -> tuple[Reported | ReportedSigning, ...]:
    return *league.reported, *league.reported_signings


def look_up(league: League, typed: str, pick, questions: list[dict]) -> Reported | ReportedSigning | None:
    """The one a person means by its id or by a player in it. None if that has to be cleared up. questions says why."""
    listed = _all(league)
    for one in listed:
        if one.id == typed:
            return one
    # One that is out of date still counts here, so that asking for it says why
    everyone = known_names(league)[1]
    names = {player: everyone[player] for one in listed for player in one.named}
    known = find(typed, names)[0]
    found = pick(typed, "player", names) if known else []
    those = [one for one in listed if one.named & set(found)]
    if len(those) == 1:
        return those[0]
    if those or not known:
        problem = (
            "is in more than one move that was reported. Type the name of the one you mean"
            if those
            else "isn't in a trade or signing on our lists of reported ones"
        )
        options = [{"id": one.id, "name": _title(league, one)} for one in those or listed]
        questions.append({"asked": typed, "about": "reported move", "problem": problem, "options": options})
    return None


def _title(league: League, one: Reported | ReportedSigning) -> str:
    if isinstance(one, ReportedSigning):
        what = f"{league.players[one.player].name} to the {league.teams[one.team].name}"
    else:
        names = [league.teams[team].name for team, _ in one.sends]
        what = f"{', '.join(names[:-1])} and {names[-1]}"
    return f"{what}, reported by {one.reporter}{', out of date now' * bool(one.why)}"


def in_plain(league: League, one: Reported | ReportedSigning) -> dict:
    """The report in plain data. In a trade, players are the ones on the move, with the team each one is on and would go
    to. In a signing, salary is None if the report doesn't say what he's paid, and two_way is whether he's on a two-way
    deal with that team now."""
    about = {"id": one.id, "reported_on": one.day.isoformat(), "reporter": one.reporter, "link": one.link}

    def team(id_: str) -> dict:
        return {"id": id_, "name": league.teams[id_].full_name}

    if isinstance(one, ReportedSigning):
        player = {"id": one.player, "name": league.players[one.player].name}
        about |= {"kind": "sign", "player": player, "team": team(one.team), "seasons": one.seasons}
        return about | {"salary": one.salary, "two_way": bool(two_way.deal(league, one.player)), "note": NOTE}
    parcels = one.deal.parcels if one.deal else ()
    moving = [
        {"player": player, "name": league.players[player].name, "from": team(p.giver), "to": team(p.taker)}
        for p in parcels
        for player in p.players
    ]
    about |= {"kind": "trade"}
    return about | {"teams": [team(id_) for id_, _ in one.sends], "players": moving, "note": NOTE}


def about(league: League, players: Collection[str], added: Collection[str]) -> list[dict]:
    """The reported trades and signings those players are in, without the ones that were added as a move."""
    asked = set(players)
    return [in_plain(league, one) for one in _all(league) if one.id not in added and one.players & asked]
