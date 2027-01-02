"""The daily job from start to finish: read the sources, save what each one said, and run the day on a practice copy.

It only writes in the folder it is given: the practice copy, or the real data once a run saves there.
docs/DATA-FORMAT.md, "The practice copy", says what is in it.
"""

import json
import re
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple
from urllib.parse import quote

from . import announced as announcements
from . import daily, daily_again, message, pages, records, results, rosters, team_news, waivers_end
from .cleared import may_be_someone_else, says_he_cleared
from .data import BadData, League
from .facts import last_day, season_start
from .judge import BALLDONTLIE, CAPSHEETS
from .links import FILE as LINKS
from .links import Links
from .names import exact, is_named, other_endings, slug, without_ending
from .pages import CLEARED, NEW_YORK, WAIVERS_END
from .standings import FILE as GAMES
from .ten_days import is_ten_day, length
from .web import BALLDONTLIE_HOST, CAPSHEETS_HOST, LOG_HOST, NEWS_HOST, TEAMS_HOST, Moved, NotFound, NotRead

LOG_FILE = f"https://{LOG_HOST}/js/data/playermovement/NBA_Player_Movement.json"
PLAYER_PAGE = f"https://{NEWS_HOST}/players/"
LOG_PAGE = "https://www.nba.com/players/transactions"  # the same moves, for a person to open
SHORT = re.compile(r"(Two-Way|10-Day) Contract\.?$")  # these have nothing more to look up
TOLD, UNDONE = "told.json", "undone.json"
SCHEDULE_DAYS = 30  # how long after a 10-day deal is signed we read the schedule, in case a game was moved late
STORY_DAYS = 30  # how long before a move a story can be and still be about it
# A source this much smaller than last time wasn't read properly. The log only grows. A team can lose a few players.
SMALLEST = {"log": 0.999, "page": 0.5, "rosters": 0.9, "schedule": 0.97, "news": 0.5}
ROSTERS = f"https://{BALLDONTLIE_HOST}/v1/players/active?per_page=100"
MOST_PARTS = 20  # of the list of every player. It has six


class Ids(NamedTuple):
    """What two sources call a team, and where its news is on nba.com. There is no single address for that."""

    league: str
    balldontlie: str
    news: str = ""


# The league's are in its log, next to each team's name. BALLDONTLIE's are at https://api.balldontlie.io/v1/teams.
_IDS = json.loads(Path(__file__).with_name("team_ids.json").read_text(encoding="utf-8"))
TEAMS = {code: Ids(**ids) for code, ids in _IDS.items()}


def today(now: datetime) -> str:
    """The day it is for the league, which is in New York."""
    return now.astimezone(NEW_YORK).date().isoformat()


@dataclass
class Day:
    """What was read. evidence is what the job uses, and raw is each page as it came, by file name."""

    evidence: dict
    raw: dict[str, str] = field(default_factory=dict)
    games: str | None = None  # the new games.csv, if it changed


class _Reader:
    def __init__(self, read: Callable[[str], str], sizes: dict[str, int], season: str) -> None:
        self.read, self.sizes, self.before, self.season = read, dict(sizes), sizes, season
        self.raw: dict[str, str] = {}
        self.not_read: list[str] = []

    def page(
        self,
        what: str,
        url: str,
        name: str,
        parse: Callable[[str], object],
        kind: str = "page",
        *,
        keep: bool = True,
        or_raise: bool = False,
    ) -> object | None:
        """The parsed page, or None after saying why not. The text is saved either way, unless it isn't ours to keep.

        or_raise leaves it to the caller to say that there is no page at that address, or that it moved.
        """
        try:
            text = self.read(url)
            if keep:
                self.raw[name] = text
            found = parse(text)
            if (size := getattr(found, "size", None)) is not None:
                self.fits(name if kind == "log" else f"{self.season} {name}", size, kind)  # a new season's starts small
            return found
        except (NotRead, pages.Changed) as error:
            if or_raise and isinstance(error, (NotFound, Moved)):
                raise
            self.not_read.append(f"{what} wasn't used: {error}{'' if keep else f'. {url}'}")
            return None

    def fits(self, key: str, size: int, kind: str) -> None:
        if size < SMALLEST[kind] * self.before.get(key, 0):
            raise pages.Changed(f"it has {size} rows and had {self.before[key]} last time")
        self.sizes[key] = size


