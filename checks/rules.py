"""Fail if the rules list in rules/rules.json is incomplete, or a quote was never matched to its source.

python3 checks/rules.py                  check the list
python3 checks/rules.py --page           rewrite rules/README.md after changing the list
python3 checks/rules.py --match FOLDER   compare every quote with saved copies of the sources, and record what matched

FOLDER has a copies.json that maps each link to a text file and the day it was saved. The copies aren't ours, so they stay
out of this repo. rules/matched.json keeps a fingerprint of each quote that was found, so changing a quote without
matching it again fails, here and on GitHub.
"""

import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

from files import ROOT

COUNTS = {"now": 52, "later": 16, "skip": 13}
KINDS = {
    "salary cap",
    "apron",
    "luxury tax",
    "salary matching",
    "trade date",
    "trade",
    "draft pick",
    "roster",
    "signing",
    "extension",
    "waiver",
    "league",
}
TEXT_FIELDS = ["id", "name", "kind", "status", "season", "summary"]
RESULTS = {"agrees", "disagrees", "not done"}
LINK = re.compile(r"https://[\w.-]+\.\w+/\S*")
RULE_ID = re.compile(r"\b[A-Z]\d{1,2}\b")


def load(root: Path) -> list[dict]:
    return json.loads((root / "rules" / "rules.json").read_text())["rules"]


def plain(text: str) -> str:
    """Ignore only what differs between copies: quote marks, dashes, spaces and capitals."""
    for old, new in {"’": "'", "‘": "'", "“": '"', "”": '"'}.items():
        text = text.replace(old, new)
    return re.sub(r"[\s\-–—]+", "", text).lower()


def fingerprint(quote: dict) -> str:
    return hashlib.sha256(f"{quote['url']}\n{plain(quote['text'])}".encode()).hexdigest()[:16]


def is_season(text: str) -> bool:
    match = re.fullmatch(r"(\d{4})-(\d{2})", text)
    return bool(match) and (int(match[1]) + 1) % 100 == int(match[2])


def is_day(text: str) -> bool:
    try:
        return bool(date.fromisoformat(text))
    except ValueError:
        return False


def rule_problems(rule: dict, ids: set[str], matched: set[str], copied: set[str]) -> list[str]:
    found = [f"{field} is missing" for field in TEXT_FIELDS if not str(rule.get(field) or "").strip()]
    if not is_season(str(rule.get("season"))):
        found.append("season must look like 2026-27")
    if rule.get("kind") not in KINDS:
        found.append(f"kind must be one of: {', '.join(sorted(KINDS))}")
    if rule.get("status") not in COUNTS:
        found.append(f"status must be one of: {', '.join(COUNTS)}")
    if rule.get("status") in ("later", "skip") and not rule.get("why"):
        found.append("why is missing: say why it isn't built now")

    sources = (rule.get("sources") or []) + (rule.get("second_sources") or [])
    if not rule.get("sources"):
        found.append("sources is missing")
    if not all(s.get("name") and LINK.fullmatch(s.get("url") or "") for s in sources):
        found.append("a source has no name or no https link")

    quotes = rule.get("quotes") or []
    if bool(quotes) == bool(rule.get("no_quote")):
        found.append("quotes is missing: give an exact quote, or say why there is none in no_quote, not both")
    for quote in quotes:
        text = (quote.get("text") or "").strip()
        if not text:
            found.append("a quote is empty")
        elif quote.get("url") not in [s.get("url") for s in sources]:
            found.append(f'the link of the quote "{text[:50]}" isn\'t in its sources')
        elif quote.get("unmatched") and quote["url"] in copied:
            found.append(f'the quote "{text[:50]}" has a saved copy, so it must be matched. Remove "unmatched"')
        elif not quote.get("unmatched") and fingerprint(quote) not in matched:
            found.append(f'the quote "{text[:50]}" was not matched to its source. Run --match')

    second = rule.get("second_check") or {}
    if second.get("result") not in RESULTS:
        found.append(f"second_check needs a result: {', '.join(sorted(RESULTS))}")
    elif second["result"] == "not done" and not second.get("note"):
        found.append("second_check needs a note saying why it isn't done")
    elif second["result"] != "not done" and not is_day(second.get("date") or ""):
        found.append("second_check needs a date")

    mentioned = set(RULE_ID.findall(re.sub(r"https?://[^\s)]+", "", json.dumps({**rule, "quotes": [], "sources": []}))))
    found += [f"mentions {other}, which isn't on the list" for other in sorted(mentioned - ids)]
    return [f"{rule.get('id') or rule.get('name') or 'a rule'}: {problem}" for problem in found]


def problems(root: Path = ROOT) -> list[str]:
    listed = load(root)
    record_path = root / "rules" / "matched.json"
    recorded = json.loads(record_path.read_text())["sources"] if record_path.exists() else []
    matched = {quote for source in recorded for quote in source["quotes"]}
    copied = {source["url"] for source in recorded}
    ids = [rule.get("id") for rule in listed]
    found = [f"{i}: this id is used twice" for i in sorted({i for i in ids if i and ids.count(i) > 1})]
    counts = {status: sum(rule.get("status") == status for rule in listed) for status in COUNTS}
    if counts != COUNTS:
        found.append(f"the list has {say_counts(counts)}. It should have {say_counts(COUNTS)}")
    for rule in listed:
        found += rule_problems(rule, set(ids), matched, copied)
    page = root / "rules" / "README.md"
    if not found and (not page.exists() or page.read_text() != render(listed)):
        found.append("rules/README.md doesn't match rules.json. Run --page")
    return found


