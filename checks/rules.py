"""Fail if the rules list in rules/rules.json is incomplete, or a quote was never matched to its source.

It also checks our own calls on unclear rules (each rule's "leans") and how they turned out (rules/scorecard.json), and
what the official CBA settles by itself (each rule's "outright"). That needs a second reader who called the passage
outright too. Without one it fails, so nothing in the code can be firm on the CBA alone without it.

python3 checks/rules.py                  check the list
python3 checks/rules.py --page           rewrite rules/README.md after changing the list
python3 checks/rules.py --match FOLDER   compare every quote with saved copies of the sources, and record what matched

FOLDER has a copies.json that maps each link to a text file and the day it was saved. The copies aren't ours, so they
stay out of this repo. rules/matched.json keeps a fingerprint of each quote that was found, so changing a quote without
matching it again fails, here and on GitHub.
"""

import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

from files import ROOT

sys.path.insert(0, str(ROOT / "src"))

from nba_cap.facts import fill  # noqa: E402

COUNTS = {"now": 64, "later": 9, "skip": 12}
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
LEAN_LINK = re.compile(r"https?://[\w.-]+\.\w+/\S*")  # one old guide only answers without the s
LEANS = {"legal", "not legal"}
CALLS = {f"we say {lean}" for lean in LEANS}
THE_CBA = "https://atlhawksfanatic.github.io/"  # a public copy of it. Guides, by-laws and the NBA's summaries aren't it
QUESTION_ID = re.compile(r"\"([A-Z]\d{1,2}(?:-[a-z0-9]+)+)\"")
RULE_ID = re.compile(r"\b[A-Z]\d{1,2}\b")
NAMED_IN_CODE = re.compile(r"""["']([A-Z]\d{1,2})["']""")
LONGEST_EXPLANATION = 420  # letters, about five lines on a phone
NEVER_ON_SCREEN = re.compile(  # CONTEXT.md
    r"\b(exceptions?|hard[- ]capp?(?:ed|s)?|cap space|repeaters?|cap holds?|dead cap|mle|tpe|dpe|salary-matching)\b",
    re.I,
)
TYPED_AMOUNT = re.compile(r"\$\s?\d|\d,\d{3}|\d{5}|\b(thousand|million)\b", re.I)
NOT_CONFIRMED = re.compile(r"(?:n't|\bnot)\b[^.]{0,20}\bconfirmed\b")


def load(root: Path) -> list[dict]:
    return json.loads((root / "rules" / "rules.json").read_text())["rules"]


def amounts_by_season(root: Path) -> dict:
    path = root / "rules" / "figures.json"
    return json.loads(path.read_text()) if path.exists() else {}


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


def lean_problems(rule_id: str, lean: dict) -> list[str]:
    """Our own call on an unclear rule. It needs both sides, and a second check that didn't see ours and leans the same
    way."""
    found = side_problems(rule_id, lean, "leans")
    if "agreed" not in lean or (lean["agreed"] is not None and not is_day(str(lean["agreed"]))):
        found.append("agreed must be the day Ishaan agreed to it, or null while it's switched off")
    return [f"lean {lean.get('id')}: {problem}" for problem in found]


def likely_problems(rule_id: str, likely: dict) -> list[str]:
    """A reading that a source backs outright, with something against it. The answer is then "likely legal"."""
    found = side_problems(rule_id, likely, "likely")
    found += [] if str(likely.get("sure_way") or "").strip() else ["sure_way is missing"]
    return [f"likely {likely.get('id')}: {problem}" for problem in found]


def outright_problems(rule_id: str, point: dict, matched: set[str], copied: set[str]) -> list[str]:
    """What the CBA says outright, which is enough for a firm answer by itself. It needs the article, its exact words,
    and a second reader who hadn't seen our answer and called it outright too."""
    found = [f"{part} is missing" for part in ("question", "says") if not str(point.get(part) or "").strip()]
    if not re.fullmatch(rf"{re.escape(rule_id)}(-[a-z0-9]+)+", str(point.get("id"))):
        found.append(f"id must look like {rule_id}-unused-option")
    if not str(point.get("article") or "").startswith("Article "):
        found.append("article must name where the CBA says it, such as Article VII 6(j)(7)")
    quotes = point.get("quotes") or []
    if not quotes:
        found.append("quotes is missing: give the CBA's exact words")
    if not all(str(link).startswith(THE_CBA) for link in [point.get("url"), *(q.get("url") for q in quotes)]):
        found.append("every link has to be to the CBA itself. Nothing else is enough alone")
    found += [problem for quote in quotes if (problem := quote_problem(quote, matched, copied))]
    second = point.get("second_reader") or {}
    if second.get("result") != "outright" or not is_day(str(second.get("date") or "")):
        found.append("no second reader called it outright, with a date. Then it can only be likely")
    return [f"outright {point.get('id')}: {problem}" for problem in found]