def collect(
    day: str,
    league: League,
    is_new: Callable[[str, str], bool],
    links: Links,
    read: Callable[[str], str],
    *,
    sizes: dict[str, int],
    experience: dict[str, int],
    teams: dict[str, tuple[str, str]] = TEAMS,
    again: Collection[str] = (),
    announced: Sequence[dict[str, str]] = (),
    different: set[str] | None = None,
    read_before: dict[str, dict] | None = None,
    missing_before: Collection[str] = (),
    games: str | None = None,
    counted: Mapping[str, str] = MappingProxyType({}),
    begins: str = "",
) -> Day:
    """Read the log, the teams' news, and then only the pages about the teams and players in moves that are new, or in
    again: the league's names for moves with something that is still being checked.

    announced is the moves the log missed. different is what the last comparison of every roster found. None means that
    another one isn't due. read_before has the teams' stories from the last run, by their links, and missing_before has
    the announced moves that weren't in the log on an earlier day. games is the text of games.csv.
    Without it no results are read. counted is the day each recorded waiver counts from,
    and begins the day our data starts.
    """
    reader = _Reader(read, sizes, league.season)
    evidence = {"log": None, "stories": [], "pages": [], "experience": {}, "again": []}
    since = season_start(league.season).isoformat()
    codes = {ids.league: code for code, ids in teams.items()}
    log = reader.page(
        "The NBA's log", LOG_FILE, "nba-log.json", lambda text: pages.log_lines(text, codes, since), kind="log"
    )
    if log:
        reader.raw["nba-log.json"] = _this_season(reader.raw["nba-log.json"], since)
        evidence["log"] = {"link": LOG_PAGE, "lines": log.lines}
        evidence["announced"] = announcements.not_in_log(announced, log.lines)
        every = [*log.lines, *evidence["announced"]]
        new = [line for line in every if is_new(line["id"], line["day"]) or line["id"] in again]
        missed: set[str] = set()  # moves with a salary page that wasn't read
        for line in every:
            links.names.setdefault(line["player_id"], line["slug"])  # someone who isn't in our data yet
            links.teams.setdefault(line["player_id"], set()).update({line["team"], line.get("from", line["team"])})
        if any(ids.news for ids in teams.values()):
            evidence["team_news"] = _team_news(
                reader, league, links, teams, day, [*log.lines, *announced], read_before or {}, missing_before
            )
        told = evidence.get("team_news", {}).get("stories", [])
        for line in (line for line in log.lines if line["kind"] == "waive"):
            if "" < counted.get(line["id"], "") < line["day"]:
                line["waived"] = counted[line["id"]]
                continue
            earlier, clear = team_news.waived_on(line, log.lines, announced, told)
            # With another move of his on the log's day, such as the trade that brought him, the order isn't clear.
            others = [one for one in log.lines if one["player_id"] == line["player_id"] and one["id"] != line["id"]]
            clear = clear and earlier >= begins and not any(one["day"] == line["day"] for one in others)
            if earlier:
                line["waived" if clear else "announced"] = earlier
        theirs: dict[str, str] = {}  # BALLDONTLIE's id for each player on these teams
        for team in dict.fromkeys(team for line in new for team in _teams(line)):
            before = len(reader.not_read)
            evidence["pages"] += _team_pages(reader, league, team, links, teams[team].balldontlie, theirs)
            if len(reader.not_read) > before:
                missed |= {line["id"] for line in new if team in _teams(line)}
        for line in new:
            if line["kind"] in ("signing", "conversion") and not SHORT.search(line["text"]):
                before = len(reader.not_read)
                evidence["pages"] += _deal_pages(reader, league, line, theirs.get(line["player_id"]))
                if len(reader.not_read) > before:
                    missed.add(line["id"])
        # A page that is down can't make what we have worse.
        evidence["again"] = [
            one for one in dict.fromkeys(line["id"] for line in new) if one in again and one not in missed
        ]
        movers = {line["player_id"]: line for line in reversed(new) if line["player_id"] != "0"}
        for line in movers.values():
            stories, called = _stories(reader, league, links, line, links.names[line["player_id"]])
            waived = [one for one in new if one["kind"] == "waive" and one["player_id"] == line["player_id"]]
            others = [name for id_, name in links.names.items() if id_ != line["player_id"]]
            in_a_link = slug(called) if links.page(team_news.RUMORS, line["player_id"]) else _in_full(line, called)
            for story in stories:
                story["claims"] = [
                    {"player_id": one["player_id"], "team": one["team"], "season": league.season}
                    | {"what": CLEARED, "says": one.get("waived", one["day"])}
                    for one in waived
                    if says_he_cleared(story, called, one.get("waived", one["day"]), others)
                    and not may_be_someone_else(story, in_a_link, _called(league, one["team"]))
                ]
                story["claims"] += [
                    {"player_id": one["player_id"], "team": one["team"], "season": league.season}
                    | {"what": WAIVERS_END, "says": ends}
                    for one in waived
                    if (ends := waivers_end.in_story(story, called, one.get("waived", one["day"]), others))
                    and not may_be_someone_else(story, in_a_link, _called(league, one["team"]))
                ]
            evidence["stories"] += stories
        evidence["schedules"] = _schedules(reader, league, every, new, day, teams)
        # The end of a 10-day deal isn't in the log, so nobody has moved on the day the job needs his years again.
        short = [line["player_id"] for line in every if is_ten_day(line["text"])]
        evidence["experience"] = {who: experience[who] for who in dict.fromkeys([*movers, *short]) if who in experience}
        if different is not None and (found := _every_roster(reader, league, links, teams)):
            evidence["rosters"] = found | _compare(
                reader, league, links, found, _moves(every, evidence["schedules"]), day, different
            )
    new_games = None
    if log and games is not None:
        new_games, said = results.read(reader, league.season, day, teams.keys(), games)
        if said:
            evidence["results"] = said
    evidence |= {"unmatched": links.unmatched, "not_read": reader.not_read, "sizes": reader.sizes}
    return Day(evidence, reader.raw, new_games)


