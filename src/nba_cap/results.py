"""The part of the daily job that keeps games.csv: every finished game of the regular season, and through which day we
have them all. It reads the whole season each time, so a corrected score replaces the old one and nothing is in twice.
"""

import csv
import io
from collections.abc import Collection
from datetime import date, timedelta
from functools import partial

from . import pages
from .facts import figures, season_of
from .judge import BALLDONTLIE
from .standings import COLUMNS, NOBODY, Game, totals
from .web import BALLDONTLIE_HOST

LINK = f"https://{BALLDONTLIE_HOST}/v1/games"
MOST_PARTS = 20  # of the season's games. A whole season has 13
CUP_FINAL = "Championship"  # it isn't a regular-season game. The other Cup games are

Saved = tuple[str | None, dict | None]


def read(reader, season: str, day: str, teams: Collection[str], kept: str) -> Saved:
    """The new file, and what changed in it for the day's evidence. Both are None if it stays as it is."""
    amounts, before = figures(season), _rows(kept)
    if not amounts or day <= amounts["regular_season_starts"]:
        return None, None
    starts, ends = amounts["regular_season_starts"], amounts["regular_season_ends"]
    if any(row["home"] == NOBODY and row["day"] == ends for row in before):
        return None, None  # the season is over and all of it is in
    # Today's games count in the site's standings as soon as they are over, so they are read too.
    if (games := _games(reader, season, starts, min(day, ends), teams)) is None:
        return None, None
    what = f"{BALLDONTLIE}'s table of standings"
    url = f"https://{BALLDONTLIE_HOST}/v1/standings?season={season[:4]}"
    theirs = reader.page(what, url, "", partial(pages.standings, season=season, teams=teams), keep=False)
    if theirs is None:
        return None, None
    counted = [game for game in games if game.stage != CUP_FINAL and not game.put_off]
    over = [Game(date.fromisoformat(one.day), one.home, one.away, one.winner) for one in counted if one.winner]
    if off := _differ(totals(over), theirs):
        reader.not_read.append(f"{BALLDONTLIE}'s results weren't used: {off}")
        return None, None
    last = min((date.fromisoformat(day) - timedelta(days=1)).isoformat(), ends)
    if waiting := sorted((one for one in counted if not one.winner and one.day <= last), key=lambda one: one.day):
        for one in waiting:
            if one.day < last:  # yesterday's can still be on when the job runs early
                about = f"{one.away} at {one.home} on {one.day}"
                reader.not_read.append(
                    f"{BALLDONTLIE} still has {about} as not finished, so our results stop before it"
                )
        last = (date.fromisoformat(waiting[0].day) - timedelta(days=1)).isoformat()
    now = [{"day": str(g.day), "home": g.home, "away": g.away, "winner": g.winner} for g in over if str(g.day) <= last]
    if not now:
        return None, None
    ended = {"day": last, "home": NOBODY, "away": NOBODY, "winner": NOBODY}
    old = [row for row in before if season_of(date.fromisoformat(row["day"])) == season]
    rows = [row | {"source": LINK} for row in [*sorted(now, key=lambda row: (row["day"], row["home"])), ended]]
    return _text(rows), {"source": BALLDONTLIE, "link": LINK, "through": last} | _changes(old, now)


def _games(reader, season: str, since: str, until: str, teams: Collection[str]) -> list[pages.GameSaid] | None:
    """Every game between two days. None if any part of the list can't be used."""
    what, found, after = f"{BALLDONTLIE}'s list of results", {}, ""
    for _ in range(MOST_PARTS):
        url = f"{LINK}?seasons[]={season[:4]}&start_date={since}&end_date={until}&per_page=100"
        url += f"&cursor={after}" if after else ""
        part = reader.page(what, url, "", partial(pages.games, season=season, teams=teams), keep=False)
        if part is None:
            return None
        found |= {game.id: game for game in part.games}
        if not (after := part.next):
            break
    try:
        if after:
            raise pages.Changed(f"it goes on after {MOST_PARTS} parts")
        playing = [(one.day, team) for one in found.values() if one.winner for team in (one.home, one.away)]
        if len(set(playing)) < len(playing):
            raise pages.Changed("a team has two games on one day")
    except pages.Changed as error:
        reader.not_read.append(f"{what} wasn't used: {error}")
        return None
    return list(found.values())


def _differ(ours: dict[str, tuple[int, int]], theirs: dict[str, tuple[int, int]]) -> str:
    """The teams whose games don't add up to the site's own standings."""
    off = [
        "{} are {}-{} by its games and {}-{} in its standings".format(team, *ours.get(team, (0, 0)), *record)
        for team, record in sorted(theirs.items())
        if ours.get(team, (0, 0)) != record
    ]
    return ", ".join(off)


def _changes(old: list[dict], now: list[dict]) -> dict[str, list[dict]]:
    def who(row: dict) -> tuple[str, str, str]:
        return row["day"], row["home"], row["away"]

    had = {who(row): row["winner"] for row in old if row["home"] != NOBODY}
    has = {who(row) for row in now}
    return {
        "new": [row for row in now if who(row) not in had],
        "corrected": [row for row in now if had.get(who(row), row["winner"]) != row["winner"]],
        "gone": [" ".join(one) for one in had if one not in has],
    }


def _rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text, newline="")))


def _text(rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()
