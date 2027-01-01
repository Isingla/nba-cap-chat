"""Rule T19: in a trade with three or more teams, each one has to deal with at least two of the others, and has to send
something and get something. Rule X12: with two teams, each one has to send something.

No official text we found has this rule, only cap sites. So does the list of what counts as dealing with a team: a
player, a pick that is sure to go, draft rights to a player picked not too long ago, or enough cash. Less is enough to
have sent or gotten something: any pick, a swap, or less cash, added up over all the teams.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date

from .data import League
from .draft_rights import why_not_sure
from .facts import draft_year
from .leans import LEGAL, settled
from .matching import Doubt
from .parcels import Asset, Cash, Deal, Parcel, PickSent, Rights
from .pick_trades import CAN, NEVER, NOT_KNOWN, and_, can_arrive, might_go, sure_to_go, surely_has

ONLY_ON_CAP_SITES = {
    "rule": "T19",
    "what": "each team in a trade with three or more has to deal with at least two others. That rule is only on cap "
    "sites. We found it in no official text",
}
MIGHT_GO = "T19-pick-that-might-not-go"  # a question in rules/rules.json that we have a lean on
PROMISED = "T19-promised-cash"  # and this one, on a pick like that with enough cash promised in case it stays
OURS = {"might go": MIGHT_GO, "promised": PROMISED}
SWAP_BASIS = (
    "One report says a swap doesn't count on its own, and a cap site leaves it off its list. No official text says"
)
UNKNOWN_PICK = "a pick, and our data doesn't say exactly where it lands, so it may never arrive"
NEVER_BASIS = (
    "Three cap guides want a pick that really arrives, though they may share one source. No official text says it"
)
SEND_AND_GET_BASIS = (
    'We found it in no official text, and cbaguide says "send and/or receive", which could mean one is enough'
)
MAY_VANISH = (
    "a {year} pick that can end with nothing going may not count once the season has started. Only cbaguide says so"
)


def notes(deal: Deal) -> list[dict]:
    return [ONLY_ON_CAP_SITES] if deal.is_multi_team else []


def check(league: League, deal: Deal, amounts: dict) -> dict[str, list[dict]]:
    """Two checks for each team. In a trade between two, one for a team that doesn't send enough."""
    if not deal.is_multi_team:
        return {team: _sends_something(league, deal, team, amounts) for team in deal.teams}
    return {team: [_check(league, deal, team, amounts), _both_ways(league, deal, team, amounts)] for team in deal.teams}


def _total(cash: list[Cash]) -> int:
    return sum(one.amount or 0 for one in cash)


def _pick_or_enough_cash(league: League, parcel: Parcel, least: int) -> bool:
    """Does either a pick go, or enough cash? If older terms can take a pick first, neither may, so that one is out."""
    picks = [asset for asset in parcel.assets if isinstance(asset, PickSent) and asset.promised()]
    promised = [cash for pick in picks if surely_has(league, parcel.giver, pick) for cash in pick.promised()]
    return bool(promised) and _may_be_enough([*parcel.cash(), *promised], least, known=True)


def _may_be_enough(cash: list[Cash], least: int, known: bool = False) -> bool:
    """Could this cash be enough to count by itself? With known, only the amounts we know."""
    return _total(cash) >= least or not known and Cash(None) in cash


def _rights(league: League, assets: Sequence[Asset], amounts: dict) -> str | None:
    """Why the draft rights here may not count. Empty if some of them do, and None if there are none."""
    why = [why_not_sure(league, asset, amounts) for asset in assets if isinstance(asset, Rights)]
    return min(why, key=bool) if why else None


def _counts(league: League, parcel: Parcel, amounts: dict) -> tuple[str, str]:
    """Does a parcel count as dealing with the other team? "sure", "promised", "maybe", "might go", "swap",
    "never" or "no", and why it isn't sure."""
    least_cash, rights = amounts["touch_cash"], _rights(league, parcel.assets, amounts)
    cash = [asset.amount for asset in parcel.assets if isinstance(asset, Cash)]
    sent = _can_arrive(league, parcel)
    picks = [asset for asset, can in sent.items() if can == CAN]
    if parcel.players or rights == "" or sum(amount or 0 for amount in cash) >= least_cash:
        return "sure", ""
    if any(sure_to_go(league, parcel.giver, pick) for pick in picks):
        return "sure", ""
    if _pick_or_enough_cash(league, parcel, least_cash):
        return (
            "promised",
            "a pick that might not go, or enough cash if it stays. No source we found says if that counts",
        )
    if rights:
        return "maybe", rights
    if None in cash:
        return "maybe", f"cash, which has to be at least ${least_cash:,} to count"
    if whole := [pick for pick in picks if not pick.swap]:
        if not any(might_go(league, parcel.giver, pick) for pick in whole):
            return "maybe", "a pick, and it isn't clear that the team sending it has it"
        if parcel.promised() and _may_be_enough([*parcel.cash(), *parcel.promised()], least_cash):
            return "maybe", "a pick that might not go, or cash if it stays. It isn't sure that enough of either goes"
        return "might go", "a pick that might not go. Cap sites disagree on whether that counts"
    if any(can == NOT_KNOWN and not asset.swap for asset, can in sent.items()):
        return "maybe", UNKNOWN_PICK
    if set(sent.values()) - {NEVER}:
        return "swap", ""
    if sent:
        return "never", f"all that moves is {_stuck(sent, sum(amount or 0 for amount in cash))}"
    return "no", f"${sum(cash):,} in cash is too little to count, because it takes ${least_cash:,}"