def quote_problem(quote: dict, matched: set[str], copied: set[str]) -> str | None:
    text = (quote.get("text") or "").strip()
    if not text:
        return "a quote is empty"
    if quote.get("unmatched") and quote["url"] in copied:
        return f'the quote "{text[:50]}" has a saved copy, so it must be matched. Remove "unmatched"'
    if not quote.get("unmatched") and fingerprint(quote) not in matched:
        return f'the quote "{text[:50]}" was not matched to its source. Run --match'
    return None


def code_problems(root: Path, listed: list[dict]) -> list[str]:
    """Every question the code names has to be on the list, and everything the CBA settles has to be used in it."""
    asked = {name for file in (root / "src").rglob("*.py") for name in QUESTION_ID.findall(file.read_text())}
    known = {one["id"] for rule in listed for kind in ("leans", "likely", "outright") for one in rule.get(kind, [])}
    settled = {one["id"] for rule in listed for one in rule.get("outright", [])}
    found = [f"{name}: the code names this question, but rules.json doesn't have it" for name in sorted(asked - known)]
    return found + [f"outright {name}: nothing in the code uses it" for name in sorted(settled - asked)]


def side_problems(rule_id: str, lean: dict, field: str) -> list[str]:
    """What is wrong with either kind. field is where it says which way it goes."""
    found = [f"{part} is missing" for part in ("question", "would_settle") if not str(lean.get(part) or "").strip()]
    if not re.fullmatch(rf"{re.escape(rule_id)}(-[a-z0-9]+)+", str(lean.get("id"))):
        found.append(f"id must look like {rule_id}-two-groups")
    if lean.get(field) not in LEANS:
        found.append(f"{field} must be one of: {', '.join(sorted(LEANS))}")
    for side in ("for", "against"):
        said = lean.get(side) or []
        if not said or not all(str(one.get("text") or "").strip() for one in said):
            found.append(f"{side} is missing")
        if not all(LEAN_LINK.fullmatch(one["url"]) for one in said if "url" in one):
            found.append(f"a link in {side} isn't one")
    second = lean.get("second_check") or {}
    if second.get(field) not in LEANS or second[field] != lean.get(field):
        found.append("the second check doesn't lean the same way, so it has to stay can't tell. Take the lean out")
    elif not is_day(second.get("date") or ""):
        found.append("its second_check needs a date")
    return found


def scorecard_problems(card: dict) -> list[str]:
    """How our own calls turned out. It starts empty."""
    found = []
    for i, call in enumerate(card.get("calls", []), 1):
        said = [f"{field} is missing" for field in ("question", "settled_by") if not str(call.get(field) or "").strip()]
        if call.get("call") not in CALLS:
            said.append(f"call must be one of: {', '.join(sorted(CALLS))}")
        days = [str(call.get(day) or "") for day in ("called", "settled")]
        if not all(map(is_day, days)) or days[0] > days[1]:
            said.append("called and settled must be days, in that order")
        if not isinstance(call.get("right"), bool):
            said.append("right must be true or false")
        found += [f"rules/scorecard.json, call {i}: {problem}" for problem in said]
    return found if "calls" in card else ["rules/scorecard.json: calls is missing"]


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
        if text and quote.get("url") not in [s.get("url") for s in sources]:
            found.append(f'the link of the quote "{text[:50]}" isn\'t in its sources')
        elif problem := quote_problem(quote, matched, copied):
            found.append(problem)

    second = rule.get("second_check") or {}
    if second.get("result") not in RESULTS:
        found.append(f"second_check needs a result: {', '.join(sorted(RESULTS))}")
    elif second["result"] == "not done" and not second.get("note"):
        found.append("second_check needs a note saying why it isn't done")
    elif second["result"] != "not done" and not is_day(second.get("date") or ""):
        found.append("second_check needs a date")

    for lean in rule.get("leans", []):
        found += lean_problems(str(rule.get("id")), lean)
    for likely in rule.get("likely", []):
        found += likely_problems(str(rule.get("id")), likely)
    for point in rule.get("outright", []):
        found += outright_problems(str(rule.get("id")), point, matched, copied)
    mentioned = set(RULE_ID.findall(re.sub(r"https?://[^\s)]+", "", json.dumps({**rule, "quotes": [], "sources": []}))))
    found += [f"mentions {other}, which isn't on the list" for other in sorted(mentioned - ids)]
    return [f"{rule.get('id') or rule.get('name') or 'a rule'}: {problem}" for problem in found]


