"""How the trial stands, worked out each time from what was saved on every day. Nothing here goes online or writes.

A "run" is one morning: the file in trial/DAY/, the separate check's folder and the job's saved day. What looks like a
mistake holds up the trial until a person has looked at it (looked.csv).
"""

import csv
import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from functools import cached_property
from pathlib import Path

from ..separate_check.gather import NEWS, RUMORS_MOVES, SENTENCE, said_of
from ..separate_check.plain import after, apart, plain, rows
from ..separate_check.table import ASKED, BY_A_PERSON, ONLY_CHECK
from ..team_news import day_of

FOLDER, SETTINGS, LOOKED = "trial", "trial.json", "looked.csv"
LOOKED_COLUMNS = ("attempt", "code", "verdict", "why", "link", "day", "about")
RIGHT, MISTAKE = "right", "mistake"  # what a person can call something
DONE, LEFT = "done", "left to a person"  # what the job did with an official move
POSSIBLE, LOOK = "possible mistake", "look"  # what there is to look at
DAYS, MOVES = 14, 10  # what it takes to pass
LATE = 2  # days after a move. A run that late is the second one that could have it
NEAR = 4  # days between a move and a story about it
MOST_UNREAD = 3  # teams' news pages that the check can miss on a day that counts
IN_A_ROW = 5  # runs without the same team's news page before a person looks at it
PAGES, WORDING, RUMORS = "not on the pages", "wording", "only Hoops Rumors"
UNKNOWN = "not known"  # some of the pages that could have it couldn't be read
SIGNED = {"signing", "conversion", "extension"}
OUTSIDE = "https://www.hoopsrumors.com/"
ENDINGS = {"jr", "sr", "ii", "iii", "iv"}
NEWS_PAGE = re.compile(rf"^{re.escape(NEWS).replace(re.escape('{}'), '(.+)')}: ")
# The check knows nothing of the first three, and uses the last one as the job does. So a person looks at each new row.
BY_HAND = "waivers_end.csv"  # the one that a person fills in. It isn't in the practice copy
ADDED = ("departures.csv", "let_go.csv", "required_offers.csv", BY_HAND)


@dataclass(frozen=True)
class Item:
    """Something a person has to look at. about is what makes it the same thing on another day."""

    what: str  # POSSIBLE or LOOK
    about: str
    words: str
    day: str
    now: bool = False  # does the newest comparison still say so?

    @property
    def code(self) -> str:
        return hashlib.sha256(self.about.encode()).hexdigest()[:8]


@dataclass(frozen=True)
class Run:
    data: Path
    info: dict

    def _read(self, folder: str, name: str) -> dict:
        path = self.data / folder / name
        return json.loads(path.read_text(encoding="utf-8")) if folder and path.is_file() else {}

    @property
    def day(self) -> str:
        return self.info["day"]

    @cached_property
    def answers(self) -> dict:
        return self._read(self.info["check"], "answers.json")

    @cached_property
    def sources(self) -> dict:
        return self._read(self.info["check"], "sources.json")

    @cached_property
    def compared(self) -> dict:
        return self._read(self.info["check"], "compared.json")

    @cached_property
    def finder(self) -> dict:
        """What the announcement finder read and understood."""
        return self._read(self.info["job"], "evidence.json").get("team_news") or {"stories": [], "elsewhere": []}

    @cached_property
    def pages(self) -> dict:
        """Every story on each team's news page, by team."""
        return self._read(self.info["job"], "team-news.json")

    @property
    def moves(self) -> list[dict]:
        return self.answers.get("moves") or []

    @property
    def has_log(self) -> bool:
        return self.answers.get("moves") is not None

    @property
    def unread_teams(self) -> set[str]:
        """The teams whose news page the check couldn't read."""
        return {found[1] for one in self.compared.get("not_read", []) if (found := NEWS_PAGE.match(one))}

    @property
    def why_not(self) -> list[str]:
        """Why this day doesn't count, in words. Nothing if it does."""
        if not self.compared.get("compared"):
            why = [*self.info["why"], *self.compared.get("why", [])] or ["the separate check has no answers"]
            return [f"nothing was compared: {'; '.join(why)}"]
        found = [] if self.info["saved"] else ["the job saved nothing"]
        if any(one.startswith(f"{RUMORS_MOVES}: ") for one in self.compared.get("not_read", [])):
            found.append(f"the check couldn't read {RUMORS_MOVES}")
        if len(self.unread_teams) > MOST_UNREAD:
            found.append(f"the check couldn't read the news of {len(self.unread_teams)} teams")
        return found

    @property
    def counts(self) -> bool:
        return not self.why_not

    @cached_property
    def names(self) -> dict[str, str]:
        """Each player's name by his number, from the log's address of him, and from the stories it lacks."""
        found = {line["player"]: line["slug"].replace("-", " ").title() for line in self.sources.get("log") or []}
        for story in self.answers.get("outside_log", []):
            found |= dict(zip(story["players"], story["names"], strict=False))
        return found


