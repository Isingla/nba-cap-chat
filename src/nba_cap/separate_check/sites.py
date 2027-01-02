"""What each page says, in plain rows. A page that isn't laid out as expected raises Unread, so it's never half read."""

import html
import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .fetch import Unread

NEW_YORK = ZoneInfo("America/New_York")
KINDS = {
    "Waive": "waive",
    "AwardOnWaivers": "claim",
    "Signing": "signing",
    "Trade": "trade",
    "ContractConverted": "conversion",
}


def _number(value: object) -> str:
    return str(int(float(value)))  # the log writes 9073.0


def log(text: str, teams: dict[str, str], since: str) -> tuple[list[dict], int]:
    """The moves since a day, and how many the whole log has. teams has our code for each of the league's numbers."""
    try:
        every = json.loads(text)["NBA_Player_Movement"]["rows"]
        found = []
        for row in every:
            if (day := date.fromisoformat(row["TRANSACTION_DATE"][:10]).isoformat()) < since:
                continue
            kind = KINDS[row["Transaction_Type"]]
            move = {"id": row["GroupSort"], "day": day, "kind": kind, "team": teams[_number(row["TEAM_ID"])]}
            move |= {"player": _number(row["PLAYER_ID"]), "slug": row["PLAYER_SLUG"] or ""}
            move |= {"words": row["TRANSACTION_DESCRIPTION"]}
            if kind == "trade":
                move["from"] = teams[_number(row["Additional_Sort"])]
            elif move["player"] == "0":
                raise Unread(f"{move['id']} has no player")
            found.append(move)
    except (KeyError, TypeError, ValueError) as error:
        raise Unread(f"a move isn't written the way it was: {error!r}") from None
    if not every:
        raise Unread("it has no moves")
    return found, len(every)


def _cells(text: str) -> list[list[str]]:
    """Every table row's cells that have something in them."""
    found = []
    for row in re.split(r"<tr\b", text)[1:]:
        cells = re.findall(r"(?s)<t[dh]\b[^>]*>(.*?)</t[dh]>", row.split("</tr>")[0])
        plain = [" ".join(html.unescape(re.sub(r"<[^>]*>", "", cell)).split()) for cell in cells]
        found.append([cell for cell in plain if cell])
    return [row for row in found if row]


def _amount(text: str) -> int:
    if text == "$ -":
        return 0
    if not re.fullmatch(r"\$ ?[\d,]+", text):
        raise Unread(f"{text!r} isn't an amount")
    return int(re.sub(r"\D", "", text))


def _position(rows: list[list[str]], name: str) -> int:
    found = next((n for n, row in enumerate(rows) if row[0] == name), None)
    if found is None:
        raise Unread(f"it has no {name}")
    return found


def cap_sheet(text: str, team: str, season: str) -> dict:
    """Capsheets' players, dead money and trade exceptions for one team. Each list has to add up to what's under it."""
    rows = _cells(text)
    first = season[:4]
    if f"{first}/{int(first) + 1}" not in text.split("</title>")[0] or not rows or not rows[0][0].startswith(team):
        raise Unread(f"it isn't the {team}' page for {season}")
    paid, dead = _position(rows, "Total Payroll"), _position(rows, "Dead Money")
    players = [row[-2:] for row in rows[1:paid] if len(row) > 1]  # a row with only its number is an open spot
    waived = rows[paid + 1 : dead]
    for part, total in ((players, rows[paid]), (waived, rows[dead])):
        if any(len(row) != 2 for row in part) or len(total) != 2:
            raise Unread("a row has more or less than a name and an amount")
        if abs(sum(_amount(amount) for _, amount in part) - _amount(total[1])) > len(part):  # each can be rounded
            raise Unread(f"the rows don't add up to {total[0]}")
    if not players:
        raise Unread("it has no players")
    left = []
    for row in rows[_position(rows, "Expiration") + 1 :]:
        if not (len(row) == 3 and re.fullmatch(r"\d+/\d+/\d\d", row[0])):
            break
        if made := re.fullmatch(r"TPE \((.+)\)", row[1]):
            ends = datetime.strptime(row[0], "%m/%d/%y").date().isoformat()
            left.append([made[1], ends, _amount(row[2])])
    dead_money = [[name, _amount(amount)] for name, amount in waived]
    return {"players": [name for name, _ in players], "dead": dead_money, "exceptions": left}


