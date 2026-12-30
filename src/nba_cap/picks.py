"""Sort the draft picks into what a team owns, owes, or could end up with. Rule P5."""

from .assets import Pick
from .data import League
from .facts import draft_year

PARTS = ("owns", "owes", "depends", "unclear", "taken_away")


def _shown(pick: Pick, league: League) -> dict:
    def named(team: str) -> dict:
        return {"id": team, "name": league.teams[team].full_name}

    return {
        "year": pick.year,
        "round": pick.round,
        "from": named(pick.team),
        "owner": named(pick.owner) if pick.owner else None,
        "could_go_to": [named(team) for team in pick.could_go_to],
        "terms": pick.terms or None,
        "frozen": pick.frozen,
        "why_unclear": pick.unclear or None,
    }


def _part(pick: Pick, team: str) -> str | None:
    if pick.taken_away:
        return "taken_away" if pick.team == team else None
    if team == pick.owner:
        return "owns"
    if team in pick.could_go_to:
        return "unclear" if pick.unclear else "depends"
    return "owes" if pick.team == team else None


def picks(league: League, team: str) -> dict:
    """depends is settled by where picks land in the draft. unclear isn't settled by anything that's been published."""
    shown = {part: [] for part in PARTS}
    to_come = [pick for pick in league.picks if pick.year >= draft_year(league.season)]
    for pick in sorted(to_come, key=lambda p: (p.year, p.round, p.team != team, p.team)):
        if part := _part(pick, team):
            shown[part].append(_shown(pick, league))
    return {"status": "known" if to_come else "unknown"} | shown
