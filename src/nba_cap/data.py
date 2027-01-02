"""Load a league from a folder of files. docs/DATA-FORMAT.md describes them."""

import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from . import assets, changes, league_bans, standings
from .facts import FIRST, LOCKS, LOCKS_NEXT_SEASON, draft_year, figures, season_after, season_of
from .judge import SOURCES
from .rows import Row, read_rows, unique

if TYPE_CHECKING:
    from .reported import Reported, ReportedSigning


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
    checking: str = ""  # where the amount comes from while it isn't confirmed. Empty once it is
    source: str = ""
    share_of_cap: tuple[float, ...] = ()  # percent of a cap that isn't out yet. Two while an award can still raise it
    just_changed: str = ""  # NEW_DEAL or TRADE_BONUS while nobody has confirmed what he is paid since then
    bonus_guess: int | None = None  # next season's unlikely bonuses go by this one's from before a new team judged them

    @property
    def can_be_claimed(self) -> bool:
        """Is it dead money that is $0 if another team claimed him, and we don't know yet that nobody did?"""
        return self.guaranteed.startswith(UNLESS_CLAIMED)

    @property
    def pay_cell(self) -> str:
        """cap_hit as the file has it."""
        if self.cap_hit is not None:
            return str(self.cap_hit)
        return " to ".join(f"{part:g}%" for part in self.share_of_cap)


@dataclass(frozen=True)
class HardCap:
    """One move that locked a team under an apron. line is None if the team is known to have no lock."""

    team: str
    season: str
    line: str | None
    rule: str
    cause: str
    day: date | None
    by_promise: bool = False  # cash that only goes if a pick stays. That it locks the team is our own reading


@dataclass(frozen=True)
class Waived:
    """The contract of a player on waivers, which a team that claims him takes over. contract has this season first.

    minimum_deal, likely_bonus and when a two-way deal ends are what trade_facts.csv had for him. facts is everything
    we knew about trading him, which only a made-up waiver keeps, and so is dead_money: the rows it left behind, which
    go if he is claimed.
    """

    contract: tuple[Salary, ...]
    minimum_deal: bool | None = None
    likely_bonus: int | None = None
    two_way_ends: str | None = None
    two_way_ends_by: str = ""
    facts: assets.TradeFacts | None = None
    dead_money: tuple[Salary, ...] | None = None