def _check(league: League, deal: Deal, team: str, amounts: dict) -> dict:
    kinds: dict[str, dict[str, str]] = {kind: {} for kind in ("sure", *OURS, "maybe", "swap", "never", "no")}
    for parcel in (*deal.out_of(team), *deal.into(team)):
        kind, why = _counts(league, parcel, amounts)
        if kind in OURS and (our_call := settled(league, OURS[kind])):
            kind, why = "sure" if our_call == LEGAL else "no", "all that moves between them is a pick that might not go"
        kinds[kind].setdefault(parcel.taker if parcel.giver == team else parcel.giver, why)
    sure, swaps = set(kinds["sure"]), set(kinds["swap"])
    unsure = {other: kind for kind in (*OURS, "maybe") for other in kinds[kind] if other not in sure}
    maybe = set(unsure)
    result = {"rule": "T19", "about": "touch", "result": "pass", "what": None, "unclear": [], "rests_on": []}
    result["deals_with"] = [{"id": id_, "name": league.teams[id_].full_name} for id_ in sorted(sure)]
    if len(sure | maybe) >= 2:
        doubts = []
        for other in sorted(maybe) if len(sure) < 2 else ():
            kind = unsure[other]
            what = f"whether it deals with the {league.teams[other].name}: all that moves between them is "
            doubts.append(Doubt("T19", what + kinds[kind][other], missing=True, question=OURS.get(kind)))
        return result | {"result": "unclear" if doubts else "pass", "unclear": doubts}
    names = [league.teams[other].name for other in sorted(sure | maybe)]
    what = f"it only deals with the {and_(names)}" if names else "it deals with no other team"
    what += ", and in a trade with three or more teams each one has to deal with at least two others"
    for other in sorted(set(kinds["no"]) - sure - maybe - swaps - set(kinds["never"])):
        what += f". With the {league.teams[other].name}, {kinds['no'][other]}"
    never = set(kinds["never"]) - sure - maybe - swaps
    for other in sorted(never):
        what += f". With the {league.teams[other].name}, {kinds['never'][other]}"
    if len(sure | maybe | swaps | never) >= 2:
        bases = [SWAP_BASIS] * bool(swaps - sure - maybe) + [NEVER_BASIS] * bool(never)
        return result | {"result": "likely broken", "what": what, "rests_on": [Doubt("T19", one) for one in bases]}
    return result | {"result": "broken", "what": what}


SMALL_EXTRA = (
    "it isn't confirmed that cash under ${least:,} is fine next to something else. Hoops Rumors calls that the least "
    "in any trade, and also lists an approved trade among seven teams with less"
)


def _sends_something(league: League, deal: Deal, team: str, amounts: dict) -> list[dict]:
    """Rule X12. What one of two teams sends is all the other one gets, so this covers getting something too."""
    parcels, least_cash = deal.out_of(team), amounts["send_or_get_cash"]
    rights = [asset for parcel in parcels for asset in parcel.assets if isinstance(asset, Rights)]
    if any(not one.player for one in rights):
        return []  # rule P5 already asks who holds them
    result = {"rule": "X12", "about": "send and get", "result": "unclear", "what": None, "note": None, "unclear": []}
    came_to = _something(league, parcels, amounts)
    if came_to == "yes":
        every = [cash for parcel in parcels for cash in (*parcel.cash(), *parcel.promised())]
        small, unknown = 0 < _total(every) < least_cash, Cash(None) in every
        return (
            [result | {"result": "pass", "note": SMALL_EXTRA.format(least=least_cash)}]
            if small and not unknown
            else [result | {"result": "pass"}] * bool(rights)  # it may rest on him being a prospect
        )
    if came_to == "no":
        what = f"it {_too_little('sends', parcels, least_cash)}. In a trade between two teams, each one has to send "
        what += f"a player, a pick, draft rights or at least ${least_cash:,} in cash"
        return [result | {"result": "broken", "what": what}]
    doubt = Doubt("X12", f"whether it sends enough: all it sends is {came_to}", missing=True)
    return [result | {"unclear": [doubt]}]


