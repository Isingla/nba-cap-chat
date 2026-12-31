"""Find moves in the teams' own announcements, and in Hoops Rumors' stories about them, that the NBA's log doesn't have.

It only reads and compares. A person looks at each one and adds it to announced.csv, so nothing here changes a roster.
What isn't clearly a move by the team itself is left out, and a player who isn't certain is a question.
"""

import csv
import io
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .announced import FILE, KINDS, REPORTED, SAME_MOVE
from .names import exact, slug
from .pages import NEW_YORK

RUMORS = "Hoops Rumors"
LOOK_BACK = 10  # days a story is looked at. The pages are short, and one can be a few days late
LATE_STORY = (
    5  # days before its date that a move in a Hoops Rumors story can be. It moves a story up when it adds to it
)
TWO_WAY, TEN_DAY, REST, OTHER = "Two-Way", "10-Day", "Rest-of-Season", ""
TRADE, EXTENSION = "trade", "extension"  # not in announced.csv: each needs a record by hand
ALSO = {
    "76ers": "Sixers",
    "Cavaliers": "Cavs",
    "Mavericks": "Mavs",
    "Timberwolves": "Wolves",
    "Trail Blazers": "Blazers",
}
SAID = {
    "waive": "waived",
    "claim": "claimed",
    "signing": "signed",
    "conversion": "converted the contract of",
    TRADE: "traded for or away",
    EXTENSION: "extended the contract of",
}

# Titles worth opening. Only the words in the story decide if there is a move in it.
TITLE = re.compile(
    r"\b(re-?sign(s|ed)?|sign(s|ed)?|waive[sd]?|waivers|claim(s|ed)?|convert(s|ed)?|acquire[sd]?|trade[sd]?|release[sd]?"
    r"|roster|part ways|two-way|10-day|contract|extension)\b",
    re.I,
)
_VERBS = (
    r"(?P<waive>waived|request(?:ed|ing) waivers on|waiving|placed(?= .{3,60}? on waivers))"
    r"|(?P<claim>claimed|claiming)"
    r"|(?P<conversion>converted|converting|exercised (?:the|its|their) (?:right|option) to convert)"
    r"|(?P<signing>(?:re-?)?sign(?:ed|ing))"
    r"|(?P<trade>acquired|acquiring|traded|trading)"
)
_AUX = r"(?:(?:have|has|also|officially|today|since|formally|now|completed)\s+)*"
_TEAM = r"(?:the team|the club|they|{names})"
_NEXT = re.compile(rf"(?:\band|,|\bby|;)\s+(?:the team\s+|they\s+)?{_AUX}(?:{_VERBS})\b", re.I)
_STAFF = (
    r"(?:president|vice president|executive|general manager|head coach|coach|assistant|governor|owner|chief|director"
    r"|broadcaster|ambassador|partner|partnership|agreement|sponsor|naming|affiliat\w+)"
)
_STARTS_STAFF = re.compile(rf"\s*(?:an?\s|the\s|its\s|their\s|\w+-year\s)?\s*(?:\w+\s){{0,2}}?{_STAFF}\b", re.I)
# Where the part about the players ends. After it come the other team, who said it, or how it came about.
_ENDS = re.compile(
    rf",?\s+(?:{_STAFF}\b|the team announced|announced|in exchange|as part of|after|following|pending|who\b|which\b"
    r"|for the (?:rest|remainder)|per team policy)",
    re.I,
)
_DEAL = re.compile(
    r"\bto (?:an? |the |his |their |its )?(?P<what>(?:[\w-]+[ -]){0,5}?"
    r"(?:contract extensions?|contracts?|deals?|extensions?))\b"
    r"|\b(?P<rest>for the (?:rest|remainder) of the)\b",
    re.I,
)
_POSITION = re.compile(r"\b(guard|forward|cent(?:er|re))s?\b", re.I)
_NAME = re.compile(r"[^\W\d_a-z][\w.'’-]*(?:\s+(?:de|da|van|von|la|[^\W\d_a-z][\w.'’-]*)){1,4}")
_NOT_A_NAME = re.compile(r"\b(?:NBA|G League|Exhibit|Rookie|Standard|Two-Way|All-Star|Draft|Finals|MVP|Round)\b", re.I)
_MONTHS = "January February March April May June July August September October November December".split()
_DATED = re.compile(
    rf"\bon (?:\w+day, )?(?P<month>{'|'.join(rf'{m[:3]}(?:{m[3:]}|t)?' for m in _MONTHS)})\.? (?P<day>\d{{1,2}})\b"
)
_PLANS = re.compile(r"\b(?:agree\w*|plan\w*|intend\w*|expect\w*|set|looking|hop\w+|could|may|might|will)\b", re.I)
_SHORT = r"(?<!\b[A-Z])(?<!\b(?:St|Mt|No|vs|Dr|Mr|Ms))(?<!\b(?:Ore|Jan|Feb|Mar|Apr|Aug|Oct|Nov|Dec|Fla|Ind|Cal|Wis))"
_SENTENCE = re.compile(rf"{_SHORT}(?<!\bSept)(?<!\bMinn)(?<!\bTenn)(?<!\bMich)(?<=[.!?])\s+(?=[\"“]?[A-Z0-9])")


