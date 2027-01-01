"""Rule L15: the exception a team gets for a player who is out for the season, and what it does in a trade.

It takes in one player, up to its amount and $100,000, if his deal ends this season. Nothing is left of it after that.
The team loses it if it trades the injured player first. Once it's used, he leaves no trade exception that season.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from math import inf

from . import rookie_extensions
from .assets import DISABLED, CapException
from .data import League, Salary
from .dates import open_option
from .limits import current_exceptions
from .matching import NO_LIMIT_KNOWN, Amount, Doubt, HeldException, Range
from .parcels import Deal
from .unconfirmed import Fact, exception_can_be_used, exception_is_open

OPTION, SAME_TRADE = "L15-open-option", "L15-same-trade"  # the questions in rules.json
BONUSES, HIS_PAY = "L15-unlikely-bonuses", "L15-pay-of-the-injured"
# Not in rules.json: a gap in our data, and a rule that only the CBA states
WHO, EXTRA = "L15-who", "L15-extra-over-the-apron"
NOT_SAID = "Our data doesn't say who he is"
MAY_BE_KEPT = "The team could also have matched salaries in an earlier move here, and then it still has it"
NOT_THE_PLAYER = "It is lost if the player it's for was in an earlier trade, and our data doesn't say who that is"


def _ours(league: League, team: str) -> list[tuple[int, CapException]]:
    """The ones it could still use, or may get."""
    return [
        (key, e)
        for key, e in current_exceptions(league, team)
        if e.kind == DISABLED and exception_can_be_used(league, e)
    ]


def _used(league: League, team: str) -> list[CapException]:
    """The ones it has used this season, or may have. They still count once their last day is over."""
    mine = (e for e in league.exceptions if (e.team, e.season, e.kind) == (team, league.season, DISABLED))
    return [e for e in mine if e.status == "used up"]


def _surely_used(league: League, e: CapException) -> bool:
    """Whether one that our data calls used up is that for sure."""
    return not exception_can_be_used(league, e)


def _key(question: str, player: str, team: str = "") -> tuple[str, ...]:
    return question, player, team


def _is_open(league: League, question: str, player: str, team: str = "") -> bool:
    return _key(question, player, team) not in league.trusted


def facts(league: League, deal: Deal) -> list[Fact]:
    """What a trade rests on when a team uses such an exception in it, or has used one for a player it sends."""
    found = []

    def add(question: str, player: str, what: str, team: str = "") -> None:
        found.append(Fact(_key(question, player, team), "L15", what, None, "", (), question=question))

    for team in deal.teams:
        sends = {player for parcel in deal.out_of(team) for player in parcel.players}
        gets = [player for parcel in deal.into(team) for player in parcel.players]
        ours, name = _ours(league, team), league.teams[team].name
        if gets and not sends and any(not e.injured_player for _, e in ours):
            what = f"that the {name} still have the player their injured player exception is for"
            found.append(Fact(_key(WHO, "", team), "L15", what, None, "", (), why=NOT_SAID))
        if sends and any(not e.injured_player for e in _used(league, team)):
            what = f"that the {name} don't send the player they used an injured player exception for"
            found.append(Fact(_key(WHO, "", team), "L15", what, None, "", (), why=NOT_SAID))
        if gets and ours:
            what = "that a team over the first apron gets the extra $100,000 in an injured player exception"
            only = "The CBA says so, and no other source we found does"
            found.append(Fact(_key(EXTRA, "", team), "L15", what, None, "", (), why=only))
        for player in gets if ours else ():
            who = league.players[player].name
            if open_option(league, player):
                add(OPTION, player, f"that {who}'s deal counts as running past this season while his option is open")
            if league.contract(player).unlikely_bonus != 0 or any(b.player == player for b in league.bonuses):
                add(BONUSES, player, f"that {who}'s unlikely bonuses don't have to fit in an injured player exception")
        could_use = {e.injured_player for _, e in ours} if gets else set()
        for player in sorted(sends & could_use):
            what = f"that the {name} can use the exception for {league.players[player].name} in the trade he leaves in"
            add(SAME_TRADE, player, what, team)
        for player in sorted(sends & (could_use | {e.injured_player for e in _used(league, team)})):
            what = f"that {league.players[player].name}'s pay can't bring anyone back once the exception for his "
            add(HIS_PAY, player, what + "injury is used", team)
    return found


def held(
    league: League,
    team: str,
    sends: Collection[str],
    comes: Sequence[Salary],
    into: Sequence[Amount],
    with_bonuses: Sequence[Amount],
    amounts: dict,
    over: bool,
) -> list[HeldException]:
    """Its injured player exceptions as ways to take a player in. with_bonuses is into with unlikely bonuses on top.
    over is if the team may end up over the first apron."""
    uses = tuple(_uses(league, *one) for one in zip(comes, into, with_bonuses, strict=True))
    extra = amounts["injured_player_extra"]
    if over and _is_open(league, EXTRA, "", team):
        doubt = Doubt("L15", "whether a team over the first apron gets the extra $100,000", missing=True)
        uses = tuple(a and replace(a, ranges=(*a.ranges, Range(doubt, up=extra))) for a in uses)
    return [
        HeldException(
            *(key, "L15", NO_LIMIT_KNOWN if _size_is_open(e) else e.amount + extra, None),
            uses,
            doubt=_doubt(league, e, sends),
            one=True,
            instead_of=e.injured_player if e.injured_player in sends else None,
        )
        for key, e in _ours(league, team)
    ]


def _size_is_open(e: CapException) -> bool:
    return e.amount is None or e.status == "used up"  # one that's used up is only here if that isn't settled


def _uses(league: League, salary: Salary, amount: Amount, with_bonuses: Amount) -> Amount | None:
    """What he counts for in one: his pay there, with a trade bonus. None if his deal runs past this season."""
    player, name = salary.player, league.players[salary.player].name
    later = [s for s in league.salaries if s.player == player and s.season > league.season and s.status != "waived"]
    if rookie_extensions.extension_of(league, player) or rookie_extensions.is_unknown(league, player):
        return None
    ranges = []
    if later:
        if not open_option(league, player) or not _is_open(league, OPTION, player):
            return None
        ranges.append(Range(Doubt("L15", f"whether {name}'s open option counts as another season", True), up=inf))
    if _is_open(league, BONUSES, player):
        more = inf if salary.unlikely_bonus is None else max(0, with_bonuses.high - amount.high)
        doubt = Doubt("L15", f"whether {name}'s unlikely bonuses have to fit too", missing=True)
        ranges += [Range(doubt, up=more)] * (more > 0)
    return replace(amount, ranges=(*amount.ranges, *ranges))


def _doubt(league: League, e: CapException, sends: Collection[str]) -> Doubt | None:
    """Why it isn't settled that the team can use this one."""
    team, about = league.teams[e.team].name, None
    if e.status == "used up":
        about = f"if the {team} still have their injured player exception"
    elif e.amount is None:
        about = f"how big the {team}' injured player exception is"
    elif e.status == "asked for":
        about = f"if the league will give the {team} the injured player exception they asked for"
    elif exception_is_open(league, e):
        about = f"if the {team} can use their injured player exception"
    elif not e.injured_player:
        if sends:
            about = f"which player the {team}' injured player exception is for. If they send him here, it may not work"
        elif _is_open(league, WHO, "", e.team):
            about = f"if the {team} still have the player their injured player exception is for"
    elif e.injured_player in sends:
        if _is_open(league, SAME_TRADE, e.injured_player, e.team):
            about = f"if the {team} can use an injured player's exception in the trade he leaves in"
    elif not (his := league.contract(e.injured_player)) or his.team != e.team:
        name = league.players[e.injured_player].name
        about = f"if the {team} can still use the exception for {name}, who isn't on the team any more"
    return Doubt("L15", about, missing=True) if about else None


