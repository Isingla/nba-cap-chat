"""The separate check's own way to the sites. It follows robots.txt, waits between pages and follows no redirects."""

import http.client
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

HOSTS = ("stats.nba.com", "www.nba.com", "www.hoopsrumors.com", "www.capsheets.com", "api.balldontlie.io")
NAME = "daily-data-checker"
WAIT = 3  # seconds between two pages of one site
MOST = 50 * 1000**2  # bytes


class Unread(Exception):
    """A page that can't be used, and why."""


class _Stay(urllib.request.HTTPRedirectHandler):
    """Only a robots.txt may send us on, and only to another robots.txt on these sites."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        there = urlsplit(newurl)
        ok = there.scheme == "https" and there.hostname in HOSTS and there.path.endswith("/robots.txt")
        if not ok or urlsplit(req.full_url).path != "/robots.txt":
            raise Unread(f"it sends us to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; {NAME}/1.0)"})
    try:
        with urllib.request.build_opener(_Stay).open(request, timeout=60) as page:
            body = page.read(MOST)
            if len(body) == MOST or page.length:
                raise Unread("only part of it came")
            return page.status, body.decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise Unread(f"no answer: {error}") from None


def rules_for_all(robots: str) -> list[tuple[str, str]]:
    """Every allow and disallow line that is for all readers or for this one. A file can have several such groups."""
    found, names, listing = [], set(), False
    for line in robots.splitlines():
        key, colon, value = (part.strip() for part in line.split("#")[0].partition(":"))
        key = key.lower()
        if not colon:
            continue
        if key == "user-agent":
            names = {value.lower()} | (names if listing else set())
        elif key in ("allow", "disallow") and value and names & {"*", NAME}:
            found.append((key, value))
        listing = key == "user-agent"
    return found


def allowed(rules: list[tuple[str, str]], url: str) -> bool:
    """The longest rule that fits decides, and allow wins a tie (RFC 9309, 2.2.2)."""
    parts = urlsplit(url)
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    fits = [
        (len(value), key == "allow")
        for key, value in rules
        if re.match(re.escape(value).replace(r"\*", ".*").replace(r"\$", "$"), path)
    ]
    return max(fits)[1] if fits else True


class Reader:
    def __init__(
        self, get: Callable[[str], tuple[int, str]] = get, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self.get, self.sleep = get, sleep
        self.asked: dict[str, float] = {}
        self.robots: dict[str, list[tuple[str, str]] | str] = {}  # or why it can't be read

    def _ask(self, url: str) -> tuple[int, str]:
        """One more try if the site is down for a moment or only says to load the page again."""
        host, answer = urlsplit(url).hostname, (0, "")
        for last in (False, True):
            self.sleep(max(0.0, self.asked.get(host, 0) + WAIT - time.monotonic()))
            try:
                answer = self.get(url)
            except Unread:
                if last:
                    raise
                continue
            finally:
                self.asked[host] = time.monotonic()
            if answer[0] < 500 and "window.location.reload" not in answer[1][:5000]:
                return answer
        raise Unread(f"it answered {answer[0]} and didn't give the page")

    def _may_read(self, host: str) -> list[tuple[str, str]]:
        if host not in self.robots:
            try:
                status, text = self._ask(f"https://{host}/robots.txt")
                if status == 200 and "<html" in text.lower():
                    raise Unread("it isn't one")
                if status != 200 and not 400 <= status < 500:  # 400 to 499 means that there are no rules (2.3.1.3)
                    raise Unread(f"it answered {status}")
                self.robots[host] = rules_for_all(text)
            except Unread as why:
                self.robots[host] = f"its robots.txt can't be read: {why}"
        if isinstance(found := self.robots[host], str):
            raise Unread(found)
        return found

    def read(self, url: str) -> str:
        host = urlsplit(url).hostname
        if not url.startswith("https://") or host not in HOSTS:
            raise Unread(f"{host} isn't one of our sites")
        if not allowed(self._may_read(host), url):
            raise Unread("its robots.txt says not to read it")
        status, text = self._ask(url)
        if status != 200:
            raise Unread(f"it answered {status}")
        return text
