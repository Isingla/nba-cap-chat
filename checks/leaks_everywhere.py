"""Look for private words and keys in everything the public repo shows, not only today's files.

`checks/leaks.py` reads the files as they are now. This also reads every old version of every file, file and branch
names, commit messages, the text of issues, pull requests, reviews and comments with old titles and earlier edits, and
the titles of GitHub's runs. Names of deleted branches count too.

Run it on the Mac, where `.private-words` is. It needs `gh` signed in, and it changes nothing. It prints counts only.
`--where` adds the places, with the word itself blanked out, for reading on the Mac and nowhere else.
"""

import json
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from files import ROOT
from leaks import PAID_DATA, checks_for, private_words

REPO = "Isingla/nba-cap-chat"
NO_COMMIT = "0" * 40
NOT_TEXT = "file version that isn't plain text, so open it yourself"
EDITS = """query($ids: [ID!]!) { nodes(ids: $ids) { id ... on Comment {
  userContentEdits(first: 100) { totalCount nodes { diff } } } } }"""

Text = tuple[str, str, str]  # the kind of place, the exact place, and what it says


def run(*args: str, cwd: Path | None = None, feed: bytes | None = None) -> bytes:
    """Stop on any failure, so a source that couldn't be read never looks clean."""
    return subprocess.run(args, cwd=cwd, input=feed, capture_output=True, check=True).stdout


def api(path: str) -> list[dict]:
    pages = json.loads(run("gh", "api", "--paginate", "--slurp", f"repos/{REPO}/{path}"))
    return [item for page in pages for item in page]


def git_texts(repo: Path) -> list[Text]:
    """Every file version, file name, branch or tag name, and commit in a full copy of the repo."""
    texts = [
        ("branch or tag name", ref, ref)
        for ref in run("git", "for-each-ref", "--format=%(refname)", cwd=repo).decode().split()
    ]
    log = run("git", "log", "--all", "--format=%H%x1f%an <%ae> %cn <%ce>%n%B%x1e", cwd=repo).decode(errors="ignore")
    for entry in filter(None, (e.strip() for e in log.split("\x1e"))):
        commit, message = entry.split("\x1f")
        texts.append(("commit message", commit, message))
    names = {}
    for line in run("git", "rev-list", "--all", "--objects", cwd=repo).decode(errors="ignore").splitlines():
        sha, _, name = line.partition(" ")
        names.setdefault(sha, name)
    data = run("git", "cat-file", "--batch", cwd=repo, feed="\n".join(names).encode())
    at = 0
    while at < len(data):
        end = data.index(b"\n", at)
        sha, kind, size = data[at:end].decode().split()
        at = end + 1 + int(size) + 1
        if kind == "blob":
            content = data[end + 1 : at - 1]
            texts.append(("file version", f"{sha} {names[sha]}", content.decode(errors="ignore")))
            if b"\0" in content:
                texts.append((NOT_TEXT, f"{sha} {names[sha]}", ""))
        elif kind == "tag":
            texts.append(("branch or tag name", sha, data[end + 1 : at - 1].decode(errors="ignore")))
    every_name = run("git", "log", "--all", "-m", "--root", "--name-only", "--format=", "-z", cwd=repo).decode(
        errors="ignore"
    )
    texts += [("file name", name, name) for name in sorted(set(every_name.split("\0"))) if name.strip()]
    return texts


def copy_repo(folder: Path) -> Path:
    """A full copy, with pull request commits and what was on branches before they were deleted or overwritten."""
    copy = folder / "copy.git"
    run("git", "clone", "--quiet", "--mirror", f"https://github.com/{REPO}.git", str(copy))
    gone = {
        a["before"] for a in api("activity?per_page=100") if a["activity_type"] in ("force_push", "branch_deletion")
    }
    wanted = [f"{sha}:refs/gone/{sha}" for sha in gone - {NO_COMMIT}]
    if wanted:
        run("git", "fetch", "--quiet", "origin", *wanted, cwd=copy)
    return copy