def game_days(text: str, team: str, season: str) -> list[str]:
    """The days a team plays, from BALLDONTLIE. A game that was put off has no day yet."""
    try:
        data = json.loads(text)
        if (data.get("meta") or {}).get("next_cursor"):
            raise Unread("it has more pages")
        found = []
        for game in data["data"]:
            playing = (game["home_team"]["abbreviation"], game["visitor_team"]["abbreviation"])
            if str(game["season"]) != season[:4] or team not in playing:
                raise Unread("it's for another team or season")
            if not game["postponed"]:
                found.append(date.fromisoformat(game["date"][:10]).isoformat())
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise Unread(f"a game isn't written the way it was: {error!r}") from None
    if not found:
        raise Unread("it has no games")
    return sorted(found)


def _day(stamp: str) -> str:
    return _new_york(stamp).date().isoformat()


def _new_york(stamp: str) -> datetime:
    when = datetime.fromisoformat(stamp)
    if when.tzinfo is None:
        raise ValueError(f"{stamp} has no time zone")
    return when.astimezone(NEW_YORK)


def _next_data(text: str) -> object:
    found = re.search(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text)
    try:
        return json.loads(found[1])
    except (TypeError, ValueError):
        raise Unread("it doesn't have its data where it was") from None


def _inside(data: object, wanted: str) -> list[dict]:
    """Every part of a page's data that has this key."""
    if isinstance(data, list):
        return [one for part in data for one in _inside(part, wanted)]
    if not isinstance(data, dict):
        return []
    return ([data] if wanted in data else []) + [one for part in data.values() for one in _inside(part, wanted)]


def team_stories(text: str) -> list[dict]:
    """The stories on a team's own news page, each once: title, link and day."""
    found = {}
    for one in _inside(_next_data(text), "permalink"):
        if one.get("type") != "article":
            continue
        try:
            title = " ".join(html.unescape(one["title"]).split())
            found[one["permalink"]] = {"title": title, "link": one["permalink"], "day": _day(one["date"])}
            found[one["permalink"]]["at"] = _new_york(one["date"]).strftime("%H:%M")
        except (KeyError, TypeError, ValueError) as error:
            raise Unread(f"a story isn't written the way it was: {error!r}") from None
    if not found:
        raise Unread("it has no stories")
    return list(found.values())


def team_story(text: str) -> list[str]:
    """One story's paragraphs."""
    parts = [one["text"] for one in _inside(_next_data(text), "text") if isinstance(one["text"], str)]
    found = [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", part)).split()) for part in parts]
    if not any(found):
        raise Unread("it has no text")
    return [part for part in found if part]


def rumors(text: str) -> list[dict]:
    """Hoops Rumors' stories on one page: title, link, day, the players it files the story under, and the text."""
    found = []
    for article in re.split(r"<article\b", text)[1:]:
        about = re.search(r"(?s)<script[^>]*lazy-schema-payload[^>]*>(.*?)</script>", article)
        body = article.partition("entry-content")[2]
        try:
            data = json.loads(about[1])
            players = [one["name"] for one in data.get("about", []) if one.get("@type") == "Person"]
            story = {"title": html.unescape(data["headline"]), "link": data["url"], "day": _day(data["datePublished"])}
        except (KeyError, TypeError, ValueError) as error:
            raise Unread(f"a story isn't written the way it was: {error!r}") from None
        words = re.sub(r"(?s)<(script|style)\b.*?</\1>|<[^>]*>", " ", body)
        found.append(story | {"players": players, "text": " ".join(html.unescape(words).split())})
    if not found:
        raise Unread("it has no stories")
    return found