def _schedules(
    reader: _Reader, league: League, every: list[dict], new: list[dict], day: str, teams: dict[str, tuple[str, str]]
) -> list[dict]:
    """The days on which each team with a 10-day deal plays. One lasts until the team has played three games."""
    since = (date.fromisoformat(day) - timedelta(days=SCHEDULE_DAYS)).isoformat()
    deals = [line for line in every if is_ten_day(line["text"]) and (line["day"] >= since or line in new)]
    first, found = int(league.season[:4]), []
    for team in dict.fromkeys(line["team"] for line in deals):
        url = f"https://{BALLDONTLIE_HOST}/v1/games?seasons[]={first}&team_ids[]={teams[team].balldontlie}&per_page=100"
        what, file = f"{BALLDONTLIE}'s schedule of the {league.teams[team].full_name}", f"balldontlie-games-{team}.json"
        read = partial(pages.schedule, team=team, season=league.season)
        if games := reader.page(what, url, file, read, kind="schedule"):
            found.append({"source": BALLDONTLIE, "link": url, "team": team, "games": games.days})
    return found


def _moves(lines: list[dict], schedules: list[dict]) -> list[tuple[str, str]]:
    """Each move's player and day, and the end of each 10-day deal."""
    games = {one["team"]: tuple(one["games"]) for one in schedules}
    deals = [line for line in lines if is_ten_day(line["text"])]
    over = [(line["player_id"], length(line["day"], games.get(line["team"])).over) for line in deals]
    return [*((line["player_id"], line["day"]) for line in lines), *over]


def _teams(line: dict) -> tuple[str, str]:
    return line["team"], line.get("from", line["team"])


def _this_season(text: str, since: str) -> str:
    """The log goes back to 2015. Keep this season's moves exactly as they came."""
    rows = json.loads(text)["NBA_Player_Movement"]["rows"]
    kept = [json.dumps(row, ensure_ascii=False) for row in rows if row["TRANSACTION_DATE"] >= since]
    return "[\n" + ",\n".join(kept) + "\n]\n"