@dataclass
class Official:
    """One official move, from the log or from a story the log doesn't have."""

    key: str
    day: str
    kinds: set[str]
    extension: bool
    teams: set[str]
    players: set[str]
    words: str
    link: str
    logged: bool
    first_run: str = ""  # the day of the first run in which the log had it
    in_time: bool | None = None  # did the log have it by the second day? None if that isn't known, or not yet
    compared: str = ""  # how the newest day that counts compared it: done by the job, left to a person, or not yet
    until: str = ""  # the day of the run that settles if the finder had it in time. Empty while it's too soon
    found: bool = False  # did the finder read it?
    why: str = ""  # which kind of miss it is
    title: str = ""
    sentence: str = ""


@dataclass
class Standing:
    runs: list[Run]
    days: list[str]  # the ones that count
    official: list[Official]
    items: list[Item]
    looked: dict[str, dict[str, str]]
    claims: list[dict]
    cleared: list[dict]
    gaps: list[str] = field(default_factory=list)

    @property
    def open(self) -> list[Item]:
        return [one for one in self.items if one.code not in self.looked]

    @property
    def mistakes(self) -> list[Item]:
        return [one for one in self.items if self.looked.get(one.code, {}).get("verdict") == MISTAKE]

    @property
    def missed(self) -> list[Official]:
        """What the finder didn't have by the second day, without what a person found to be no official move."""
        return [one for one in self.official if one.until and not one.found and not self._is_nothing(one)]

    @property
    def waiting(self) -> list[Official]:
        """Moves only a story has, when it's too soon to say if the log and the finder miss them, and moves in the log
        that weren't compared with what the job did yet."""
        told = [one for one in self.official if not one.logged and not one.found and one.in_time is None]
        return told + [one for one in self.official if one.logged and not one.compared]

    def _is_nothing(self, one: Official) -> bool:
        return not one.logged and self.looked.get(missed_by_both(one).code, {}).get("verdict") == RIGHT

    @property
    def counted(self) -> list[Official]:
        """The official moves that the job did and the check compared."""
        return [one for one in self.official if one.compared == DONE]

    @property
    def left(self) -> list[Official]:
        """What the job asked a person about, or a person added. It's no mistake, and no move that the job did."""
        return [one for one in self.official if one.compared == LEFT]

    @property
    def enough(self) -> bool:
        return len(self.days) >= DAYS and len(self.counted) >= MOVES

    @property
    def passed(self) -> bool:
        sure = bool(self.runs) and self.runs[-1].counts  # a day on which nothing was compared can't settle anything
        return sure and self.enough and not self.open and not self.mistakes and not self.waiting


def settings(data: Path) -> dict | None:
    """The trial that is being counted, or None before the first one and after one that ended with a mistake."""
    path = data / FOLDER / SETTINGS
    found = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    return found if found and not found["over"] else None


def looked_at(data: Path) -> list[dict[str, str]]:
    path = data / FOLDER / LOOKED
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def every_info(data: Path) -> list[dict]:
    """What every run wrote down, oldest first."""
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted((data / FOLDER).glob("*/*.json"))]


def newest(data: Path) -> dict | None:
    return next(reversed(every_info(data)), None)


def every_run(data: Path, attempt: int) -> list[Run]:
    """The runs of one attempt, oldest first. Attempt 0 is the practice runs since the last one ended."""
    found = every_info(data)
    if attempt == 0:
        last = max((number for number, one in enumerate(found) if one["attempt"]), default=-1)
        found = found[last + 1 :]
    return [Run(data, one) for one in found if one["attempt"] == attempt]


