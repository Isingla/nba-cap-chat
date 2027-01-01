"""Hoops Rumors' list of this season's trades, read for what the league's log leaves out: which picks moved, on what
terms, and the draft rights to whom. What a phrase means is only taken if every word of it is one we know."""

import html
import re
from collections.abc import Collection, Mapping

from .fetch import Unread
from .plain import plain

# What the site calls a team, if that isn't the name in teams.csv
ALSO = {
    "Sixers": "76ers",
    "Blazers": "Trail Blazers",
    "Cavs": "Cavaliers",
    "Mavs": "Mavericks",
    "Wolves": "Timberwolves",
}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")  # fmt: skip
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "lottery": 14}  # fmt: skip
ACQUIRES = r"(?P<team>[\w ]+?) (?:to )?acquires? "
ROUNDS = {"first": "1", "second": "2"}
PARENS = r"(?: ?\([^()]*\))*"
SAID = re.compile(r"(?:from|via) (?P<giver>[\w ]+)|whichever is (?:the )?\w+(?:[- ]\w+)? favorable|unprotected", re.I)
KEEPS = re.compile(r"(?:top-(?P<top>\w+)|(?P<first>\d+)-(?P<last>\d+)|(?P<lottery>lottery))[- ]protected", re.I)


def address(text: str, season: str) -> str | None:
    """The list's address, from the links beside every page of the site. It has a new one each season."""
    first, last = season.split("-")
    found = re.search(rf"https://www\.hoopsrumors\.com/\d{{4}}/\d\d/{first}-?{last}-in-season-nba-trades\.html", text)
    return found[0] if found else None


def trades(text: str, season: str) -> list[dict]:
    """Each trade on the list: its day, and what each team got in the site's words. No day means it isn't official."""
    body = text.partition("entry-content")[2]
    found = []
    block = r"(?s)<p>\s*<strong>((?:(?!</p>).)*)</strong>\s*</p>\s*<ul\b[^>]*>(.*?)</ul>"
    for title, rows in re.findall(block, body):
        gets = {}
        for row in re.findall(r"(?s)<li\b[^>]*>(.*?)</li>", rows):
            words = _words(row)
            if words.startswith("Note:"):
                continue
            said = re.fullmatch(rf"{ACQUIRES}(?P<what>.+?)\.?", words)
            if not said or said["team"] in gets:  # then this trade counts as one that isn't on the list
                gets = {}
                break
            gets[said["team"]] = said["what"]
        day = re.fullmatch(rf"({'|'.join(MONTHS)}) (\d+)", _words(title))
        month = MONTHS.index(day[1]) + 1 if day else 0
        year = int(season[:4]) + (month < 7)
        one = {"day": f"{year}-{month:02d}-{int(day[2]):02d}" if day else "", "gets": gets}
        if gets and one not in found:  # the site has had an entry twice
            found.append(one)
    if not found:
        raise Unread("it has no trades")
    return found


def _words(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).replace("’", "'").split())


def teams_by_name(rows: list[dict[str, str]]) -> dict[str, str]:
    """Every way the site names a team, and our code for it."""
    found = {row["name"]: row["team"] for row in rows}
    return found | {ours: found[theirs] for ours, theirs in ALSO.items() if theirs in found}


