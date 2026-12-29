"""Load a league from a folder of files. docs/DATA-FORMAT.md describes them."""

import csv
import json
import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .facts import LOCKS, season_of


@dataclass(frozen=True)
class Team:
    id: str
    city: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.city} {self.name}"


@dataclass(frozen=True)
class Player:
    id: str
    name: str


@dataclass(frozen=True)
class Salary:
    """What one player counts for one team in one season. None is an amount we don't know."""

    team: str
    season: str
    player: str
    status: str
    cap_hit: int | None
    unlikely_bonus: int | None
    min_top_up: int | None
    option: str
    guaranteed: str


@dataclass(frozen=True)
class HardCap:
    """One move that locked a team under an apron. line is None if the team is known to have no lock."""

    team: str
    season: str
    line: str | None
    rule: str
    cause: str
    day: date | None


@dataclass(frozen=True)
class League:
    name: str
    made_up: bool
    as_of: date
    teams: dict[str, Team]
    players: dict[str, Player]
    salaries: tuple[Salary, ...]
    hard_caps: tuple[HardCap, ...]

    @property
    def season(self) -> str:
        return season_of(self.as_of)


class BadData(Exception):
    """The folder can't be used. problems says why, one line each."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


FORMAT = 1
STATUSES = {"active", "waived", "two-way"}
HARD_CAPS = {"none": None, "first apron": "first_apron", "second apron": "second_apron"}
OPTION = re.compile(r"((player|team|mutual) option.*)?")
GUARANTEED = re.compile(r"((yes|no|partly|not reported)\b.*)?")
SEASON = re.compile(r"\d{4}-\d{2}")
COLUMNS = {
    "teams.csv": ["team", "city", "name"],
    "players.csv": ["player_id", "name"],
    "salaries.csv": [
        *["team", "season", "player_id", "status", "cap_hit", "unlikely_bonus", "min_top_up"],
        *["option", "guaranteed", "source"],
    ],
    "hard_caps.csv": ["team", "season", "hard_cap", "rule_id", "cause", "date", "source"],
}


class _Row:
    """One line of a file. Reading a value that's wrong adds a problem and carries on, so all of them get listed."""

    def __init__(self, cells: dict[str, str], place: str, problems: list[str]):
        self.cells, self.place, self.problems = cells, place, problems

    def bad(self, what: str) -> None:
        self.problems.append(f"{self.place}: {what}")

    def text(self, column: str) -> str:
        if not self.cells[column]:
            self.bad(f"{column} is empty")
        return self.cells[column]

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

    def dollars(self, column: str) -> int | None:
        value = self.cells[column]
        if value and not re.fullmatch(r"[0-9]+", value):
            self.bad(f"{column} is {value!r}. Use whole dollars with no commas, or leave it empty if it isn't known")
            return None
        return int(value) if value else None

    def day(self, column: str) -> date | None:
        try:
            return date.fromisoformat(self.cells[column])
        except ValueError:
            self.bad(f"{column} is {self.cells[column]!r}. Write days like 2026-12-26")
            return None

    def season(self) -> str:
        value = self.cells["season"]
        if not SEASON.fullmatch(value) or season_of(date(int(value[:4]), 7, 1)) != value:
            self.bad(f"season is {value!r}. Write it as the two years it covers, like the other rows")
        return value

    def known(self, column: str, ids: Collection[str], file: str) -> str:
        value = self.cells[column]
        if value not in ids:
            self.bad(f"{column} {value} isn't in {file}")
        return value


def _rows(folder: Path, name: str, problems: list[str]) -> list[_Row]:
    if not (folder / name).is_file():
        problems.append(f"{name} is missing")
        return []
    rows = []
    try:
        with (folder / name).open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            columns = next(reader, [])
            if sorted(columns) != sorted(COLUMNS[name]):
                problems.append(f"{name}: needs the columns {', '.join(COLUMNS[name])}. It has {', '.join(columns)}")
                return []
            for cells in reader:
                place = f"{name} line {reader.line_num}"
                if len(cells) == len(columns):
                    values = dict(zip(columns, (cell.strip() for cell in cells), strict=True))
                    rows.append(_Row(values, place, problems))
                elif cells:
                    problems.append(f"{place}: has {len(cells)} cells, not {len(columns)}")
    except (csv.Error, UnicodeDecodeError) as error:
        problems.append(f"{name}: can't be read. {error}")
    return rows


def _unique(rows: list[_Row], column: str) -> None:
    seen: dict[str, str] = {}
    for row in rows:
        value = row.text(column)
        if value in seen:
            row.bad(f"{column} {value} is already on {seen[value]}")
        seen.setdefault(value, row.place.split(" ", 1)[1])


def _about(folder: Path, problems: list[str]) -> tuple[str, bool, date | None]:
    path = folder / "league.json"
    if not path.is_file():
        problems.append("league.json is missing")
        return "", False, None
    try:
        about = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        problems.append(f"league.json: can't be read. {error}")
        return "", False, None
    if not isinstance(about, dict):
        problems.append("league.json: has to be one set of names and values in { }")
        return "", False, None
    name, made_up, as_of = about.get("name"), about.get("made_up"), None
    if about.get("format") != FORMAT:
        problems.append(f"league.json: format has to be {FORMAT}")
    if not isinstance(name, str) or not name:
        problems.append("league.json: name is empty")
    if not isinstance(made_up, bool):
        problems.append("league.json: made_up has to be true or false")
    try:
        as_of = date.fromisoformat(about.get("as_of"))
    except (TypeError, ValueError):
        problems.append("league.json: as_of has to be the day the data was checked, like 2026-12-26")
    return name, made_up, as_of


