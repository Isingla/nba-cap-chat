"""Read today's sources for the separate check. What comes back is plain data that is saved as it is."""

import json
import re
from collections.abc import Callable, Mapping
from datetime import date

from . import sites
from .fetch import Unread
from .plain import Files, after, apart, plain, rows

LOG = "https://stats.nba.com/js/data/playermovement/NBA_Player_Movement.json"
MOVES = "https://www.hoopsrumors.com/transactions"
LOOK_BACK = 10  # days of stories to compare with the log
MOST_PAGES = 15  # of Hoops Rumors' moves
FRESH = 6  # days after a waiver that a story can still say he cleared
SMALLEST = 0.999  # of the log's size the last time. It only grows
TEN_DAY = re.compile(r"10-Day Contract\.?$")
# In the title of a story about a move.
VERBS = re.compile(
    r"\b(re-?sign(?:s|ed)?|sign(?:s|ed)?|waive[sd]?|claim(?:s|ed)?|acquire[sd]?|trade[sd]?|convert(?:s|ed)?|exten(?:d|ds|ded|sion)"
    r"|release[sd]?|part(?:s|ed)? ways|ink(?:s|ed)?|add(?:s|ed)?|buy(?:s|ing)? out|bought out)\b",
    re.I,
)
PLAN = re.compile(
    r"\b(?:to|could|may|might|expected|nearing|agree\w*|plan\w*|will|would|considering|interest\w*|rumors?)"
    r" (?:re-?sign|sign|waive|claim|acquire|trade|convert|extend|release|part|ink|add|buy)\b"
    r"|\b(?:agree\w*|expected|nearing)\b",
    re.I,
)
SAYS_SO = re.compile(r"\b(?:signed|waived|acquired|claimed|converted|released|traded|re-signed)\b", re.I)
CLEARED = re.compile(r"cleared (?:waivers|the waiver wire)|went unclaimed|clears waivers", re.I)


def read_all(
    day: str,
    start: Files,
    read: Callable[[str], str],
    teams: Mapping[str, Mapping[str, str]],
    *,
    log_size: int = 0,
    stories_since: str = "",
) -> dict:
    """What each site says on this day. start is the data from before the moves, and teams is team_ids.json."""
    league, not_read = json.loads(start["league.json"]), []
    since, season = league["as_of"], _season(league["as_of"])

    def page(what: str, url: str, parse: Callable[[str], object]) -> object | None:
        try:
            return parse(read(url))
        except Unread as why:
            not_read.append(f"{what}: {why}. {url}")
            return None

    found = {"day": day, "season": season, "log": None, "log_size": log_size, "sheets": {}, "schedules": {}}
    found |= {"stories": [], "cleared": {}, "not_read": not_read}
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
    moved = [line for line in lines if line["kind"] in ("trade", "waive", "claim")]
    for team in sorted({line[side] for line in moved for side in ("team", "from") if side in line}):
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
    known = players(start, found["log"])
    first = stories_since or max(since, after(day, -LOOK_BACK))
    found["stories"] = _from_teams(page, teams, names, known, found["log"], first) + _from_rumors(page, known, first)
    for line in lines:
        if line["kind"] == "waive" and after(line["day"], FRESH) >= day:
            url = f"https://www.hoopsrumors.com/players/{line['slug']}"
            for story in page(f"Hoops Rumors on {known[line['player']]}", url, sites.rumors) or []:
                if story["day"] >= after(line["day"], 2) and CLEARED.search(f"{story['title']} {story['text']}"):
                    found["cleared"][line["id"]] = story["link"]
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


def _from_teams(
    page: Callable, teams: Mapping, names: Mapping, known: Mapping[str, str], log: list[dict], first: str
) -> list[dict]:
    """The teams' own stories about moves. One is only opened if its title doesn't already fit the log."""
    found = []
    for team, ids in teams.items():
        if not ids.get("news"):
            continue
        for story in page(f"The {names[team]}' news", f"https://www.nba.com/{ids['news']}", sites.team_stories) or []:
            if story["day"] < first or not VERBS.search(story["title"]) or PLAN.search(story["title"]):
                continue
            about = {"where": "team", "team": team, "sentence": ""} | story | {"players": named(story["title"], known)}
            if not about["players"] or not all(in_log(log, player, story["day"]) for player in about["players"]):
                text = page(f'"{story["title"]}"', story["link"], sites.team_story) or []
                said = next((part for part in text if SAYS_SO.search(part)), "")
                if not said:  # "Sign up for the newsletter", or a story about a trade from long ago
                    continue
                about |= {"sentence": said[:300], "players": about["players"] or named(said, known)}
            found.append(about)
    return found


def _from_rumors(page: Callable, known: Mapping[str, str], first: str) -> list[dict]:
    """Hoops Rumors' stories about moves that were made, back to the first day."""
    found = []
    for number in range(1, MOST_PAGES + 1):
        url = MOVES + (f"/page/{number}" if number > 1 else "")
        stories = page("Hoops Rumors' page of moves", url, sites.rumors)
        for story in stories or []:
            if story["day"] < first or not VERBS.search(story["title"]) or PLAN.search(story["title"]):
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


def in_log(log: list[dict], player: str, day: str) -> list[dict]:
    """His moves in the log within four days of a story."""
    return [line for line in log if line["player"] == player and apart(line["day"], day) <= 4]
