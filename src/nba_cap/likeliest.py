"""Which of the names that fit is the likeliest. It's only marked, so a person can still pick another.

The cutoffs are our own pick, and no source has them: a name spelled clearly closer, then someone the move can be about
at all, then someone paid at least twice as much as the next one.
"""

from .data import League
from .names import CLEARLY_CLOSER, closeness
from .typed import known_names

CLOSE_ENOUGH = 0.8  # of 1, which is the same name
TIMES_THE_PAY = 2


def likeliest(league: League, question: dict, kind: str | None) -> str | None:
    """The id of the likeliest option, or None if none is likelier. kind is the move it's about, if it's about one."""
    options = [option["id"] for option in question["options"]]
    if question["problem"] not in ("fits several", "not found") or question["about"] not in ("player", "team"):
        return None
    if question["problem"] == "not found" and options:
        teams, players = known_names(league)
        known = teams if question["about"] == "team" else players
        close = {id_: max(closeness(question["asked"], name) for name in known[id_]) for id_ in options}
        options = [id_ for id_ in options if close[id_] >= max(CLOSE_ENOUGH, max(close.values()) - CLEARLY_CLOSER)]
    if question["about"] == "player" and len(options) > 1:
        options = _best_paid(league, _can_be_in(league, options, kind))
    return options[0] if len(options) == 1 else None


def _can_be_in(league: League, players: list[str], kind: str | None) -> list[str]:
    """Those the move can be about: someone with no contract for a signing, or with one for a trade."""
    if kind not in ("sign", "trade", "waive"):
        return players
    return [id_ for id_ in players if bool(league.contract(id_)) != (kind == "sign")] or players


def _best_paid(league: League, players: list[str]) -> list[str]:
    """Only the best paid one, if he has a clear lead. Everyone if not, or if we don't know what one of them is paid."""
    pay = {id_: _pay(league, id_) for id_ in players}
    if None in pay.values():
        return players
    first, *rest = sorted(players, key=lambda id_: -pay[id_])
    return [first] if pay[first] and all(pay[first] >= TIMES_THE_PAY * pay[id_] for id_ in rest) else players


def _pay(league: League, player: str) -> int | None:
    """This season's pay, or last season's for a free agent. 0 for a two-way deal or someone who hasn't signed."""
    if his := league.contract(player):
        return 0 if his.status == "two-way" else his.cap_hit
    free = league.free_agents.get(player)
    return free.pay_last_season if free else 0