def explained_ids(root: Path, listed: list[dict]) -> set[str]:
    """The rules a trade or signing answer can name: every one we build now, and any other that the answers' code names.

    The daily job's code and the separate check are left out, because their rules never reach an answer.
    """
    code = [path for path in (root / "src" / "nba_cap").glob("*.py") if not path.name.startswith("daily")]
    named = {found for path in code for found in NAMED_IN_CODE.findall(path.read_text())}
    points = ("leans", "likely", "outright")  # an answer can rest on one
    rests = {rule.get("id") for rule in listed if any(rule.get(kind) for kind in points)}
    return {str(rule.get("id")) for rule in listed if rule.get("status") == "now" or rule.get("id") in named | rests}


def on_screen(rule: dict) -> str:
    """The name the site shows, as facts.screen_name() gives it."""
    return str(rule.get("screen_name") or rule.get("name") or "")


def explanation_problems(rule: dict, amounts: dict | None) -> list[str]:
    """What is wrong with the plain words an answer shows for this rule."""
    explanation = rule["explanation"]
    text, found = str(explanation.get("text") or "").strip(), []
    if not text:
        return ["explanation is missing"]
    if not 1 <= len(re.findall(r"[.?!](?=\s+[A-Z](?!T\b)|$)", text)) <= 3:
        found.append("explanation must be one to three sentences")
    if len(text) > LONGEST_EXPLANATION:
        found.append(f"explanation is too long: {len(text)} letters, and {LONGEST_EXPLANATION} is the most")
    for word in NEVER_ON_SCREEN.findall(text):
        found.append(f'explanation says "{word}", which we never say on screen. See CONTEXT.md')
    for other in RULE_ID.findall(text):
        found.append(f"explanation names rule {other}. Say what it is instead")
    if TYPED_AMOUNT.search(text):
        found.append("explanation has an amount typed in. Name one from rules/figures.json, such as {cap}")
    filled = fill(text, amounts)
    if filled is None or "{" in filled:
        found.append("explanation names a figure that isn't in rules/figures.json for its season")
    is_open = any(rule.get(field) for field in ("not_confirmed", "leans", "likely"))
    if is_open and not NOT_CONFIRMED.search(text):
        found.append("explanation has to say what isn't confirmed")
    if not is_open and "confirmed" in text:
        found.append("explanation says something isn't confirmed, but the rule has nothing open")
    if not is_day(str(explanation.get("compared"))):
        found.append("explanation needs compared: the day someone who didn't write it compared it with the quotes")
    return found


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
    needed, amounts = explained_ids(root, listed), amounts_by_season(root)
    for rule in listed:
        found += rule_problems(rule, set(ids), matched, copied)
        name = rule.get("id") or rule.get("name") or "a rule"
        if rule.get("explanation"):
            found += [f"{name}: {problem}" for problem in explanation_problems(rule, amounts.get(rule.get("season")))]
        elif rule.get("id") in needed:
            found.append(f"{name}: explanation is missing: say the rule in plain words, because answers name it")
        if rule.get("id") in needed and (said := NEVER_ON_SCREEN.search(on_screen(rule))):
            found.append(f'{name}: its name says "{said[0]}", which we never say on screen. Give it a screen_name')
    asked = [one.get("id") for rule in listed for kind in ("leans", "likely", "outright") for one in rule.get(kind, [])]
    found += [
        f"{i}: this id is used twice under leans, likely or outright"
        for i in sorted({i for i in asked if i and asked.count(i) > 1})
    ]
    card = root / "rules" / "scorecard.json"
    found += scorecard_problems(json.loads(card.read_text())) if card.exists() else ["rules/scorecard.json is missing"]
    page = root / "rules" / "README.md"
    if not found and (not page.exists() or page.read_text() != render(listed, amounts)):
        found.append("rules/README.md doesn't match rules.json. Run --page")
    return found


def say_counts(counts: dict) -> str:
    return ", ".join(f"{n} {status}" for status, n in counts.items())


