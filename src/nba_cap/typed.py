"""Read a trade or a signing the way a person typed it."""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path

from . import draft_rights
from .data import League
from .facts import draft_year
from .most import AskedMost
from .names import about_as_close, exactly, find
from .options import problem_with
from .parcels import PICKED_UP, TURNED_DOWN, Asset, Cash, Deal, Parcel, PickSent, Rights
from .pick_trades import ROUNDS, find_pick
from .signing import MINIMUM, Offer, pay_each_season, seasons_in
from .two_way_deals import TwoWayOffer

# Problems that reported.py looks for, to tell a trade that has gone through from one that was typed wrong
NOT_ON, DRAFT_OVER, SEVERAL = "not on the", "is from a draft that is over", "fits several"
HAS_SIGNED = "so nobody holds his draft rights any more"

A_NAME = re.compile(r"[^\W\d_](?:\w|[ .,'’‘‐‑–-])*|\d+")  # or an id
ONE_PIECE = re.compile(r"(?:\$\s*\d{1,3}(?:,\d{3})+(?!\d)|[^,])+")  # the commas inside $1,000,000 don't end one
TWO_WAY = ("two-way", "two way", "2-way", "a two-way deal", "two-way deal", "two-way contract")
CASH = re.compile(r"\$|\bcash\b", re.IGNORECASE)
PICK = re.compile(r"\b(picks?|firsts?|seconds?|1st|2nd|round|swaps?|draft|rights)\b", re.IGNORECASE)

