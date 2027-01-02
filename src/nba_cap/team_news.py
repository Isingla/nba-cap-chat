"""Find moves in the teams' own announcements, and in Hoops Rumors' stories about them, that the NBA's log doesn't have.

It only reads and compares. A person looks at each one and adds it to announced.csv, so nothing here changes a roster.
What isn't clearly a move by the team itself is left out, and a player who isn't certain is a question.
"""

import csv
import io
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from .announced import FILE, ID, KINDS, SAME_MOVE, is_reported, is_same
from .names import exact, slug, without_ending
from .pages import NEW_YORK

RUMORS = "Hoops Rumors"
LOOK_BACK = 10  # days a story is looked at. The pages are short, and one can be a few days late
LATE_STORY = (
    5  # days before its date that a move in a Hoops Rumors story can be. It moves a story up when it adds to it
)
DEAL_TWO_WAY, DEAL_TEN_DAY, DEAL_REST, DEAL_UNNAMED = "Two-Way", "10-Day", "Rest-of-Season", ""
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
    r"\b(re-?sign(s|ed)?|sign(s|ed)?|adds?|waive[sd]?|waivers|claim(s|ed)?|convert(s|ed)?|acquire[sd]?|trade[sd]?|release[sd]?"
    r"|roster|part(s|ed)? (ways|with)|cut|two-way|10-day|contract|extension)\b",
    re.I,
)
_VERBS = (
    r"(?P<waive>waived|request(?:ed|ing) waivers on|waiving|placed(?= .{3,60}? on waivers))"
    r"|(?P<claim>claimed|claiming|awarded(?= .{3,60}? waiver))"
    r"|(?P<conversion>converted|converting|exercised (?:the|its|their) (?:right|option) to convert)"
    r"|(?P<signing>(?:re-?)?sign(?:ed|ing)|announced the (?:re-?)?signing of)"
    r"|(?P<trade>acquired|acquiring|traded|trading)"
)
_AUX = r"(?:(?:have|has|were|was|been|also|officially|today|since|formally|now|completed)\s+)*"
_NAME = re.compile(r"[^\W\d_a-z][\w.'’-]*(?:\s+(?:de|da|van|von|la|[^\W\d_a-z][\w.'’-]*)){1,4}")
# A name with a verb of its own isn't what the team's verb is about: "signed X and Y has been waived".
_SUBJECT = re.compile(rf"(?P<who>{_NAME.pattern})\s+(?:has|have|had|was|were|is|are|will)\b")
_PASSIVE = re.compile(
    r"\s+(?:has|have|was|were)\s+(?:also\s+)?(?:been\s+)?(?:(?P<waive>waived|released)|(?P<claim>claimed)"
    r"|(?P<conversion>converted)|(?P<signing>(?:re-?)?signed))\b(?!\s+(?:off waivers\s+)?by\b)"
)
_WHO = re.compile(r"\b(?:who|whom|whose|which)\b", re.I)
_ASIDE = re.compile(r"\b(?:who|whom|whose|which|after|following|when)\b", re.I)
_STAFF = (
    r"(?:president|vice president|executive|general manager|head coach|coach|assistant|governor|owner|chief|director"
    r"|broadcaster|ambassador|partner|partnership|agreement|sponsor|naming|affiliat\w+)"
)
_STARTS_STAFF = re.compile(rf"\s*(?:an?\s|the\s|its\s|their\s|\w+-year\s)?\s*(?:\w+\s){{0,2}}?{_STAFF}\b", re.I)
# Where the part about the players ends. After it come the other team, who said it, or how it came about.
_ENDS = re.compile(
    rf",?\s+(?:{_STAFF}\b|the team announced|announced|in exchange|as part of|after|following|pending|who\b|which\b"
    r"|while\b|in place of|instead of"
    r"|to (?:replace|make|create|fill|open|clear)\b"
    r"|(?:and |but )?(?:that )?(?:they |the team )?(?:will|plans?|expects?|intends?)\b"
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
_OTHERS = re.compile(r"\b(?:the|at|from) (?:[A-Z0-9][\w.'’&-]*\s?)+")  # a team or a school
_NOT_A_NAME = re.compile(r"\b(?:NBA|G League|Exhibit|Rookie|Standard|Two-Way|All-Star|Draft|Finals|MVP|Round)\b", re.I)
_MONTHS = "January February March April May June July August September October November December".split()
_DATED = re.compile(
    rf"\bon (?:\w+day, )?(?P<month>{'|'.join(rf'{m[:3]}(?:{m[3:]}|t)?' for m in _MONTHS)})\.? (?P<day>\d{{1,2}})\b"
)
_PLANS = re.compile(
    r"\b(?:agree\w*|plan\w*|intend\w*|expect\w*|set|looking|hop\w+|could|may(?! \d)|might|will)\b", re.I
)
_OLD = re.compile(
    r"\b(?:earlier (?:this|last)|last|this past) (?:season|summer|year|month|fall|spring|off-?season)\b", re.I
)
_PICKED = re.compile(r"\b(?:pick|selection|selected|drafted|taken|overall)\b[^,;]*", re.I)  # the year isn't the move's
# A full stop after one of these doesn't end a sentence: A.J., St. John's, Dec. 26.
_SHORT = "".join(
    rf"(?<!\b{one}\.)"
    for one in (
        "[A-Z]",
        *"St Mt No vs Dr Mr Ms Ore Jan Feb Mar Apr Aug Sept Oct Nov Dec Fla Ind Cal Wis Minn Tenn Mich".split(),
    )
)
_SENTENCE = re.compile(rf"{_SHORT}(?<=[.!?])\s+(?=[\"“]?[A-Z0-9])")


@dataclass(frozen=True)
class Move:
    kind: str
    player: str  # the NBA's id, or empty if it isn't certain who he is
    name: str
    position: str = "player"
    deal: str = DEAL_UNNAMED
    named: bool = True  # does the announcement say what kind of deal it is?
    why: str = ""  # why it isn't certain who he is
    day: str = ""  # the day of the move, if the announcement gives one


def called(city: str, name: str) -> tuple[str, ...]:
    """What a team calls itself in its stories."""
    return tuple(filter(None, (name, city, ALSO.get(name))))


def day_of(published: str) -> str:
    """The day it was in New York. The pages give the universal time, which is a day ahead in the evening."""
    return datetime.fromisoformat(published).astimezone(NEW_YORK).date().isoformat()


def waived_on(
    line: dict[str, str], log: list[dict[str, str]], rows: Iterable[dict], stories: Iterable[dict]
) -> tuple[str, bool]:
    """The day a player was waived, if that is before the log's day. The log can have a late waiver a day later than his
    team announced it. rows are from announced.csv and count first, and stories are the teams' own. It's empty
    if he was waived another time within those days. And if that is clear: with a story on the log's day as well, the
    earlier one can be about somebody else's waiver, or the later one can repeat it."""
    if line["kind"] != "waive":
        return "", False

    def first(ids: Iterable[str]) -> tuple[str, bool]:
        days = {ID.fullmatch(id_)[2] for id_ in ids if is_same(id_, line, log)}
        return min((day for day in days if day < line["day"] and not is_another(day)), default="")

    def is_another(day: str) -> bool:
        his = (one for one in log if one["player_id"] == line["player_id"] and one["id"] != line["id"])
        return any(one["kind"] == "waive" and day <= one["day"] <= line["day"] for one in his)

    told = [
        f"Announced waive {one['day'] or day_of(story['published'])} {story['team']} {one['player']}"
        for story in stories
        for one in story["moves"]
        if one["kind"] == "waive" and one["player"]
    ]
    by_hand = first(row["id"] for row in rows if row["kind"] == "waive")
    that_day = f"Announced waive {line['day']} {line['team']} {line['player_id']}" in told
    return by_hand or first(told), bool(by_hand) or not that_day


def is_recent(published: str, today: str) -> bool:
    return day_of(published) >= (date.fromisoformat(today) - timedelta(days=LOOK_BACK)).isoformat()


def _apart(first: str, second: str) -> int:
    return abs((date.fromisoformat(first) - date.fromisoformat(second)).days)


# Reading an announcement


def _names(team: Sequence[str]) -> str:
    """How a story names the team. team is its name, its city, and what else it's called."""
    name, city, *others = map(re.escape, team)
    return rf"(?:(?:{city}|LA) )?(?:{'|'.join((name, *others))})|{city}"


def _opening(sentence: str, team: Sequence[str]) -> re.Match | None:
    """Where the team says it did something. The Windy City Bulls aren't the Bulls."""
    who = rf"(?:(?P<sure>the team|the club|they)|(?P<the>the )?(?:{_names(team)}))"
    told = rf"announced(?: \w+)? that (?=(?:\w+ )?(?-i:{_SUBJECT.pattern.replace('?P<who>', '?:')}))"
    said = re.compile(rf"\b{who}\s+{_AUX}(?:(?:{_VERBS})\b|{told})", re.I)
    for found in said.finditer(sentence):
        before = re.search(r"([A-Z][\w.]*) $", sentence[: found.start()])
        if found["sure"] or found["the"] or not before or re.fullmatch(r"\w+day|Today|Your|Our", before[1]):
            return found
    return re.search(rf"\broster\b.*? by (?:{_VERBS})\b", sentence, re.I)


def sentences(paragraph: str) -> list[str]:
    text = re.sub(r"\s*\([^)]*\)", "", " ".join(paragraph.split()))  # how to say his name, his height, the day
    text = re.sub(r"\b(Jr|Sr)\.\s+(?=[A-Z])", r"\1.. ", text)  # a new sentence, because no name goes on after it
    return [one.replace("..", ".") for one in _SENTENCE.split(text)]


def said(title: str, paragraphs: Iterable[str], team: Sequence[str], published: str) -> list[str]:
    """The sentences in which the team says it made a move. team is what called() gives.

    A plan, a report or something that happened long before isn't one.
    """
    if is_reported(title):
        return []
    found = []
    for sentence in (one for paragraph in paragraphs for one in sentences(paragraph)):
        start = _opening(sentence, team)
        if not start or re.search(r"\breport(?:s|ed|edly)?\b|\bsources?\b", sentence, re.I):
            continue
        if _PLANS.search(sentence[: start.end()]) or _is_old(sentence, published):
            continue
        found.append(sentence)
    return found


def _own_words(sentence: str) -> str:
    """Without what it tells about the player: who he is, and when he was drafted."""
    return _PICKED.sub("", re.split(r",? \bwho(?:m|se)?\b", sentence)[0])


def _days_told(sentence: str, published: str) -> list[date | None]:
    """Each day it gives, in the year nearest to the story. None is a day that doesn't exist."""
    now, found = date.fromisoformat(day_of(published)), []
    for one in _DATED.finditer(_own_words(sentence)):
        month = next(n for n, name in enumerate(_MONTHS, 1) if name.startswith(one["month"][:3]))
        try:
            years = [date(now.year + n, month, int(one["day"])) for n in (-1, 0, 1)]
            found.append(min(years, key=lambda day: abs((now - day).days)))
        except ValueError:
            found.append(None)
    return found


def _is_old(sentence: str, published: str) -> bool:
    """Does it give a time that isn't about when the story came out?"""
    now, own = date.fromisoformat(day_of(published)), _own_words(sentence)
    if _OLD.search(own) or any(int(year) < now.year for year in re.findall(r"\b[Ii]n (\d{4})\b", own)):
        return True
    near = {_MONTHS[(now - timedelta(days=n)).month - 1] for n in (0, SAME_MOVE)}
    if any(month not in near for month in re.findall(rf"\bin ({'|'.join(_MONTHS)})\b", own)):
        return True
    return any(day is None or abs((now - day).days) > SAME_MOVE for day in _days_told(sentence, published))


def _by_name(names: Mapping[str, str]) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for id_, name in names.items():
        found.setdefault(_base(name), {})[id_] = name
    return found


def _parts(sentence: str, team: Sequence[str]) -> list[tuple[str, str]]:
    """Each thing it says was done, as a kind of move and the words about it."""
    start = _opening(sentence, team)
    if not start:
        return []
    again = (
        rf"(?:\band|,|\bby|;)\s+(?:that\s+)?(?:(?:the team|they|(?:the )?(?:{_names(team)}))\s+)?{_AUX}(?:{_VERBS})\b"
    )
    cuts = [(one.start(), one.end(), one, "") for one in re.compile(again, re.I).finditer(sentence, start.end())]
    cuts = [one for one in cuts if not _WHO.search(re.split(r"[,;]", sentence[: one[0]])[-1])]
    for one in _SUBJECT.finditer(sentence, start.end()):
        aside = _ASIDE.search(re.split(r"[,;]", sentence[start.end() : one.start()])[-1])
        if not aside and not any(name in one["who"] for name in team):
            verb = _PASSIVE.match(sentence, one.end("who"))
            cuts.append((one.start(), verb.end() if verb else one.end(), verb, one["who"]))
    cuts = [(start.start(), start.end(), start, ""), *sorted(cuts, key=lambda one: one[0])]
    found = []
    for (_, at, verb, who), (until, *_) in zip(cuts, [*cuts[1:], (len(sentence),)], strict=True):
        if verb:
            kind = next((kind for kind in (*KINDS, TRADE) if verb.groupdict().get(kind)), None)
        if verb and kind:
            found.append((kind, f" {who}{sentence[at:until]}" if who else sentence[at:until]))
    return found


def moves(
    sentences: Iterable[str],
    names: Mapping[str, str],
    teams: Mapping[str, Collection[str]],
    team: Sequence[str],
    code: str,
    published: str,
) -> list[Move]:
    """Every move in what the team said. names has each player by the NBA's id, and teams has the ones he's on."""
    index, now, found = _by_name(names), day_of(published), []
    for sentence in sentences:
        told = _days_told(sentence, published)
        day = told[0].isoformat() if len(told) == 1 and told[0] and told[0].isoformat() < now else ""
        for kind, text in _parts(sentence, team):
            found += [replace(one, day=day) for one in _clause(kind, text, index, teams, team, code)]
    kept: dict[tuple[str, str], Move] = {}
    for one in found:
        kept.setdefault((one.kind, one.player or one.name), one)
    return list(kept.values())


def _base(name: str) -> str:
    return without_ending(slug(name))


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
    about = _OTHERS.sub(lambda one: "\n" * len(one[0]), about)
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
        return DEAL_TWO_WAY, True
    if re.search(r"\b(?:10|ten)[- ]day", words):
        return DEAL_TEN_DAY, True
    if deal and (deal["rest"] or re.search(r"\brest|\bremainder", words)):
        return DEAL_REST, True
    return DEAL_UNNAMED, False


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


# Hoops Rumors. A title says who and what, and the story says if the team has announced it.

_OFFICIAL = re.compile(r"\b(?:announce[ds]?|confirm(?:ed|s|ing)|press releases?|official(?:ly)?|stated)\b", re.I)
_NOT_YET = re.compile(
    r"(?:\b(?:not|yet to|expected to|will|once|until)|n['’]t)\b(?:\W+\w+){0,4}?\W+(?:announce|official|confirm)", re.I
)
_PLANNED = re.compile(
    r"\bTo (?:Be |Re-?)?(?:Sign|Waive|Claim|Convert|Release|Cut|Part|Join)|\b(?:Could|May|Likely)\b", re.I
)
_TITLE_VERBS = {
    "waive": r"waiv(?:e|es|ed|ing)|cut|release[sd]?|part(?:s|ed)? ways",
    "claim": r"claim(?:s|ed)?",
    "conversion": r"convert(?:s|ed)?|promote[sd]?",
    "signing": r"(?:re-?)?sign(?:s|ed)?",
}


def made_official(story: Mapping[str, str], teams: Mapping[str, str], names: Mapping[str, str]) -> list[Move]:
    """The moves in a story that it says a team has announced. teams has each one's name, such as Bulls, by our code.

    It repeats the team, so it can only point to an announcement. Trades and extensions are left to the teams' pages.
    """
    title, text = story["title"], story["text"]
    if is_reported(title) or _PLANNED.search(title):
        return []
    if re.search(r"\b(?:trade[sd]?|acquire[sd]?|extension)\b", title, re.I):
        return []
    team = re.compile("|".join(rf"\b{re.escape(name)}\b" for name in (*teams.values(), "team", "official")))
    every = [one for line in text.split("\n") for one in sentences(line)]
    if not any(_OFFICIAL.search(one) and team.search(one) and not _NOT_YET.search(one) for one in every):
        return []
    people = {name: id_ for id_, name, *_ in _who(text, _by_name(names)) if id_}
    found, last = [], ""
    for part in re.split(r",\s+|;\s+|\s+(?:After|And|While)\s+", title):
        here = [name for name in people if re.search(rf"\b{re.escape(_last(name))}\b", part)]
        if len({_last(name) for name in here}) < len(here):  # two with one last name: only the one it names in full
            here = [name for name in here if name in part]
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
            theirs = [one for one in theirs if one.kind != TRADE]
        elif trades:
            theirs = [one for one in theirs if one.kind != TRADE] + trades[:1]
        for one in theirs:
            day = one.day or day_of(story["published"])
            if not _is_logged(one, story["team"], day, lines):
                which = f" {day}" if one.deal == DEAL_TEN_DAY else ""  # a team can sign him to a second one
                found.setdefault(f"{one.kind} {story['team']} {one.player or one.name}{which}", (story, one))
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
    if is_reported(link):
        return f"{about}. Its link reads like a reported deal, so {FILE} won't take it. Check that it's the team's own"
    unsure = ""
    deal = move.deal
    if move.kind == "signing" and not move.named:
        deal = DEAL_REST if in_season else DEAL_UNNAMED
        unsure = (
            f". The team doesn't say what kind of deal it is. The line has the log's usual name at this time of year, "
            f'"{" ".join(filter(None, (deal, "Contract")))}"'
        )
    row = [move.day or day, move.kind, story["team"], move.player, names.get(move.player, move.name)]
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
        return (
            f"{full} converted the contract of {who} to {'a Two-Way' if deal == DEAL_TWO_WAY else 'an NBA'} Contract."
        )
    return f"{full} signed {who} to a {f'{deal} ' if deal else ''}Contract."