def already_there(run: Run) -> dict:
    """What was already there when counting began, so that it isn't counted. A story from the last days isn't in
    it if the log can still get its move: what both of them miss then has to come up in the trial."""
    return {
        "moves": sorted(one["id"] for one in run.moves),
        "stories": sorted(
            {one["link"] for one in run.answers.get("outside_log", []) if after(one["day"], LATE) <= run.day}
        ),
        "cleared": sorted(_cleared_key(one) for one in run.info["cleared"]),
    }


def standing(data: Path, runs: Sequence[Run], first_day: str, before: Mapping) -> Standing:
    """Everything there is to know after these runs. before is what already_there gave."""
    runs = list(runs)
    attempts = {str(run.info["attempt"]) for run in runs}
    looked = {row["code"]: row for row in looked_at(data) if row["attempt"] in attempts}
    days = sorted({run.day for run in runs if run.counts})
    official = _official(runs, before)
    last = next((run.compared["facts"] for run in reversed(runs) if run.counts), [])
    rows = {row["about"][1]: row for row in last if row["about"][0] == "move"}
    for one in official:
        _look_up(one, runs)
        if row := rows.get(one.key):
            # A difference or a move the job lacks is something to look at already. The rest is what it hadn't read yet.
            lacks = row["status"] == ONLY_CHECK
            left = row["note"].startswith(BY_A_PERSON) or row["job"] == ASKED or lacks and row["serious"]
            one.compared = LEFT if left else "" if lacks else DONE
    read = [run for run in runs if run.has_log]
    claims = [_claim(one, read) for one in official if one.logged and "claim" in one.kinds]
    cleared = _cleared(runs, before, read[-1] if read else None)
    gaps = _gaps(runs, first_day) if attempts != {"0"} else []  # nobody has to run a practice day
    items = [*_serious(runs), *(missed_by_both(one) for one in official if not one.found and one.in_time is False)]
    items += [_claimed_later(one) for one in cleared if one["claimed"]]
    items += [Item(POSSIBLE, f"no run on {day}", f"No run on {day}. Was Ishaan told that day?", day) for day in gaps]
    items += [_outside_practice(run) for run in runs if run.info["outside"]]
    items += [_to_look_at(run, one) for run in runs for one in run.info["look"]]
    once = {one.code: one for one in reversed([*items, *_never_read(runs)])}
    return Standing(runs, days, official, list(reversed(once.values())), looked, claims, cleared, gaps)


def _gaps(runs: list[Run], first_day: str) -> list[str]:
    ran, found = {run.day for run in runs}, []
    day = date.fromisoformat(first_day)
    while runs and day.isoformat() < runs[-1].day:
        if day.isoformat() not in ran:
            found.append(day.isoformat())
        day += timedelta(days=1)
    return found


def _serious(runs: Iterable[Run]) -> list[Item]:
    """What the comparison called serious on any day, also if it was gone the next day. If it comes back after that,
    it's another thing to look at, because what a person found the first time may not hold any more."""
    found: dict[tuple[str, str], Item] = {}
    began: dict[str, str] = {}  # what the run before this one had too, and the first day of that
    for run in runs:
        if not run.compared.get("compared"):
            continue
        rows = {json.dumps([row["about"], row["job"], row["check"]]): row for row in run.compared.get("serious", [])}
        began = {about: began.get(about, run.day) for about in rows}
        for about, row in rows.items():
            what = " ".join(str(part) for part in row["about"])
            words = f"{row['name']} ({what}): the job has {_shown(row['job'])}, the check has {_shown(row['check'])}"
            words = f"{words}. {row['note']}".rstrip(". ")
            found.setdefault((about, began[about]), Item(POSSIBLE, f"{about} {began[about]}", words, began[about]))
    return [replace(one, now=began.get(about) == first) for (about, first), one in found.items()]


def _never_read(runs: Iterable[Run]) -> list[Item]:
    """Teams whose news the check couldn't read many times in a row, so it would miss what only they say."""
    times: dict[str, list[str]] = {}
    found = []
    for run in runs:
        if run.compared.get("compared"):
            times = {team: [*times.get(team, []), run.day] for team in run.unread_teams}
            for team, days in times.items():
                if len(days) == IN_A_ROW:
                    words = f"The check couldn't read {NEWS.format(team)} {IN_A_ROW} times in a row, since {days[0]}"
                    found.append(Item(LOOK, words, words, run.day))
    return found


