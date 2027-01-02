"""Whether a newcomer who is waived had signed the one-season offer that a team had to make him as a second-round pick.

If he had, no other team can give him a two-way deal that season (CBA X 4(d), rule L14).
"""

from collections.abc import Sequence

from .assets import NO_OFFER, WAIVED
from .data import League, Salary

FILE = "required_offers.csv"


def once_waived(
    league: League, contract: Sequence[Salary], years: str, converted: bool = False
) -> tuple[dict | None, bool, str | None]:
    """A player's row when his team waives him, if that's confirmed, and what a person has to look up. contract is his
    rows just before it, and years is how long he has been in the league, as our files write it. converted says if
    a team turned a deal of his into another kind this season.

    Such an offer is for one season of a regular deal (CBA I 1(ddd)), so a two-way deal or a longer one wasn't it. It
    can be turned into a two-way deal, though. Of a deal for one season nobody prints whether it was.
    """
    now, known = contract[0], league.required_offers or {}
    if now.player in known or (years and years.split(",")[0] != "0"):
        return None, False, None
    earlier = any(one.player == now.player and one.how == WAIVED for one in league.departures or ())
    later = [row for row in contract[1:] if row.cap_hit is not None or row.share_of_cap]
    if years and not earlier and (later or now.status == "two-way") and not converted:
        sure = now.status == "two-way" or any(not row.checking for row in later)
        by = "" if sure else later[0].checking
        return {"player_id": now.player, "team": NO_OFFER, "going_by": by}, sure, None
    name = league.players[now.player].name
    ask = f"If {name} is a second-round pick who signed the one-season offer a team had to make him this season. Until "
    ask += f"{FILE} says so, or says {NO_OFFER}, a two-way deal with him is only likely legal (rule L14)"
    return None, False, ask
