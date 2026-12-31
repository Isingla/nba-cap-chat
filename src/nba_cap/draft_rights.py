"""Draft rights in a trade: who holds them, whether they are enough to send, and what moves with them.

Rule P5: a team can only send rights it holds. Rules X12 and T19: they count as sending something if the player is still
a prospect. He is one automatically if he was picked in the last five drafts. For anyone older that depends on where he
plays, which we don't check. Rule M6: the hold of an unsigned first-round pick goes with the rights.
"""

from collections.abc import Collection
from dataclasses import replace

from .assets import RIGHTS, DraftRights, Hold, TradedAway
from .data import League
from .facts import draft_year
from .matching import Doubt
from .parcels import Deal, Rights
from .trade_back import CBAGUIDE, free_again, traded_away
from .unconfirmed import Fact, links_in

SURE_DRAFTS = 5
NOT_LISTED = (
    "He isn't on our list of draft rights. He may have signed or been given up. Or only one old list has him, and we "
    "leave those out"
)
HOLD_UNKNOWN = (
    "a hold of 120% of his rookie scale pay for {name}, because we don't know if it counts now. It doesn't while he is "
    "under contract abroad"
)


def sent(deal: Deal) -> list[tuple[str, str, Rights]]:
    """Who sends which rights to whom."""
    return [(p.giver, p.taker, one) for p in deal.parcels for one in p.assets if isinstance(one, Rights)]


def drafted(rights: DraftRights) -> dict:
    return {"year": rights.year, "pick": rights.pick}


def place(pick: int) -> str:
    """50 is "50th"."""
    ending = "th" if pick % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(pick % 10, "th")
    return f"{pick}{ending}"


def option(league: League, player: str) -> dict:
    """The player as a choice to pick from, with what tells him apart from someone with the same name."""
    his = league.draft_rights[player]
    name = f"{league.players[player].name}, picked {place(his.pick)} in {his.year}"
    return {"id": player, "name": name, "team": league.teams[his.team].full_name}


def listed(league: League, team: str) -> list[dict]:
    """The rights a team holds, the newest draft first."""
    ours = sorted((r for r in league.draft_rights.values() if r.team == team), key=lambda r: (-r.year, r.pick))
    return [plain(league, one) for one in ours]


def plain(league: League, rights: DraftRights) -> dict:
    about = {"player": rights.player, "name": league.players[rights.player].name, "drafted": drafted(rights)}
    return about | {"since": rights.since.isoformat(), "going_by": rights.going_by or None, "rule": "P5"}


def _holder_key(player: str) -> tuple[str, ...]:
    return "draft rights", player


def _prospect_key(player: str) -> tuple[str, ...]:
    return "prospect", player


def picked_recently(league: League, rights: DraftRights, amounts: dict) -> bool:
    """Was he surely picked in the last five drafts? In late June the next draft may be over already."""
    may_be_over = league.day.isoformat() >= amounts["draft_not_before"]
    return rights.year >= draft_year(league.season) - SURE_DRAFTS + may_be_over


def why_not_sure(league: League, asset: Rights, amounts: dict) -> str:
    """Why rights may not count as sending something. Empty if they do."""
    if not asset.player:
        return "draft rights, which only count if the player was picked not too long ago"
    his = league.draft_rights[asset.player]
    if picked_recently(league, his, amounts) or _prospect_key(asset.player) in league.trusted:
        return ""
    return f"the draft rights to {asset.name}, which only count if he is still a prospect"


def holder_fact(league: League, his: DraftRights) -> Fact | None:
    """That this team holds his rights, while that isn't confirmed."""
    if not his.going_by:
        return None
    what = f"that the {league.teams[his.team].name} hold {league.players[his.player].name}'s draft rights"
    return Fact(_holder_key(his.player), "P5", what, None, his.going_by, links_in(his.source))


def facts(league: League, deal: Deal, amounts: dict) -> list[Fact]:
    """What isn't confirmed about the rights in a trade."""
    found = []
    for _, taker, asset in sent(deal):
        if not asset.player:
            continue
        his = league.draft_rights[asset.player]
        if fact := holder_fact(league, his):
            found.append(fact)
        if not picked_recently(league, his, amounts):
            what = f"that {asset.name}, picked in {his.year}, still counts as a prospect: he has a reasonable chance "
            what += "of signing in the NBA, or plays regularly in a reputable league. We don't check where he plays"
            rule, source = "T19" if deal.is_multi_team else "X12", "cbaguide, which gives that test"
            found.append(Fact(_prospect_key(his.player), rule, what, None, source, (CBAGUIDE,)))
        if fact := free_again(league, taker, his.player, amounts):
            found.append(fact)
    return found