def record(root: Path, copies: Path) -> list[str]:
    """Write rules/matched.json and return the quotes that weren't found."""
    missing, sources = [], []
    listed = load(root)
    quotes = [(rule["id"], quote) for rule in listed for quote in rule.get("quotes") or []]
    quotes += [(one["id"], quote) for rule in listed for one in rule.get("outright", []) for quote in one["quotes"]]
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


def render_lean(lean: dict) -> list[str]:
    def said(side: str) -> str:
        return "; ".join(f"{o['text']} ([source]({o['url']}))" if "url" in o else o["text"] for o in lean[side])

    second, sure = lean["second_check"], []
    if "likely" in lean:
        first = f"- **Not confirmed: likely {lean['likely']}.** {lean['question']}"
        sure = [f"  - **The sure way:** {lean['sure_way']}"]
    else:
        off = "" if lean["agreed"] else " Switched off: Ishaan hasn't agreed to it yet"
        first = f"- **Our own call, not confirmed: we say {lean['leans']}.** {lean['question']}{off}"
    return [
        first,
        f"  - **For:** {said('for')}",
        f"  - **Against:** {said('against')}",
        f"  - **What would settle it:** {lean['would_settle']}",
        *sure,
        f"  - **Blind second check:** leans the same way. {second['date']}. {second['note']}",
    ]


def render_outright(point: dict) -> list[str]:
    second = point["second_reader"]
    words = "; ".join(f'"{quote["text"]}" ([source]({quote["url"]}))' for quote in point["quotes"])
    return [
        f"- **Settled by the CBA itself:** {point['says']}. {point['article']}",
        f"  - **Its words:** {words}",
        f"  - **Blind second reader:** called it {second['result']} too. {second['date']}. {second['note']}",
    ]


def render_rule(rule: dict, amounts: dict | None) -> str:
    lines = [f"### {rule['id']}. {rule['name']}", "", rule["summary"], ""]
    if said := rule.get("explanation"):
        lines += [f"> **In plain words:** {fill(said['text'], amounts) or said['text']}", ""]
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
    lines += [line for point in rule.get("outright", []) for line in render_outright(point)]
    lines += [f"- **Not confirmed:** {text}" for text in rule.get("not_confirmed") or []]
    lines += [line for lean in (*rule.get("leans", []), *rule.get("likely", [])) for line in render_lean(lean)]
    second = rule["second_check"]
    parts = [second["result"], second.get("date"), second.get("note")]
    lines.append(f"- **Blind second answer:** {'. '.join(p for p in parts if p)}")
    return "\n".join(lines)


HEADINGS = {"now": "Build now", "later": "Build later", "skip": "Skip"}


def render(listed: list[dict], amounts: dict) -> str:
    counts = say_counts({status: sum(rule["status"] == status for rule in listed) for status in COUNTS})
    unsure = [rule for rule in listed if rule.get("not_confirmed")]
    out = [
        "<!-- Made from rules.json by `python3 checks/rules.py --page`. Change rules.json, not this page. -->",
        "# The rules we use",
        f"{len(listed)} NBA rules on trades, signings and free agency: {counts}. Each has its source and, where one "
        "exists, the exact words. This is our own summary, not the league's or legal advice.",
        "Quotes were compared word for word with a saved copy, ignoring only capitals, "
        'spaces, dashes and the style of quote marks. "Blind second answer" means that someone who had not seen ours '
        "worked the rule out again.",
        "What the CBA itself says outright is enough for a firm answer, once a second reader who hadn't seen ours has "
        "called the passage outright too. Those points are marked. Anything we had to interpret is at most likely.",
        "The CBA links go to a public web copy of the CBA, not an official site. On 2026-12-29 every quote "
        "from it but one, a table row in T4, was also found in the official PDF. The by-laws are the June 2024 ones.",
        "## Not fully confirmed",
        "\n".join(f"- **{r['id']}. {r['name']}:** {' '.join(r['not_confirmed'])}" for r in unsure) or "None",
    ]
    for status, heading in HEADINGS.items():
        out.append(f"## {heading}")
        out += [render_rule(rule, amounts.get(rule["season"])) for rule in listed if rule["status"] == status]
    return "\n\n".join(out) + "\n"


def write_page(root: Path = ROOT) -> None:
    (root / "rules" / "README.md").write_text(render(load(root), amounts_by_season(root)))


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
        found = problems() + code_problems(ROOT, load(ROOT))
        for rule in load(ROOT):
            if (rule.get("second_check") or {}).get("result") == "disagrees":
                print(f"NEEDS PERSON: {rule['id']}: {rule['second_check'].get('note', 'the two answers disagree')}")
    print("\n".join(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