def _every_roster(reader: _Reader, league: League, links: Links, teams: dict[str, tuple[str, str]]) -> dict | None:
    """Where BALLDONTLIE has every player. None if any part of its list can't be used."""
    what, rows, after = f"{BALLDONTLIE}'s list of every player", [], ""
    for number in range(1, MOST_PARTS + 1):
        url = ROSTERS + (f"&cursor={after}" if after else "")
        part = reader.page(what, url, f"balldontlie-players-{number}.json", lambda text: pages.roster(text, teams))
        if not part:
            return None
        rows += part.rows
        if not (after := part.next):
            break
    try:
        if after:
            raise pages.Changed(f"it goes on after {MOST_PARTS} parts")
        if missing := sorted(teams.keys() - {team for *_, team in rows}):
            raise pages.Changed(f"it has nobody on {', '.join(missing)}")
        reader.fits(f"{league.season} balldontlie-players", len(rows), "rosters")
    except pages.Changed as error:
        reader.not_read.append(f"{what} wasn't used: {error}")
        return None
    found = [
        {"player_id": links.anyone(BALLDONTLIE, theirs, name), "name": name, "team": team}
        for theirs, name, team in rows
    ]
    return {"source": BALLDONTLIE, "link": ROSTERS, "rows": found}


def _compare(
    reader: _Reader,
    league: League,
    links: Links,
    found: dict,
    moves: list[tuple[str, str]],
    day: str,
    before: set[str],
) -> dict:
    """What is different now and was last time, and the newest story about each player who has been so twice."""
    moved = rosters.just_moved(moves, day)
    now = rosters.different(league, found["source"], found["rows"], moved)
    stories = {}
    for player in sorted(before & now.keys() & league.players.keys()):
        name = league.players[player].name
        about, _ = _stories(reader, league, links, {"player_id": player, "slug": slug(name), "day": day}, name)
        if about:
            stories[player] = {part: about[0][part] for part in ("title", "link")}
    return {"before": sorted(before), "different": sorted(now), "stories": stories}


def _team_news(
    reader: _Reader,
    league: League,
    links: Links,
    teams: dict[str, Ids],
    day: str,
    lines: list[dict],
    before: dict[str, dict],
    missing: Collection[str],
) -> dict:
    """What the teams say about their own moves, and Hoops Rumors' stories that say a team has announced one. Whole
    pages aren't kept: only each story's title, link and days, and the sentences that are used."""
    listed, stories, elsewhere = {}, [], []
    for code, ids in teams.items():
        if not ids.news:
            continue
        team, url = league.teams[code], f"https://{TEAMS_HOST}/{ids.news}"
        names = team_news.called(team.city, team.name)
        what = f"The {team.name}' news page"
        name = f"{TEAMS_HOST}-{code}"
        page = reader.page(what, url, name, pages.team_news, "news", keep=False)
        if not page:
            continue
        listed[code] = page.stories
        for story in page.stories:
            if not team_news.is_recent(story["published"], day) or not team_news.TITLE.search(story["title"]):
                continue
            kept = before.get(story["link"])
            if kept and kept["changed"] == story["changed"]:
                said = kept["said"]
            else:
                about = f'The {team.name}\' story "{story["title"]}"'
                text = reader.page(about, story["link"], "", pages.announcement, keep=False)
                if text is None:
                    continue
                said = team_news.said(story["title"], text, names, story["published"])
            moves = team_news.moves(said, links.names, links.teams, names, code, story["published"])
            stories.append(story | {"team": code, "said": said, "moves": [vars(one) for one in moves]})
    url = f"https://{NEWS_HOST}/transactions"
    read = partial(pages.stories, host=NEWS_HOST)
    if found := reader.page(f"{team_news.RUMORS}' page of moves", url, "hoopsrumors-transactions.html", read):
        every = {code: team.name for code, team in league.teams.items()}
        for story in found.stories:
            if team_news.is_recent(story["published"], day):
                moves = team_news.made_official(story, every, links.names)
                about = {part: story[part] for part in ("title", "link", "published")}
                elsewhere.append(about | {"moves": [vars(one) for one in moves]})
    reader.raw["team-news.json"] = _json(listed)
    news = {"stories": stories, "elsewhere": elsewhere, "before": sorted(missing)}
    return news | {"missing": sorted(team_news.missing(news, lines))}