def _outside_practice(run: Run) -> Item:
    words = f"The job changed more than the practice copy: {', '.join(run.info['outside'][:5])}"
    return Item(POSSIBLE, f"outside {run.day}", words, run.day)


def _shown(value: object) -> str:
    return f"${value:,}" if isinstance(value, int) else "nothing" if value is None else str(value)


def _to_look_at(run: Run, words: str) -> Item:
    return Item(LOOK, words, words, run.day)


def missed_by_both(one: Official) -> Item:
    words = f"Neither the log nor the finder had this by the second day: {one.words}, {one.day}, {one.link}"
    return Item(POSSIBLE, f"missed {one.key}", words, one.day)


# Official moves, and what the finder made of them


def _official(runs: list[Run], before: Mapping) -> list[Official]:
    """Each official move since counting began: the log's, and the ones only a story has."""
    read = [run for run in runs if run.has_log]
    if not read:
        return []
    return sorted([*_logged(read, before), *_only_told(read, before)], key=lambda one: (one.day, one.key))


def _logged(read: list[Run], before: Mapping) -> Iterable[Official]:
    had = {run.day: {one["id"] for one in run.moves} for run in read}
    for move in read[-1].moves:
        if move["id"] in before["moves"]:
            continue
        first = next(run.day for run in read if move["id"] in had[run.day])
        second = after(move["day"], LATE)
        late = any(second <= run.day < first for run in read)
        yield Official(
            key=move["id"],
            day=move["day"],
            kinds={move["kind"]},
            extension=any(one.rstrip(".").endswith("Extension") for one in move["words"]),
            teams=set(move["teams"]),
            players=set(move["players"]) - {"0"},
            words=". ".join(one.rstrip(".") for one in move["words"]),
            link=next((one for one in move["where"] if one.startswith("http")), ""),
            logged=True,
            first_run=first,
            in_time=True if first <= second else False if late else None,
        )


def _only_told(read: list[Run], before: Mapping) -> list[Official]:
    """What a story says was done and the log doesn't have. Stories about one move are one."""
    found: list[Official] = []
    stories = {
        (one["link"], *one["players"]): one for run in read for one in run.answers["outside_log"] if one["players"]
    }
    for story in sorted(stories.values(), key=lambda one: (one["day"], one["link"])):
        said = {player: set(kinds) for player, kinds in story["players"].items()}
        missing = [one for one, kinds in said.items() if not _in_log(read[-1].moves, one, kinds, story["day"])]
        if story["link"] in before["stories"]:
            continue
        # A trade is one move. Anything else is one for each player, so that reading one of two doesn't hide the other.
        traded = {one for one in missing if said[one] == {"trade"}}
        for players in [*([traded] if traded else []), *({one} for one in missing if one not in traded)]:
            kinds, teams = set().union(*(said[one] for one in players)), {story["team"]} - {""}
            same = (
                one
                for one in found
                if one.players & players and one.kinds & kinds and apart(one.day, story["day"]) <= NEAR
            )
            if one := next(same, None):
                one.players |= players
                one.teams |= teams
                continue
            who = ", ".join(sorted(read[-1].names.get(one, one) for one in players))
            found.append(
                Official(
                    key=f"Story {story['link']} {' '.join(sorted(players))}",
                    day=story["day"],
                    kinds=kinds,
                    extension="extension" in story["title"].lower(),
                    teams=teams,
                    players=players,
                    words=f'{who}: "{story["sentence"] or story["title"]}"',
                    link=story["link"],
                    logged=False,
                    in_time=None if read[-1].day < after(story["day"], LATE) else False,
                )
            )
    return found


def _in_log(moves: list[dict], player: str, kinds: set[str], day: str) -> bool:
    return any(player in one["players"] and one["kind"] in kinds and apart(one["day"], day) <= NEAR for one in moves)


