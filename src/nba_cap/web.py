"""Read a page from one of the five sites the daily job uses. Nothing else in the job goes online.

It reads each site's robots.txt first, waits between pages, and refuses every other site, even after a redirect.
"""

import http.client
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

LOG_HOST, NEWS_HOST = "stats.nba.com", "www.hoopsrumors.com"
CAPSHEETS_HOST, BALLDONTLIE_HOST = "www.capsheets.com", "api.balldontlie.io"
TEAMS_HOST = "www.nba.com"  # every team's own news page
HOSTS = (LOG_HOST, NEWS_HOST, CAPSHEETS_HOST, BALLDONTLIE_HOST, TEAMS_HOST)
NAME = "daily-data-reader"  # who we say we are
PACE = 3  # seconds between two pages of a site. Capsheets sent waiting pages at 2
PAUSE = 10  # seconds before the one second try
BIGGEST = 50 * 1024**2  # bytes
WAITING = "window.location.reload"  # a page that only says to load it again


class NotRead(Exception):
    """The page couldn't be read, or we may not read it."""


class NotFound(NotRead):
    """The site is up and has no such page."""


class Moved(NotRead):
    """The site sent us to another address, which we didn't follow."""

    def __init__(self, to: str) -> None:
        super().__init__(f"it sent us to {to}")
        self.to = to


class OnlyRobots(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only for a robots.txt. Anywhere else it could lead to a page we may not read."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        here, there = urlsplit(req.full_url), urlsplit(newurl)
        # The log's site keeps its robots.txt on the league's main site.
        same = there.hostname == here.hostname or (here.hostname, there.hostname) == (LOG_HOST, TEAMS_HOST)
        robots = here.path == "/robots.txt" and there.path.endswith("/robots.txt")
        if there.scheme != "https" or not same or not robots:
            raise Moved(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> tuple[int, str]:
    """The status and the text."""
    request = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; {NAME}/1.0)"})
    try:
        with urllib.request.build_opener(OnlyRobots).open(request, timeout=60) as answer:
            body = answer.read(BIGGEST + 1)
            if len(body) > BIGGEST:
                raise NotRead("it's far too big")
            if answer.length:
                raise NotRead("it was cut off")
            return answer.status, body.decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise NotRead(f"it can't be reached: {error}") from None


def _for_us(robots: str) -> list[str]:
    """The rules for everyone or for us, from every group. Python's parser can drop a second group for the same readers,
    and Hoops Rumors has two."""
    found, agents, naming = [], set(), False
    for line in robots.splitlines():
        name, _, value = line.split("#")[0].partition(":")
        name, value = name.strip().lower(), value.strip()
        if name == "user-agent":
            agents = {*(agents if naming else ()), value.lower()}
        elif name and agents & {"*", NAME}:
            found.append(f"{name}: {value}")
        naming = name == "user-agent" or (naming and not name)
    return found


class Web:
    def __init__(
        self,
        get: Callable[[str], tuple[int, str]] = download,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.get, self.sleep, self.clock = get, sleep, clock
        self.last: dict[str, float] = {}
        self.rules: dict[str, tuple[RobotFileParser | None, float] | NotRead] = {}

    def read(self, url: str) -> str:
        site = urlsplit(url)
        if site.scheme != "https" or site.hostname not in HOSTS:
            raise NotRead(f"the job may not read {site.hostname}")
        if site.hostname not in self.rules:
            try:
                self.rules[site.hostname] = self._robots(site.hostname)
            except NotRead as error:
                self.rules[site.hostname] = NotRead(f"its robots.txt can't be read: {error}")
        if isinstance(found := self.rules[site.hostname], NotRead):  # don't keep asking a site that is down
            raise found
        rules, pace = found
        if rules and not rules.can_fetch(NAME, url):
            raise NotRead("its robots.txt says not to")
        status, text = self._twice(url, site.hostname, pace)
        if status != 200:
            raise (NotFound if status == 404 else NotRead)(f"it answered {status}")
        return text

    def _twice(self, url: str, host: str, pace: float) -> tuple[int, str]:
        """A site that is briefly down, or asks us to load the page again, gets one more try."""
        try:
            return self._once(url, host, pace)
        except NotRead:
            self.sleep(PAUSE)
            return self._once(url, host, pace)

    def _once(self, url: str, host: str, pace: float) -> tuple[int, str]:
        """The page, or a status that trying again won't change."""
        status, text = self._after_a_wait(url, host, pace)
        if status >= 500:
            raise NotRead(f"it answered {status}")
        if status == 200 and WAITING in text[:5000]:
            raise NotRead("it only said to try again later")
        return status, text

    def _after_a_wait(self, url: str, host: str, pace: float) -> tuple[int, str]:
        if host in self.last and (left := self.last[host] + pace - self.clock()) > 0:
            self.sleep(left)
        try:
            return self.get(url)
        finally:
            self.last[host] = self.clock()

    def _robots(self, host: str) -> tuple[RobotFileParser | None, float]:
        """The rules and seconds between pages. By the standard (RFC 9309, 2.3.1), a robots.txt that answers 400 to 499
        means there are no rules, and one that can't be reached means stay away."""
        status, text = self._twice(f"https://{host}/robots.txt", host, PACE)
        if 400 <= status < 500:
            return None, PACE
        if status != 200 or "<html" in text.lower():
            raise NotRead(f"it answered {status} with something else")
        rules = RobotFileParser()
        rules.parse(["User-agent: *", *_for_us(text)])
        delays = [float(delay) for delay in re.findall(r"(?im)^\s*crawl-delay:\s*(\d+(?:\.\d+)?)", text)]
        return rules, max([PACE, *delays])