@dataclass(frozen=True)
class Move:
    kind: str
    player: str  # the NBA's id, or empty if it isn't certain who he is
    name: str
    position: str = "player"
    deal: str = OTHER
    named: bool = True  # does the announcement say what kind of deal it is?
    why: str = ""  # why it isn't certain who he is


def called(city: str, name: str) -> tuple[str, ...]:
    """What a team calls itself in its stories."""
    return tuple(filter(None, (name, city, ALSO.get(name))))


def day_of(published: str) -> str:
    """The day it was in New York. The pages give the universal time, which is a day ahead in the evening."""
    return datetime.fromisoformat(published).astimezone(NEW_YORK).date().isoformat()


def is_recent(published: str, today: str) -> bool:
    return day_of(published) >= (date.fromisoformat(today) - timedelta(days=LOOK_BACK)).isoformat()


def _apart(first: str, second: str) -> int:
    return abs((date.fromisoformat(first) - date.fromisoformat(second)).days)


# Reading an announcement


def _team_said(team: Sequence[str]) -> re.Pattern:
    names = "|".join(rf"(?:the )?(?:[\w.]+ ){{0,2}}{re.escape(name)}" for name in team)
    return re.compile(rf"\b{_TEAM.format(names=names)}\s+(?:today\s+)?{_AUX}(?:{_VERBS})\b", re.I)


def _sentences(paragraph: str) -> list[str]:
    text = re.sub(r"\s*\([^)]*\)", "", " ".join(paragraph.split()))  # how to say his name, his height, the day
    text = re.sub(r"\b(Jr|Sr)\.\s+(?=[A-Z])", r"\1.. ", text)  # a new sentence, because no name goes on after it
    return [one.replace("..", ".") for one in _SENTENCE.split(text)]


def said(title: str, paragraphs: Iterable[str], team: Sequence[str], published: str) -> list[str]:
    """The sentences in which the team says it made a move. team is what it's called, such as Los Angeles and Lakers.

    A plan, a report or something that happened long before isn't one.
    """
    if REPORTED.search(title):
        return []
    verb, found = _team_said(team), []
    for sentence in (one for paragraph in paragraphs for one in _sentences(paragraph)):
        start = verb.search(sentence) or re.search(rf"\broster\b.* by (?:{_VERBS})\b", sentence, re.I)
        if not start or re.search(r"\breport(?:s|ed|edly)?\b|\bsources?\b", sentence, re.I):
            continue
        if _PLANS.search(sentence[: start.end()]) or _is_old(sentence, published):
            continue
        found.append(sentence)
    return found