def _team_pages(
    reader: _Reader, league: League, team: str, links: Links, number: str, ids: dict[str, str]
) -> list[dict]:
    """Both sites' lists for one team. BALLDONTLIE's id for each player goes into ids."""
    full, season = league.teams[team].full_name, league.season
    first, found = int(season[:4]), []
    place = full.lower().replace(" ", "-")
    url = f"https://{CAPSHEETS_HOST}/{place}-cap-sheet-{first}-{first + 1}-season/"
    sheet = reader.page(
        f"{CAPSHEETS}' page for the {full}",
        url,
        f"capsheets-{team}.html",
        lambda text: pages.cap_sheet(text, full, season),
    )
    about = {"team": team, "season": season}
    if sheet:
        rows = [
            {"player_id": player} | about | {"what": what, "amount": amount}
            for name, what, amount in sheet.rows
            if (player := links.player(CAPSHEETS, name, name, team))
        ]
        rows += [
            {"player_id": player} | about | {"what": pages.TRADE_EXCEPTION, "amount": amount}
            for name, ends, amount in sheet.exceptions
            if (player := _traded(links, name, ends, team, season))
        ]
        page = {"source": CAPSHEETS, "link": url, "team": team, "total": sheet.total, "locked": sheet.locked}
        found.append(page | {"rows": rows})
    url = f"https://{BALLDONTLIE_HOST}/v1/contracts/teams?team_id={number}&season={first}&per_page=100"
    listed = reader.page(
        f"{BALLDONTLIE}'s list for the {full}",
        url,
        f"balldontlie-{team}.json",
        lambda text: pages.contracts(text, team, season),
    )
    if listed:
        rows = []
        for theirs, name, amount in listed.rows:
            if player := links.player(BALLDONTLIE, theirs, name, team):
                rows.append({"player_id": player} | about | {"what": pages.SALARY, "amount": amount})
                ids[player] = theirs
        found.append({"source": BALLDONTLIE, "link": url, "rows": rows})
    return found


def _deal_pages(reader: _Reader, league: League, line: dict, theirs: str | None) -> list[dict]:
    """What BALLDONTLIE has on a new deal besides this season's pay. It's the only source that lists all of it.

    theirs is its id for him. Without one it doesn't list him on that team yet.
    """
    if not theirs:
        return []
    player, team, season = line["player_id"], line["team"], league.season
    site, about = f"https://{BALLDONTLIE_HOST}/v1/contracts/players", {"player_id": player, "team": team}
    pay, terms = f"{site}?player_id={theirs}&per_page=100", f"{site}/aggregate?player_id={theirs}"
    extends = line["text"].endswith("Extension.")
    what, file, found = f"{BALLDONTLIE}'s {{}} of player {theirs}", f"balldontlie-{{}}-{player}.json", []
    listed = reader.page(what.format("pay"), pay, file.format("pay"), lambda text: pages.later_pay(text, team, season))
    if listed:
        rows = [about | {"season": later, "what": pages.SALARY, "amount": amount} for later, amount in listed]
        found.append({"source": BALLDONTLIE, "link": pay, "rows": rows})
    said = reader.page(
        what.format("deals"),
        terms,
        file.format("deal"),
        lambda text: pages.deal_terms(text, team, season, extends),
    )
    if said:
        rows = [about | {"season": when, "what": what, "says": says} for when, what, says in said]
        found.append({"source": BALLDONTLIE, "link": terms, "rows": rows})
    return found


def _traded(links: Links, label: str, ends: str, team: str, season: str) -> str | None:
    """Whose trade made this exception, from a label like "TPE (Basil Birdsong)". None if it isn't a trade exception."""
    if not (name := re.fullmatch(r"TPE \((.+)\)", label)):
        return None
    if ends > last_day(season).isoformat():  # it lasts a year, so he was traded this season and the log has him there
        return links.player(CAPSHEETS, name[1], name[1], team)
    fits = [id_ for ids in exact(name[1], links.names) for id_ in ids]
    return fits[0] if len(fits) == 1 else None  # he may have left the league since, which is nobody's mistake