def say_counts(counts: dict) -> str:
    return ", ".join(f"{n} {status}" for status, n in counts.items())


def record(root: Path, copies: Path) -> list[str]:
    """Write rules/matched.json and return the quotes that weren't found."""
    missing, sources = [], []
    quotes = [(rule["id"], quote) for rule in load(root) for quote in rule.get("quotes") or []]
    for url, entry in sorted(json.loads((copies / "copies.json").read_text()).items()):
        raw = (copies / entry["file"]).read_bytes()
        source = plain(raw.decode())
        here = [(i, q) for i, q in quotes if q.get("url") == url]
        missing += [f'{i}: not in {url}: "{q["text"]}"' for i, q in here if plain(q["text"]) not in source]
        good = sorted({fingerprint(q) for _, q in here if plain(q["text"]) in source})
        digest = hashlib.sha256(raw).hexdigest()
        if good:
            sources.append({"url": url, "saved": entry["saved"], "copy_sha256": digest, "quotes": good})
    (root / "rules" / "matched.json").write_text(json.dumps({"sources": sources}, indent=2) + "\n")
    return missing


def links(sources: list[dict]) -> str:
    return "; ".join(f"[{s['name']}]({s['url']})" for s in sources)


def render_rule(rule: dict) -> str:
    lines = [f"### {rule['id']}. {rule['name']}", "", rule["summary"], ""]
    lines.append(f"- **Kind:** {rule['kind']}. **Season:** {rule['season']}")
    if rule.get("why"):
        lines.append(f"- **Why {rule['status']}:** {rule['why']}")
    if rule.get("figures"):
        lines.append(f"- **Numbers for {rule['season']}:** {rule['figures']}")
    lines += [f"- {detail}" for detail in rule.get("details") or []]
    if rule.get("example"):
        lines.append(f"- **Example:** {rule['example']}")
    if rule.get("must_block"):
        lines.append(f"- **Not legal:** {rule['must_block']}")
    for quote in rule.get("quotes") or []:
        about = f" ({quote['about']})" if quote.get("about") else ""
        note = f" *Not compared with a saved copy: {quote['unmatched']}*" if quote.get("unmatched") else ""
        lines.append(f'- **Quote{about}:** "{quote["text"]}" ([source]({quote["url"]})){note}')
    if rule.get("no_quote"):
        lines.append(f"- **No quote:** {rule['no_quote']}")
    lines.append(f"- **Source:** {links(rule['sources'])}")
    if rule.get("second_sources"):
        lines.append(f"- **Second source:** {links(rule['second_sources'])}")
    lines += [f"- **Not confirmed:** {text}" for text in rule.get("not_confirmed") or []]
    second = rule["second_check"]
    parts = [second["result"], second.get("date"), second.get("note")]
    lines.append(f"- **Blind second answer:** {'. '.join(p for p in parts if p)}")
    return "\n".join(lines)


HEADINGS = {"now": "Build now", "later": "Build later", "skip": "Skip"}


def render(listed: list[dict]) -> str:
    counts = say_counts({status: sum(rule["status"] == status for rule in listed) for status in COUNTS})
    unsure = [rule for rule in listed if rule.get("not_confirmed")]
    out = [
        "<!-- Made from rules.json by `python3 checks/rules.py --page`. Change rules.json, not this page. -->",
        "# The rules we use",
        f"{len(listed)} NBA rules on trades, signings and free agency: {counts}. Each has its source and, where one "
        "exists, the exact words. This is our own summary, not the league's or legal advice.",
        "Quotes from the CBA and the by-laws were compared word for word with a saved copy, ignoring only capitals, "
        'spaces, dashes and the style of quote marks. "Blind second answer" means that someone who had not seen ours '
        "worked the rule out again.",
        "The CBA links go to a public web copy of the CBA, not an official site. On 2026-12-29 every quote "
        "from it but one, a table row in T4, was also found in the official PDF. Some rules come from the 2019 copy of the league's by-laws, the newest we could read.",
        "## Not fully confirmed",
        "\n".join(f"- **{r['id']}. {r['name']}:** {' '.join(r['not_confirmed'])}" for r in unsure) or "None",
    ]
    for status, heading in HEADINGS.items():
        out.append(f"## {heading}")
        out += [render_rule(rule) for rule in listed if rule["status"] == status]
    return "\n\n".join(out) + "\n"


def write_page(root: Path = ROOT) -> None:
    (root / "rules" / "README.md").write_text(render(load(root)))


def main(args: list[str]) -> int:
    if args[:1] == ["--match"] and len(args) == 2:
        found = record(ROOT, Path(args[1]))
    elif args == ["--page"]:
        write_page()
        found = []
    elif args:
        print(__doc__)
        return 2
    else:
        found = problems()
        for rule in load(ROOT):
            if (rule.get("second_check") or {}).get("result") == "disagrees":
                print(f"NEEDS PERSON: {rule['id']}: {rule['second_check'].get('note', 'the two answers disagree')}")
    print("\n".join(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
