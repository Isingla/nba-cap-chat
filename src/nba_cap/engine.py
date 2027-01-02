"""The one front door. The command line, the chatbot and the website all call answer()."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import partial
from itertools import chain

from . import draft_rights, reasons, reported
from .data import League
from .dates import next_open_day
from .facts import cite, day_in_words, explain, figures, last_day
from .likeliest import likeliest
from .limits import LEGAL
from .most import AskedMost, most_offer
from .names import find
from .scenario import builds_on, in_short, settled
from .sheet import being_checked, by_pay, cap_sheet, rules_used
from .signing import Offer, sign, unlisted
from .signing import rules_in as signing_rules
from .trade import rules_in, trade
from .two_way_deals import TwoWayOffer, sign_two_way
from .typed import known_names, read_offer, read_trade
from .waivers import claim, waive
from .waivers import rules_in as waiver_rules

# From the league, the move, how to look a name up and where questions go, to the move. None if it's a question first
Reads = Callable[[League, dict, Callable, list[dict]], dict | None]
NOT_CHECKED = {
    "extend": "extensions",
    "sign-and-trade": "sign-and-trades",
}


def answer(
    league: League,
    *,
    teams: Sequence[str] = (),
    players: Sequence[str] = (),
    moves: Sequence[dict] = (),
    all_ways: bool = False,
    clock: datetime | None = None,
    read: Reads | None = None,
) -> dict:
    """Answer in plain data: dollars are whole numbers, dates are text, and None is something we don't know.

    teams and players are names as a person typed them. A name that fits several, or none, comes back in "questions".
    Its "likeliest" is the id of the option a person most likely means, or None if none is likelier.
    moves is one made-up move, or several in the order they happen. Each one is checked against where the ones before it
    left the teams. It stops at the first one that isn't legal, or that has something to clear up, and "scenario" says
    which. Nothing is ever saved: the real rosters stay as they are. started_from has the cap sheets of the teams in the
    moves before any of them, in the same shape as cap_sheets.
    A trade is {"kind": "trade", "sends": [("Gulls", ["Larkspur"]), ("Goats", [])]}.
    With three or more teams, each thing says who gets it: ("Gulls", ["Larkspur to the Goats", "2029 first to Foxes"]).
    A player's option can be part of it: "Larkspur with his option picked up", or "turned down".
    A signing is {"kind": "sign", "team": "Gulls", "player": "Dovetail", "salary": "$5,000,000", "seasons": 2}, where
    salary is what he's paid this season and can be "minimum", or "two-way" for a two-way deal, which can't have any of
    the rest. It can have "unlikely_bonuses", a yearly "raise" in percent, and "option": True if its last season is an
    option. "guaranteed" is a list of (season, how much), where how much is "yes", "no" or an amount. A season it leaves
    out counts as fully guaranteed. Without a salary, or with "most", the answer is the most the team can offer, for any
    number of seasons or the one given, and "most_offer" says what that is.
    {"kind": "waive", "team": "Gulls", "player": "Larkspur"} waives someone, and "claim" claims him off waivers, or
    asks what would happen if his team waived him.
    {"kind": "reported", "name": "Larkspur"} is the trade or signing he's in that was reported and isn't official yet,
    by a player in it or by its own name. It's checked as a made-up move. For a signing with no pay reported,
    that is the most the team could offer him. "reported" lists the ones that the players asked about are in,
    unless it was added as a move: the real rosters don't have them yet.
    Any other kind of move comes back as one we don't check yet. After a move, cap_sheets shows where it leaves its
    teams. all_ways adds every other kind of legal way to match a trade's salaries, to sign the player, or to claim him.

    A move is checked today, or on the day in its "day", such as "2027-01-31". clock is the time in New York, where the
    league keeps its own. After the trade deadline has passed that day, a trade with no day is checked on the next one.
    A later move with no day is on the day of the one before it.
    Without a clock, and always for a made-up league, today is the day the rosters are from.

    read is for moves in another shape, such as a form's (form_answers.py), where "move" says which kind it is. It turns
    each one into a move from the list above. It gets the league as the moves before it left it, because who is on which
    team can hang on them.

    "data" has "not_yet" only if the data is behind this code: what each missing format change adds, by its name. If a
    verdict could depend on one, no verdict is sure, and each move has "data_behind".
    """
    questions = []
    team_names, player_names = known_names(league)

    def pick(league: League, typed: str, about: str, names: dict[str, list[str]]) -> list[str]:
        fits, close = find(typed, names)
        if len(fits) == 1:
            return fits
        options = [{"id": id_, "name": names[id_][0]} for id_ in fits or close]
        if about == "player":
            options = [
                draft_rights.option(league, option["id"])
                if option["id"] in league.draft_rights
                else option | {"team": _team_of(league, option["id"])}
                for option in options
            ]
        problem = "fits several" if fits else "not found"
        questions.append({"asked": typed, "about": about, "problem": problem, "options": options})
        return []

    now = league.as_of
    if clock and not league.made_up:
        now = max(now, next_open_day(clock, figures(league.season)))
    done = _line_up(league, moves, _Typed(pick, questions, team_names, player_names, read), now, all_ways)
    asked_for = [id_ for typed in teams for id_ in pick(done.after, typed, "team", team_names)]
    found = [
        _contracts(done.after, id_) for typed in players for id_ in pick(done.after, typed, "player", player_names)
    ]
    touched = dict.fromkeys([*asked_for, *done.teams])
    sheets = [cap_sheet(done.after, league.teams[id_]) for id_ in touched]
    before = [cap_sheet(replace(league, day=now), league.teams[id_]) for id_ in dict.fromkeys(done.teams)]
    added = [move["reported"]["id"] for move in done.checked if move.get("reported")]
    asked_about = [one["player"]["id"] for one in found] + [id_ for move in done.checked for id_ in _players_in(move)]
    # "He isn't on that team" is about someone too, but a spelling that comes close isn't
    said = [q["options"] for q in questions if q["about"] == "player" and q["problem"] != "not found"]
    asked_about += [options[0]["id"] for options in said if len(options) == 1]
    _mark_likeliest(done.after, questions)
    rules = set().union(*map(rules_used, sheets), *(move["rules"] for move in done.checked))
    return {
        "data": about_data(league),
        "moves": done.checked,
        "scenario": done.scenario,
        "started_from": before,
        "cap_sheets": sheets,
        "players": found,
        "reported": reported.about(league, asked_about, added),
        "questions": questions,
        "rules": {rule: cite(rule) | {"explanation": explain(rule, league.season)} for rule in sorted(rules)},
    }


def _mark_likeliest(league: League, questions: list[dict], kind: str | None = None) -> None:
    for question in questions:
        if "likeliest" not in question:
            question["likeliest"] = likeliest(league, question, kind)


def about_data(league: League) -> dict:
    about = {"name": league.name, "made_up": league.made_up, "as_of": league.as_of.isoformat()}
    if league.not_yet:  # so no answer can leave it out without a word, whatever the move's own code says
        about["not_yet"] = {name: change.adds for name, change in league.not_yet.items()}
    return about


@dataclass(frozen=True)
class _Typed:
    """What reading a move needs: how to look a name up, and where to put what has to be cleared up first."""

    pick: Callable[[League, str, str, dict], list[str]]  # the league is where the moves so far left it
    questions: list[dict]
    team_names: dict[str, list[str]]
    player_names: dict[str, list[str]]
    read: Reads | None


@dataclass(frozen=True)
class _Done:
    checked: list[dict]
    teams: list[str]  # every team the moves touched
    after: League
    scenario: dict


def _line_up(league: League, moves: Sequence[dict], typed: _Typed, now: date, all_ways: bool) -> _Done:
    """Check each move against where the ones before it left the teams. The league itself is never changed."""
    checked, teams, stopped, earliest = [], [], None, now
    for number, move in enumerate(moves, 1):
        why = "question"
        if typed.read:
            kind = move["move"]
            move = typed.read(league, move, partial(typed.pick, league), typed.questions)
            _mark_likeliest(league, typed.questions, kind)
        if move and (day := _day(league, move.get("day"), earliest, typed.questions, follows=number > 1)):
            before = replace(league, day=day)
            found = _check(before, move, typed, all_ways)
            _mark_likeliest(before, typed.questions, move["kind"])
            if found:
                result, after, touched = found
                result = _as_sure_as_the_data(before, result)
                result |= {"number": number, "builds_on": builds_on(checked)}
                result |= {"assumes_todays_rosters": day > now, "left_out": after is before}
                checked.append(result)
                teams += touched
                if "not legal" not in result["verdict"]:
                    league, earliest = settled(before, after, result), day
                    continue
                why, league = result["verdict"], before
        stopped = {"move": number, "why": why}
        break
    return _Done(checked, teams, league, in_short(league, len(moves), stopped, now, earliest))


SURE = {LEGAL: "likely legal", "not legal": "likely not legal"}


def _as_sure_as_the_data(league: League, move: dict) -> dict:
    """No verdict is sure while the data lacks something that one could depend on.

    That goes for every move, because the code for one kind can forget to ask. "data_behind" then says what the data
    lacks, and the verdict from what is there. A move has it only on such data.
    """
    if not (lacks := [change.adds for change in league.not_yet.values() if not change.no_verdict]):
        return move

    def less_sure(part: object) -> object:
        if isinstance(part, list | tuple):
            return [less_sure(one) for one in part]
        if not isinstance(part, dict):
            return part
        return {name: SURE.get(one, one) if name == "verdict" else less_sure(one) for name, one in part.items()}

    lowered = less_sure(move) | {"data_behind": {"lacks": lacks, "verdict": move["verdict"]}}
    if move["kind"] == "trade":
        lowered["reason"] = reasons.if_data_is_behind(move["reason"], move["verdict"])
        said = [(team["most_it_can_take_in"], *(one["combine"] for one in team["gets"])) for team in lowered["teams"]]
        for one in filter(None, chain.from_iterable(said)):
            one["sure"] = False
    return lowered


def _check(league: League, move: dict, typed: _Typed, all_ways: bool) -> tuple[dict, League, list[str]] | None:
    """The answer for one move, the league after it and the teams in it. None if something has to be cleared up first.

    The league comes back as it was if the move can't happen, or if we can't work out what it would do.
    """
    pick, questions = partial(typed.pick, league), typed.questions
    team_names, player_names = typed.team_names, typed.player_names
    if move["kind"] == "sign":
        asked = len(questions)
        if offer := read_offer(league, move, pick, questions, team_names, player_names):
            check = {Offer: sign, TwoWayOffer: sign_two_way, AskedMost: most_offer}[type(offer)]
            result, after = check(league, offer, all_ways)
            return result | {"rules": sorted(signing_rules(result))}, after, [offer.team]
        if [(q["about"], q["options"]) for q in questions[asked:]] != [("player", [])]:
            return None
        questions.pop()  # nobody we know has a name like that, so he isn't on the list
        (team,) = pick(move["team"], "team", team_names)
        result = unlisted(league, team, move["player"])
        return result | {"rules": sorted(signing_rules(result))}, league, []
    if move["kind"] in ("waive", "claim"):
        found = pick(move["team"], "team", team_names)
        if move["kind"] == "waive" and found:
            who = _on_the_team(league, found[0], move["player"], pick, questions, player_names)
        else:
            who = pick(move["player"], "player", player_names)
        if not found or not who:
            return None
        if move["kind"] == "waive":
            result, after = waive(league, found[0], who[0])
        else:
            result, after = claim(league, found[0], who[0], all_ways)
            found = [*found, *([result["from_team"]["id"]] if result["from_team"] else [])]
        return result | {"rules": sorted(waiver_rules(result))}, after, found
    if move["kind"] == "reported":
        if not (one := reported.look_up(league, move["name"], pick, questions)):
            return None
        if one.why:
            problem = f"was reported, but it doesn't fit the rosters any more: {one.why}"
            questions.append({"asked": move["name"], "about": "reported move", "problem": problem, "options": []})
            return None
        if not (found := _check(league, one.move, typed, all_ways)):
            return None
        result, after, touched = found
        return result | {"reported": reported.in_plain(league, one)}, after, touched
    if move["kind"] != "trade":
        return _not_checked(league, move), league, []
    if len(move["sends"]) < 2:
        raise ValueError("a trade needs at least two teams")
    if not (deal := read_trade(league, move["sends"], pick, questions, team_names, player_names)):
        return None
    result, after = trade(league, deal, all_ways)
    return result | {"rules": sorted(rules_in(result))}, after, list(deal.teams)


def _on_the_team(league: League, team: str, typed: str, pick, questions: list[dict], names: dict) -> list[str]:
    """The player on that team. Someone who isn't on it comes back in questions."""
    ours = {id_: name for id_, name in names.items() if (his := league.contract(id_)) and his.team == team}
    fits = [
        id_ for id_ in find(typed, names)[0] if id_ in ours
    ]  # a whole name on another team wins over part of one here
    if fits:
        return fits if len(fits) == 1 else pick(typed, "player", ours)
    if not (found := pick(typed, "player", names)):
        return []
    option = {"id": found[0], "name": names[found[0]][0], "team": _team_of(league, found[0])}
    problem = f"is not on the {league.teams[team].name}, so they can't waive him"
    questions.append({"asked": typed, "about": "player", "problem": problem, "options": [option]})
    return []