def _both_ways(league: League, deal: Deal, team: str, amounts: dict) -> dict:
    """Does the team send something and get something? Every guide but one says it has to do both."""
    result = {"rule": "T19", "about": "send and get", "result": "pass", "what": None, "note": None, "unclear": []}
    ways, least_cash = {"sends": deal.out_of(team), "gets": deal.into(team)}, amounts["send_or_get_cash"]
    came_to = {verb: _something(league, parcels, amounts) for verb, parcels in ways.items()}
    if missing := [verb for verb in ways if came_to[verb] == "no"]:
        fine = [f"{verb} something" for verb in ways if came_to[verb] == "yes"]
        what = "it " + and_([*fine, *(_too_little(verb, ways[verb], least_cash) for verb in missing)])
        what += ". Cap guides say every team in a trade has to send something and get something"
        return result | {"result": "likely broken", "what": what, "rests_on": [Doubt("T19", SEND_AND_GET_BASIS)]}
    doubts = [
        Doubt("T19", f"whether it {verb} anything that counts: all it {verb} is {came_to[verb]}", missing=True)
        for verb in ways
        if came_to[verb] != "yes"
    ]
    if any(_rests_on_one_that_may_vanish(league, parcels, amounts) for parcels in ways.values()):
        result["note"] = MAY_VANISH.format(year=draft_year(league.season))
    return result | {"result": "unclear" if doubts else "pass", "unclear": doubts}


def _something(league: League, parcels: tuple[Parcel, ...], amounts: dict) -> str:
    """Do these add up to something? "yes", "no", or the thing that leaves it open."""
    assets, least_cash = [asset for parcel in parcels for asset in parcel.assets], amounts["send_or_get_cash"]
    rights = _rights(league, assets, amounts)
    sent = {asset: can for parcel in parcels for asset, can in _can_arrive(league, parcel).items()}
    if any(parcel.players for parcel in parcels) or CAN in sent.values():
        return "yes"
    if rights == "" or _cash(parcels) >= least_cash:
        return "yes"
    if rights:
        return rights
    if Cash(None) in assets:
        return f"cash, which has to be at least ${least_cash:,} in total"
    if NOT_KNOWN in sent.values():
        return UNKNOWN_PICK
    return _stuck(sent, _cash(parcels)) if sent else "no"


def _can_arrive(league: League, parcel: Parcel) -> dict[PickSent, str]:
    picks = [asset for asset in parcel.assets if isinstance(asset, PickSent)]
    return {pick: can_arrive(league, parcel.giver, parcel.taker, pick) for pick in picks}


def _stuck(sent: Collection[PickSent], cash: int) -> str:
    """What picks and swaps that never go are called, with cash that is too little to count."""
    name = "a swap that can never happen" if all(pick.swap for pick in sent) else "a pick that can never arrive"
    return f"{name} and ${cash:,} in cash" if cash else name


def _cash(parcels: tuple[Parcel, ...]) -> int:
    return _total([cash for parcel in parcels for cash in parcel.cash()])


def _too_little(verb: str, parcels: tuple[Parcel, ...], least_cash: int) -> str:
    """Why what it sends or gets isn't enough. Cash is the only thing that can be too little."""
    if cash := _cash(parcels):
        return f"{verb} only ${cash:,} in cash, when it takes ${least_cash:,} to count"
    return f"{verb} nothing"


def _rests_on_one_that_may_vanish(league: League, parcels: tuple[Parcel, ...], amounts: dict) -> bool:
    """After the season started, would there be nothing sure left without the picks in the very next draft that may not
    go, with nothing owed then?"""
    if league.day < date.fromisoformat(amounts["regular_season_starts"]):
        return False

    def may_vanish(giver: str, asset: Asset) -> bool:
        return (
            isinstance(asset, PickSent)
            and asset.year == draft_year(league.season)
            and not (asset.swap or asset.otherwise)
            and not _may_be_enough(asset.promised(), amounts["send_or_get_cash"])
            and might_go(league, giver, asset)
            and not sure_to_go(league, giver, asset)
        )

    rest = tuple(replace(p, assets=tuple(a for a in p.assets if not may_vanish(p.giver, a))) for p in parcels)
    return rest != parcels and _something(league, rest, amounts) != "yes"