def _is_old(sentence: str, published: str) -> bool:
    """Does it give a day that isn't about when the story came out?"""
    now = date.fromisoformat(day_of(published))
    if any(int(year) < now.year for year in re.findall(r"\b[Ii]n (\d{4})\b", sentence)):
        return True
    for found in _DATED.finditer(sentence):
        month = next(n for n, name in enumerate(_MONTHS, 1) if name.startswith(found["month"][:3]))
        try:
            told = min(
                (date(now.year + n, month, int(found["day"])) for n in (-1, 0)), key=lambda d: abs((now - d).days)
            )
        except ValueError:
            return True
        if abs((now - told).days) > SAME_MOVE:
            return True
    return False


def moves(
    sentences: Iterable[str],
    names: Mapping[str, str],
    teams: Mapping[str, Collection[str]],
    team: Sequence[str],
    code: str,
) -> list[Move]:
    """Every move in what the team said. names has each player by the NBA's id, and teams has the ones he's on."""
    index: dict[str, dict[str, str]] = {}
    for id_, name in names.items():
        index.setdefault(_base(name), {})[id_] = name
    found: list[Move] = []
    for sentence in sentences:
        start = _team_said(team).search(sentence) or re.search(rf"\bby (?:{_VERBS})\b", sentence, re.I)
        if not start:
            continue
        verbs = [start, *(one for one in _NEXT.finditer(sentence, start.end()))]
        for number, verb in enumerate(verbs):
            until = verbs[number + 1].start() if number + 1 < len(verbs) else len(sentence)
            kind = next(kind for kind in (*KINDS, TRADE) if verb.groupdict().get(kind))
            found += _clause(kind, sentence[verb.end() : until], index, teams, team, code)
    kept: dict[tuple[str, str], Move] = {}
    for one in found:
        kept.setdefault((one.kind, one.player or one.name), one)
    return list(kept.values())


def _base(name: str) -> str:
    return re.sub(r"-(?:jr|sr|ii|iii|iv|v)$", "", slug(name))


def _clause(
    kind: str,
    text: str,
    index: dict[str, dict[str, str]],
    teams: Mapping[str, Collection[str]],
    team: Sequence[str],
    code: str,
) -> list[Move]:
    if kind != TRADE and _STARTS_STAFF.match(text):
        return []
    if kind == TRADE and re.search(r"\boff (?:of )?waivers\b", text, re.I):
        kind = "claim"
    deals = [] if kind in (TRADE, "waive", "claim") else list(_DEAL.finditer(text))
    about = text
    for deal in reversed(deals):  # its words aren't names. The length stays the same
        about = about[: deal.start()] + "\n" * len(deal[0]) + about[deal.end() :]
    if end := _ENDS.search(about):
        about = about[: end.start()]
    if kind == TRADE:
        return [Move(TRADE, id_, name) for id_, name, *_ in _who(text, index)] or [Move(TRADE, "", "")]
    found = []
    for id_, name, at, why in _who(about, index, team):
        if id_ and kind in ("waive", "conversion") and code not in teams.get(id_, ()):
            id_, why = "", f"fits only player {id_}, who isn't on that team in our data"
        deal = next((one for one in deals if one.start() >= at), None)
        what, is_named = _kind_of_deal(deal)
        before = [one for one in _POSITION.finditer(about, 0, at)]
        position = before[-1][1].lower().replace("centre", "center") if before else "player"
        this = EXTENSION if what == EXTENSION else kind
        found.append(Move(this, id_, name, position, "" if this == EXTENSION else what, is_named, why))
    return found


def _kind_of_deal(deal: re.Match | None) -> tuple[str, bool]:
    words = (deal[0] if deal else "").lower()
    if "extension" in words:
        return EXTENSION, True
    if "two-way" in words or "two way" in words:
        return TWO_WAY, True
    if re.search(r"\b(?:10|ten)[- ]day", words):
        return TEN_DAY, True
    if deal and (deal["rest"] or re.search(r"\brest|\bremainder", words)):
        return REST, True
    return OTHER, False


