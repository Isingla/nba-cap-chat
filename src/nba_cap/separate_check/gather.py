"""Read today's sources for the separate check. What comes back is plain data that is saved as it is."""

import json
import re
from collections.abc import Callable, Mapping
from datetime import date
from functools import cache
from types import MappingProxyType

from . import hours, sites, trades
from .fetch import Unread
from .plain import Files, after, apart, plain, rows

LOG = "https://stats.nba.com/js/data/playermovement/NBA_Player_Movement.json"
MOVES = "https://www.hoopsrumors.com/transactions"
TRADES = "Hoops Rumors' list of trades"
RUMORS_MOVES, NEWS = "Hoops Rumors' page of moves", "The {}' news"  # what they're called if they can't be read
LOOK_BACK = 10  # days of stories to compare with the log
MOST_PAGES = 15  # of Hoops Rumors' moves
FRESH = 6  # days after a waiver that a story can still say he cleared
SMALLEST = 0.999  # of the log's size the last time. It only grows
NEAR = 4  # days between a story and its move in the log
TEN_DAY = re.compile(r"\b10-Day\b", re.I)
# What a title says was done, and what the log calls that.
SIGNED, TRADED = {"signing", "conversion"}, {"trade"}
SAYS = {
    r"re-?sign(?:s|ed)?|sign(?:s|ed)?|ink(?:s|ed)?|brings? back|brought back|exten(?:d|ds|ded|sion)": SIGNED,
    r"convert(?:s|ed)?|promote[sd]?|elevate[sd]?|finaliz(?:e|es|ed)|secure[sd]?": SIGNED,
    r"waive[sd]?|release[sd]?|cuts?|part(?:s|ed)? ways|buy(?:s|ing)? out|bought out|buyout|terminate[sd]?": {"waive"},
    r"place[sd]?(?=\b.{0,80}\bon waivers)|let go|lets go|moved? on from|request(?:s|ed)? waivers": {"waive"},
    r"claim(?:s|ed)?": {"claim"},
    r"trade[sd]?|deal(?:s|t)?|send(?:s)?|sent|swap(?:s|ped)?|dumps?|dumped": TRADED,
    r"acquire[sd]?|lands?|landed|gets?|add(?:s|ed)?": {*SIGNED, *TRADED, "claim"},
}
VERBS = re.compile("|".join(rf"\b(?P<k{n}>{words})\b" for n, words in enumerate(SAYS)), re.I)
PLAN = re.compile(
    r"\b(?:to|could|may|might|expected|nearing|agree\w*|plan\w*|will|would|considering|interest\w*|rumors?)"
    r"(?: to)?(?: be)? (?:re-?sign|sign|waive|claim|acquire|trade|convert|extend|release|part|ink|add|buy|cut"
    r"|promote|land|bring|get|send|deal|place)(?:e?d)?\b"
    r"|\b(?:agree\w*|expected|nearing)\b",
    re.I,
)
EARLIER = re.compile(r"\b(?:recently|newly)[- ](?:acquired|signed|claimed|waived|added)\b", re.I)
SAYS_SO = re.compile(
    r"\b(?:signed|waived|acquired|claimed|converted|released|traded|re-signed|requested waivers on|bought out"
    r"|parted ways|placed\b.{0,80}\bon waivers)\b",
    re.I,
)
# What a team says it did besides, such as waiving someone to make room in a trade. The title only has the trade.
BESIDES = (
    r"\b(?:{team})(?: (?:has|have|also|then|officially))* (?:waived|requested waivers on|signed|claimed|converted"
    r"|parted ways with|placed(?=\b.{{0,80}}\bon waivers))\b"
)
LONG_AGO = re.compile(
    r"\b(?:in|since|during) (?:\w+ )?\d{4}\b|\b(?:last|previous|earlier this) (?:season|year|summer)\b", re.I
)
MONTHS = "January February March April May June July August September October November December".split()
DATED = re.compile(rf"\b({'|'.join(MONTHS)}) (\d{{1,2}})\b")
ABOUT_HIM = re.compile(r",? who(?:m|se)?\b", re.I)
SENTENCE = re.compile(r"(?<=[a-zć\d)][.!?])\s+(?=[A-Z\"“])")
CLEARED = re.compile(r"cleared (?:waivers|the waiver wire)|went unclaimed|clears waivers", re.I)


