"""Rule T19: in a trade with three or more teams, each one has to deal with at least two of the others.

No official text we found has this rule, only cap sites. So does the list of what counts: a player, a pick that is sure
to go, draft rights to a player picked not too long ago, or enough cash.
"""

from .data import League
from .leans import LEGAL, settled
from .matching import Doubt
from .parcels import Cash, Deal, Parcel, PickSent, Rights
from .pick_trades import and_, might_go, sure_to_go

ONLY_ON_CAP_SITES = {
    "rule": "T19",
    "what": "each team in a trade with three or more has to deal with at least two others. That rule is only on cap "
    "sites. We found it in no official text",
}
MIGHT_GO = "T19-pick-that-might-not-go"  # a question in rules/rules.json that we have a lean on
SWAP_BASIS = (
    "One report says a swap doesn't count on its own, and a cap site leaves it off its list. No official text says"
)


def notes(deal: Deal) -> list[dict]:
    return [ONLY_ON_CAP_SITES] if deal.is_multi_team else []


def check(league: League, deal: Deal, amounts: dict) -> dict[str, list[dict]]:
    """One check for each team, or none at all in a trade between two."""
    if not deal.is_multi_team:
        return {team: [] for team in deal.teams}
    return {team: [_check(league, deal, team, amounts["touch_cash"])] for team in deal.teams}


def _counts(league: League, parcel: Parcel, least_cash: int) -> tuple[str, str]:
    """Does a parcel count as dealing with the other team? "sure", "maybe", "might go", "swap" or "no", and why
    it isn't sure."""
    cash = [asset.amount for asset in parcel.assets if isinstance(asset, Cash)]
    picks = [asset for asset in parcel.assets if isinstance(asset, PickSent)]
    if parcel.players or sum(amount or 0 for amount in cash) >= least_cash:
        return "sure", ""
    if any(sure_to_go(league, parcel.giver, pick) for pick in picks):
        return "sure", ""
    if whole := [pick for pick in picks if not pick.swap]:
        if not any(might_go(league, parcel.giver, pick) for pick in whole):
            return "maybe", "a pick, and it isn't clear that the team sending it has it"
        return "might go", "a pick that might not go. Cap sites disagree on whether that counts"
    if any(isinstance(asset, Rights) for asset in parcel.assets):
        return "maybe", "draft rights, which only count if the player was picked not too long ago"
    if None in cash:
        return "maybe", f"cash, which has to be at least ${least_cash:,} to count"
    if picks:
        return "swap", ""
    return "no", f"${sum(cash):,} in cash is too little to count, because it takes ${least_cash:,}"


def _check(league: League, deal: Deal, team: str, least_cash: int) -> dict:
    kinds: dict[str, dict[str, str]] = {kind: {} for kind in ("sure", "maybe", "might go", "swap", "no")}
    our_call = settled(league, MIGHT_GO)
    for parcel in (*deal.out_of(team), *deal.into(team)):
        kind, why = _counts(league, parcel, least_cash)
        if kind == "might go" and our_call:
            kind, why = "sure" if our_call == LEGAL else "no", "all that moves between them is a pick that might not go"
        kinds[kind].setdefault(parcel.taker if parcel.giver == team else parcel.giver, why)
    sure, swaps = set(kinds["sure"]), set(kinds["swap"])
    maybe = (set(kinds["maybe"]) | set(kinds["might go"])) - sure
    result = {"rule": "T19", "about": "touch", "result": "pass", "what": None, "unclear": [], "rests_on": []}
    result["deals_with"] = [{"id": id_, "name": league.teams[id_].full_name} for id_ in sorted(sure)]
    if len(sure | maybe) >= 2:
        doubts = []
        for other in sorted(maybe) if len(sure) < 2 else ():
            kind = "maybe" if other in kinds["maybe"] else "might go"
            what = f"whether it deals with the {league.teams[other].name}: all that moves between them is "
            question = MIGHT_GO if kind == "might go" else None
            doubts.append(Doubt("T19", what + kinds[kind][other], missing=True, question=question))
        doubts += _one_way(league, deal, team, least_cash)
        return result | {"result": "unclear" if doubts else "pass", "unclear": doubts}
    names = [league.teams[other].name for other in sorted(sure | maybe)]
    what = f"it only deals with the {and_(names)}" if names else "it deals with no other team"
    what += ", and in a trade with three or more teams each one has to deal with at least two others"
    for other in sorted(set(kinds["no"]) - sure - maybe - swaps):
        what += f". With the {league.teams[other].name}, {kinds['no'][other]}"
    if len(sure | maybe | swaps) >= 2:
        return result | {"result": "likely broken", "what": what, "rests_on": [Doubt("T19", SWAP_BASIS)]}
    return result | {"result": "broken", "what": what}


def _one_way(league: League, deal: Deal, team: str, least_cash: int) -> list[Doubt]:
    """cbaguide says "send and/or receive". A cap analyst says each team has to do both, with something that counts.

    A pick that might not go is enough here: the Clippers only got a top-55 protected second in a July 2026 trade.
    """
    sends, gets = (
        any(_counts(league, parcel, least_cash)[0] in ("sure", "maybe", "might go") for parcel in way)
        for way in (deal.out_of(team), deal.into(team))
    )
    if sends and gets:
        return []
    missing = "sends" if gets else "gets" if sends else "sends or gets"
    what = f"whether a trade works when a team {missing} nothing that counts. One cap site says a team can "
    return [Doubt("T19", what + "only send or only get, and a cap analyst says it has to do both", missing=True)]