def _players_in(move: dict) -> list[str]:
    """Everyone who changes teams in it, or would have."""
    his = [move["player"]["id"]] if move.get("player") else []
    return [id_ for id_ in his if id_] + [sent["player"] for team in move["teams"] for sent in team["sends"]]


def _not_checked(league: League, move: dict) -> dict:
    """A kind of move the engine doesn't know yet. It says so, and never guesses."""
    what = f"we don't check {NOT_CHECKED.get(move['kind'], 'this kind of move')} yet"
    unclear = [{"rule": None, "what": what, "missing_fact": False, "link": None, "question": None, "figure": None}]
    about = {"kind": move["kind"], "day": league.day.isoformat(), "verdict": "can't tell"}
    about |= {"teams": [], "leans": [], "unclear": unclear, "rules": [], "conditions": [], "checks": []}
    about |= {"first_day": None}
    return about | {"closes_at": None, "notes": []}


def _day(league: League, typed: str | None, now: date, questions: list[dict], *, follows: bool = False) -> date | None:
    """The day to check a move on, or None if we can't. Then questions says why.

    now is the day if nobody typed one. follows is if that's the day of the move before this one.
    """
    last = last_day(league.season)
    try:
        day = date.fromisoformat(typed) if typed else now
    except ValueError:
        problem = "isn't a day we can read. Write it like 2027-01-31"
    else:
        if (now if follows else league.as_of) <= day <= last:
            return day
        problem = (
            f"we can only check days up to {day_in_words(last)}. A new season starts after that, with new cap figures"
            if day > last
            else f"the move before it is on {day_in_words(now)}, and moves have to be in order"
            if follows
            else f"our rosters are from {day_in_words(league.as_of)}, so we can't check an earlier day"
        )
    questions.append({"asked": typed or "today", "about": "day", "problem": problem, "options": []})
    return None


def _team_of(league: League, player: str) -> str | None:
    salary = league.contract(player)
    return league.teams[salary.team].full_name if salary else None


def _contracts(league: League, player: str) -> dict:
    rows = by_pay([s for s in league.salaries if s.player == player and s.season >= league.season], league)
    his = league.draft_rights.get(player)
    held_by = {"id": his.team, "name": league.teams[his.team].full_name} if his else None
    return {
        "player": {"id": player, "name": league.players[player].name},
        "draft_rights": draft_rights.plain(league, his) | {"team": held_by} if his else None,
        "contracts": [
            {
                "season": s.season,
                "team": {"id": s.team, "name": league.teams[s.team].full_name},
                "status": s.status,
                "cap_hit": s.cap_hit,
                "share_of_cap": list(s.share_of_cap) or None,
                "being_checked": being_checked(s),
                "option": s.option or None,
                "guaranteed": s.guaranteed or None,
            }
            for s in sorted(rows, key=lambda s: s.season)
        ],
    }
