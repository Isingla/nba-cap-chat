"""Which pages the daily job may read, and how fast. Nothing here goes online."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request

import pytest

from nba_cap.web import Moved, NotFound, NotRead, OnlyRobots, Web, download

SHEET, ROBOTS = "https://www.capsheets.com/herons/", "https://www.capsheets.com/robots.txt"


class Site:
    """Answers for each page, in order, and a clock that only moves when the job waits."""

    def __init__(self, robots=(200, "User-agent: *\nDisallow:\n"), **pages):
        self.robots, self.pages, self.now, self.asked = robots, {SHEET: [(200, "fine")]} | pages, 0.0, []

    def get(self, url):
        self.asked.append((self.now, url))
        answer = self.robots if url.endswith("/robots.txt") else self.pages[url].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def sleep(self, seconds):
        self.now += seconds

    def read(self, url=SHEET):
        self.web = getattr(self, "web", None) or Web(self.get, self.sleep, lambda: self.now)
        return self.web.read(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.espn.com/nba/",
        "https://www.spotrac.com/nba/",
        "https://www.basketball-reference.com/contracts/",
        "http://www.capsheets.com/herons/",
        "https://www.capsheets.com.evil.example/",
        "https://evil.example/www.capsheets.com",
    ],
)
def test_no_other_site_is_ever_asked(url):
    site = Site()
    with pytest.raises(NotRead):
        site.read(url)
    assert site.asked == []


@pytest.mark.parametrize(
    "robots",
    [
        "User-agent: *\nDisallow: /herons/\n",
        "User-agent: *\nDisallow: /a\n\nUser-agent: * # all\nDisallow: /herons/\n",
        "User-agent: other\nUser-agent: *\n\nDisallow: /herons/\n",
        "User-agent: Daily-Data-Reader\nDisallow: /\n",
    ],
)
def test_robots_is_read_once_and_followed(robots):
    site = Site((200, robots))
    for _ in range(2):
        with pytest.raises(NotRead, match="robots"):
            site.read()
    assert [url for _, url in site.asked] == ["https://www.capsheets.com/robots.txt"]


@pytest.mark.parametrize("robots", [(404, ""), (403, "")])
def test_a_site_without_robots_can_be_read(robots):
    assert Site(robots).read() == "fine"


@pytest.mark.parametrize(
    "robots",
    [(500, ""), NotRead("down"), (200, "window.location.reload()"), (200, "<html>Welcome</html>")],
)
def test_a_site_whose_robots_is_down_is_left_alone(robots):
    site = Site(robots)
    for _ in range(2):
        with pytest.raises(NotRead, match="robots"):
            site.read()
    assert len(site.asked) <= 2 and SHEET not in [url for _, url in site.asked]


@pytest.mark.parametrize(
    ("robots", "seconds"), [("", 3), ("User-agent: *\nDisallow: /a\n\nUser-agent: * \nCrawl-delay: 7\n", 7)]
)
def test_the_wait_between_pages(robots, seconds):
    site = Site((200, robots), **{SHEET: [(200, "one"), (200, "two")]})
    assert [site.read(), site.read()] == ["one", "two"]
    times = [when for when, _ in site.asked]
    assert times == [0, seconds, 2 * seconds]


@pytest.mark.parametrize("first", [(503, ""), NotRead("down"), (200, "<script>window.location.reload();</script>")])
def test_one_more_try_after_a_pause(first):
    site = Site(**{SHEET: [first, (200, "fine")]})
    assert site.read() == "fine"
    assert site.asked[2][0] - site.asked[1][0] >= 10


@pytest.mark.parametrize(
    ("answers", "why"),
    [
        ([(503, ""), (503, "")], "503"),
        ([(200, "window.location.reload()")] * 2, "try again later"),
        ([(404, "")], "404"),  # asking again wouldn't help
        ([(402, "")], "402"),
    ],
)
def test_a_page_that_stays_away_is_not_read(answers, why):
    site = Site(**{SHEET: list(answers)})
    with pytest.raises(NotRead, match=why):
        site.read()
    assert site.pages[SHEET] == []


@pytest.mark.parametrize(("status", "missing"), [(404, True), (402, False), (403, False), (503, False)])
def test_a_page_that_is_not_there_is_told_apart_from_one_that_is_down(status, missing):
    with pytest.raises(NotRead) as error:
        Site(**{SHEET: [(status, "")] * 2}).read()
    assert isinstance(error.value, NotFound) == missing


def test_a_page_that_moved_says_where_to():
    with pytest.raises(Moved) as error:
        OnlyRobots().redirect_request(Request(SHEET), None, 301, "Moved", {}, "https://www.capsheets.com/b/")
    assert error.value.to == "https://www.capsheets.com/b/"


@pytest.mark.parametrize(
    ("page", "there", "allowed"),
    [
        (SHEET, "https://www.capsheets.com/private/", False),  # its robots.txt could say not to
        (ROBOTS, "https://www.capsheets.com/other/robots.txt", True),
        (ROBOTS, "https://www.capsheets.com/other/", False),
        (ROBOTS, "http://www.capsheets.com/robots.txt", False),
        ("https://stats.nba.com/robots.txt", "https://www.nba.com/stats/robots.txt", True),
        ("https://stats.nba.com/robots.txt", "https://www.nba.com/news", False),
        (ROBOTS, "https://www.hoopsrumors.com/robots.txt", False),
        (SHEET, "https://www.spotrac.com/", False),
    ],
)
def test_only_a_robots_file_may_send_us_on(page, there, allowed):
    def follow():
        return OnlyRobots().redirect_request(Request(page), None, 302, "Found", {}, there)

    if allowed:
        assert follow().full_url == there
    else:
        with pytest.raises(NotRead):
            follow()


@pytest.fixture
def answers():
    """A small site on this computer. It gives each path's bytes, and says they are longer for /cut."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = {"/good": "Dončić".encode(), "/odd": b"\xff\xfe", "/cut": b"half"}.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body or b"") + 100 * (self.path == "/cut")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_a_download_gives_the_status_and_the_text(answers):
    assert download(f"{answers}/good") == (200, "Dončić")
    assert download(f"{answers}/missing") == (404, "")


@pytest.mark.parametrize("path", ["odd", "cut"])
def test_a_download_that_is_not_whole_text_is_not_read(answers, path):
    with pytest.raises(NotRead):
        download(f"{answers}/{path}")


def test_a_site_that_is_gone_is_not_read(answers):
    with pytest.raises(NotRead):
        download("http://127.0.0.1:1/")


def test_rules_for_other_readers_are_not_ours():
    assert Site((200, "User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow:\n")).read() == "fine"