def _who(text: str, index: dict[str, dict[str, str]], team: Sequence[str] = ()) -> list[tuple[str, str, int, str]]:
    """Each player named here: his id or empty, his name, where it is, and why he isn't certain."""
    found, words = [], [(one[0], one.start(), one.end()) for one in re.finditer(r"[^\s,;:/\n]+", text)]
    taken: list[tuple[int, int]] = []
    n = 0
    while n < len(words):
        for size in range(min(5, len(words) - n), 1, -1):
            first, last = words[n][1], words[n + size - 1][2]
            printed = re.sub(r"['’]s?$", "", text[first:last]).strip(".")
            if (
                text[first].isupper()
                and not re.search(r"[,\n]", text[first:last])
                and (fits := index.get(_base(printed)))
            ):
                printed += "." if re.search(r"\b[JS]r$", printed) else ""
                same, close = exact(printed, fits)
                ids = same or close
                if not ids:
                    continue
                why = "" if len(ids) == 1 else f"fits {len(ids)} players ({', '.join(ids)})"
                found.append((ids[0] if len(ids) == 1 else "", printed, first, why))
                taken.append((first, last))
                n += size - 1
                break
        n += 1
    rest = list(text)
    for first, last in taken:
        rest[first:last] = "\n" * (last - first)
    for one in _NAME.finditer("".join(rest)):
        if not team or _NOT_A_NAME.search(one[0]) or any(name.lower() in one[0].lower() for name in team):
            continue
        found.append(("", re.sub(r"['’]s?$", "", one[0]).rstrip("."), one.start(), "fits no player we have"))
    return sorted(found, key=lambda one: one[2])


# Hoops Rumors. A title says who and what, and the story says if the team has confirmed it.

_CONFIRMED = re.compile(r"\b(?:announce[ds]?|confirm(?:ed|s|ing)|press releases?|official(?:ly)?|stated)\b", re.I)
_PLANNED = re.compile(
    r"\bTo (?:Be |Re-?)?(?:Sign|Waive|Claim|Convert|Release|Cut|Part|Join)|\b(?:Could|May|Likely)\b", re.I
)
_TITLE_VERBS = {
    "waive": r"waiv(?:e|es|ed|ing)|cut|release[sd]?|part(?:s|ed)? ways",
    "claim": r"claim(?:s|ed)?",
    "conversion": r"convert(?:s|ed)?|promote[sd]?",
    "signing": r"(?:re-?)?sign(?:s|ed)?",
}


def confirmed(story: Mapping[str, str], teams: Mapping[str, str], names: Mapping[str, str]) -> list[Move]:
    """The moves in a story that it says a team has confirmed. teams has each one's name, such as Bulls, by our code.

    It repeats the team, so it can only point to an announcement. Trades and extensions are left to the teams' pages.
    """
    title, text = story["title"], story["text"]
    if REPORTED.search(title) or _PLANNED.search(title):
        return []
    if re.search(r"\b(?:trade[sd]?|acquire[sd]?|extension)\b", title, re.I):
        return []
    called = re.compile("|".join(rf"\b{re.escape(name)}\b" for name in (*teams.values(), "team", "official")))
    if not any(_CONFIRMED.search(one) and called.search(one) for line in text.split("\n") for one in _sentences(line)):
        return []
    index: dict[str, dict[str, str]] = {}
    for id_, name in names.items():
        index.setdefault(_base(name), {})[id_] = name
    people = {name: id_ for id_, name, *_ in _who(text, index) if id_}
    found, last = [], ""
    for part in re.split(r",\s+|;\s+|\s+(?:After|And|While)\s+", title):
        here = [name for name in people if re.search(rf"\b{re.escape(_last(name))}\b", part)]
        last = here or last
        for kind, verb in _TITLE_VERBS.items():
            if re.search(rf"\b(?:{verb})\b", part, re.I):
                found += [Move(kind, people[name], name) for name in last]
    return list(dict.fromkeys(found))


def _last(name: str) -> str:
    words = [word for word in name.split() if not re.fullmatch(r"(?:Jr|Sr)\.?|I{1,3}|IV|V", word)]
    return words[-1]


# Comparing with the log


