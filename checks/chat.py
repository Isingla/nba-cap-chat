"""The chat gives the same answers as the command line, asked over a real connection like the page asks it.

Each trade in chat_questions.json is asked both ways, and the two answers have to be the same down to every number. The
trick questions have to come back without a verdict. Until the AI is there (#252), a stand-in reads the questions, so
this says nothing yet about how well an AI reads them.
"""

import json
import subprocess
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from files import ROOT

sys.path.insert(0, str(ROOT / "src"))
from nba_cap.chat import EXAMPLES  # noqa: E402
from nba_cap.chat_server import serve, site  # noqa: E402
from nba_cap.cli import MADE_UP_LEAGUE  # noqa: E402
from nba_cap.data import load  # noqa: E402

QUESTIONS = json.loads(Path(__file__).with_name("chat_questions.json").read_text(encoding="utf-8"))


def asked(port: int, message: str) -> dict:
    """The one answer that came back for a message."""
    body = json.dumps({"message": message}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/ask", body, {"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # this computer needs no proxy
    with opener.open(request, timeout=60) as said:
        lines = [line.removeprefix("data: ") for line in said.read().decode().split("\n\n") if line]
    parts = [json.loads(line) for line in lines if line != "[DONE]"]
    (answers,) = [part["data"] for part in parts if part["type"] == "data-answer"]
    (one,) = answers["answers"]
    return one


def typed(words: list[str]) -> dict:
    command = [sys.executable, "-m", "nba_cap.cli", "trade", *words, "--json", "--data", str(MADE_UP_LEAGUE)]
    code = "import sys; from nba_cap.cli import main; sys.exit(main(sys.argv[1:]))"
    run = subprocess.run([command[0], "-c", code, *command[3:]], capture_output=True, text=True, cwd=ROOT)
    return json.loads(run.stdout)


def wrong_with(port: int, trade: dict) -> str | None:
    answer, same = asked(port, trade["asks"])["answer"], typed(trade["typed"])
    if answer != same:
        return f"{trade['asks']} The chat and the command line gave different answers"
    found = same["moves"][0]["verdict"] if same["moves"] else "no verdict"
    return None if found == trade["verdict"] else f"{trade['asks']} It is {found}, and should be {trade['verdict']}"


def main() -> int:
    server = serve(0, site(load(MADE_UP_LEAGUE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port
    with ThreadPoolExecutor(4) as pool:
        wrong = [one for one in pool.map(lambda trade: wrong_with(port, trade), QUESTIONS["trades"]) if one]
        tricks = pool.map(lambda message: (message, asked(port, message)), QUESTIONS["no_verdict"])
        for message, one in tricks:
            if one["result"] == "answered" or (one["answer"] or {}).get("moves"):
                wrong.append(f"{message} This got a verdict")
        for message, one in pool.map(lambda message: (message, asked(port, message)), EXAMPLES):
            if one["result"] != "answered":
                wrong.append(f"{message} The page offers this example and can't answer it")
    server.shutdown()
    if wrong:
        print("\n".join(wrong))
        return 1
    counts = len(QUESTIONS["trades"]), len(QUESTIONS["no_verdict"]), len(EXAMPLES)
    print("{} trades are the same as the command line, {} tricks got no verdict, {} examples work".format(*counts))
    print("NOT CHECKED YET: the 200 questions that test a real AI (#252)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
