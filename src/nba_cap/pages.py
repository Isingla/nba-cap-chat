"""Read what each source printed. Every reader takes the page's text and gives back plain rows, or says that the page
isn't laid out the way it was. Nothing here goes online, and nothing is worked out or matched to a player.
"""

import html
import json
import math
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from .facts import season_from

NEW_YORK = ZoneInfo("America/New_York")

SALARY, DEAD_MONEY, TOTAL = "salary", "dead money", "total"
CLEARED, WAIVERS_END = "cleared waivers", "waivers end"
PAID_WITH = (
    *("minimum", "full mid-level", "taxpayer mid-level", "room mid-level", "bi-annual", "disabled player", "trade"),
    *("cap room", "bird rights"),
)
TERMS = {  # what a source can say about a deal in words, and how it has to be written
    "exception": "|".join(PAID_WITH),
    "option": "none|(player|team|mutual) option",
    CLEARED: r"\d{4}-\d{2}-\d{2}",  # he has cleared waivers. says is the day he was waived
    WAIVERS_END: r"\d{4}-\d{2}-\d{2}",  # says is the day they end
    "guaranteed": r"(yes|no|partly, \$[\d,]+)(, until \d{4}-\d{2}-\d{2})?",
}
USED = {  # BALLDONTLIE's names for what a team used, and ours. It has more, such as the second-round exception
    "Minimum": "minimum",
    "Non-Taxpayer MLE": "full mid-level",
    "Taxpayer MLE": "taxpayer mid-level",
    "room-mid-level-exception": "room mid-level",
    "Bi-Annual": "bi-annual",
    "cap-space": "cap room",
    **dict.fromkeys(["Bird Rights", "Early Bird Rights", "Non-Bird Rights"], "bird rights"),
}
TRADE_EXCEPTION, PICK = "trade exception", "pick"
LOCKS = ("first apron", "second apron", "none")  # what a team can be locked under, the tightest first
KINDS = {  # the log's names for a move, and ours
    "Waive": "waive",
    "AwardOnWaivers": "claim",
    "Signing": "signing",
    "Trade": "trade",
    "ContractConverted": "conversion",
}


def is_term(what: str, says: str) -> bool:
    """Is it written the way TERMS has it, with a day that exists?"""
    if not re.fullmatch(TERMS[what], says):
        return False
    try:
        return all(date.fromisoformat(day) for day in re.findall(r"\d{4}-\d{2}-\d{2}", says))
    except ValueError:
        return False


class Changed(Exception):
    """The page isn't what the reader expects, so nothing on it can be used."""


@dataclass(frozen=True)
class Log:
    lines: list[dict]
    size: int  # every move it lists, from any season


@dataclass(frozen=True)
class Sheet:
    rows: list[tuple[str, str, int]]  # his name as printed, SALARY or DEAD_MONEY, and the amount
    total: int  # players and dead money, without holds
    exceptions: list[tuple[str, str, int]]  # its name as printed, its last day and what is left
    locked: str  # one of LOCKS

    @property
    def size(self) -> int:
        return len(self.rows)


@dataclass(frozen=True)
class Contracts:
    rows: list[tuple[str, str, int]]  # the site's id for him, his name and the amount
    size: int  # with the players who have no amount


@dataclass(frozen=True)
class Schedule:
    days: list[str]  # on which the team plays
    size: int  # with the games that were put off


@dataclass(frozen=True)
class News:
    name: str  # who the page is about
    stories: list[dict]

    @property
    def size(self) -> int:
        return len(self.stories)


@dataclass(frozen=True)
class Roster:
    """Part of the list of everyone on a team. next is where the following part starts, or empty at the end."""

    rows: list[tuple[str, str, str]]  # the site's id for him, his name and our code for his team
    next: str


@dataclass(frozen=True)
class NewsPage:
    """A team's news page. size counts its videos and photos too, because some pages have only one or two stories."""

    stories: list[dict[str, str]]
    size: int