def replaced(league: League, team: str, sends: Collection[str]) -> tuple[frozenset[str], frozenset[str], Doubt | None]:
    """The players it sends whose exception it has used already, the ones who may be that player, and the doubt while
    we leave open that his pay could still bring someone back."""
    used = _used(league, team)
    before = frozenset(e.injured_player for e in used if _surely_used(league, e) and e.injured_player in sends)
    if sends and any(not e.injured_player for e in used) and _is_open(league, WHO, "", team):
        what = f"if the {league.teams[team].name} send the player they used an injured player exception for"
        return before, frozenset(sends), Doubt("L15", what, missing=True)
    if may_be := frozenset(e.injured_player for e in used if e.injured_player in sends) - before:
        what = f"if the {league.teams[team].name} still have their injured player exception"
        return before, may_be, Doubt("L15", what, missing=True)
    here = {e.injured_player for _, e in _ours(league, team) if e.injured_player in sends}
    open_ = [player for player in sorted(before | here) if _is_open(league, HIS_PAY, player, team)]
    if not open_:
        return before, frozenset(), None
    what = f"whether {league.players[open_[0]].name}'s pay can bring someone back once the exception for him is used"
    return before, frozenset(), Doubt("L15", what, missing=True)


def leaves_none(effect: dict, player: str) -> bool:
    """Whether this player may leave no trade exception, because the team may have used the one for his injury."""
    return any(one["status"] == "used up" and one["player"] in (None, player) for one in effect["unknown"])


def effects(league: League, team: str, sends: Collection[str], uses: Collection[int]) -> dict:
    """What sending these players does to its injured player exceptions. uses has the keys of the ones it uses here.

    loses are the ones that go with the injured player, and no_exception_for the players who leave none. unknown are
    the ones that may be either, because the data doesn't say who they are for, or if they are used up.
    """
    ours = _ours(league, team)
    before = [e for e in _used(league, team) if _surely_used(league, e)]
    spent = [*before, *(e for key, e in ours if key in uses)]

    def about(key: int | None, e: CapException) -> dict:
        who = league.players[e.injured_player].name if e.injured_player else None
        return {"key": key, "amount": e.amount, "player": e.injured_player, "name": who, "status": e.status}

    used_or_not = [
        (key, e) for key, e in ours if key not in uses and e.status == "used up" and e.injured_player in sends
    ]
    return {
        "loses": [
            about(key, e) for key, e in ours if key not in uses and e.injured_player in sends and e.status != "used up"
        ],
        "no_exception_for": [
            {"player": e.injured_player, "name": league.players[e.injured_player].name}
            for e in spent
            if e.injured_player in sends
        ],
        "unknown": [
            *(about(key, e) for key, e in ours if sends and not e.injured_player),
            *(about(key, e) for key, e in used_or_not),
            *(about(None, e) for e in before if sends and not e.injured_player),
        ],
    }
