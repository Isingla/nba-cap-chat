"""The day a player's waivers end: two days after he was waived, or three if that was after 5 PM ET (rule S17).

The NBA's log has no hours. So the day is only known if something shows it: a person looked it up, his own team
announced it before 5 PM that day, a story says how long he is on waivers, or he signed with a team on the second day.
An announcement after 5 PM shows nothing, because he can have been waived hours before it. Hoops Rumors' own hours don't
count: a story about a plan can keep its hour when its title changes.
"""

import csv
import io
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .data import BadData
from .day import Evidence, Line
from .facts import DAYS_ON_WAIVERS, HOUR_NOT_KNOWN, LATE_DAYS
from .judge import site
from .names import is_named, names_someone_else_with
from .pages import NEW_YORK, WAIVERS_END
from .team_news import day_of, sentences

FILE = "waivers_end.csv"
COLUMNS = ("team", "player_id", "waived", "ends", "link")
CUTOFF = time(17)  # requests go out to the other teams at 5 PM ET
FRESH = 7  # days after he was waived. "On Friday" in a later story could be about another time
KNOWN = re.compile(
    r"His waivers end on (\d{4}-\d\d-\d\d), by (\S+?)\.?(?:\s|$)"
)  # the note that keeps it for later runs
NOT_KNOWN = ". If it was after 5 PM ET, his waivers end on "
ONE_SOURCE = ". One source"
DISPUTED = "The sources don't agree on when he was waived"

_DAYS = {"two": 2, "2": 2, "three": 3, "3": 3}
_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_NUMBER = r"(?<![\w-])(?<!\bof )(?<!\bof the )(?<!\bamong )(two|three|2|3)"
_LASTS = re.compile(
    rf"{_NUMBER}(?: (?:more|full))?(?: days)?(?:,? (?:that )?(?:he|it)\b[^.;,]{{0,40}})? (?:on|to clear) waivers\b"
    rf"|\bon waivers for {_NUMBER}(?: more| full)?(?: days)?\b(?! (?:weeks|months|hours|teams))",
    re.I,
)
_ON_DAY = re.compile(
    rf"\b(?:clear(?:s|ed)? waivers|(?:goes|went|going|go) unclaimed)(?: (?:on|by))? ({'|'.join(_WEEK)})\b", re.I
)
# He isn't waived yet, or it's about another time or only a maybe. "Assuming he goes unclaimed" is fine.
_PLAN = re.compile(
    r"\b(?:if|once|when|assuming|after|until|unless)\b[^,;]{0,40}\b(?:waived|cut|released|placed)\b"
    r"|\b(?:last|previous|earlier|next) (?:season|year|summer|month|week|time)\b|\b(?:not|never|or)\b"
    r"|\bin (?:January|February|March|April|May|June|July|August|September|October|November|December)\b",
    re.I,
)


@dataclass(frozen=True)
class Ends:
    """first is the day his waivers end. If that isn't known it's the first day they can end, and last is the other."""

    first: str
    last: str
    links: tuple[str, ...] = ()  # where the day comes from
    disputed: bool = False  # two sources give another day
    one_site: bool = False  # only one site's stories give it, not the league, his team or a person

    @property
    def known(self) -> bool:
        return self.first == self.last

    @property
    def confirmed(self) -> bool:
        return self.known and not self.one_site

    def days(self, waived: str) -> tuple[int, int]:
        began = date.fromisoformat(waived)
        return tuple((date.fromisoformat(one) - began).days for one in (self.first, self.last))

    @property
    def note(self) -> str:
        """What his row in free_agents.csv says about it. A later run reads the day back from it."""
        if self.known:
            return f"His waivers end on {self.first}, by {self.links[0]}" + (ONE_SOURCE if self.one_site else "")
        why = DISPUTED if self.disputed else "We don't know when he was waived"
        return f"{why}{NOT_KNOWN}{self.last}"