def github_texts() -> list[Text]:
    """Issues, pull requests, reviews and comments, with their titles and earlier edits."""
    issues = api("issues?state=all&per_page=100")
    written = [("issue or pull request", i) for i in issues]
    asks = [("comment", f"{kind}comments?per_page=100") for kind in ("issues/", "pulls/", "")]
    asks += [("review", f"pulls/{i['number']}/reviews?per_page=100") for i in issues if "pull_request" in i]
    with ThreadPoolExecutor(8) as pool:
        for (kind, _), answer in zip(asks, pool.map(lambda ask: api(ask[1]), asks), strict=True):
            written += [(kind, item) for item in answer]
    runs = json.loads(run("gh", "api", "--paginate", "--slurp", f"repos/{REPO}/actions/runs?per_page=100"))
    texts = [("run title", r["html_url"], r["display_title"]) for page in runs for r in page["workflow_runs"]]
    about = json.loads(run("gh", "api", f"repos/{REPO}"))
    words = [about["description"] or "", about["homepage"] or "", *about["topics"]]
    texts.append(("repo description", REPO, "\n".join(words)))
    branches = {a["ref"] for a in api("activity?per_page=100")}
    branches |= {pull[end]["ref"] for pull in api("pulls?state=all&per_page=100") for end in ("head", "base")}
    texts += [("branch or tag name", name, name) for name in sorted(branches)]
    texts += [(kind, w["html_url"], f"{w.get('title') or ''}\n{w.get('body') or ''}") for kind, w in written]
    for event in api("issues/events?per_page=100"):
        if event["event"] == "renamed":
            texts.append(("old title", event["issue"]["html_url"], event["rename"]["from"]))
    for kind, path in {"label": "labels", "milestone": "milestones?state=all", "release": "releases"}.items():
        for item in api(path):
            words = [item.get(k) or "" for k in ("name", "title", "description", "body")]
            texts.append((kind, item["url"], "\n".join(words)))
    links = {w["node_id"]: w["html_url"] for _, w in written}
    ids = list(links)
    for start in range(0, len(ids), 50):
        asked = [x for i in ids[start : start + 50] for x in ("-f", f"ids[]={i}")]
        for node in json.loads(run("gh", "api", "graphql", "-f", f"query={EDITS}", *asked))["data"]["nodes"]:
            edits = node["userContentEdits"] or {"totalCount": 0, "nodes": []}
            if edits["totalCount"] > len(edits["nodes"]):
                raise RuntimeError(f"{links[node['id']]} has more edits than this can read")
            texts += [("earlier edit", links[node["id"]], e["diff"] or "") for e in edits["nodes"]]
    return texts


def search(texts: list[Text], words: list[str]) -> list[tuple[str, str, str]]:
    """What was found, as the problem, the kind of place, and the exact place with the find blanked out."""
    found = []
    checks = checks_for(words)
    for kind, place, text in texts:
        for _, pattern in checks:
            place = pattern.sub("[...]", place)
        found += [(name, kind, place) for name, pattern in checks if pattern.search(text)]
        if kind == "file name" and PAID_DATA.search(Path(text).name):
            found.append(("paid EPM data file", kind, place))
    return found


def main() -> int:
    words = private_words(ROOT)
    if not words:
        print("NOT CHECKED: there is no .private-words list here, or it's empty. Run this on the Mac")
        return 2
    with tempfile.TemporaryDirectory() as folder:
        with ThreadPoolExecutor(2) as pool:
            from_git = pool.submit(lambda: git_texts(copy_repo(Path(folder))))
            from_github = pool.submit(github_texts)
            texts = from_git.result() + from_github.result()
    for kind, count in Counter(kind for kind, _, _ in texts).items():
        print(f"read {count} x {kind}")
    found = search(texts, words)
    for (name, kind), count in Counter((name, kind) for name, kind, _ in found).items():
        print(f"FOUND {name} in {count} x {kind}")
    if "--where" in sys.argv:
        print("\n".join(f"{name}: {place}" for name, _, place in found))
    print(f"{len(found)} found" if found else "nothing found")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