def _result(rule: str, what: str | None = None, result: str = "pass", unclear: str = "") -> dict:
    doubts = [Doubt(rule, unclear, missing=True)] * bool(unclear)
    about = {"rule": rule, "about": "draft rights", "result": "unclear" if unclear else result, "what": what}
    return about | {"unclear": doubts, "rests_on": []}


def check(league: League, deal: Deal, amounts: dict) -> dict[str, list[dict]]:
    """Rule P5 for each team that sends rights, and L13 for one that gets back rights it traded away."""
    checks: dict[str, list[dict]] = {team: [] for team in deal.teams}
    for giver, taker, asset in sent(deal):
        club = league.teams[giver].name
        if not asset.player:
            checks[giver].append(_result("P5", unclear=f"whether the {club} hold {_whose(asset)}. {NOT_LISTED}"))
            continue
        his = league.draft_rights[asset.player]
        if his.going_by and _holder_key(his.player) not in league.trusted:
            checks[giver].append(_result("P5", unclear=f"whether the {club} hold {_whose(asset)}"))
        elif his.team != giver:
            what = f"the {club} don't hold {_whose(asset)}. The {league.teams[his.team].name} do"
            checks[giver].append(_result("P5", what, "broken"))
        else:
            checks[giver].append(_result("P5"))
        if fact := free_again(league, taker, his.player, amounts):
            checks[taker].append(_result("L13", unclear="" if fact.key in league.trusted else fact.what))
    return checks


def _whose(asset: Rights) -> str:
    return f"{asset.name}'{'s' * (not asset.name.endswith('s'))} draft rights"


def move(league: League, deal: Deal) -> League:
    """The league with the rights on their new teams, and any hold that goes with them."""
    rights, taker_of = dict(league.draft_rights), {}
    for giver, taker, asset in sent(deal):
        if asset.player and rights[asset.player].team == giver:
            old = rights[asset.player]
            away = traded_away(old.traded_away_by, giver, league.day)
            away = (*away[:-1], TradedAway(giver, league.day, RIGHTS))
            rights[asset.player] = replace(old, team=taker, since=league.day, traded_away_by=away)
            taker_of[asset.player] = taker
    return replace(league, draft_rights=rights, holds=_holds_moved(league, taker_of))


def _holds_moved(league: League, taker_of: dict[str, str]) -> tuple[Hold, ...]:
    """A team whose last hold goes is known to have none. One whose holds we don't know stays that way."""
    now = [hold for hold in league.holds if hold.season == league.season]
    moves = {h.player for h in now if h.kind == "first-round pick" and h.player in taker_of}
    if not moves:
        return league.holds
    known = {hold.team for hold in now}
    held = [replace(h, team=taker_of[h.player]) if h.player in moves else h for h in now if h.kind]
    held = [h for h in held if h.team in known]
    none = Hold("", league.season, "", None, None, None, None, None)
    empty = [replace(none, team=team) for team in sorted(known - {h.team for h in held})]
    return (*(h for h in league.holds if h.season != league.season), *held, *empty)


def without(league: League, players: Collection[str]) -> dict[str, DraftRights]:
    """The list once these players have signed, or their team has given them up."""
    return {player: his for player, his in league.draft_rights.items() if player not in players}


def _unknown_holds(league: League, players: Collection[str]) -> list[str]:
    """The names of first-round picks who may count against the cap, when we don't know if they do (rule M6)."""
    firsts = [his for player in players if (his := league.draft_rights[player]).is_first and his.hold_off is None]
    held = {hold.player for hold in league.holds if hold.season == league.season}
    return [league.players[one.player].name for one in firsts if one.player not in held]


def not_counted(league: League, players: Collection[str]) -> list[dict]:
    """What a team's salary leaves out, because we don't know if these players count."""
    names = _unknown_holds(league, players)
    return [{"rule": "M6", "what": HOLD_UNKNOWN.format(name=name), "changes": ["team_salary"]} for name in names]


def unknown_hold(league: League, team: str) -> Doubt | None:
    """Why a team may have less cap room than we count."""
    names = _unknown_holds(league, [one.player for one in league.draft_rights.values() if one.team == team])
    what = f"whether the hold of 120% of his rookie scale pay for {' and '.join(names)} uses up its cap room"
    return Doubt("M6", what, missing=True) if names else None