def what_moved(text: str, taker: str, teams: Mapping[str, str], known: Collection[str] = ()) -> dict:
    """What one team got: picks, swaps, rights, and unclear, the words that nothing here can read. known has every
    player's name in its plain form, and cash is left to a person.

    A pick has teams (whose pick it was, more than one if it's the best or worst of some), year, round, giver if it's
    said, and keeps, the first and last place at which it stays. A swap has mine, what the team gives for it, and
    theirs. Rights have a player's name and giver."""
    team = "|".join(sorted(map(re.escape, teams), key=len, reverse=True))
    one = rf"(?:the )?(?:(?:{team})'s?|their(?: own)?)(?: own)?{PARENS}"
    of = rf"(?:either )?(?:the (?:most|least) favorable of )?{one}(?:(?:, or |, and |, | or and | or | and ){one})*"
    pick = rf"{of} \d{{4}} (?:first|second)-round pick{PARENS}"
    side = rf"{pick}(?: or {pick})*"
    found = {"picks": [], "swaps": [], "rights": [], "unclear": []}

    def named(words: str) -> tuple[list[dict], str]:
        """Every pick in a part of the text, and what its words say that we can't read."""
        picks, odd = [], ""
        for said in re.finditer(
            rf"(?P<of>{of}) (?P<year>\d{{4}}) (?P<round>first|second)-round pick(?P<more>{PARENS})", words
        ):
            whose = [teams[name] if name else taker for name in re.findall(rf"\b({team})'s?|\btheir\b", said["of"])]
            giver, keeps = None, None
            for part in re.split(r"; |, ", " ".join(re.findall(r"\(([^()]*)\)", said["more"])).replace(") (", "; ")):
                if not part:
                    continue
                if about := KEEPS.fullmatch(part):
                    top = about["top"] or about["lottery"]
                    last = about["last"] or (WORDS.get(top.lower()) or (top if top.isdigit() else None))
                    start = max(int(about["first"] or 1), 30 * int(ROUNDS[said["round"]]) - 29)  # a second starts at 31
                    fits = bool(last) and int(last) >= start  # "top-four" on a second is no place
                    keeps = [start, int(last)] if fits else None
                    odd = odd or ("" if fits else part)
                elif about := SAID.fullmatch(part):
                    giver = teams.get(about["giver"] or "", giver)
                    odd = odd or ("" if not about["giver"] or about["giver"] in teams else part)
                else:
                    odd = odd or part
            if (
                "(" in said["of"] and len(whose) == 1
            ):  # on one of several it's an older term, and who can get it is the same
                odd = odd or said["of"]
            about = {"teams": whose, "year": said["year"], "round": ROUNDS[said["round"]], "giver": giver}
            picks.append(about | {"keeps": keeps})
        return picks, odd

    def take(pattern: str, text: str, add) -> str:
        def one(said: re.Match) -> str:
            if odd := add(said):
                found["unclear"].append(said[0] if odd == said[0] else f"{said[0]} ({odd!r})")
            return ";"

        return re.sub(pattern, one, text)

    def unread(picks: list[dict], odd: str) -> str:
        """A pick whose words we can't read whole still moved, and nobody here knows on what terms."""
        for one in picks if odd else ():
            one["unread"] = True
        return odd

    def swap(said: re.Match) -> str:
        (mine, odd), (theirs, more) = named(said["mine"]), named(said["theirs"])
        found["swaps"].append({"mine": mine, "theirs": theirs})
        return unread([*mine, *theirs], odd or more)

    def plainly(said: re.Match) -> str:
        picks, odd = named(said[0])
        if len(picks) > 1:  # one pick or another: the same as the better or worse of them
            same = {(one["year"], one["round"]) for one in picks}
            odd = odd or ("" if len(same) == 1 and not any(one["keeps"] for one in picks) else said[0])
            picks = [picks[-1] | {"teams": [team for one in picks for team in one["teams"]]}]
        found["picks"].extend(picks)
        return unread(picks, odd)

    def rights(said: re.Match) -> str:
        giver = re.search(r"from ([\w ]+)", said["more"])
        about = {"name": said["name"].strip(), "giver": teams.get(giver[1]) if giver else None}
        found["rights"].append(about)
        return ""

    left = take(rf"the right to swap (?P<mine>{side}) for (?P<theirs>{side})", text, swap)
    left = take(side, left, plainly)
    left = take(rf"(?:the )?draft rights to (?P<name>[^,;(]+?)(?P<more>{PARENS})(?=,|;|$| and )", left, rights)
    left = re.sub(r"(?:and )?\bcash(?: considerations)?\b" + PARENS, ";", left)
    for part in re.split(r"[;,]|\band\b", re.sub(r"\((?:sign-and-trade|two-way|from [\w ]+)\)", "", left)):
        if (said := part.strip(" .")) and plain(said) not in known:
            found["unclear"].append(said)
    return found


def same_trade(listed: dict, got: Mapping[str, list[str]], teams: Mapping[str, str]) -> bool:
    """Is it the trade in which these teams got these players? The log leaves out a team that only got cash
    or draft rights."""
    theirs = {teams.get(name): f" {plain(re.sub('[,;()]', ' ', what))} " for name, what in listed["gets"].items()}
    names = all(f" {plain(name)} " in theirs.get(team, "") for team, players in got.items() for name in players)
    more = [what_moved(what, "", teams) for name, what in listed["gets"].items() if teams.get(name) not in got]
    return set(got) <= set(theirs) and names and not any(one["picks"] or one["swaps"] or one["unclear"] for one in more)