def _look_up(one: Official, runs: list[Run]) -> None:
    """Did the finder have it by the second day? If not, why it didn't, from what each run up to then wrote down."""
    second = after(one.day, LATE)
    one.until = next((run.day for run in runs if run.day >= second), "")
    runs = [run for run in runs if not one.until or run.day <= one.until]
    one.found = any(
        _is_it(one, move, story, run.names)
        for run in runs
        for part in ("stories", "elsewhere")
        for story in run.finder[part]
        for move in story["moves"]
    )
    if one.found:
        return
    saved = [run.info["missed"][one.key] for run in runs if one.key in run.info["missed"]]
    known = next((each for each in reversed(saved) if each["why"] == WORDING), saved[-1] if saved else {"why": ""})
    one.why, one.title, one.sentence = known["why"], known.get("title", ""), known.get("sentence", "")
    if one.why == WORDING:
        one.link = known["link"]


def _is_it(one: Official, move: Mapping, story: Mapping, names: Mapping[str, str]) -> bool:
    """Is this what the finder read? It can have read a trade without a name, or a name it couldn't place."""
    near = apart(move["day"] or day_of(story["published"]), one.day) <= NEAR
    if move["kind"] not in one.kinds | _signed(one) or not near:
        return False
    if move["player"] in one.players:
        return True
    if move["player"]:
        return False
    if move["name"]:
        known = [names.get(player, "") for player in one.players]
        return (
            any(_has_name(name, move["name"]) for name in known) if all(known) else _has_name(one.words, move["name"])
        )
    told = " ".join([story["title"], *story.get("said", [])])
    mine = story.get("team") in one.teams
    return move["kind"] == "trade" and mine and any(_has_name(told, names.get(player, "")) for player in one.players)


def _has_name(text: str, name: str) -> bool:
    """Is every part of his name in it? Endings such as Jr. are often left out."""
    parts = set(plain(name).split()) - ENDINGS
    return bool(parts) and parts <= set(plain(text).split())


def may_be_about(one: Official, run: Run, names: Mapping[str, str]) -> list[dict]:
    """Stories on his team's news page that could be about a move the finder missed, the ones with his name first."""
    last = {plain(names.get(player, "")).split(" ")[-1] for player in one.players} - {""}
    near = [
        story | {"team": team}
        for team, stories in run.pages.items()
        if team in one.teams or not one.teams
        for story in stories
        if apart(day_of(story["published"]), one.day) <= NEAR
    ]
    named = [bool(last & set(plain(story["title"]).split())) for story in near]
    return [story for has, story in zip(named, near, strict=True) if has] + [
        story for has, story in zip(named, near, strict=True) if not has
    ]


def says_it(one: Official, paragraphs: Iterable[str], names: Mapping[str, str]) -> str:
    """The sentence in a team's own story that says this was done, or nothing."""
    for text in paragraphs:
        for sentence in SENTENCE.split(text):
            for player in one.players:
                name = names.get(player, "")
                if name and plain(name) in plain(sentence) and said_of(sentence, name) & (one.kinds | _signed(one)):
                    return sentence
    return ""


def _signed(one: Official) -> set[str]:
    return SIGNED if one.kinds & SIGNED else set()


def without_a_story(one: Official, run: Run) -> str:
    """Which kind of miss it is when the team's page has no story about it."""
    rumors = any(
        story["where"] == "Hoops Rumors"
        and one.players & set(story["players"])
        and apart(story["day"], one.day) <= NEAR
        for story in run.sources.get("stories", [])
    )
    return RUMORS if rumors and (one.extension or "trade" in one.kinds) else PAGES


def tickets(found: Standing) -> dict[str, dict]:
    """For each kind of miss: how many, how many the log lacked on the second day too, and if a ticket is due."""
    counts = {}
    for why in (PAGES, WORDING, RUMORS):
        mine = [one for one in found.missed if one.why == why]
        late = [one for one in mine if one.in_time is False]
        counts[why] = {"all": len(mine), "late": len(late), "due": bool(late) or (why == WORDING and len(mine) >= 2)}
    return counts


# Claims


def _claim(one: Official, read: list[Run]) -> dict:
    """When a claim was made, when a story first had it, and when the log did."""
    stories = {
        story["day"]: story["link"]
        for run in read
        for story in run.sources.get("stories", [])
        if one.players & set(story["players"])
        and any("claim" in said_of(story["title"], run.names.get(player, "nobody")) for player in one.players)
        and apart(story["day"], one.day) <= NEAR
    }
    first = min(stories, default="")
    about = {"words": one.words, "day": one.day, "story": first, "link": stories.get(first, ""), "log": one.first_run}
    return about | {"runs_before": sum(one.day <= run.day < one.first_run for run in read)}