def _is_logged(move: Move, team: str, day: str, lines: Iterable[Mapping[str, str]], early: int = SAME_MOVE) -> bool:
    """Is it one of these lines? The kind of deal isn't compared: a team doesn't always say it, and the log can call a
    two-way deal that became a regular one a signing."""
    signed = ("signing", "conversion", EXTENSION)
    for line in lines:
        near = -early <= (date.fromisoformat(line["day"]) - date.fromisoformat(day)).days <= SAME_MOVE
        same = line["kind"] in (signed if move.kind in signed else (move.kind,))
        here = team in ("", line["team"], line.get("from"))
        if near and same and here and (line["player_id"] == move.player or (move.kind == TRADE and not move.player)):
            return True
    return False


def missing(news: Mapping, lines: Sequence[Mapping[str, str]]) -> dict[str, tuple[Mapping, Move]]:
    """Each announced move that isn't in the lines, by a name of its own. lines are the log's and announced.csv's."""
    found: dict[str, tuple[Mapping, Move]] = {}
    for story in news["stories"]:
        theirs = [Move(**one) for one in story["moves"]]
        trades = [one for one in theirs if one.kind == TRADE]
        if trades and any(_is_logged(one, story["team"], day_of(story["published"]), lines) for one in trades):
            theirs = [
                one for one in theirs if one.kind != TRADE
            ]  # with two trades in one story a person can't be missed
        elif trades:
            theirs = [one for one in theirs if one.kind != TRADE] + trades[:1]
        for one in theirs:
            if not _is_logged(one, story["team"], day_of(story["published"]), lines):
                found.setdefault(f"{one.kind} {story['team']} {one.player or one.name}", (story, one))
    known = {(one.kind, one.player) for _, one in found.values()}
    for story in news["elsewhere"]:
        for one in (Move(**one) for one in story["moves"]):
            if (one.kind, one.player) not in known:
                if not _is_logged(one, "", day_of(story["published"]), lines, LATE_STORY):
                    found.setdefault(f"{one.kind} {RUMORS} {one.player}", (story, one))
    return found


def in_words(story: Mapping, move: Move, team: str, full: str, in_season: bool, names: Mapping[str, str]) -> str:
    """What to tell the owner. team is its short name and full is the one the log uses."""
    day, link = day_of(story["published"]), story["link"]
    log = "and the NBA's log doesn't have it"
    if "team" not in story:
        kind = SAID[move.kind].replace("converted the contract of", "converted")
        return (
            f"{move.name} is said to have been {kind}, {log}. {RUMORS} says the team announced it, on {day}: "
            f"\"{story['title']}\" {link}. There's no line for {FILE}, because that needs the team's own page"
        )
    start = f"The {team} announced on {day} that they"
    if move.kind == TRADE:
        return f'{start} made a trade, {log}: "{story["title"]}" {link}. A trade needs a record by hand'
    if move.kind == EXTENSION:
        return f"{start} {SAID[move.kind]} {move.name}, {log}: {link}. An extension needs a record by hand"
    about = f"{start} {SAID[move.kind]} {move.name}, {log}: {link}"
    if not move.player:
        return f"{about}. His name {move.why}, so there's no line for {FILE}. Who is he?"
    unsure = ""
    deal = move.deal
    if move.kind == "signing" and not move.named:
        deal = REST if in_season else OTHER
        unsure = (
            f". The team doesn't say what kind of deal it is. The line has the log's usual name at this time of year, "
            f'"{" ".join(filter(None, (deal, "Contract")))}"'
        )
    row = [day, move.kind, story["team"], move.player, names.get(move.player, move.name)]
    line = io.StringIO()
    csv.writer(line, lineterminator="").writerow([*row, _as_the_log(move, deal, full), link])
    return f"{about}{unsure}. If that's right, add this line to {FILE}: {line.getvalue()}"


def _as_the_log(move: Move, deal: str, full: str) -> str:
    who = f"{move.position} {move.name}"
    if move.kind == "waive":
        return f"{full} waived {who}."
    if move.kind == "claim":
        return f"{full} claimed {who} off waivers."
    if move.kind == "conversion":
        return f"{full} converted the contract of {who} to {'a Two-Way' if deal == TWO_WAY else 'an NBA'} Contract."
    return f"{full} signed {who} to a {f'{deal} ' if deal else ''}Contract."