def _stories(reader: _Reader, league: League, links: Links, line: dict, name: str) -> tuple[list[dict], str]:
    """The stories about him since a month before his move, and his name in them. claims is empty: nobody reads the
    amounts out of them.

    Hoops Rumors leaves Jr., III and the like out of many addresses, so a page that isn't there is tried without it.
    That one can be his father's, or someone else's with the same name.
    """
    what, player, full = f"{team_news.RUMORS}' page for {name}", line["player_id"], _in_full(line, name)
    if address := links.page(team_news.RUMORS, player):
        return _stories_by_hand(reader, what, line, name, address)
    news = _player_page(reader, what, player, full)
    if not news:
        return [], name
    if not any(exact(news.name, {player: name})):
        reader.not_read.append(f"{what} wasn't used: it's about {news.name}. {_add_by_hand(player)}")
        return [], name
    recent = _recent(news, line["day"])
    if full != without_ending(full) and not exact(news.name, {player: full})[0]:
        shared = [id_ for id_ in exact(news.name, links.names)[0] if id_ != player]
        teams = [] if shared else [one for team in links.teams.get(player, ()) for one in _called(league, team)]
        his = [story for story in recent or news.stories if _is_his(story["text"], full, teams)]
        if not his:
            reader.not_read.append(f"{what} wasn't used: no story on it shows that {news.name} is him")
            return [], name
        recent = [story for story in recent if story in his]
    return [story | {"claims": []} for story in recent], name


_PRINTED = {"jr": "Jr.", "sr": "Sr."}


def _stories_by_hand(reader: _Reader, what: str, line: dict, name: str, address: str) -> tuple[list[dict], str]:
    """The same from the page a person gave. No other address is tried for it. His name is then the site's, with the
    Jr. or III that the log or our data has, because a relative can have that name too."""
    news = _read_page(reader, what, line["player_id"], address, or_raise=False)
    if not news:
        return [], name
    ending = next(
        (has for full in (_in_full(line, name), slug(name)) if (has := full[len(without_ending(full)) :])), ""
    )
    short = without_ending(address)
    if slug(news.name) not in (short, short + ending if ending else address):
        reader.not_read.append(f"{what} wasn't used: {LINKS} says it's {address}, and that is about {news.name}")
        return [], name
    missing = _PRINTED.get(ending[1:], ending[1:].upper()) if slug(news.name) == short else ""
    called = f"{news.name} {missing}".rstrip()
    return [story | {"claims": []} for story in _recent(news, line["day"])], called


def _recent(news: pages.News, day: str) -> list[dict]:
    since = (date.fromisoformat(day) - timedelta(days=STORY_DAYS)).isoformat()
    return [story for story in news.stories if story["published"][:10] >= since]


def _in_full(line: dict, name: str) -> str:
    """His name as a link writes it, with his Jr. or III if the log or our data has it."""
    address = line["slug"].replace(",", "")  # the log has "dominique-daniels,-jr"
    return slug(name) if without_ending(slug(name)) == address else address


def _called(league: League, team: str) -> tuple[str, ...]:
    """The Sixers are the 76ers too. Without the city, because two teams can share one."""
    return team_news.called("", league.teams[team].name)


def _player_page(reader: _Reader, what: str, player: str, address: str) -> pages.News | None:
    short = without_ending(address)

    try:
        return _read_page(reader, what, player, address)
    except (NotFound, Moved) as error:
        to_short = isinstance(error, NotFound) or error.to.rstrip("/") == PLAYER_PAGE + quote(short, safe="")
        why = error
    if address != short and to_short:
        try:
            return _read_page(reader, what, player, short)
        except (NotFound, Moved) as error:
            why = error
    reader.not_read.append(f"{what} wasn't used: {why}. {_add_by_hand(player)}")
    return None


def _read_page(reader: _Reader, what: str, player: str, address: str, *, or_raise: bool = True) -> pages.News | None:
    url, file = PLAYER_PAGE + quote(address, safe=""), f"hoopsrumors-{player}.html"
    return reader.page(what, url, file, lambda text: pages.stories(text, NEWS_HOST), or_raise=or_raise)


def _add_by_hand(player: str) -> str:
    """What to do when the site calls him by another name than the log does."""
    return f"If he has another page there, add the end of its address to {LINKS} by hand, for player {player}"