@dataclass(frozen=True)
class League:
    name: str
    made_up: bool
    as_of: date  # the day the rosters are from
    day: date  # the day being looked at. The same, unless a move is checked on a later one
    teams: dict[str, Team]
    players: dict[str, Player]
    salaries: tuple[Salary, ...]
    hard_caps: tuple[HardCap, ...]
    exceptions: tuple[assets.CapException, ...]
    holds: tuple[assets.Hold, ...]
    picks: tuple[assets.Pick, ...]
    linked_firsts: tuple[assets.LinkedFirsts, ...]
    tax_history: dict[tuple[str, str], bool]
    trade_facts: dict[str, assets.TradeFacts]
    bonuses: tuple[assets.Bonus, ...]
    team_results: dict[tuple[str, str], assets.TeamResult]
    free_agents: dict[str, assets.FreeAgent]
    on_waivers: dict[str, Waived]
    last_trades: tuple[assets.LastTrade, ...]
    let_go: tuple[assets.LetGo, ...]
    two_way_seasons: tuple[assets.TwoWaySeason, ...]
    postseason: dict[tuple[str, str], assets.Postseason]
    cash: tuple[assets.CashPaid, ...]
    bans: tuple[league_bans.LeagueBan, ...]
    draft_rights: dict[str, assets.DraftRights]
    rookie_extensions: dict[str, assets.RookieExtension] | None = None  # None if the data doesn't have them yet
    departures: tuple[assets.Departure, ...] | None = None  # None if the data doesn't have them yet
    required_offers: dict[str, assets.RequiredOffer] | None = None  # the same
    awards: tuple[assets.Award, ...] | None = None  # the same, and so is how those players changed teams
    team_changes: dict[str, bool | None] | None = None
    not_yet: dict[str, changes.Change] = field(default_factory=dict)  # what the data lacks, so it isn't known
    results: standings.Results = standings.Results()  # this season's games, for who comes first on a claim (S16)
    reported: tuple["Reported", ...] = ()  # trades in the news that aren't official yet
    reported_signings: tuple["ReportedSigning", ...] = ()  # and signings
    # Only set while a move is being worked out (certainty.py): unconfirmed facts taken as right, and our own calls.
    # Only ask if something is in them, or add to them: remember.py puts its own kind here, which does nothing else
    trusted: frozenset[tuple[str, ...]] = frozenset()
    holds_on: date | None = (
        None  # the day first-round picks' holds are read on, while `day` is moved for something else
    )
    leaning: frozenset[str] = frozenset()
    # Only set between made-up moves: teams one of them leaves with too many players, until they waive someone (T15)
    owes_waivers: frozenset[str] = frozenset()
    # And each (player, season) of a made-up deal we count as guaranteed only because nobody said how much of it is
    taken_as_guaranteed: frozenset[tuple[str, str]] = frozenset()

    @cached_property
    def season(self) -> str:
        return season_of(self.day)

    def contract(self, player: str) -> Salary | None:
        """His pay this season from the team he plays for now. A team that waived him doesn't count."""
        for salary in self.salaries:
            if salary.player == player and salary.season == self.season and salary.status != "waived":
                return salary
        return None

    def contract_rows(self, player: str) -> tuple[Salary, ...]:
        """His seasons from this one on, for the team he plays for now."""
        rows = (s for s in self.salaries if s.player == player and s.season >= self.season and s.status != "waived")
        return tuple(sorted(rows, key=lambda s: s.season))


class BadData(Exception):
    """The folder can't be used. problems says why, one line each."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


FORMAT = 21  # the last number. Every change since then has a name (changes.py)
# In guaranteed, for what a team owes someone it waived, until he has cleared waivers. A claim makes it $0 (rule S16).
UNLESS_CLAIMED = "yes unless he was claimed"  # and nothing else about the amount is in doubt
UNSURE_UNLESS_CLAIMED = f"{UNLESS_CLAIMED}. The amount isn't sure either"
NEW_DEAL, TRADE_BONUS = "new deal", "trade bonus"  # why pay that isn't confirmed could still be far off
STATUSES = {"active", "waived", "two-way"}
SHARE = re.compile(r"(\d+(?:\.\d+)?)%(?: to (\d+(?:\.\d+)?)%)?")
OPTION = re.compile(r"((player|team|mutual) option.*)?")
GUARANTEED = re.compile(r"((yes|no|partly|not reported|at least \$\d[\d,]*)\b.*)?")
COLUMNS = {  # in format 21. A new file or column goes in format-changes/, not here
    "teams.csv": ["team", "city", "name"],
    "players.csv": ["player_id", "name"],
    "salaries.csv": [
        *["team", "season", "player_id", "status", "cap_hit", "unlikely_bonus", "min_top_up"],
        *["option", "guaranteed", "checking", "just_changed", "source"],
    ],
    "hard_caps.csv": ["team", "season", "hard_cap", "rule_id", "cause", "date", "source"],
    standings.FILE: standings.COLUMNS,
    **assets.COLUMNS,
}


def layout(names: Iterable[str]) -> changes.Layout:
    """What data with these files has to look like. Raises BadData if this code can't read it."""
    problems: list[str] = []
    found = changes.layout(COLUMNS, names, problems)
    if problems:
        raise BadData(problems)
    return found


def _marks_needed(file: str, there: Collection[str], has: changes.Layout) -> str:
    names = {name for (where, column), name in has.later_columns.items() if where == file and column in there}
    return f"If it does have it, {' and '.join(changes.mark(name) for name in sorted(names))} has to say so"


