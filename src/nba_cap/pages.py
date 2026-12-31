"""Read what each source printed. Every reader takes the page's text and gives back plain rows, or says that the page
isn't laid out the way it was. Nothing here goes online, and nothing is worked out or matched to a player.
"""

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser

SALARY, DEAD_MONEY = "salary", "dead money"
TRADE_EXCEPTION, PICK = "trade exception", "pick"
LOCKS = ("first apron", "second apron", "none")  # what a team can be locked under, the tightest first
KINDS = {  # the log's names for a move, and ours
    "Waive": "waive",
    "AwardOnWaivers": "claim",
    "Signing": "signing",
    "Trade": "trade",
    "ContractConverted": "conversion",
}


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
class News:
    name: str  # who the page is about
    stories: list[dict]

    @property
    def size(self) -> int:
        return len(self.stories)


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
