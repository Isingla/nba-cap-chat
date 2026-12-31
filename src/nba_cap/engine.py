"""The one front door. The command line, the chatbot and the website all call answer()."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime

from .data import League
from .dates import next_open_day
from .facts import cite, day_in_words, figures, last_day
from .most import most_offer
from .names import find
from .sheet import being_checked, by_pay, cap_sheet, rules_used
from .signing import Offer, sign, unlisted
from .signing import rules_in as signing_rules
from .trade import rules_in, trade
from .typed import read_offer, read_trade
from .waivers import claim, waive
from .waivers import rules_in as waiver_rules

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
) -> dict:
    """Answer in plain data: dollars are whole numbers, dates are text, and None is something we don't know.

    teams and players are names as a person typed them. A name that fits several, or none, comes back in "questions".
    moves is one made-up move for now. A trade is {"kind": "trade", "sends": [("Gulls", ["Larkspur"]), ("Goats", [])]}.
    With three or more teams, each thing says who gets it: ("Gulls", ["Larkspur to the Goats", "2029 first to Foxes"]).
    A player's option can be part of it: "Larkspur with his option picked up", or "turned down".
    A signing is {"kind": "sign", "team": "Gulls", "player": "Dovetail", "salary": "$5,000,000", "seasons": 2}, where
    salary is what he's paid this season and can be "minimum". It can have "unlikely_bonuses", a yearly "raise" in
    percent, and "option": True if its last season is an option. Without a salary, or with "most", the answer is
    the most the team can offer, for any number of seasons or the one given, and "most_offer" says what that is.
    {"kind": "waive", "team": "Gulls", "player": "Larkspur"} waives someone, and "claim" claims him off waivers, or
    asks what would happen if his team waived him.
    Any other kind of move comes back as one we don't check yet. After a move, cap_sheets shows where it leaves its
    teams. all_ways adds every other kind of legal way to match a trade's salaries, to sign the player, or to claim him.

    A move is checked today, or on the day in its "day", such as "2027-01-31". clock is the time in New York, where the
    league keeps its own. After the trade deadline has passed that day, a trade with no day is checked on the next one.
    Without a clock, and always for a made-up league, today is the day the rosters are from.
    """
    questions = []
    team_names = {team.id: [team.full_name, team.name] for team in league.teams.values()}
    player_names = {player.id: [player.name] for player in league.players.values()}

    def pick(typed: str, about: str, names: dict[str, list[str]]) -> list[str]:
        fits, close = find(typed, names)
        if len(fits) == 1:
            return fits
        options = [{"id": id_, "name": names[id_][0]} for id_ in fits or close]
        if about == "player":
            options = [option | {"team": _team_of(league, option["id"])} for option in options]
        problem = "fits several" if fits else "not found"
        questions.append({"asked": typed, "about": about, "problem": problem, "options": options})
        return []

    if len(moves) > 1:
        raise ValueError("only one move at a time can be checked so far")
    checked = []
    now = league.as_of
    if clock and not league.made_up:
        now = max(now, next_open_day(clock, figures(league.season)))
    for move in moves:
        if not (day := _day(league, move.get("day"), now, questions)):
            continue
        league = replace(league, day=day)
        if move["kind"] == "sign":
            asked = len(questions)
            if offer := read_offer(league, move, pick, questions, team_names, player_names):
                check = sign if isinstance(offer, Offer) else most_offer
                result, league = check(league, offer, all_ways)
                teams = [*teams, offer.team]
            elif [(q["about"], q["options"]) for q in questions[asked:]] == [("player", [])]:
                questions.pop()  # nobody we know has a name like that, so he isn't on the list
                (team,) = pick(move["team"], "team", team_names)
                result = unlisted(league, team, move["player"])
            else:
                continue
            checked.append(result | {"assumes_todays_rosters": day > now, "rules": sorted(signing_rules(result))})
        elif move["kind"] in ("waive", "claim"):
            found = pick(move["team"], "team", team_names)
            if move["kind"] == "waive" and found:
                who = _on_the_team(league, found[0], move["player"], pick, questions, player_names)
            else:
                who = pick(move["player"], "player", player_names)
            if not found or not who:
                continue
            if move["kind"] == "waive":
                result, league = waive(league, found[0], who[0])
            else:
                result, league = claim(league, found[0], who[0], all_ways)
            checked.append(result | {"assumes_todays_rosters": day > now, "rules": sorted(waiver_rules(result))})
            teams = [*teams, *found]
        elif move["kind"] != "trade":
            checked.append(_not_checked(league, move, day > now))
        elif len(move["sends"]) < 2:
            raise ValueError("a trade needs at least two teams")
        elif deal := read_trade(league, move["sends"], pick, questions, team_names, player_names):
            result, league = trade(league, deal, all_ways)
            checked.append(result | {"assumes_todays_rosters": day > now, "rules": sorted(rules_in(result))})
            teams = [*teams, *deal.teams]
    sheets = [cap_sheet(league, league.teams[id_]) for typed in teams for id_ in pick(typed, "team", team_names)]
    found = [_contracts(league, id_) for typed in players for id_ in pick(typed, "player", player_names)]
    rules = set().union(*map(rules_used, sheets), *(move["rules"] for move in checked))
    return {
        "data": {"name": league.name, "made_up": league.made_up, "as_of": league.as_of.isoformat()},
        "moves": checked,
        "cap_sheets": sheets,
        "players": found,
        "questions": questions,
        "rules": {rule: cite(rule) for rule in sorted(rules)},
    }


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


def _not_checked(league: League, move: dict, later: bool) -> dict:
    """A kind of move the engine doesn't know yet. It says so, and never guesses."""
    what = f"we don't check {NOT_CHECKED.get(move['kind'], 'this kind of move')} yet"
    unclear = [{"rule": None, "what": what, "missing_fact": False, "link": None, "question": None, "figure": None}]
    about = {"kind": move["kind"], "day": league.day.isoformat(), "verdict": "can't tell"}
    about |= {"teams": [], "leans": [], "unclear": unclear, "rules": [], "conditions": [], "checks": []}
    about |= {"first_day": None}
    return about | {"closes_at": None, "notes": [], "assumes_todays_rosters": later}


def _day(league: League, typed: str | None, now: date, questions: list[dict]) -> date | None:
    """The day to check a move on, or None if we can't. Then questions says why."""
    last = last_day(league.season)
    try:
        day = date.fromisoformat(typed) if typed else now
    except ValueError:
        problem = "isn't a day we can read. Write it like 2027-01-31"
    else:
        if league.as_of <= day <= last:
            return day
        problem = (
            f"we can only check days up to {day_in_words(last)}. A new season starts after that, with new cap figures"
            if day > last
            else f"our rosters are from {day_in_words(league.as_of)}, so we can't check an earlier day"
        )
    questions.append({"asked": typed or "today", "about": "day", "problem": problem, "options": []})
    return None


def _team_of(league: League, player: str) -> str | None:
    salary = league.contract(player)
    return league.teams[salary.team].full_name if salary else None


def _contracts(league: League, player: str) -> dict:
    rows = by_pay([s for s in league.salaries if s.player == player and s.season >= league.season], league)
    return {
        "player": {"id": player, "name": league.players[player].name},
        "contracts": [
            {
                "season": s.season,
                "team": {"id": s.team, "name": league.teams[s.team].full_name},
                "status": s.status,
                "cap_hit": s.cap_hit,
                "being_checked": being_checked(s),
                "option": s.option or None,
                "guaranteed": s.guaranteed or None,
            }
            for s in sorted(rows, key=lambda s: s.season)
        ],
    }