def _is_his(text: str, full: str, teams: list[str]) -> bool:
    """Whether a story on a page without his ending is about him: it writes the ending, or it writes no ending at all
    and names a team he is or was on. For some players, such as Jimmy Butler III, Hoops Rumors never writes it."""
    if is_named(full, text):
        return True
    short = without_ending(full)
    someone_else = any(is_named(other, text) for other in other_endings(full))
    return is_named(short, text) and not someone_else and any(re.search(rf"\b{re.escape(t)}\b", text) for t in teams)


# The practice copy


def update(
    practice: Path,
    now: datetime,
    start: dict[str, str],
    real: dict[str, str],
    links: str,
    experience: dict[str, int],
    read: Callable[[str], str],
    teams: dict[str, tuple[str, str]] = TEAMS,
    announced: str | None = None,
    rights_trades: Sequence[dict[str, str]] = (),
    ends: str | None = None,
) -> dict:
    """Save today's evidence, run the job on it and give back the report, with what to tell the owner in news.

    start is the starting point's files, and real is every record in the real data. Those only fill a practice copy that
    is new. links is the real player_links.csv, and the links made by hand there count in every run. announced is the
    real announced.csv, and ends the real waivers_end.csv.
    rights_trades are the trades of draft rights that a person wrote down.
    """
    day, start = today(now), _with_games(start, practice)
    known = records.read(practice / "moves") if (practice / "moves").is_dir() else dict(real)
    try:
        files = records.build(start, known)
        league, undone = records.league_of(files), _kept(practice / UNDONE)
        kept = practice / LINKS
        linked = Links(kept.read_text(encoding="utf-8") if kept.is_file() else links, *_who(league))
        linked.settle(links)
        told = _kept(practice / TOLD)
        missed = announcements.lines(announced, league.teams, day) if announced else []
        looked_up = waivers_end.by_hand(ends, league.teams) if ends else []
    except BadData as error:  # the data was broken before today, so there is nothing to read for
        report = {"day": day} | {part: [] for part in daily.PARTS} | {"failed": error.problems}
        return report | {"news": [[message.WRONG, error.problems]]}

    is_new, last = daily.new_since(start, known, day, undone), _last_comparison(practice)
    corrected = waivers_end.corrected(known, looked_up, files["free_agents.csv"] + files.get("let_go.csv", ""))
    found = collect(
        day,
        league,
        is_new,
        linked,
        read,
        sizes=_last_sizes(practice),
        experience=experience,
        teams=teams,
        again={id_ for one in daily_again.still_open(files, known, corrected) for id_ in one.log},
        announced=missed,
        different=(last.different if last else set()) if rosters.is_due(day, last) else None,
        read_before=_last_stories(practice, day),
        missing_before=_missing_before(practice, day),
        games=start[GAMES],
        counted=waivers_end.days(known),
        begins=json.loads(start["league.json"])["as_of"],
    )
    if found.games:
        start = start | {GAMES: found.games}
    if looked_up:
        found.evidence["waivers_end"] = looked_up
    if rights_trades:
        found.evidence["rights_trades"] = list(rights_trades)
    folder = practice / "saved-days" / day / now.astimezone(NEW_YORK).strftime("%H%M%S")
    folder.mkdir(parents=True)  # a run never writes over another one
    for name, text in found.raw.items():
        _write(folder / name, text)
    _write(folder / "evidence.json", _json({"read_at": now.isoformat(timespec="seconds")} | found.evidence))

    result = daily.run(day, found.evidence, start, known, undone)
    teams_read = {league.teams[page["team"]].name for page in found.evidence["pages"] if "total" in page}
    say, told = message.news(result.report, told, teams_read)
    _write(folder / "report.json", _json(result.report))
    # A new copy's records appear all at once. With half of them there, the next run would do the others again.
    moves = practice / "moves"
    filling = moves if moves.is_dir() else practice / ".moves"
    if filling != moves:
        shutil.rmtree(filling, ignore_errors=True)  # left by a run that was cut short
        filling.mkdir()
    for name, text in result.records.items():
        _write(filling / f"{name}.json", text)
    filling.rename(moves)
    for name, text in (result.files or {}).items():
        _write(practice / name, text)
    linked.keep_only(start["players.csv"] + (result.files or files)["players.csv"])
    _write(practice / LINKS, linked.text())
    _write(practice / TOLD, _json(told))
    return result.report | {"news": say}