def _json(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        raise Changed("it isn't the data it used to be") from None


def _id(value: object) -> str:
    """The log writes ids as 9073.0."""
    number = isinstance(value, int | float) and not isinstance(value, bool)
    if not number or not math.isfinite(value) or value != int(value) or value < 0:
        raise Changed(f"an id is {value!r}")
    return str(int(value))


def log_lines(text: str, teams: dict[str, str], since: str) -> Log:
    """The moves from since on. teams gives our code for each of the league's team ids. A pick or cash is player 0."""
    try:
        rows = _json(text)["NBA_Player_Movement"]["rows"]
        lines = [_log_line(row, teams, since) for row in rows]
    except (KeyError, TypeError, OverflowError) as error:
        raise Changed(f"the log has no {error}") from None
    if not lines:
        raise Changed("the log has no moves")
    return Log([line for line in lines if line], len(lines))


def _log_line(row: dict, teams: dict[str, str], since: str) -> dict | None:
    """None for a move before since. Its other parts aren't read, but its day has to be there."""
    try:
        day = datetime.fromisoformat(row["TRANSACTION_DATE"]).date().isoformat()
    except ValueError:
        raise Changed(f"a day is {row['TRANSACTION_DATE']!r}") from None
    if day < since:
        return None
    kind, team, player = row["Transaction_Type"], _id(row["TEAM_ID"]), _id(row["PLAYER_ID"])
    if kind not in KINDS:
        raise Changed(f"a new kind of move, {kind!r}")
    if team not in teams:
        raise Changed(f"a new team, {team}")
    if player == "0" and kind != "Trade":
        raise Changed(f"{row['GroupSort']} has no player")
    words = {"id": row["GroupSort"], "text": row["TRANSACTION_DESCRIPTION"], "slug": row["PLAYER_SLUG"]}
    if not all(isinstance(value, str) for value in words.values()) or not words["id"] or not words["text"]:
        raise Changed("a move has no name or description")
    giver = {}
    if kind == "Trade":  # the team that sent him or the pick
        if (sent_by := _id(row["Additional_Sort"])) not in teams:
            raise Changed(f"a new team, {sent_by}")
        giver = {"from": teams[sent_by]}
    return {
        "id": words["id"],
        "day": day,
        "kind": KINDS[kind],
        "team": teams[team],
        "player_id": player,
        "text": words["text"],
        "slug": words["slug"],
    } | giver


class _Page(HTMLParser):
    """The title and every sgs-table, as rows of cells without the empty ones."""

    def __init__(self) -> None:
        super().__init__()
        self.title, self.tables, self.text = "", [], None
        self.inside = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self.inside = "sgs-table" in (dict(attrs).get("class") or "").split()
            self.tables += [[]] if self.inside else []
        elif tag == "tr" and self.inside:
            self.tables[-1].append([])
        elif tag == "title" or (tag in ("td", "th") and self.inside):
            self.text = []

    def handle_data(self, data: str) -> None:
        if self.text is not None:
            self.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self.inside = False
        if self.text is None or tag not in ("title", "td", "th"):
            return
        text = " ".join("".join(self.text).split())
        self.text = None
        if tag == "title":
            self.title = self.title or text
        elif text and self.tables[-1]:
            self.tables[-1][-1].append(text)


def _dollars(text: str) -> int:
    if text == "$ -":
        return 0
    if not re.fullmatch(r"\$ ?\d{1,3}(,\d{3})*", text):
        raise Changed(f"an amount is {text!r}")
    return int(re.sub(r"\D", "", text))


def cap_sheet(text: str, team: str, season: str) -> Sheet:
    """Capsheets' page for one team. The parts have to add up to its own totals, or a row was missed or misread."""
    page = _Page()
    page.feed(text)
    if not page.tables:
        raise Changed("it has no cap sheet")
    first = int(season[:4])
    if f"{first}/{first + 1}" not in page.title:
        raise Changed(f"it isn't for {season}")
    rows = [row for row in page.tables[0] if row]
    # The number of players after the name is typed by hand and is sometimes wrong, so only the totals are checked.
    if not rows or not re.fullmatch(rf"{re.escape(team)} \([\d/+ ]+\)", rows[0][0]) or rows[0][1:] != ["Salary"]:
        raise Changed(f"it doesn't start with the {team}")

    found, sums = [], {SALARY: 0, DEAD_MONEY: 0}
    part = SALARY
    for row in rows[1:]:
        if part == SALARY and re.fullmatch(r"\d+", row[0]):
            if len(row) == 1:  # an open roster spot
                continue
            row = row[1:]
        elif part == SALARY and row[0] != "Total Payroll":
            raise Changed(f"a row starts with {row[0]!r}")
        if len(row) != 2:
            raise Changed(f"the row for {row[0]} has {len(row)} parts")
        name, amount = row[0], _dollars(row[1])
        if name in ("Total Payroll", "Dead Money", "Total Salaries"):
            expected = {"Total Payroll": SALARY, "Dead Money": DEAD_MONEY, "Total Salaries": "total"}[name]
            if part != expected:
                raise Changed(f"{name} is in another place")
            if abs(amount - sums.get(part, sum(sums.values()))) > len(found):  # each row can round by a dollar
                raise Changed(f"the rows don't add up to {name}")
            if part == "total":
                break
            part = DEAD_MONEY if part == SALARY else "total"
        elif part == "total":
            raise Changed(f"{name} is where Total Salaries was")
        else:
            found.append((name, part, amount))
            sums[part] += amount
    else:
        raise Changed("it has no Total Salaries")
    if not sums[SALARY]:
        raise Changed("it has no players")
    return Sheet(found, amount, _exceptions(page.tables), _locked(rows))


AFTER_EXCEPTIONS = (
    ["Player", "Waivable Salary", "Protection"],
    ["Year", "First-Round Picks", "Trade-eligibility"],  # when the players come before the exceptions
)


def _exceptions(tables: list[list[list[str]]]) -> list[tuple[str, str, int]]:
    """The part of the page about exceptions. It can go on in the next table, and it ends where another list starts."""
    rows = [row for table in tables for row in table if row]
    try:
        first = rows.index(["Expiration", "Exceptions", "Value"]) + 1
        last = next(n for n, row in enumerate(rows) if n >= first and row in AFTER_EXCEPTIONS)
    except (ValueError, StopIteration):
        raise Changed("it has no list of exceptions") from None
    found = []
    for row in rows[first:last]:
        try:
            ends, name, amount = row
            day = datetime.strptime(ends, "%m/%d/%y").date().isoformat()
        except ValueError:
            raise Changed(f"an exception's row is {row}") from None
        found.append((name, day, _dollars(amount)))
    return found


def _locked(rows: list[list[str]]) -> str:
    names = [row[0].lower() for row in rows]
    lines = [line for line in LOCKS if line != "none"]
    if not all(line in names or f"{line} (hard capped)" in names for line in lines):
        raise Changed("it has no aprons")
    return next((line for line in lines if f"{line} (hard capped)" in names), "none")


def contracts(text: str, team: str, season: str) -> Contracts:
    """BALLDONTLIE's list of one team's contracts. A two-way player has no amount."""
    data = _json(text)
    try:
        if (data.get("meta") or {}).get("next_cursor"):
            raise Changed("it has a second page")
        rows = data["data"]
        for row in rows:
            if row["season"] != int(season[:4]) or row["team"]["abbreviation"] != team:
                raise Changed("it's for another team or season")
        found = [
            (_id(row["player_id"]), f"{row['player']['first_name']} {row['player']['last_name']}", row["cap_hit"])
            for row in rows
        ]
    except (KeyError, TypeError, AttributeError) as error:
        raise Changed(f"a contract has no {error}") from None
    if not found:
        raise Changed("it has no contracts")
    if odd := [amount for *_, amount in found if amount is not None and (type(amount) is not int or amount < 0)]:
        raise Changed(f"an amount is {odd[0]!r}")
    return Contracts([row for row in found if row[2] is not None], len(found))


def roster(text: str, teams: Collection[str]) -> Roster:
    """Part of BALLDONTLIE's list of the players on every team, two-way players too."""
    data = _json(text)
    try:
        rows = [
            (_id(row["id"]), f"{row['first_name']} {row['last_name']}", row["team"]["abbreviation"])
            for row in data["data"]
        ]
        after = data["meta"].get("next_cursor")
    except (KeyError, TypeError, AttributeError) as error:
        raise Changed(f"a player has no {error}") from None
    if not rows:
        raise Changed("it has no players")
    if odd := [team for *_, team in rows if team not in teams]:
        raise Changed(f"a new team, {odd[0]}")
    return Roster(rows, "" if after is None else _id(after))


def schedule(text: str, team: str, season: str) -> Schedule:
    """The days one team plays, from BALLDONTLIE's list of its games. A game that was put off has no day yet.

    A game's date is the day in the United States, and its time is universal. If they don't fit, one of them is old.
    """
    data = _json(text)
    try:
        if (data.get("meta") or {}).get("next_cursor"):
            raise Changed("it has a second page")
        found = []
        for game in data["data"]:
            teams = (game["home_team"]["abbreviation"], game["visitor_team"]["abbreviation"])
            if game["season"] != int(season[:4]) or team not in teams:
                raise Changed("it's for another team or season")
            if game["postponed"]:
                continue
            day = date.fromisoformat(game["date"]).isoformat()
            if game["datetime"]:
                starts = datetime.fromisoformat(game["datetime"]).astimezone(NEW_YORK).date().isoformat()
                if starts != day:
                    raise Changed(f"a game is on {day} and starts on {starts}")
            found.append(day)
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise Changed(f"a game isn't written the way it was: {error}") from None
    if not found:
        raise Changed("it has no games")
    return Schedule(sorted(found), len(data["data"]))


@dataclass(frozen=True)
class GameSaid:
    """One game on BALLDONTLIE's list. winner is empty until it's over."""

    id: str
    day: str
    home: str
    away: str
    winner: str
    stage: str  # of the NBA Cup
    put_off: bool


@dataclass(frozen=True)
class Games:
    games: list[GameSaid]
    next: str


def games(text: str, season: str, teams: Collection[str]) -> Games:
    """Part of BALLDONTLIE's list of the season's games. A game's date is the day in the United States."""
    data, found = _json(text), []
    try:
        for game in data["data"]:
            home, away = game["home_team"]["abbreviation"], game["visitor_team"]["abbreviation"]
            points, theirs = game["home_team_score"], game["visitor_team_score"]
            if game["season"] != int(season[:4]) or game["postseason"]:
                raise Changed("it has games from another season or the playoffs")
            if odd := {home, away} - set(teams):
                raise Changed(f"a new team, {sorted(odd)[0]}")
            over = game["status_state"] == "final" and not game["postponed"]
            if over and points == theirs:
                raise Changed(f"{away} at {home} is over at {theirs} to {points}")
            winner = "" if not over else home if points > theirs else away
            day, stage = date.fromisoformat(game["date"]).isoformat(), game["ist_stage"] or ""
            found.append(GameSaid(_id(game["id"]), day, home, away, winner, stage, bool(game["postponed"])))
        after = (data.get("meta") or {}).get("next_cursor")
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise Changed(f"a game isn't written the way it was: {error}") from None
    return Games(found, "" if after is None else _id(after))


def standings(text: str, season: str, teams: Collection[str]) -> dict[str, tuple[int, int]]:
    """Each team's wins and losses, as BALLDONTLIE has them now."""
    try:
        rows = [row for row in _json(text)["data"] if row["season"] == int(season[:4])]
        found = {row["team"]["abbreviation"]: (int(row["wins"]), int(row["losses"])) for row in rows}
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise Changed(f"a team isn't written the way it was: {error}") from None
    if found.keys() != set(teams):
        raise Changed(f"it has {len(found)} teams, and not our {len(teams)}")
    return found


def later_pay(text: str, team: str, season: str) -> list[tuple[str, int]]:
    """BALLDONTLIE's pay for one player with that team in the seasons after this one."""
    try:
        rows = [row for row in _json(text)["data"] if row["season"] > int(season[:4])]
        found = {row["season"]: row["cap_hit"] for row in rows if row["team"]["abbreviation"] == team}
    except (KeyError, TypeError, AttributeError) as error:
        raise Changed(f"a contract has no {error}") from None
    if odd := [amount for amount in found.values() if amount is not None and (type(amount) is not int or amount < 0)]:
        raise Changed(f"an amount is {odd[0]!r}")
    return [(season_from(year), found[year]) for year in sorted(found) if found[year] is not None]


def deal_terms(text: str, team: str, season: str, extension: bool) -> list[tuple[str, str, str]]:
    """What BALLDONTLIE says in words about the deal he just signed: the season, what it is about, and what it says.

    Its notes are typed by hand. One that isn't written the usual way is left out.
    """
    try:
        deals = [
            deal
            for deal in _json(text)["data"]
            if deal["team"]["abbreviation"] == team
            and ("extension" in deal["contract_type"].lower()) == extension
            and deal["contract_type"] not in ("two-way", "ten-day")
            and (deal["start_year"] > int(season[:4]) if extension else deal["start_year"] == int(season[:4]))
        ]
        if len(deals) != 1:  # he can have signed twice with them this season, and nothing says which one is new
            return []
        (deal,) = deals
        notes, used = deal["contract_notes"] or [], USED.get(deal["signed_using"])
        starts = season_from(deal["start_year"])
        found = [(season, "exception", used)] if used and not extension else []
        for note in notes:
            about = re.fullmatch(r"(?:(\d{4}-\d\d): )?(.+)", note)
            found += [(about[1] or starts, what, says) for what, says in _terms(about[2])] if about else []
    except (KeyError, TypeError, AttributeError) as error:
        raise Changed(f"a deal has no {error}") from None
    return found


def _terms(note: str) -> list[tuple[str, str]]:
    """The option and the guarantee in one note, such as "Club Option/non-guaranteed, fully guaranteed 1/10/28"."""
    found, note = [], note.lower()
    option = re.match(r"(player|club|team|mutual) option\b", note)
    if option and not re.search("exercised|declined", note):
        found.append(("option", f"{option[1].replace('club', 'team')} option"))
    part = re.match(r"(?:\w+ option/)?(?:(non-guaranteed)|(\$[\d,]+) guaranteed)\b", note)
    if part and note.count("$") == (0 if part[1] else 1):  # with more amounts it goes up in steps
        until = re.search(r"fully guaranteed (\d{1,2})/(\d{1,2})/(\d\d)\b", note)
        day = f", until 20{until[3]}-{int(until[1]):02d}-{int(until[2]):02d}" if until else ""
        says = ("no" if part[1] else f"partly, {part[2]}") + day
        found += [("guaranteed", says)] if is_term("guaranteed", says) else []
    return found


def _page_data(text: str) -> dict:
    """nba.com keeps what a page shows in one script."""
    found = re.search(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text)
    try:
        return _json(found[1])["props"]["pageProps"]
    except (KeyError, TypeError):
        raise Changed("it doesn't have the data it used to have") from None


def _posts(data: object) -> list[dict]:
    """Everything that was posted, wherever the page shows it."""
    if isinstance(data, list):
        return [one for part in data for one in _posts(part)]
    if not isinstance(data, dict):
        return []
    if data.get("type") in ("article", "video", "gallery") and "permalink" in data:
        return [data]
    return _posts(list(data.values()))


def team_news(text: str) -> NewsPage:
    """The stories on a team's news page on nba.com: title, link and when each came out and was last changed."""
    posts = {str(one["permalink"]): one for one in _posts(_page_data(text))}
    found = []
    for link, one in posts.items():
        if one["type"] != "article":
            continue
        try:
            story = {"title": " ".join(html.unescape(one["title"]).split()), "link": link}
            story |= {"published": one["date"], "changed": one.get("modified") or one["date"]}
            certain = datetime.fromisoformat(one["date"]).tzinfo is not None
        except (KeyError, TypeError, ValueError):
            raise Changed("a story has no title or day") from None
        if not certain or not link.startswith("https://www.nba.com/"):
            raise Changed("a story's day or link isn't written the way it was")
        found.append(story)
    if not found:
        raise Changed("it has no stories")
    return NewsPage(sorted(found, key=lambda one: one["published"], reverse=True), len(posts))


def announcement(text: str) -> list[str]:
    """The paragraphs of one story on nba.com."""
    try:
        parts = _page_data(text)["pageObject"]["contentStructured"]
        found = [" ".join(html.unescape(one["text"]).split()) for one in parts if one.get("text")]
    except (KeyError, TypeError, AttributeError):
        raise Changed("it has no text") from None
    if not any(found):
        raise Changed("it has no text")
    return [one for one in found if one]


@dataclass
class _Story:
    about: str = ""
    text: list[str] = field(default_factory=list)


class _News(HTMLParser):
    """The page's heading, and each article's facts and text."""

    BREAKS = ("p", "div", "li", "br", "hr", "blockquote", "h2", "h3", "h4", "tr")

    def __init__(self) -> None:
        super().__init__()
        self.name, self.stories = "", []
        self.part, self.depth, self.code = "", 0, False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.code = tag in ("script", "style")
        classes = (dict(attrs).get("class") or "").split()
        if self.part == "text":
            self.depth += tag == "div"
            if tag in self.BREAKS:
                self.stories[-1].text.append("\n")
        elif tag == "article":
            self.stories.append(_Story())
        elif tag == "h1" and "entry-title" in classes:
            self.part = "name"
        elif self.stories and tag == "script" and "lazy-schema-payload" in classes:
            self.part = "about"
        elif self.stories and tag == "div" and "entry-content" in classes:
            self.part, self.depth = "text", 1

    def handle_endtag(self, tag: str) -> None:
        self.code = False
        if self.part == "text":
            self.depth -= tag == "div"
            if tag in self.BREAKS:
                self.stories[-1].text.append("\n")
            self.part = "text" if self.depth else ""
        elif (self.part, tag) in (("name", "h1"), ("about", "script")):
            self.part = ""

    def handle_data(self, data: str) -> None:
        if self.part == "name":
            self.name += data
        elif self.part == "about":
            self.stories[-1].about += data
        elif self.part == "text" and not self.code:
            self.stories[-1].text.append(data)


def stories(text: str, host: str) -> News:
    """Hoops Rumors' page about one player, the newest story first."""
    page = _News()
    page.feed(text)
    if not page.name.strip() or not page.stories:
        raise Changed("it has no name or no stories")
    found = []
    for one in page.stories:
        about = _json(one.about)
        words = [" ".join(line.split()) for line in "".join(one.text).split("\n")]
        words = "\n".join(line for line in words if line)
        try:
            link, title, published = about["url"], about["headline"], about["datePublished"]
            certain = datetime.fromisoformat(published).tzinfo is not None
        except (KeyError, TypeError, ValueError):
            raise Changed("a story has no link, title or day") from None
        if not certain or not words or not isinstance(title, str) or not str(link).startswith(f"https://{host}/"):
            raise Changed("a story has no text, link, title or day")
        found.append({"link": link, "title": title, "published": published, "text": words})
    return News(" ".join(page.name.split()), found)