def read_all(
    day: str,
    start: Files,
    read: Callable[[str], str],
    teams: Mapping[str, Mapping[str, str]],
    *,
    log_size: int = 0,
    stories_since: str = "",
    earlier: Mapping[str, list[str]] = MappingProxyType({}),
) -> dict:
    """What each site says on this day. start is the data from before the moves, and teams is team_ids.json. earlier has
    the waivers that a team announced before the log's day, as an earlier check found them: the story can be gone."""
    league, not_read = json.loads(start["league.json"]), []
    since, season = league["as_of"], _season(league["as_of"])
    pages: dict[str, str] = {}

    def page(what: str, url: str | list[str], parse: Callable[[str], object]) -> object | None:
        """What a page says. With more than one address, the first that can be read counts."""
        problems = []
        for one in [url] if isinstance(url, str) else url:
            try:
                if one not in pages:
                    pages[one] = read(one)
                return parse(pages[one])
            except Unread as why:
                problems.append(f"{why}. {one}")
            except (ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
                problems.append(f"it isn't laid out the way it was: {error!r}. {one}")
        not_read.append(f"{what}: {' And '.join(problems)}")
        return None

    found = {"day": day, "season": season, "log": None, "log_size": log_size, "sheets": {}, "schedules": {}}
    found |= {"stories": [], "cleared": {}, "hours": {}, "not_read": not_read}
    numbers = {ids["league"]: code for code, ids in teams.items()}
    log = page("The NBA's log", LOG, lambda text: sites.log(text, numbers, f"{season[:4]}-07-01"))
    if log and log[1] < SMALLEST * log_size:
        not_read.append(f"The NBA's log: it has {log[1]} moves and had {log_size} last time. {LOG}")
        log = None
    if not log:
        return found
    found |= {"log": [line for line in log[0] if line["day"] <= day], "log_size": log[1]}
    names = {row["team"]: f"{row['city']} {row['name']}" for row in rows(start, "teams.csv")}
    lines = [line for line in found["log"] if line["day"] >= since]
    known = players(start, found["log"])
    first = stories_since or max(since, after(day, -LOOK_BACK))
    found["stories"] = _from_teams(page, teams, names, known, found["log"], first) + _from_rumors(page, known, first)

    @cache
    def of_team(team: str) -> list[dict]:
        """Every story on its page. A title such as "Roster update" doesn't say what it's about."""
        where = teams[team].get("news")
        stories = (
            page(f"The {names[team]}' news", f"https://www.nba.com/{where}", sites.team_stories) if where else None
        )
        return [{"where": "team", "team": team} | story for story in stories or []]

    found["earlier"] = dict(earlier)
    for line in (line for line in lines if line["kind"] == "waive"):
        if line["id"] not in earlier and (
            told := hours.announced_earlier(
                of_team(line["team"]),
                line,
                found["log"],
                known[line["player"]],
                names[line["team"]],
                lambda story: page(f'"{story["title"]}"', story["link"], sites.team_story) or [],
            )
        ):
            found["earlier"][line["id"]] = list(told)
        if line["id"] in found["earlier"] and since <= (day_told := found["earlier"][line["id"]][0]) < line["day"]:
            line |= {"logged": line["day"], "day": day_told}
    moved = [line for line in lines if line["kind"] in ("trade", "waive", "claim")]
    sheets = {line[side] for line in moved for side in ("team", "from") if side in line}
    # A team's own story about a move that the log lacks. Once a person adds that move, the team's page settles it.
    sheets |= {
        story["team"]
        for story in found["stories"]
        for player in story["players"]
        if story["team"]
        and not in_log(found["log"], player, story["day"], said_of(story["sentence"] or story["title"], known[player]))
    }
    for team in sorted(sheets):
        place, year = names[team].lower().replace(" ", "-"), int(season[:4])
        url = f"https://www.capsheets.com/{place}-cap-sheet-{year}-{year + 1}-season/"
        sheet = page(
            f"Capsheets on the {names[team]}", url, lambda text, t=team: sites.cap_sheet(text, names[t], season)
        )
        if sheet:
            found["sheets"][team] = sheet | {"link": url}
    for team in sorted({line["team"] for line in lines if TEN_DAY.search(line["words"])}):
        url = f"https://api.balldontlie.io/v1/games?seasons[]={season[:4]}&team_ids[]={teams[team]['balldontlie']}"
        what = f"The {names[team]}' schedule"
        games = page(what, f"{url}&per_page=100", lambda text, t=team: sites.game_days(text, t, season))
        if games:
            found["schedules"][team] = games
    found["trades"] = _list_of_trades(page, season)
    if not found["trades"] and not any(line["kind"] == "trade" for line in lines):  # before the first there is no list
        not_read[:] = [one for one in not_read if not one.startswith(TRADES)]
    for line in (line for line in lines if line["kind"] == "waive"):
        if links := hours.in_time(found["stories"], line, known[line["player"]], said_of):
            found["hours"][line["id"]] = [[hours.TWO, link] for link in links]
    for line in lines:
        if line["kind"] == "waive" and after(line["day"], FRESH) >= day:
            url = f"https://www.hoopsrumors.com/players/{line['slug']}"
            short = re.sub(r"-(?:jr|sr|i{2,3}|iv)$", "", url)  # some of its addresses leave the ending out
            what = f"Hoops Rumors on {known[line['player']]}"
            for story in page(what, [url, short] if short != url else [url], sites.rumors) or []:
                if story["day"] >= after(line["day"], 2) and CLEARED.search(f"{story['title']} {story['text']}"):
                    found["cleared"][line["id"]] = story["link"]
                if days := hours.counted(story, line, known[line["player"]]):
                    found["hours"].setdefault(line["id"], []).append([days, story["link"]])
    return found


def _season(day: str) -> str:
    when = date.fromisoformat(day)
    first = when.year - (when.month < 7)
    return f"{first}-{(first + 1) % 100:02d}"


def players(start: Files, log: list[dict]) -> dict[str, str]:
    """Every player's name by his number. Someone new has only the name in the log."""
    found = {line["player"]: line["slug"].replace("-", " ").title() for line in log if line["player"] != "0"}
    return found | {row["player_id"]: row["name"] for row in rows(start, "players.csv")}


def named(text: str, known: Mapping[str, str]) -> list[str]:
    """Everyone whose full name is in a text. Two players with one name both count."""
    words = f" {plain(text)} "
    return [player for player, name in known.items() if f" {plain(name)} " in words]


def _said(words: str) -> list[tuple[int, set[str]]]:
    """Each thing a title or a sentence says was done: where in it, and what the log calls it. A plan is empty."""
    plans = [(found.start(), found.end()) for found in PLAN.finditer(words)]
    words = EARLIER.sub(lambda found: " " * len(found[0]), words)
    done = [(start, set()) for start, _ in plans]
    for found in VERBS.finditer(words):
        if not any(start <= found.start() < end for start, end in plans):
            done.append((found.start(), list(SAYS.values())[int(found.lastgroup[1:])]))
    return sorted(done, key=lambda one: one[0])


def moved(words: str) -> bool:
    """Does it say that something was done, and not only planned?"""
    return any(kinds for _, kinds in _said(words))


def said_of(words: str, name: str) -> set[str]:
    """What it says was done to this player: the last thing before his name, or the first one if he comes before all."""
    done = _said(words)
    place = re.search(rf"\b{re.escape(name.split()[-1])}\b", words, re.I)
    if not place:  # a name that the site spells in another way
        last = plain(name).split()[-1]
        place = next((one for one in re.finditer(r"[^\W\d_]+", words) if plain(one[0]) == last), None)
    if not place:
        return set().union(*(kinds for _, kinds in done))
    after_him = [
        kinds for start, kinds in done if kinds and not words[place.end() : start].strip() and start > place.start()
    ]
    if after_him:  # "Winterbourne Waived By Herons"
        return after_him[0]
    before = [kinds for start, kinds in done if start < place.start()]
    return before[-1] if before else done[0][1] if done else set()


def _from_teams(
    page: Callable, teams: Mapping, names: Mapping, known: Mapping[str, str], log: list[dict], first: str
) -> list[dict]:
    """The teams' own stories about moves, and what each one says besides its title."""
    found = []
    for team, ids in teams.items():
        if not ids.get("news"):
            continue
        for story in page(NEWS.format(names[team]), f"https://www.nba.com/{ids['news']}", sites.team_stories) or []:
            if story["day"] < first or not moved(story["title"]):
                continue
            about = {"where": "team", "team": team, "sentence": ""} | story | {"players": named(story["title"], known)}
            fits = about["players"] and all(
                in_log(log, player, story["day"], said_of(story["title"], known[player])) for player in about["players"]
            )
            text = page(f'"{story["title"]}"', story["link"], sites.team_story) or []
            besides = _besides(text, names[team], known, log, story["day"], about["players"])
            if not fits:
                said = next((part for part in text if SAYS_SO.search(part)), "")
                if not said:  # "Sign up for the newsletter", or a story about a trade from long ago
                    continue
                about |= {"sentence": said[:300], "players": about["players"] or named(said, known)}
            found.append(about)
            found += [about | one for one in besides if not set(one["players"]) <= set(about["players"])]
    return found


def _besides(
    text: list[str], team: str, known: Mapping[str, str], log: list[dict], day: str, told: list[str]
) -> list[dict]:
    """What else the team says in this story that it did, if the log doesn't have it. told is who the title is about."""
    names = "|".join(map(re.escape, ("the team", "the club", "they", team, team.split()[-1])))
    did, found = re.compile(BESIDES.format(team=names), re.I), []
    for sentence in dict.fromkeys(one for part in text for one in SENTENCE.split(part)):
        mainly = ABOUT_HIM.split(sentence)[
            0
        ]  # "waived Horace Inkwell, who signed on October 3": that date isn't of this
        if not did.search(mainly) or LONG_AGO.search(mainly) or _dated_else(mainly, day):
            continue
        new = [
            player
            for player in named(sentence, known)
            if player not in told
            and (kinds := said_of(sentence, known[player]))
            and not in_log(log, player, day, kinds)
        ]
        if new:
            found.append({"sentence": sentence[:300], "players": new})
    return found


def _dated_else(sentence: str, day: str) -> bool:
    """Does it only give days that aren't near the story's, such as "signed on October 3" in a story from December?"""
    near = [date.fromisoformat(after(day, n)) for n in range(-NEAR, NEAR + 1)]
    days = {(MONTHS[one.month - 1], str(one.day)) for one in near}
    given = {(month, str(int(number))) for month, number in DATED.findall(sentence)}
    return bool(given) and not given & days


def _from_rumors(page: Callable, known: Mapping[str, str], first: str) -> list[dict]:
    """Hoops Rumors' stories about moves that were made, back to the first day."""
    found = []
    for number in range(1, MOST_PAGES + 1):
        url = MOVES + (f"/page/{number}" if number > 1 else "")
        stories = page(RUMORS_MOVES, url, sites.rumors)
        for story in stories or []:
            if story["day"] < first or not moved(story["title"]):
                continue
            last = {name: plain(name).split()[-1] for name in story["players"]}
            title = plain(story["title"]).split()
            mine = [name for name in story["players"] if last[name] in title] or story["players"]
            ids = [player for player, name in known.items() if plain(name) in {plain(one) for one in mine}]
            about = {"where": "Hoops Rumors", "team": "", "sentence": "", "players": ids}
            found.append(
                about | {key: story[key] for key in ("title", "link", "day")} | {"unknown": len(mine) > len(ids)}
            )
        if not stories or min(story["day"] for story in stories) < first:
            return found
    return found


def _list_of_trades(page: Callable, season: str) -> list[dict] | None:
    """Every page of Hoops Rumors has a link to this season's list. None if it can't be read."""

    def find(text: str) -> str:
        if not (url := trades.address(text, season)):
            raise Unread(f"it has no link to the list of {season} trades")
        return url

    url = page(TRADES, MOVES, find)
    return page(TRADES, url, lambda text: trades.trades(text, season)) if url else None


def in_log(log: list[dict], player: str, day: str, kinds: set[str]) -> list[dict]:
    """His moves of these kinds in the log near the day of a story."""
    return [
        line for line in log if line["player"] == player and line["kind"] in kinds and apart(line["day"], day) <= NEAR
    ]