def _check_salaries(rows: list[tuple[_Row, Salary]], teams: Collection[str], now: str, problems: list[str]) -> None:
    """A gap or a double here would quietly change a team's total. Seasons before now are ignored."""
    rows = [(row, salary) for row, salary in rows if salary.season >= now]
    contracts: dict[tuple[str, str], str] = {}  # the team, for each player and season
    lines: dict[tuple, str] = {}
    for row, salary in rows:
        same = lines.setdefault(tuple(row.cells.items()), row.place)
        if same != row.place:
            row.bad(f"is the same as line {same.split()[-1]}")
        elif salary.status != "waived":
            if (salary.player, salary.season) in contracts:
                row.bad(f"player {salary.player} already has a contract for {salary.season}")
            contracts[salary.player, salary.season] = salary.team
    advice = "If the amount isn't known, add the row and leave cap_hit empty"
    for (player, season), team in contracts.items():
        if (player, now) not in contracts:
            problems.append(f"salaries.csv: player {player} has a later season but no row for {now}. {advice}")
        elif contracts[player, now] != team:
            was = contracts[player, now]
            problems.append(f"salaries.csv: player {player} is with {team} in {season} but {was} in {now}")
    waived = {(s.team, s.player, s.season == now) for _, s in rows if s.status == "waived"}
    for team, player, current in sorted(waived):
        if not current and (team, player, True) not in waived:
            problems.append(
                f"salaries.csv: {team} pays waived player {player} in a later season but has no row for {now}. {advice}"
            )
    paying = {s.team for _, s in rows if s.season == now and s.status != "two-way"}
    problems += [f"salaries.csv: {team} has no salaries for {now}" for team in teams if team not in paying]


def _hard_cap(row: _Row, teams: Collection[str], as_of: date | None) -> HardCap:
    team, season = row.known("team", teams, "teams.csv"), row.season()
    line = HARD_CAPS.get(row.one_of("hard_cap", HARD_CAPS))
    row.text("source")
    if row.cells["hard_cap"] == "none":
        if row.cells["rule_id"] or row.cells["cause"] or row.cells["date"]:
            row.bad("a team with no hard cap can't have a rule, cause or date")
        return HardCap(team, season, None, "", "", None)
    rule, day = row.cells["rule_id"], row.day("date")
    if rule not in LOCKS:
        row.bad(f"rule {rule} doesn't lock a team under an apron. The ones that do: {', '.join(LOCKS)}")
    elif line and line not in LOCKS[rule]:
        row.bad(
            f"rule {rule} locks a team under the {LOCKS[rule][0].replace('_', ' ')}, not the {row.cells['hard_cap']}"
        )
    if day and as_of and day > as_of:
        row.bad("date is after the data's own date in league.json")
    elif day and season not in (season_of(day), season_of(day.replace(year=day.year + 1, day=1))):
        row.bad(f"a move on {day} can't lock a team in {season}")
    return HardCap(team, season, line, rule, row.text("cause"), day)


def load(folder: Path) -> League:
    """Read and check the folder. Raises BadData with every problem found, never a half-read league."""
    if not folder.is_dir():
        raise BadData([f"there is no folder {folder}"])
    problems: list[str] = []
    name, made_up, as_of = _about(folder, problems)
    tables = {file: _rows(folder, file, problems) for file in COLUMNS}
    _unique(tables["teams.csv"], "team")
    _unique(tables["players.csv"], "player_id")
    teams = {r.cells["team"]: Team(r.cells["team"], r.text("city"), r.text("name")) for r in tables["teams.csv"]}
    players = {r.cells["player_id"]: Player(r.cells["player_id"], r.text("name")) for r in tables["players.csv"]}
    if problems and not (teams and players):
        raise BadData(problems)  # the other files point at these two, so checking them now would only add noise

    salaries = []
    for row in tables["salaries.csv"]:
        row.text("source")
        salary = Salary(
            team=row.known("team", teams, "teams.csv"),
            season=row.season(),
            player=row.known("player_id", players, "players.csv"),
            status=row.one_of("status", STATUSES),
            cap_hit=row.dollars("cap_hit"),
            unlikely_bonus=row.dollars("unlikely_bonus"),
            min_top_up=row.dollars("min_top_up"),
            option=row.shaped("option", OPTION),
            guaranteed=row.shaped("guaranteed", GUARANTEED),
        )
        salaries.append((row, salary))
    if as_of:
        _check_salaries(salaries, teams, season_of(as_of), problems)

    hard_caps = [_hard_cap(row, teams, as_of) for row in tables["hard_caps.csv"]]
    locked = {(h.team, h.season) for h in hard_caps if h.line}
    for row, cap in zip(tables["hard_caps.csv"], hard_caps, strict=True):
        if row.cells["hard_cap"] == "none" and (cap.team, cap.season) in locked:
            row.bad(f"says {cap.team} has no hard cap, but another line gives it one")
    if problems:
        raise BadData(problems)
    return League(name, made_up, as_of, teams, players, tuple(s for _, s in salaries), tuple(hard_caps))
