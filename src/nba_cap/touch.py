"""Rule T19: in a trade with three or more teams, each one has to deal with at least two of the others.

No official text we found has this rule, only cap sites. So does the list of what counts: a player, a pick that is sure
to go, draft rights to a player picked not too long ago, or enough cash.
"""

from .data import League
from .matching import Doubt
from .parcels import Cash, Deal, PickSent
from .pick_trades import and_, sure_to_go

ONLY_ON_CAP_SITES = {
    "rule": "T19",
    "what": "each team in a trade with three or more has to deal with at least two others. That rule is only on cap "
    "sites. We found it in no official text",
}
SWAP_BASIS = (
    "One report says a swap doesn't count on its own, and a cap site leaves it off its list. No official text says"
)


def notes(deal: Deal) -> list[dict]:
    return [ONLY_ON_CAP_SITES] if len(deal.teams) > 2 else []


def check(league: League, deal: Deal, amounts: dict) -> dict[str, list[dict]]:
    """One check for each team, or none at all in a trade between two."""
    if len(deal.teams) == 2:
        return {team: [] for team in deal.teams}
    return {team: [_check(league, deal, team, amounts["touch_cash"])] for team in deal.teams}


def _check(league: League, deal: Deal, team: str, least_cash: int) -> dict:
    sure: set[str] = set()
    maybe: dict[str, str] = {}  # the other team, and the thing we can't be sure counts
    swaps, too_little = set(), {}
    for parcel in (*deal.out_of(team), *deal.into(team)):
        other = parcel.taker if parcel.giver == team else parcel.giver
        cash = [asset.amount for asset in parcel.assets if isinstance(asset, Cash)]
        if parcel.players or sum(amount or 0 for amount in cash) >= least_cash:
            sure.add(other)
        elif cash and None in cash:
            maybe.setdefault(other, f"cash, which has to be at least ${least_cash:,} to count")
        elif cash:
            too_little[other] = sum(cash)
        for asset in parcel.assets:
            if isinstance(asset, Cash):
                continue
            if not isinstance(asset, PickSent):
                maybe.setdefault(other, "draft rights, which only count if the player was picked not too long ago")
            elif asset.swap:
                swaps.add(other)
            elif sure_to_go(league, parcel.giver, asset):
                sure.add(other)
            else:
                maybe.setdefault(other, "a pick that might not go. Cap sites disagree on whether that counts")
    result = {"rule": "T19", "about": "touch", "result": "pass", "what": None, "unclear": [], "rests_on": []}
    result["deals_with"] = [{"id": id_, "name": league.teams[id_].full_name} for id_ in sorted(sure)]
    if len(sure) >= 2:
        doubts = _one_way(deal, team)
        return result | {"result": "unclear" if doubts else "pass", "unclear": doubts}
    if len(sure | maybe.keys()) >= 2:
        doubts = [
            Doubt(
                "T19",
                f"whether it deals with the {league.teams[other].name}: all that moves between them is {what}",
                True,
            )
            for other, what in sorted(maybe.items())
            if other not in sure
        ]
        return result | {"result": "unclear", "unclear": doubts + _one_way(deal, team)}
    names = [league.teams[other].name for other in sorted(sure | maybe.keys())]
    what = f"it only deals with the {and_(names)}" if names else "it deals with no other team"
    what += ", and in a trade with three or more teams each one has to deal with at least two others"
    for other, amount in sorted(too_little.items()):
        if other not in sure | maybe.keys():
            what += f". The ${amount:,} between it and the {league.teams[other].name} is too little to count, "
            what += f"because it takes ${least_cash:,}"
    if len(sure | maybe.keys() | swaps) >= 2:
        return result | {"result": "likely broken", "what": what, "rests_on": [Doubt("T19", SWAP_BASIS)]}
    return result | {"result": "broken", "what": what}


def _one_way(deal: Deal, team: str) -> list[Doubt]:
    """cbaguide says "send and/or receive". A cap analyst says each team has to do both."""
    if deal.out_of(team) and deal.into(team):
        return []
    does = "get something without sending anything" if deal.into(team) else "send something without getting anything"
    return [
        Doubt("T19", f"whether a team can only {does}. One cap site says it can, and a cap analyst says it can't", True)
    ]