class Tables(dict[str, list[Row]]):
    """Each file's rows. One that the data doesn't have yet isn't there, and never looks like a file without rows.

    So code that reads it without asking stops, instead of taking "not known" for "none".
    """

    def __missing__(self, file: str) -> list[Row]:
        raise LookupError(
            f"This data doesn't have {file} yet. Read it with tables.get(), keep None without it, and have every "
            'answer that needs it say it isn\'t known (docs/DATA-FORMAT.md, "Changing the format")'
        )


def _tables(folder: Path, has: changes.Layout, problems: list[str]) -> Tables:
    """A file or column that comes with a change this data doesn't have yet can't be there."""
    tables = Tables()
    for file, columns in has.columns.items():
        before, late = len(problems), has.not_known.get(file, {})
        tables[file] = read_rows(folder, file, columns, problems, late)
        if len(problems) > before and not tables[file] and (folder / file).is_file():
            with (folder / file).open(encoding="utf-8-sig", errors="replace") as lines:
                there = {cell.strip() for cell in lines.readline().split(",")}
            if why := has.why_not(file, there):
                problems[-1] += f". {why}. {_marks_needed(file, there, has)}"
    for file, name in has.later_files.items():
        if (folder / file).is_file():
            problems.append(f"{file} comes with the change {name}, and {changes.mark(name)} isn't there")
    return tables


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


def _salary(row: Row, teams: Collection[str], players: Collection[str], statuses: Collection[str]) -> Salary:
    row.text("source")
    share = SHARE.fullmatch(row.cells["cap_hit"])
    salary = Salary(
        team=row.known("team", teams, "teams.csv"),
        season=row.season(),
        player=row.known("player_id", players, "players.csv"),
        status=row.one_of("status", statuses),
        cap_hit=None if share else row.dollars("cap_hit"),
        unlikely_bonus=row.dollars("unlikely_bonus"),
        min_top_up=row.dollars("min_top_up"),
        option=row.shaped("option", OPTION),
        guaranteed=row.shaped("guaranteed", GUARANTEED),
        checking=row.one_of("checking", ("", *SOURCES)),
        source=row.cells["source"],
        share_of_cap=tuple(float(part) for part in share.groups() if part) if share else (),
        just_changed=row.one_of("just_changed", ("", NEW_DEAL, TRADE_BONUS)),
    )
    # A maximum deal is 25%, 30% or 35% of the cap (rule S9, CBA Article II 7(a))
    if share and (salary.status != "active" or not 0 < salary.share_of_cap[0] <= salary.share_of_cap[-1] <= 35):
        row.bad("a share of the cap is for a player on the team, and goes up to 35%. The lower one comes first")
    if share and salary.checking:
        row.bad("checking is for an amount in dollars, and cap_hit is a share of the cap")
    if salary.checking and not row.cells["cap_hit"]:
        row.bad("checking says where cap_hit comes from, and cap_hit is empty")
    if salary.just_changed and not salary.checking:
        row.bad("just_changed is only for pay that isn't confirmed, and checking is empty")
    if salary.can_be_claimed and (salary.status != "waived" or not salary.checking):
        row.bad(f"guaranteed says '{UNLESS_CLAIMED}', which is only for dead money that isn't confirmed")
    return salary


def _on_waivers(
    rows: list[Row],
    teams: Collection[str],
    players: Collection[str],
    free_agents: dict[str, assets.FreeAgent],
    now: str,
) -> dict[str, Waived]:
    """Each player's contract as it was when he was waived. Rows from before this season are ignored."""
    unique(rows, "player_id", "season")
    found: dict[str, list[tuple[Row, Salary]]] = {}
    for row in rows:
        salary = _salary(row, teams, players, STATUSES - {"waived"})
        if salary.season >= now:
            found.setdefault(salary.player, []).append((row, salary))
    contracts = {}
    for player, his in found.items():
        his.sort(key=lambda one: one[1].season)
        row, first = his[0]
        if first.season != now:
            row.bad(f"player {player} has a later season but no row for {now}")
        if len({salary.team for _, salary in his}) > 1:
            row.bad(f"player {player} is on two teams")
        if player not in free_agents or not free_agents[player].waived:
            row.bad(f"player {player} has to be in free_agents.csv too, with the day he was waived")
        minimum = assets.YES_NO.get(row.one_of("minimum_deal", (*assets.YES_NO, "")))
        ends = assets.two_way_ends(row, now, first.status)
        contracts[player] = Waived(tuple(salary for _, salary in his), minimum, row.dollars("likely_bonus"), *ends)
    return contracts


