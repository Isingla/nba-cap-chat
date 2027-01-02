"""The chat page's own server: the finished page, and the answers to what people type on it.

uv run python -m nba_cap.chat_server [--port 8000] [--data DATA]

It only uses what comes with Python, as a WSGI app, which Vercel can run too. It starts with the made-up league, also on
a computer that is set up for the real one. The answer is streamed the way Vercel's AI SDK reads it
(https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol), so the page sees each step when it starts.
"""

import argparse
import json
import mimetypes
import sys
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .chat import MOST_LETTERS, reply, start
from .cli import MADE_UP_LEAGUE, clock
from .data import League, load

PAGE = Path(__file__).resolve().parents[2] / "site" / "dist"
MOST_BYTES = 8 * MOST_LETTERS  # a letter can take several, and there is a little around the message
TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
YEAR = 365 * 24 * 60 * 60  # seconds a file is kept whose name changes when it does
SAFE = [
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
]
STREAM = [
    ("Content-Type", "text/event-stream; charset=utf-8"),
    ("Cache-Control", "no-store"),
    ("x-vercel-ai-ui-message-stream", "v1"),
]

type Start = Callable[..., object]
type App = Callable[[dict, Start], Iterable[bytes]]


class _Refused(Exception):
    def __init__(self, status: str, why: str) -> None:
        super().__init__(why)
        self.status, self.why = status, why


def site(league: League, page: Path = PAGE, now: Callable[[], datetime] = clock) -> App:
    """The whole site for one league. It reads the page's files once, so no address can reach any other file."""
    files = {f"/{path.relative_to(page).as_posix()}": path.read_bytes() for path in page.rglob("*") if path.is_file()}
    if "/index.html" in files:
        files["/"] = files["/index.html"]

    def app(environ: dict, start_response: Start) -> Iterable[bytes]:
        path, method = environ.get("PATH_INFO", "/"), environ["REQUEST_METHOD"]
        try:
            if path == "/api/ask":
                _only(method, "POST")
                message = _message(environ)
                start_response("200 OK", [*STREAM, *SAFE])
                return _stream(league, message, now())
            _only(method, "GET", "HEAD")
            if path == "/api/start":
                kind, body, keep = "application/json", json.dumps(start(league)).encode(), "no-store"
            elif path in files:
                name = "index.html" if path == "/" else path
                kind, body = TYPES.get(Path(name).suffix) or mimetypes.guess_type(name)[0], files[path]
                keep = f"public, max-age={YEAR}, immutable" if path.startswith("/assets/") else "no-cache"
            else:
                raise _Refused("404 Not Found", "There is nothing here")
        except _Refused as refused:
            kind, keep = "application/json", "no-store"
            body = json.dumps({"error": refused.why}).encode()
            start_response(refused.status, _headers(kind, body, keep))
            return [body]
        start_response("200 OK", _headers(kind, body, keep))
        return [b"" if method == "HEAD" else body]

    return app


def _headers(kind: str | None, body: bytes, keep: str) -> list[tuple[str, str]]:
    text = kind in ("text/html", "application/json", "text/javascript", "text/css")
    about = [("Content-Type", f"{kind or 'application/octet-stream'}{'; charset=utf-8' * text}")]
    return [*about, ("Content-Length", str(len(body))), ("Cache-Control", keep), *SAFE]


def _only(method: str, *allowed: str) -> None:
    if method not in allowed:
        raise _Refused("405 Method Not Allowed", f"Use {allowed[0]}")


def _message(environ: dict) -> str:
    """What was typed, from {"message": "..."}."""
    if environ.get("CONTENT_TYPE", "").partition(";")[0].strip().lower() != "application/json":
        raise _Refused("415 Unsupported Media Type", "Send it as JSON")
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        size = 0
    if size > MOST_BYTES:
        raise _Refused("413 Content Too Large", f"A message can have {MOST_LETTERS} letters")
    try:
        asked = json.loads(environ["wsgi.input"].read(size)) if size > 0 else None
    except (ValueError, RecursionError):
        asked = None
    message = asked.get("message") if isinstance(asked, dict) else None
    if not isinstance(message, str):
        raise _Refused("400 Bad Request", "There is no message in it")
    if len(message) > MOST_LETTERS:
        raise _Refused("413 Content Too Large", f"A message can have {MOST_LETTERS} letters")
    return message.encode("utf-8", "replace").decode()  # half a character can't be sent back


def _stream(league: League, message: str, now: datetime) -> Iterator[bytes]:
    yield _part({"type": "start"})
    try:
        for part in reply(league, message, now):
            if "step" in part:
                yield _part({"type": "data-step", "data": part["step"], "transient": True})
            else:
                yield _part({"type": "data-answer", "data": part["answer"]})
        yield _part({"type": "finish"})
    except Exception as problem:  # never what went wrong, and never a half answer
        print(f"An answer failed: {type(problem).__name__}", file=sys.stderr)
        yield _part({"type": "error", "errorText": "We couldn't work this out"})
    yield b"data: [DONE]\n\n"


def _part(part: dict) -> bytes:
    return f"data: {json.dumps(part, ensure_ascii=False)}\n\n".encode()


class _Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _Quiet(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        """Say nothing. What people ask isn't written down yet (#256)."""


def serve(port: int, app: App) -> WSGIServer:
    """A server on this computer only. Port 0 takes any free one."""
    return make_server("127.0.0.1", port, app, server_class=_Server, handler_class=_Quiet)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the chat page on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data", type=Path, default=MADE_UP_LEAGUE, help="without it: the made-up league")
    args = parser.parse_args()
    if not (PAGE / "index.html").exists():
        print("The page isn't built yet. Run: npm ci && npm run build, in site/", file=sys.stderr)
        return 1
    server = serve(args.port, site(load(args.data)))
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
