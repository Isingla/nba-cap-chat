"""The chat page's server, asked over a real connection the way the page asks it."""

import json
import threading
from http.client import HTTPConnection

import pytest
from test_chat import SEVEN

from nba_cap import chat_server
from nba_cap.cli import MADE_UP_LEAGUE
from nba_cap.data import load


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    page = folder / "dist"
    (page / "assets").mkdir(parents=True)
    (page / "index.html").write_text("<!doctype html><title>AskGM</title>")
    (page / "assets" / "page.js").write_text("1")
    (folder / "secret.txt").write_text("not for anyone")
    running = chat_server.serve(0, chat_server.site(load(MADE_UP_LEAGUE), page))
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield running.server_port
    running.shutdown()
    running.server_close()


@pytest.fixture
def get(server):
    def run(path, method="GET", body=None, kind="application/json"):
        connection = HTTPConnection("127.0.0.1", server, timeout=20)
        connection.request(method, path, body, {"Content-Type": kind} if body is not None else {})
        answer = connection.getresponse()
        said = answer.read().decode()
        connection.close()
        return answer.status, said, answer.headers

    return run


def parts(said):
    *found, last = [line.removeprefix("data: ") for line in said.strip().split("\n\n")]
    assert last == "[DONE]"
    return [json.loads(one) for one in found]


def test_an_answer_comes_in_the_parts_the_page_reads(get, ask):
    message, typed = SEVEN["not legal"]
    status, said, headers = get("/api/ask", "POST", json.dumps({"message": message}))
    assert status == 200 and headers["x-vercel-ai-ui-message-stream"] == "v1" and headers["Cache-Control"] == "no-store"
    found = parts(said)
    assert [part["type"] for part in found] == ["start", "data-step", "data-step", "data-answer", "finish"]
    assert all(part["transient"] for part in found if part["type"] == "data-step")
    assert found[3]["data"]["answers"][0]["answer"] == ask("trade", *typed)


@pytest.mark.parametrize(
    ("body", "kind", "status"),
    [
        ('{"message": "%s"}' % ("a" * 501), "application/json", 413),
        ('{"message": "%s"}' % ("a" * 9000), "application/json", 413),
        ('{"message": 5}', "application/json", 400),
        ("[]", "application/json", 400),
        ("{", "application/json", 400),
        ("[" * 3000, "application/json", 400),
        ("", "application/json", 400),
        ('{"message": "hello"}', "text/plain", 415),  # so another site's form can't send one
    ],
)
def test_it_refuses_what_isnt_a_message(get, body, kind, status):
    got, said, _ = get("/api/ask", "POST", body, kind)
    assert got == status and [*json.loads(said)] == ["error"]


def test_half_a_character_doesnt_break_it(get):
    status, said, _ = get("/api/ask", "POST", '{"message": "Can the \\ud83d trade A to the Goats for B?"}')
    assert status == 200 and parts(said)[-1]["type"] == "finish"


def test_a_mistake_of_ours_is_one_plain_line(get, monkeypatch, capsys):
    def broken(*_):
        yield {"step": "Reading the question"}
        raise KeyError("something only we should see")

    monkeypatch.setattr(chat_server, "reply", broken)
    _, said, _ = get("/api/ask", "POST", '{"message": "hello"}')
    assert parts(said)[-1] == {"type": "error", "errorText": "We couldn't work this out"}
    assert "only we should see" not in said + capsys.readouterr().err


def test_the_start_has_the_day_of_the_data_and_the_examples(get):
    status, said, _ = get("/api/start")
    start = json.loads(said)
    assert status == 200 and start["data"] == {"as_of": "2026-12-26", "made_up": True}
    assert len(start["examples"]) >= 20 and start["most_letters"] == 500


@pytest.mark.parametrize(
    ("path", "kind"), [("/", "text/html"), ("/index.html", "text/html"), ("/assets/page.js", "text/javascript")]
)
def test_it_gives_the_page(get, path, kind):
    status, said, headers = get(path)
    assert status == 200 and said and headers["Content-Type"].startswith(kind)
    assert "default-src 'none'" in headers["Content-Security-Policy"]


@pytest.mark.parametrize(
    "path", ["/secret.txt", "/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/nothing"]
)
def test_it_gives_nothing_else(get, path):
    status, said, _ = get(path)
    assert status == 404 and "not for anyone" not in said


@pytest.mark.parametrize(("path", "method"), [("/api/ask", "GET"), ("/", "POST"), ("/api/start", "DELETE")])
def test_each_address_has_its_own_way_to_ask(get, path, method):
    assert get(path, method)[0] == 405


def test_several_people_can_ask_at_once(get):
    asked = {verdict: message for verdict, (message, _) in SEVEN.items()}
    found = {}

    def run(verdict):
        said = parts(get("/api/ask", "POST", json.dumps({"message": asked[verdict]}))[1])
        found[verdict] = said[3]["data"]["answers"][0]["answer"]["moves"][0]["verdict"]

    threads = [threading.Thread(target=run, args=(verdict,)) for verdict in asked]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert found == {verdict: verdict for verdict in asked}