def _check_salaries(rows: list[tuple[Row, Salary]], teams: Collection[str], now: str, problems: list[str]) -> None:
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


def _hard_cap(row: Row, teams: Collection[str], as_of: date | None) -> HardCap:
    team, season = row.known("team", teams, "teams.csv"), row.season()
    line = assets.LOCKED_UNDER.get(row.one_of("hard_cap", assets.LOCKED_UNDER))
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


def _check_next_locks(rows: list[Row], caps: list[HardCap]) -> None:
    """Rule L1: from the day after the regular season, a move that locks a team does so next season too."""
    for row, cap in zip(rows, caps, strict=True):
        if not cap.day or cap.rule not in LOCKS_NEXT_SEASON or cap.season != season_of(cap.day):
            continue
        amounts, later = figures(cap.season), season_after(cap.season)
        if not amounts or cap.day.isoformat() <= amounts["regular_season_ends"]:
            continue
        if not any((c.team, c.season) == (cap.team, later) and c.line in (cap.line, FIRST) for c in caps):
            row.bad(f"a move after the regular season locks {cap.team} in {later} too. Add a row for it (rule L1)")


def why_far_off(s: Salary) -> str:
    """What goes in just_changed with new pay for him. Where he had none yet, it's the first report of his deal."""
    return s.just_changed or (NEW_DEAL if s.cap_hit is None and s.status == "active" else "")