# Only words for a pick or cash, such as "2028 first round pick". A player's name never wins over these.
ONLY_ASSET = re.compile(
    r"((a|the|an|\d{4}|picks?|firsts?|seconds?|1st|2nd|round|swaps?|draft|rights|cash)\b\s*)+", re.I
)
DOLLARS = re.compile(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(million|mil|m|thousand|k)?", re.IGNORECASE)
SEASON = re.compile(r"(20\d\d)\s*[-–/]\s*(?:20)?(\d\d)")
TIMES = {"million": 10**6, "mil": 10**6, "m": 10**6, "thousand": 1_000, "k": 1_000}
PROTECTED = (
    re.compile(r"\btop[ -]?(?P<high>\d+)(?:[ -]protect(?:ed|ion))?\b"),
    re.compile(r"\bprotect(?:ed|ion)\s+(?:for\s+|at\s+)?(?:picks?\s+)?(?P<low>\d+)\s*(?:-|–|to)\s*(?P<high>\d+)\b"),
    re.compile(r"\b(?P<low>\d+)\s*(?:-|–|to)\s*(?P<high>\d+)[ -]protect(?:ed|ion)\b"),
)
LOTTERY = 14  # rule P4: what "lottery protected" has meant until now
SMALL_WORDS = re.compile(
    r"\b(a|an|the|their|its|own|from|via|of|to|for|with|in|picks?|round|draft|rights?|unprotected|s)\b"
)
# "to the Goats" ends where words about the pick itself start again, such as "from the Foxes" or "top-4 protected"
TAKER = re.compile(
    r"\b(?:to|with|for)\b(?P<who>.*?)(?=\b(?:to|with|for|from|via|in|top|lottery|(?:un)?protected|swaps?|cash|round|then|otherwise|or|if|becomes?|turns?|converts?|rolls?|20\d\d|"
    r"firsts?|seconds?|1st|2nd)\b|\b\d+\s*[-–]\s*\d+|[(),$]|$)",
    re.IGNORECASE,
)
# What comes between a protected pick and what it turns into: "then", "otherwise it becomes a", "rolls over to"
_VERB = r"(?:becomes?|(?:turns?|converts?|changes?)\s+(?:in)?to|(?:rolls?|moves?|goes)\s+(?:over\s+|on\s+)?to)"
THEN = re.compile(
    rf"[\s,;]*\b(?:(?:and\s+)?(?:then|otherwise|or\s+else|if\s+not|or(?=\s+nothing))\b[\s,]*(?:it\s+)?(?:{_VERB}\b)?"
    rf"|(?:it\s+)?{_VERB}(?=\s+(?:an?\s+|the\s+)?(?:20\d\d|\$|cash\b)))\s*",
    re.IGNORECASE,
)
NOTHING = re.compile(r"nothing(?:\s+else)?(?:\s+is)?(?:\s+owed)?[\s.]*", re.IGNORECASE)
AND = re.compile(r"\s*(?:\band\b|\bplus\b|&)\s*", re.IGNORECASE)
YEAR_ONLY = re.compile(r"(?:(?:an?|the|its|their|own)\s+)*20\d\d", re.IGNORECASE)
WAITS = re.compile(
    r"\b(?:years?|drafts?|seasons?)\s+(?:after|later|following)\b|\b(?:once|after|when)\b.*\b(?:sent|conveyed|conveys|goes)\b",
    re.IGNORECASE,
)
PUT_OFF = re.compile(
    r"\b(?:defer\w*|delay\w*|postpone\w*|option\s+to|choos\w+|chose|put(?:s|ting)?\s+(?:\w+\s+){0,2}off|at\s+(?:its|their)\s+(?:choice|option))\b",
    re.I,
)
# "with his option picked up", "picks up his player option", "opts in", and the same for turning it down
_WITH = r"[\s,(]*\b(?:(?:and|who|with|if|after|once|he|they|by)\s+)*"
_OPTION = r"(?:(?:his|her|their|the|a|an)\s+)?(?:(?:player|team|club|mutual)\s+)?option"
_BE = r"(?:\s+(?:is|gets|being|has\s+been|was))?\s+"
_END = r"\b[\s)]*"
OPTIONS = {
    TURNED_DOWN: re.compile(
        rf"{_WITH}(?:{_OPTION}{_BE}(?:not\s+picked\s+up|turned\s+down|declined)|(?:turn(?:s|ing)?\s+down|declin(?:es?|ing))\s+"
        rf"{_OPTION}|opt(?:s|ing)?\s+out){_END}",
        re.IGNORECASE,
    ),
    PICKED_UP: re.compile(
        rf"{_WITH}(?:{_OPTION}{_BE}(?:picked\s+up|exercised)|(?:pick(?:s|ing)?\s+up|exercis(?:es?|ing))\s+{_OPTION}"
        rf"|opt(?:s|ing)?\s+in){_END}",
        re.IGNORECASE,
    ),
}
EARLY_END = re.compile(r"\bearly[\s-]+termination\b|\bETO\b", re.IGNORECASE)
IF = re.compile(
    r"\b(?:if|unless|in\s+case|or|back-?up|fallback|instead|when\w*|once|until|as\s+long|provided|"
    r"depend\w*|based|subject\s+to)\b",
    re.IGNORECASE,
)
INSTEAD = re.compile(r"\s*\binstead\b[\s.]*$", re.IGNORECASE)
CASH_WAITS_FOR_A_PICK = (
    "has cash that depends on something. Cash can only wait for a protected pick in the same trade, written like "
    '"2029 first top-4 protected, then $1,000,000". If the cash goes either way, put a comma before it'
)
HOW = (
    'Write it like "2029 first", "2028 second from the Goats", "2029 first top-4 protected", '
    '"2029 first top-4 protected, then 2030 second" or "2029 first swap"'
)


def pieces(typed: str) -> list[str]:
    """What one team sends, piece by piece: "9006, 2029 first, $1,000,000" is three. "nothing" is none."""
    names = [name.strip() for name in ONE_PIECE.findall(typed) if name.strip()]
    return [] if [name.lower() for name in names] == ["nothing"] else names


def only_a_name(typed: str) -> bool:
    """Whether this can only be read as a player's name, and not as a pick, cash, an option or who gets him."""
    other = (PICK, CASH, TAKER, THEN, AND, WAITS, PUT_OFF, EARLY_END, *OPTIONS.values())
    if len(typed) > 60 or not A_NAME.fullmatch(typed) or YEAR_ONLY.fullmatch(typed):
        return False
    return not any(shape.search(typed) for shape in other)


def known_names(league: League) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """What each team and each player can be called, by id, with the full name first and nicknames last."""
    called = nicknames()["made up" if league.made_up else "real"]
    teams = {team.id: [team.full_name, team.name, *called["teams"].get(team.id, ())] for team in league.teams.values()}
    return teams, {
        player.id: [player.name, *called["players"].get(player.id, ())] for player in league.players.values()
    }


@cache
def nicknames() -> dict:
    """What people call teams and players, by id, for the real league and the made-up one."""
    return json.loads(Path(__file__).with_name("nicknames.json").read_text(encoding="utf-8"))


class _Unread(Exception):
    """Why a pick, draft rights or cash can't be read, with what it could be."""

    def __init__(self, problem: str, options: Sequence[dict] = (), about: str = "pick"):
        super().__init__(problem)
        self.problem, self.options, self.about = problem, list(options), about


def _cash(typed: str) -> Cash:
    left = re.sub(r"\b(in|of|cash|considerations?)\b", " ", typed, flags=re.IGNORECASE).strip()
    if not left:
        return Cash(None)
    amount = _dollars(left)
    if amount is None:
        raise _Unread('isn\'t an amount we can read. Write it like "$1,000,000", or just "cash"')
    if amount < 1 or amount != int(amount):
        raise _Unread("isn't an amount we can read. Use whole dollars")
    return Cash(int(amount))


def _dollars(typed: str) -> Decimal | None:
    found = DOLLARS.fullmatch(typed.strip())
    if not found or not re.fullmatch(r"\d+|\d{1,3}(,\d{3})+", found[1].split(".")[0]):
        return None
    return Decimal(found[1].replace(",", "")) * TIMES.get((found[2] or "").lower(), 1)


def read_offer(
    league: League, move: dict, pick, questions: list[dict], team_names: dict, player_names: dict
) -> Offer | TwoWayOffer | AskedMost | None:
    """The signing as typed, or the question about the most the team can offer if it has no salary. None if something in
    it has to be cleared up first. Then questions says what."""
    had = len(questions)

    def ask(typed: object, about: str, problem: str, options: list[dict] | None = None) -> None:
        questions.append({"asked": str(typed), "about": about, "problem": problem, "options": options or []})

    def money(typed: object, about: str, least: int) -> int:
        amount = _dollars(str(typed))
        if amount is None or amount < least or amount != int(amount):
            ask(typed, about, 'isn\'t an amount we can read. Write it in whole dollars, like "$5,000,000"')
            return least
        return int(amount)

    typed_salary, seasons = (
        "" if move.get(part) is None else str(move[part]).strip() for part in ("salary", "seasons")
    )
    is_two_way = typed_salary.lower() in TWO_WAY
    teams, players = pick(move["team"], "team", team_names), pick(move["player"], "player", player_names)
    for player in players:
        contract = league.contract(player)
        if contract and (is_two_way or contract.status != "two-way"):  # his own team can move him (rule S18)
            team = league.teams[contract.team].full_name
            option = {"id": player, "name": league.players[player].name, "team": team}
            problem = "is under contract, so he can't be signed"
            if contract.status == "two-way":
                problem = "is on a two-way deal already, so he can't sign another one now"
            ask(move["player"], "player", problem, [option])
    asks_most = typed_salary.lower() in ("", "most", "the most", "max", "maximum")
    if asks_most and any(move.get(part) for part in ("unlikely_bonuses", "raise", "option", "guaranteed")):
        ask(
            "bonuses, a raise, an option or a guarantee",
            "salary",
            "needs a salary with it. Leave it out to see the most he can get",
        )
    if is_two_way and any(move.get(part) for part in ("unlikely_bonuses", "raise", "guaranteed")):
        ask("bonuses, a raise or a guarantee", "salary", "can't be part of a two-way deal, because its pay is set")
    salary = MINIMUM
    if not asks_most and not is_two_way and typed_salary.lower() not in ("minimum", "min", "the minimum"):
        salary = money(move["salary"], "salary", 1)
    unlikely = money(move.get("unlikely_bonuses") or 0, "bonuses", 0)
    if not re.fullmatch(r"[1-9]\d?", seasons) and (seasons or not asks_most):
        if not seasons:
            how = "has no number of seasons after it. Add one, like 2, or write 'most 2' for the most for two"
            how = "has no number of seasons after it. Add 1 or 2" if is_two_way else how
            ask(typed_salary, "seasons", how)
            return None
        ask(seasons, "seasons", "isn't a number of seasons we can read. Write it like 2, and count this season")
    if move.get("option") and seasons == "1":
        ask("an option", "option", "needs a season before it. Count the option year in the seasons, like 2")
    raises = str(move.get("raise") or 0).strip().removesuffix("%")
    if not re.fullmatch(r"-?\d{1,3}(\.\d+)?", raises):
        ask(raises, "raise", "isn't a raise we can read. Write the percent, like 5")
    if len(questions) > had:
        return None
    if asks_most:
        return AskedMost(teams[0], players[0], int(seasons) if seasons else None)
    if is_two_way:
        return TwoWayOffer(teams[0], players[0], int(seasons), bool(move.get("option")))
    offer = Offer(teams[0], players[0], salary, int(seasons), unlikely, Fraction(raises), bool(move.get("option")))
    offer = replace(offer, guaranteed=_guarantees(league, offer, move.get("guaranteed") or (), ask))
    return None if len(questions) > had else offer


def _guarantees(
    league: League, offer: Offer, typed: Sequence[tuple[str, str]], ask: Callable[[object, str, str], None]
) -> tuple[tuple[str, str], ...]:
    """How much of each season is guaranteed, the way salaries.csv says it. Anything that can't be right is asked."""
    seasons, found = seasons_in(league, offer), {}
    pay = dict(zip(seasons, pay_each_season(league, offer), strict=False))
    for when, how in typed:
        year = SEASON.fullmatch(str(when).strip())
        season = f"{year[1]}-{year[2]}" if year else ""
        if season not in seasons:
            ask(when, "guarantee", f"isn't a season of this deal. Write it like {seasons[0]}. {_runs(seasons)}")
            continue
        if season in found:
            ask(when, "guarantee", "has more than one guarantee. Give each season one")
            continue
        words = str(how).strip().lower()
        amount = _dollars(words)
        if words not in ("yes", "no") and (amount is None or amount != int(amount)):
            ask(how, "guarantee", 'isn\'t a guarantee we can read. Write yes, no or whole dollars, like "$1,000,000"')
            continue
        most, exact = pay.get(season, (None, False))
        if amount is not None and most is not None and amount > most:
            can_be = "is paid" if exact else "can be paid"
            ask(how, "guarantee", f"is more than he {can_be} in {season}, which is ${most:,}")
            continue
        if amount is not None:
            words = "no" if not amount else "yes" if exact and amount == most else f"partly, ${int(amount):,}"
        found[season] = words
    return tuple(found.items())


def _runs(seasons: Sequence[str]) -> str:
    return f"It runs from {seasons[0]} to {seasons[-1]}" if len(seasons) > 1 else f"It only has {seasons[0]}"


def _protection(text: str, round_: int) -> tuple[tuple[int, int] | None, str]:
    """The places where the pick doesn't go, and the text without them."""
    found = None
    for shape in PROTECTED:
        if match := shape.search(text):
            low, high = int(match.groupdict().get("low") or 1), int(match["high"])
            found, text = (low, high), text[: match.start()] + " " + text[match.end() :]
            break
    else:
        if match := re.search(r"\blottery[ -]protect(?:ed|ion)\b", text):
            found, text = (1, LOTTERY), text[: match.start()] + " " + text[match.end() :]
    if found:
        first, last = (1, 30) if round_ == 1 else (31, 60)
        low, high = found
        if low > high or high >= last and low <= first or not first <= high <= last or (low != 1 and low < first):
            raise _Unread(f"has protection that can't be right. This round is picks {first} to {last}")
        found = (max(low, first), high)
    return found, text


def _means(league: League, team: str, year: int, round_: int) -> tuple[str, ...]:
    """Whose pick a team means by "2028 first": its own if it can still get that, or else the only other one it has.

    When it gets exactly one of some linked picks, it means whichever one that turns out to be.
    """

    def together(origin: str) -> tuple[str, ...]:
        for group in league.linked_firsts if round_ == 1 else ():
            if (origin, year) in group.picks:
                same_year = [i for i, pick in enumerate(group.picks) if pick[1] == year]
                if all(sum(owners[i] == team for i in same_year) <= 1 for owners, _ in group.ways):
                    could = [group.picks[i][0] for i in same_year if any(o[i] == team for o, _ in group.ways)]
                    return tuple(sorted(could, key=lambda t: (t != team, t)))
        return (origin,)

    those = [p for p in league.picks if (p.year, p.round) == (year, round_)]
    held = [p.team for p in those if p.owner == team]
    maybe = [p.team for p in those if team in p.could_go_to]
    if team in held or team not in held + maybe and not held + maybe:
        return (team,)
    choices = {together(origin) for origin in ([team, *maybe] if team in maybe else held + maybe)}
    if len(choices) == 1:
        return choices.pop()
    options = [
        {"id": f"{t} {year} {ROUNDS[round_]}", "name": f"{year} {ROUNDS[round_]} from the {league.teams[t].full_name}"}
        for t in dict.fromkeys(held + maybe)
    ]
    raise _Unread(SEVERAL, options)


def _without_taker(text: str, other: str, team_names: dict[str, list[str]]) -> str:
    """The text without "to the Gulls" or "with the Gulls". That says who gets the pick, not whose it is."""
    for found in re.finditer(r"\b(?:to|with|for)\b(.*?)(?=\b(?:from|via)\b|$)", text):
        name = " ".join(SMALL_WORDS.sub(" ", found[1]).split())
        if not name:
            continue
        if other not in find(name, team_names)[0]:
            raise _Unread(f'has "{name}" in it, which isn\'t the other team. {HOW}')
        return text[: found.start()] + " " + text[found.end() :]
    return text


def _pick(league: League, team: str, other: str, typed: str, team_names: dict[str, list[str]]) -> PickSent:
    text = re.sub(r"['’]s?\b", " ", typed.lower())
    years = re.findall(r"\b20\d\d\b", text)
    rounds = {1 for _ in re.findall(r"\b(first|1st|round 1)\b", text)}
    rounds |= {2 for _ in re.findall(r"\b(second|2nd|round 2|firsts? or seconds?)\b", text)}
    swap = bool(re.search(r"\bswaps?\b", text))
    rounds |= {1 for _ in re.findall(r"\bfirsts\b", text) if swap} | {
        2 for _ in re.findall(r"\bseconds\b", text) if swap
    }
    if len(set(years)) != 1 or len(rounds) != 1:
        raise _Unread(f"has to be one pick, with its year and round. {HOW}")
    year, (round_,) = int(years[0]), rounds
    if year < draft_year(league.season):
        raise _Unread(f"{DRAFT_OVER}. The next one is in {draft_year(league.season)}")
    own = bool(re.search(r"\bown\b", text))
    text = re.sub(r"\b20\d\d\b|\b(firsts?|1st|seconds?|2nd|round [12]|swaps?)\b", " ", text)
    protected, text = _protection(text, round_)
    text = _without_taker(text, other, team_names)
    left = " ".join(re.sub(r"[()–-]", " ", SMALL_WORDS.sub(" ", text)).split())
    if left:
        fits, _ = find(left, team_names)
        if len(fits) != 1:
            why = "fits more than one team" if fits else "isn't something we can read"
            raise _Unread(f'has "{left}" in it, which {why}. {HOW}')
        of = (fits[0],)
    else:
        try:
            of = (team,) if own else _means(league, team, year, round_)
        except _Unread as why:
            rest = (f" protected {protected[0]}-{protected[1]}" if protected else "") + " swap" * swap
            raise _Unread(why.problem, [{k: v + rest for k, v in option.items()} for option in why.options]) from None
    theirs: tuple[str, ...] | None = ()
    if swap:
        try:
            theirs = _means(league, other, year, round_)
        except _Unread:
            theirs = None
        else:
            found = [find_pick(league, (t, year, round_)) for t in theirs]
            if all(p and other not in (p.owner, *p.could_go_to) for p in found):
                theirs = ()
    return PickSent(year, round_, of, swap, theirs, protected)


def _step_parts(typed: str) -> tuple[list[str], list[str]]:
    """The picks in one step, and the cash: "2030 and 2031 seconds and $1,000,000" is two picks and some cash."""
    typed = re.sub(r"\b(first|second)s\b", r"\1", typed, flags=re.IGNORECASE)
    parts = [part for part in AND.split(typed) if part]
    cash = [part for part in parts if CASH.search(part)]
    parts = [part for part in parts if part not in cash]
    if not parts:
        return ([] if cash else [""]), cash
    rest = re.sub(r"\b20\d\d\b", " ", parts[-1])
    return [f"{part} {rest}" if YEAR_ONLY.fullmatch(part.strip()) else part for part in parts], cash


def _promised(typed: str) -> Cash:
    """Cash that only goes if the pick before it stays."""
    typed = INSTEAD.sub("", typed)
    if IF.search(typed) or PICK.search(typed):
        raise _Unread(CASH_WAITS_FOR_A_PICK)
    try:
        return _cash(typed)
    except _Unread as why:
        raise _Unread(f'has "{typed.strip()}" in it, which {why.problem}') from None


def _with_fallbacks(league: League, team: str, other: str, typed: str, team_names: dict[str, list[str]]) -> PickSent:
    """A pick, and what it turns into if its protection keeps it: "2029 first top-4 protected, then 2030 second"."""
    if WAITS.search(typed):
        raise _Unread("ties one pick to when another one is sent. That can't be typed yet. Give each pick its own year")
    if PUT_OFF.search(typed):
        raise _Unread("lets a team put a pick off by choice. We don't cover that yet")
    first, *later = THEN.split(typed)
    if later and NOTHING.fullmatch(later[-1]):
        later.pop()
    if not later and first == typed:
        return _pick(league, team, other, typed, team_names)
    split = [([first], []), *map(_step_parts, later)]
    if any(cash for _, cash in split[:-1]):
        raise _Unread("has something after cash. Cash always goes, so nothing can come after cash")
    parts = [picks for picks, _ in split]
    promised = [_promised(part) for part in split[-1][1]]
    steps: list[tuple[PickSent, ...]] = []
    for i, step in enumerate(parts):
        found = []
        for j, part in enumerate(step):
            try:
                found.append(_pick(league, team, other, part, team_names))
            except _Unread as why:
                around = [[*step[:j], "{}", *step[j + 1 :]] if k == i else one for k, one in enumerate(parts)]
                around[-1] = [*around[-1], *split[-1][1]]  # the cash
                whole = ", then ".join(" and ".join(one) for one in around)
                options = [option | {"id": whole.replace("{}", option["id"])} for option in why.options]
                raise _Unread(f'has "{part.strip()}" in it, which {why.problem}', options) from None
        steps.append(tuple(found))
    _check_order(steps, bool(promised))
    *before, after = steps
    known = sum(one.amount or 0 for one in promised)
    cash = (Cash(known),) * bool(known) + (Cash(None),) * (Cash(None) in promised)
    for (pick,) in reversed(before):
        after, cash = (replace(pick, otherwise=after, cash=cash),), ()
    return after[0]


def _check_order(steps: Sequence[tuple[PickSent, ...]], cash: bool) -> None:
    """Can these picks follow each other? Every step but the last needs protection, or the next could never happen.
    A first step with nothing after it needs it too, because "then nothing" was typed."""
    everything = [pick for step in steps for pick in step]
    if any(pick.swap for pick in everything) and cash:
        raise _Unread("has a swap and something that comes after it. We can't check those together yet")
    if any(pick.swap for pick in everything) and len(everything) > 1:
        raise _Unread("has a swap and a pick that comes after another one. We can't check those together yet")
    if cash and any(pick.protected for pick in steps[-1]):
        raise _Unread("has a protected pick and cash in one step. Only a pick with no protection can go with cash")
    if any(len(step) > 1 for step in steps[:-1]) or len(steps[-1]) > 1 and any(p.protected for p in steps[-1]):
        raise _Unread("has several picks in one step. Only the last step can have several, with no protection")
    if any(not pick.protected for step in steps[: max(len(steps) - 1, 1)] for pick in step):
        raise _Unread('has something after "then", but the pick before it has no protection, so it always goes')
    keys = [key for pick in everything for key in pick.keys()]
    if len(keys) != len(set(keys)):
        raise _Unread("has the same pick in it twice")
    for before, after in zip(steps, steps[1:], strict=False):  # a step with only cash has no picks
        if any((pick.year, pick.round) < (before[0].year, before[0].round) for pick in after):
            raise _Unread("goes back to a pick that is made before the protected one, so it would already be gone")


RIGHTS = re.compile(r"\brights\b", re.IGNORECASE)
RIGHTS_WORDS = re.compile(r"['’]s?(?=\s+(?:draft\s+)?rights\b)|\b(the|draft|rights|to|of|for)\b", re.IGNORECASE)


def _rights(league: League, name: str) -> Rights:
    """The draft rights to someone with this name. Without a player if he isn't on our list."""

    def unread(problem: str, players: Sequence[str] = ()) -> _Unread:
        return _Unread(problem, [draft_rights.option(league, player) for player in players], "draft rights")

    if not name:
        raise unread('doesn\'t say whose they are. Write it like "draft rights to" and his name')
    everyone = known_names(league)[1]
    fits, close = find(name, {id_: everyone[id_] for id_ in league.draft_rights})
    if len(fits) == 1:
        return Rights(league.players[fits[0]].name, fits[0])
    if fits:
        raise unread(SEVERAL, fits)
    others = find(name, everyone)[0]
    if len(others) == 1 and (signed := league.contract(others[0])):
        his, club = league.players[signed.player].name, league.teams[signed.team].name
        raise unread(f"{his} has signed with the {club}, {HAS_SIGNED}")
    if close:
        raise unread("not found", close)
    return Rights(league.players[others[0]].name if len(others) == 1 else name)


def _asset(league: League, team: str, other: str, typed: str, team_names: dict[str, list[str]]) -> Asset | None:
    """A pick, a swap, draft rights or cash. None if it's none of those. Raises _Unread if it is one we can't read."""
    if CASH.search(typed):
        first, *later = THEN.split(typed)
        if later and PICK.search(first) and not CASH.search(first):
            return _with_fallbacks(league, team, other, typed, team_names)
        if PICK.search(typed) or later or IF.search(typed):
            raise _Unread(CASH_WAITS_FOR_A_PICK)
        return _cash(typed)
    if not PICK.search(typed):
        return None
    if RIGHTS.search(typed) and not re.search(r"\bswaps?\b|\b20\d\d\b", typed, re.IGNORECASE):
        return _rights(league, " ".join(RIGHTS_WORDS.sub(" ", typed).split()))
    return _with_fallbacks(league, team, other, typed, team_names)


def _option(typed: str) -> tuple[str, str | None]:
    """What was typed without "with his option picked up", and which of the two it said, if any."""
    for how, shape in OPTIONS.items():
        if found := shape.search(typed):
            return f"{typed[: found.start()]} {typed[found.end() :]}".strip(), how
    return typed, None


def _together(names: Sequence[str]) -> list[str]:
    """What was typed, with what belongs to a pick or cash back on it, such as "then 2030 first", after a comma."""
    whole: list[str] = []
    for name in names:
        last = THEN.split(whole[-1])[1:][-1:] if whole else []  # what was typed after the last "then"
        only_years = bool(last) and all(YEAR_ONLY.fullmatch(part) for part in AND.split(last[0]))
        if last and (only_years or AND.match(name)):
            whole[-1] += f" and {AND.sub(' ', name, count=1) if AND.match(name) else name}"
        elif whole and not PICK.search(whole[-1]) and _option(name)[1] and not _option(name)[0]:
            whole[-1] += f" {name}"
        elif whole and PICK.search(whole[-1]) and (THEN.match(name) or WAITS.search(name) or PUT_OFF.search(name)):
            whole[-1] += f", {name}"
        elif whole and CASH.search(whole[-1]) and (THEN.match(name) or IF.match(name)):
            whole[-1] += f", {name}"  # cash with a backup, which _asset turns down
        else:
            whole.append(name)
    return whole


def _taker(typed: str, others: Sequence[str], team_names: dict[str, list[str]]) -> tuple[str, str | None]:
    """What is sent and which of these teams gets it, from "Jasper Fairweather to the Goats". The team is None if the
    text doesn't say. Raises _Unread if it names a team that isn't one of them."""
    wrong = None
    for found in reversed(list(TAKER.finditer(typed))):
        name = " ".join(SMALL_WORDS.sub(" ", found["who"].lower()).split())
        if not name or name.isdigit():
            continue
        fits = find(name, team_names)[0]
        ours = [team for team in fits if team in others]
        if len(ours) == 1:
            return " ".join((typed[: found.start()] + " " + typed[found.end() :]).split()), ours[0]
        wrong = wrong or (name if fits else None)
    if wrong and len(others) > 1:
        raise _Unread(f'has "{wrong}" in it, which isn\'t one other team in this trade')
    return typed, None


def _twice(assets: Sequence[Asset]) -> bool:
    # A swap between two teams whose picks are linked has the same picks on both sides, so each asset counts once
    keys = [key for a in assets if isinstance(a, PickSent) for key in set(a.every_key())]
    return len(keys) != len(set(keys))


def _same_name(league: League, player: str, typed: str, team: str) -> list[str]:
    """Anyone with exactly this player's name whose draft rights the team holds. Typing an id is clear."""
    name = league.players[player].name
    held = [one.player for one in league.draft_rights.values() if one.team == team]
    return [] if typed == player else [other for other in held if league.players[other].name == name]


def read_trade(
    league: League,
    typed: Sequence[tuple[str, Sequence[str]]],
    pick: Callable[[str, str, dict], list[str]],
    questions: list[dict],
    team_names: dict[str, list[str]],
    player_names: dict[str, list[str]],
) -> Deal | None:
    """The trade, or None if a name has to be cleared up first. Then questions says which.

    With three or more teams, everything has to say who gets it: "Jasper Fairweather to the Goats".
    """
    ids = [pick(team, "team", team_names) for team, _ in typed]
    if not all(ids):
        return None
    teams = [id_ for (id_,) in ids]
    if again := [i for i, team in enumerate(teams) if team in teams[:i]]:
        questions.append({"asked": typed[again[0]][0], "about": "team", "problem": "same team twice", "options": []})
        return None
    asked = len(questions)
    plays_for = {id_: salary.team for id_ in player_names if (salary := league.contract(id_))}
    players: dict[tuple[str, str], list[str]] = {}
    assets: dict[tuple[str, str], list[Asset]] = {}
    decided: dict[str, str] = {}
    for team, (_, names) in zip(teams, typed, strict=True):
        others = [other for other in teams if other != team]
        ours = {id_: names_ for id_, names_ in player_names.items() if plays_for.get(id_) == team}
        for whole in _together(names):
            without, how = _option(whole)
            is_player = not PICK.search(without)
            if is_player and EARLY_END.search(whole):
                problem = "has an early termination option in it. The CBA only lets a trade pick up or turn down a "
                problem += "player or team option (rule T10), so he can't be traded until that is given up"
                questions.append({"asked": whole, "about": "option", "problem": problem, "options": []})
                continue
            whole, how = (without, how) if is_player else (whole, None)
            try:
                name, taker = _taker(whole, others, team_names)
                if not taker and len(others) > 1:
                    problem = "doesn't say which team gets it. Write it like "
                    raise _Unread(f'{problem}"{whole} to the {league.teams[others[0]].name}"')
            except _Unread as why:
                questions.append({"asked": whole, "about": "taker", "problem": why.problem, "options": []})
                continue
            other = taker or others[0]
            words_only = ONLY_ASSET.fullmatch(name) and not name.isdigit()
            fits = () if words_only else find(name, ours)[0]
            if fits and not exactly(name, ours) and exactly(name, player_names):
                fits = ()  # it's all of someone else's name or nickname, and only the start of a teammate's
            if len(fits) == 1 and (same := _same_name(league, fits[0], name, team)):
                options = [{"id": fits[0], "name": player_names[fits[0]][0], "team": league.teams[team].full_name}]
                options += [draft_rights.option(league, player) for player in same]
                questions.append({"asked": name, "about": "player", "problem": SEVERAL, "options": options})
                continue
            known = () if words_only or fits else find(name, player_names)[0]
            unsigned = bool(known) and all(id_ in league.draft_rights for id_ in known)
            if not fits and (unsigned or not known):
                try:
                    asset = _rights(league, name) if unsigned else _asset(league, team, other, name, team_names)
                except _Unread as why:
                    to = f" to {other}" * (len(others) > 1)  # so that a choice can be typed as it is
                    options = [option | {"id": option["id"] + to} for option in why.options]
                    questions.append({"asked": name, "about": why.about, "problem": why.problem, "options": options})
                    continue
                if asset:
                    assets.setdefault((team, other), []).append(asset)
                    continue
            ours_first = fits or not known and about_as_close(name, ours, player_names)
            if found := pick(name, "player", ours if ours_first else player_names):
                if fits:
                    players.setdefault((team, other), []).extend(found)
                    if how and (problem := problem_with(league, found[0], how)):
                        asked_name = player_names[found[0]][0]
                        questions.append({"asked": asked_name, "about": "option", "problem": problem, "options": []})
                    elif how and decided.setdefault(found[0], how) != how:
                        problem = "can't have his option both picked up and turned down"
                        questions.append({"asked": name, "about": "option", "problem": problem, "options": []})
                else:
                    options = [{"id": found[0], "name": player_names[found[0]][0]}]
                    options[0]["team"] = league.teams[plays_for[found[0]]].full_name if found[0] in plays_for else None
                    problem = f"{NOT_ON} {league.teams[team].name}"
                    questions.append({"asked": name, "about": "player", "problem": problem, "options": options})
    if len(questions) == asked and _twice([asset for sent in assets.values() for asset in sent]):
        everything = ", ".join(name for _, names in typed for name in names)
        questions.append(
            {"asked": everything, "about": "pick", "problem": "has the same pick in it twice", "options": []}
        )
    rights = [asset.player for sent in assets.values() for asset in sent if isinstance(asset, Rights) and asset.player]
    for player in sorted({player for player in rights if rights.count(player) > 1}):
        problem = "has the same draft rights in it twice"
        name = player_names[player][0]
        questions.append({"asked": name, "about": "draft rights", "problem": problem, "options": []})
    sent_to: dict[str, str] = {}
    for (_, taker), sent in players.items():
        for player in dict.fromkeys(sent):
            if sent_to.setdefault(player, taker) != taker:
                name = player_names[player][0]
                questions.append({"asked": name, "about": "player", "problem": "goes to two teams", "options": []})
    if len(questions) > asked:
        return None
    parcels = [
        Parcel(*way, tuple(dict.fromkeys(players.get(way, ()))), tuple(assets.get(way, ())))
        for way in {**players, **assets}
    ]
    return Deal(tuple(teams), tuple(parcels), tuple(sorted(decided.items())))