def _after(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def both(waived: str) -> tuple[str, str]:
    """The two days on which his waivers can end."""
    return _after(waived, DAYS_ON_WAIVERS), _after(waived, LATE_DAYS)


def by_hand(text: str, teams: Collection[str]) -> list[dict[str, str]]:
    """What people looked up, from waivers_end.csv. Raises BadData."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise BadData([f"{FILE}: the columns are {', '.join(COLUMNS)}"])
    found, problems = [], []
    for number, row in enumerate(reader, 2):
        try:
            if None in row or not all(row.values()) or not row["player_id"].isdigit():
                raise ValueError(f"fill in {', '.join(COLUMNS)}. player_id is the NBA's number for him")
            if row["team"] not in teams:
                raise ValueError(f"team {row['team']} isn't in teams.csv")
            if date.fromisoformat(row["waived"]).isoformat() != row["waived"]:
                raise ValueError("write days like 2026-12-26")
            if row["ends"] not in both(row["waived"]):
                raise ValueError(f"ends has to be {' or '.join(both(row['waived']))} (rule S17)")
            if not site(row["link"]):
                raise ValueError("link has to be one link that shows it")
            found.append(row)
        except ValueError as why:
            problems.append(f"{FILE} line {number}: {why}")
    about = [(row["team"], row["player_id"], row["waived"]) for row in found]
    problems += [f"{FILE}: {' '.join(one)} is there twice" for one in dict.fromkeys(about) if about.count(one) > 1]
    if problems:
        raise BadData(problems)
    return found


def in_story(story: dict, name: str, waived: str, others: Sequence[str]) -> str | None:
    """The day his waivers end, if a story says outright how long he is on them or on which day he clears them.

    story has title, published and text, and others is every other player we know of. Two days is what anyone would
    write before the hour is known, so it only counts in a story from a later day. Three days nobody writes by habit.
    """
    told = day_of(story["published"])
    if not waived <= told <= _after(waived, FRESH):
        return None
    surname = re.sub(r",? (?:Jr\.?|Sr\.?|II|III|IV|V)$", "", name).rpartition(" ")[2]
    if names_someone_else_with(surname, name, others, f"{story['title']}\n{story['text']}"):
        return None
    found = set()
    for one in (one for part in story["text"].split("\n") for one in sentences(part)):
        if not is_named(surname, one) or _PLAN.search(one) or any(is_named(other, one) for other in others):
            continue
        for hit in _LASTS.finditer(one):  # "two more days" counts from the day of the story
            day = _after(told if " more" in hit[0].lower() else waived, _DAYS[(hit[1] or hit[2]).lower()])
            found.add(day if day in both(waived) else "")
        for hit in _ON_DAY.finditer(one):
            days = [day for day in both(waived) if _WEEK[date.fromisoformat(day).weekday()] == hit[1].lower()]
            found.add(days[0] if days else "")
    if len(found) != 1 or not (day := found.pop()):
        return None
    return None if day == both(waived)[0] and told == waived else day


def _announced_in_time(line: Line, seen: Evidence) -> list[str]:
    """His team's own announcements from that day before 5 PM ET. They show nothing if the log has a later day."""
    if line.logged:
        return []
    return [
        story["link"]
        for story in seen.news.get("stories", [])
        if story["team"] == line.team
        and day_of(story["published"]) == line.day
        and datetime.fromisoformat(story["published"]).astimezone(NEW_YORK).time() < CUTOFF
        and any(
            (one["kind"], one["player"]) == ("waive", line.player) and one.get("day", "") in ("", line.day)
            for one in story["moves"]
        )
    ]


def of(line: Line, seen: Evidence, today: str) -> Ends:
    """When the waivers of this line of the log end. What a person looked up decides. If the others don't agree, it
    isn't known."""
    two, three = both(line.day)
    for row in seen.waivers_end:
        if (row["team"], row["player_id"], row["waived"]) == (line.team, line.player, line.day):
            return Ends(row["ends"], row["ends"], (row["link"],))
    found: dict[str, list[str]] = {}
    for one in seen.terms:
        if (one.player, one.team, one.what) == (line.player, line.team, WAIVERS_END) and one.says in (two, three):
            found.setdefault(one.says, []).append(one.claim.link)
    if links := _announced_in_time(line, seen):
        found.setdefault(two, []).extend(links)
    if any((one.player, one.kind, one.day) == (line.player, "signing", two) for one in seen.lines) and two <= today:
        found.setdefault(two, []).append(seen.log_link)
    today_says = {link for links in found.values() for link in links}
    sure = False
    for day, link, confirmed in seen.recorded_ends.get(line.id, ()):
        if link not in today_says or link in found.get(day, []):  # a story can have been corrected since
            found.setdefault(day, []).append(link)
            sure |= confirmed
    if len(found) == 1:
        ((day, links),) = found.items()
        sites = {site(link) for link in links}
        one_site = not sure and len(sites) == 1 and not sites & {site(seen.log_link), "nba.com"}
        return Ends(day, day, tuple(dict.fromkeys(links)), one_site=one_site)
    return Ends(two, three, disputed=len(found) > 1)


def corrected(moves: Mapping[str, str], rows: Collection[Mapping[str, str]], now: str) -> dict[str, str]:
    """The recorded waivers for which a person has looked up another day since: each one's name in the log, and the day.
    now is today's free_agents.csv and let_go.csv. Once neither has the old day any more, nothing rests on it."""
    ends = {(row["team"], row["player_id"], row["waived"]): row["ends"] for row in rows}
    found = {}
    for text in moves.values() if ends else ():
        for move in json.loads(text)["moves"]:
            teams = {
                fact["add"]["team"] for fact in move["facts"] if fact["file"] == "departures.csv" and "add" in fact
            }
            for fact in (one for one in move["facts"] if one["file"] == "free_agents.csv" and "add" in one):
                row = fact["add"]
                unknown = fact["state"] == "being checked" and NOT_KNOWN in fact.get("note", "")
                day = next((ends.get((team, row["player_id"], row["waived"])) for team in teams), None)
                old = f"{row['free_from']},"
                still = any(old in line and row["player_id"] in line.split(",")[:2] for line in now.splitlines())
                if day and (unknown or day != row["free_from"]) and still:
                    found |= dict.fromkeys(move.get("log", []), day)
    return found


def days(records: Mapping[str, str]) -> dict[str, str]:
    """The day each recorded waiver counts from, by its name in the log."""
    found = {}
    for text in records.values():
        for move in json.loads(text)["moves"]:
            for row in (fact.get("add", {}) for fact in move["facts"] if fact["file"] == "free_agents.csv"):
                if row.get("waived", "none") != "none":
                    found |= dict.fromkeys(move.get("log", []), row["waived"])
    return found


def recorded(records: Mapping[str, str]) -> dict[str, tuple[tuple[str, str, bool], ...]]:
    """The day each recorded waiver already has, by its name in the log, with the link and if it was confirmed. A story
    or an announcement can be gone by the next run. If its sources didn't agree, both days, so that it stays open until
    a person settles it."""
    found = {}
    for text in records.values():
        for move in json.loads(text)["moves"]:
            if days := _kept(move):
                found |= dict.fromkeys(move.get("log", []), days)
    return found


def _kept(move: dict) -> tuple[tuple[str, str, bool], ...]:
    for fact in move["facts"]:
        row, note = fact.get("add", {}), fact.get("note", "")
        if fact["file"] != "free_agents.csv" or row.get("waived", "none") == "none" or not row.get("free_from"):
            continue
        if known := KNOWN.search(note):
            return ((known[1], known[2], ONE_SOURCE not in note),)
        two, three = both(row["waived"])
        if note.startswith(DISPUTED):
            return (two, "", False), (three, "", False)
        if row["free_from"] == three:  # a person wrote the record. Nobody counts a third day by habit
            return ((three, fact["sources"][0], fact["state"] == "confirmed"),)
    return ()


def goes_by(cleared: str, known: bool) -> str:
    """What `cleared` in free_agents.csv says, with or without that nobody knows the hour."""
    return cleared.removesuffix(HOUR_NOT_KNOWN) + ("" if known else HOUR_NOT_KNOWN)