def cleared_now(moves: Iterable[str], log: Iterable[Mapping]) -> list[dict]:
    """Everyone the job calls cleared, from its records, and if it only goes by two days without a claim."""
    signed = {(line["player"], line["day"]) for line in log if line["kind"] == "signing"}
    found = []
    for text in moves:
        for move in json.loads(text)["moves"]:
            for fact in move["facts"]:
                row = fact.get("add") or fact.get("to") or {}
                if fact["file"] != "free_agents.csv" or row.get("cleared") != "yes":
                    continue
                who = row.get("player_id") or fact["change"]["player_id"]
                waived = row.get("waived") or fact.get("change", {}).get("waived", "")
                again = any(player == who and day > waived for player, day in signed)
                story = any(link.startswith(OUTSIDE) for link in fact.get("sources", []))
                found.append({"player": who, "waived": waived, "what": move["what"], "quiet": not (story or again)})
    return found


def _cleared_key(one: Mapping) -> str:
    return f"{one['player']} {one['waived']}"


def _cleared(runs: list[Run], before: Mapping, last: Run | None) -> list[dict]:
    """Each player who became cleared during the trial, the run that said so, and a claim that came after all."""
    found: dict[str, dict] = {}
    for run in runs:
        for one in run.info["cleared"]:
            if _cleared_key(one) not in before["cleared"]:
                found.setdefault(_cleared_key(one), one | {"run": run.day, "claimed": ""})
    for one in found.values():
        for move in last.moves if last else []:
            ends = after(one["waived"], NEAR) if one["waived"] else ""
            if move["kind"] == "claim" and one["player"] in move["players"] and one["waived"] <= move["day"] <= ends:
                one["claimed"] = move["day"]
    return list(found.values())


def _claimed_later(one: dict) -> Item:
    words = f"{one['what']}. The job called him cleared on {one['run']}, and the log has a claim on {one['claimed']}"
    return Item(POSSIBLE, f"cleared {_cleared_key(one)}", words, one["run"])


# What no program checks yet


def added_rows(files: Mapping[str, str]) -> dict[str, list[str]]:
    """A short code for each row of the files where every new one goes to a person."""
    return {name: sorted({_code_of(row) for row in rows(files, name)}) for name in ADDED}


def _code_of(row: Mapping[str, str]) -> str:
    return hashlib.sha256(json.dumps(sorted(row.items())).encode()).hexdigest()[:10]


def nameless(story: Mapping) -> bool:
    return not story["players"] or story.get("unknown", False)


def to_look_at(
    had: Mapping[str, list[str]], now: Mapping[str, str], run: Run, old: Iterable[str], seen: set[str]
) -> list[str]:
    """What a person has to look at after this run, in words. had is added_rows of the run before, and now the practice
    copy's files. old is the moves that were there before, and seen is the links that were looked at before."""
    names = {row["player_id"]: row["name"] for row in rows(now, "players.csv")}
    found = []
    for name in ADDED:
        for row in rows(now, name):
            if _code_of(row) not in had[name]:
                shown = ", ".join(f"{key} {value}" for key, value in row.items() if value and key != "source")
                found.append(f"New in {name}: {names.get(row['player_id'], row['player_id'])}. {shown}")
    extended = {row["player_id"] for row in rows(now, "rookie_extensions.csv")}
    renamed = {
        row["player_id"]
        for row in rows(now, "player_links.csv")
        if (row["source"], row["how"]) == ("Hoops Rumors", "by hand")
    }
    old = set(old)
    for move in run.moves:
        if move["id"] in old:
            continue
        for player in dict.fromkeys(move["players"]):
            who = names.get(player, player)
            if move["kind"] == "trade" and player in extended:
                found.append(f"{who} was traded on {move['day']} with a new rookie extension: check his pay (#204)")
            if move["kind"] == "waive" and player in renamed:
                found.append(f"{who} was waived on {move['day']}, and the check can't follow him in stories (#236)")
    for story in run.answers.get("outside_log", []):
        if nameless(story) and story["link"] not in seen:
            found.append(f'A story about someone we can\'t name: "{story["title"]}", {story["day"]}, {story["link"]}')
    return found