def undo(practice: Path, day: str, today: str, start: dict[str, str]) -> list[str]:
    """Take out everything that is recorded for one day, and keep the job from doing it again. The days around it stay.
    Gives back what was taken out. Raises BadData, and changes nothing, if a later day rests on it."""
    known = records.read(practice / "moves")
    if day not in known:
        raise BadData([f"there is no record for {day}"])
    moves = json.loads(known.pop(day))["moves"]
    files = records.build(_with_games(start, practice), known)
    undone = _kept(practice / UNDONE) | {id_: today for move in moves for id_ in daily.names_of(move)}
    (practice / "moves" / f"{day}.json").unlink()
    for name, text in files.items():
        _write(practice / name, text)
    _write(practice / UNDONE, _json(undone))
    linked = Links((practice / LINKS).read_text(encoding="utf-8"), {}, {})
    linked.keep_only(start["players.csv"] + files["players.csv"])
    _write(practice / LINKS, linked.text())
    return [move["what"] for move in moves]


def _with_games(start: dict[str, str], practice: Path) -> dict[str, str]:
    """games.csv doesn't come from the records. The copy's own is the newest, and it's never built again."""
    kept = practice / GAMES
    return start | {GAMES: kept.read_text(encoding="utf-8")} if kept.is_file() else start


def _kept(path: Path) -> dict:
    """A file the job keeps for itself. It isn't there until it's needed."""
    if not path.is_file():
        return {}
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise BadData([f"{path.name} can't be read. {error}"]) from None
    if not isinstance(kept, dict):
        raise BadData([f"{path.name} has to be names and values in {{ }}"])
    return kept


def _json(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def _write(path: Path, text: str) -> None:
    """All of it or nothing, because a file that is cut short would stop every later run."""
    unfinished = path.with_name(f".{path.name}")
    unfinished.write_text(text, encoding="utf-8", newline="")  # keep each line ending the way it came
    unfinished.replace(path)


def _who(league: League) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Every player's name, and the teams that pay each one from this season on."""
    teams: dict[str, set[str]] = {}
    for salary in league.salaries:
        if salary.season >= league.season:
            teams.setdefault(salary.player, set()).add(salary.team)
    return {player.id: player.name for player in league.players.values()}, teams


def _last_sizes(practice: Path) -> dict[str, int]:
    """How much each source had the last time it was read properly."""
    for path in sorted(practice.glob("saved-days/*/*/evidence.json"), reverse=True):
        try:
            return json.loads(path.read_text(encoding="utf-8"))["sizes"]
        except (ValueError, KeyError):  # a run that was cut short
            continue
    return {}


def _last_comparison(practice: Path) -> rosters.Comparison | None:
    for path in sorted(practice.glob("saved-days/*/*/evidence.json"), reverse=True):
        try:
            found = json.loads(path.read_text(encoding="utf-8")).get("rosters")
        except ValueError:  # a run that was cut short
            continue
        if found:
            return rosters.Comparison(path.parts[-3], set(found["different"]), set(found["before"]))
    return None


def _news_from(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("team_news") or {}
    except ValueError:  # a run that was cut short
        return {}


def _recent_news(practice: Path, day: str) -> list[tuple[str, dict]]:
    """What the teams' pages said on each run a story can still be from, the oldest first."""
    since = (date.fromisoformat(day) - timedelta(days=team_news.LOOK_BACK)).isoformat()
    paths = sorted(practice.glob("saved-days/*/*/evidence.json"))
    return [(path.parts[-3], _news_from(path)) for path in paths if since <= path.parts[-3] <= day]


def _last_stories(practice: Path, day: str) -> dict[str, dict]:
    """The teams' stories that were read before, as they were the last time, so no page is asked for every day."""
    return {story["link"]: story for _, news in _recent_news(practice, day) for story in news.get("stories", [])}


def _missing_before(practice: Path, day: str) -> set[str]:
    """The announced moves that the log didn't have on an earlier day."""
    return {one for on, news in _recent_news(practice, day) if on < day for one in news.get("missing", [])}