def load(folder: Path) -> League:
    """Read and check the folder. Raises BadData with every problem found, never a half-read league."""
    if not folder.is_dir():
        raise BadData([f"there is no folder {folder}"])
    has = layout(path.name for path in folder.iterdir() if path.is_file())
    problems: list[str] = []
    name, made_up, as_of = _about(folder, problems)
    tables = _tables(folder, has, problems)
    unique(tables["teams.csv"], "team")
    unique(tables["players.csv"], "player_id")
    teams = {r.cells["team"]: Team(r.cells["team"], r.text("city"), r.text("name")) for r in tables["teams.csv"]}
    players = {r.cells["player_id"]: Player(r.cells["player_id"], r.text("name")) for r in tables["players.csv"]}
    if problems and not (teams and players):
        raise BadData(problems)  # the other files point at these two, so checking them now would only add noise

    salaries = [(row, _salary(row, teams, players, STATUSES)) for row in tables["salaries.csv"]]
    if as_of:
        _check_salaries(salaries, teams, season_of(as_of), problems)

    hard_caps = [_hard_cap(row, teams, as_of) for row in tables["hard_caps.csv"]]
    locked = {(h.team, h.season) for h in hard_caps if h.line}
    for row, cap in zip(tables["hard_caps.csv"], hard_caps, strict=True):
        if row.cells["hard_cap"] == "none" and (cap.team, cap.season) in locked:
            row.bad(f"says {cap.team} has no hard cap, but another line gives it one")

    _check_next_locks(tables["hard_caps.csv"], hard_caps)

    now = season_of(as_of) if as_of else ""
    for row, salary in salaries:
        if salary.share_of_cap and salary.season <= now:
            row.bad("a share of the cap is only for a season whose cap isn't out yet. Write the dollars")
    signed = {(s.player, s.season) for _, s in salaries if s.status != "waived"}
    exceptions = assets.exceptions(tables["exceptions.csv"], teams, players)
    exceptions = assets.on_january_10(tables["january_10.csv"], exceptions)
    holds = assets.holds(tables["holds.csv"], teams, players, signed)
    picks = assets.picks(tables["picks.csv"], teams, draft_year(now) if now else 0, problems)
    linked = assets.linked_firsts(tables["linked_firsts.csv"], picks)
    tax_history = assets.tax_history(tables["tax_history.csv"], teams)
    deals = {s.player: s.status for _, s in salaries if s.season == now and s.status != "waived"}
    trade_facts = assets.trade_facts(tables["trade_facts.csv"], teams, players, now, deals)
    counted = {(s.player, False): s.unlikely_bonus for _, s in salaries if s.season == now and s.status == "active"}
    counted |= {(player, True): facts.likely_bonus for player, facts in trade_facts.items()}
    bonuses = assets.bonuses(tables["bonuses.csv"], players, now, counted)
    team_results = assets.team_results(tables["team_results.csv"], teams)
    results = standings.read(tables.get(standings.FILE, []), teams)  # without rows, the results aren't known
    playing = {player for player, season in signed if season == now}
    free_agents = assets.free_agents(tables["free_agents.csv"], teams, players, playing)
    on_waivers = _on_waivers(tables["on_waivers.csv"], teams, players, free_agents, now)
    last_trades = assets.last_trades(tables["last_trades.csv"], teams, players)
    let_go = assets.let_go(tables["let_go.csv"], teams, players)
    two_way_seasons = assets.two_way_seasons(tables["two_way_seasons.csv"], teams, now)
    two_way = {(s.team, s.player, s.season): s.status == "two-way" for _, s in salaries}
    postseason = assets.postseason(tables["postseason.csv"], teams, as_of, two_way)
    paid = assets.cash(tables["cash.csv"], teams, as_of, problems)
    free = {(cap.team, cap.season) for cap in hard_caps if not cap.line}
    for giver in sorted({one.giver for one in paid if one.day and (one.giver, season_of(one.day)) in free}):
        problems.append(f"hard_caps.csv says {giver} has no hard cap, but it sent cash, which brings one (rule M4)")
    now_held = [hold for hold in holds if hold.season == now]
    rights = assets.draft_rights(tables["draft_rights.csv"], teams, players, playing, now_held, as_of)
    departures = assets.departures(tables.get("departures.csv"), teams, players)
    extensions = assets.rookie_extensions(tables.get("rookie_extensions.csv"), players, trade_facts, now)
    offers = assets.required_offers(tables.get("required_offers.csv"), teams, players)
    given = assets.awards(tables.get("awards.csv"))
    team_changes = assets.team_changes(tables.get("team_changes.csv"), players)
    bans = league_bans.read(teams, {id_: player.name for id_, player in players.items()}, problems)
    if problems:
        raise BadData(problems)
    league = League(
        *[name, made_up, as_of, as_of, teams, players, tuple(s for _, s in salaries), tuple(hard_caps)],
        exceptions=exceptions,
        holds=holds,
        picks=picks,
        linked_firsts=linked,
        tax_history=tax_history,
        trade_facts=trade_facts,
        bonuses=bonuses,
        team_results=team_results,
        free_agents=free_agents,
        on_waivers=on_waivers,
        last_trades=last_trades,
        let_go=let_go,
        two_way_seasons=two_way_seasons,
        postseason=postseason,
        cash=paid,
        bans=bans,
        draft_rights=rights,
        results=results,
        rookie_extensions=extensions,
        departures=departures,
        required_offers=offers,
        awards=given,
        team_changes=team_changes,
        not_yet={change.name: change for change in has.not_yet},
    )
    from . import reported  # it reads trades as a person types them, and that needs a league

    league = replace(league, reported=reported.read(folder, league, problems))
    league = replace(league, reported_signings=reported.read_signings(folder, league, problems))
    if problems:
        raise BadData(problems)
    return league
