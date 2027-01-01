"""What changes on a known day without a move: pay that becomes guaranteed.

Most contracts do on the same day of the season (rule S17). One with a date of its own is left to that date.
"""

import json
from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date

from .data import League, Salary
from .day import rows
from .dead_money import UNTIL
from .facts import cite, figures
from .judge import site
from .web import HOSTS

OURS = "The daily job wrote this because the day had come"  # tells it from a guarantee that a person wrote down

# A record only has links to sites the job may read. Our starting point was made by hand and cites a few others.
READ = {site(f"https://{host}") for host in HOSTS}


def guaranteed(
    league: League, files: dict[str, str], records: dict[str, str], today: str, unsure: Collection[str], log: str
) -> list[tuple[str, dict, dict]]:
    """Each player whose pay is guaranteed by today: the day it goes under, the move, and what the report says.

    unsure is who has a line in the log that the job couldn't do. He may be gone, so nothing changes for him.
    log is the link to the log, which shows that the others are still there.
    """
    everyone = (figures(league.season) or {}).get("pay_guaranteed_from")
    found = []
    for salary in league.salaries:
        if salary.status != "active" or salary.season < league.season or salary.player in unsure:
            continue
        if salary.guaranteed.startswith("yes") or ("option" in salary.option and "picked up" not in salary.option):
            continue
        own = UNTIL.search(salary.guaranteed)
        ruled = salary.season == league.season and (not own or own[1] == everyone)
        day = everyone if ruled else own and own[1]
        if day and day <= today:
            day = max(day, _last_change(records, salary.player))
            found.append((day, *_move(league, files, salary, today, ruled, log)))
    return found


def _move(
    league: League, files: dict[str, str], salary: Salary, today: str, ruled: bool, log: str
) -> tuple[dict, dict]:
    where = {"team": salary.team, "season": salary.season, "player_id": salary.player, "status": "active"}
    fact = {"file": "salaries.csv", "change": where, "from": {"guaranteed": salary.guaranteed}}
    fact |= {"to": {"guaranteed": "yes"}, "checked": today}
    links = [log]
    if ruled:
        links.append(cite("S17")["link"])
        fact |= {"state": "confirmed", "rule": "S17", "sources": links}
    else:
        (row,) = rows(files, "salaries.csv", **where)
        terms = [link for link in row["source"].split() if site(link)]  # where his date comes from
        two = len({site(link) for link in terms}) > 1
        ours = [link for link in terms if site(link) in READ]
        note = "His deal has its own date, and he was still on the team after it"
        if len(ours) < len(terms):
            note += ". The starting point has every link for the date"
        links = [*ours, *(link for link in links if link not in ours)]
        fact |= {"state": "confirmed" if two and ours else "being checked", "sources": links, "note": note}
    what = f"{league.players[salary.player].name}'s pay for {salary.season} is now guaranteed"
    about = {"what": what, "day": today, "team": salary.team, "player": salary.player, "pay": []}
    return {"what": what, "official": links, "facts": [fact], "note": OURS}, about


def _last_change(records: dict[str, str], player: str) -> str:
    """The last day a record changed his pay. The guarantee has to come after it to find his row."""
    return max((day for day, text in records.items() for move in _moves(text) if _pays(move, player)), default="")


def _moves(text: str) -> list[dict]:
    return json.loads(text)["moves"]


def _pays(move: dict, player: str) -> bool:
    facts = [fact for fact in move["facts"] if fact["file"] == "salaries.csv"]
    return any(fact.get(part, {}).get("player_id") == player for fact in facts for part in ("add", "change", "remove"))


def in_writing(
    start: dict[str, str], records: dict[str, str], league: League, contract: Sequence[Salary]
) -> tuple[League, list[Salary]]:
    """His contract as it says itself, without what has become guaranteed since our starting point because a day had
    come, and the league as of that starting point. After that day the data alone can't tell the two apart."""
    amounts, player, before = figures(league.season), contract[0].player, {}
    for day, text in sorted(records.items()):
        for move in _moves(text):
            for fact in move["facts"]:
                row = fact.get("add") or fact.get("change") or {}
                if fact["file"] != "salaries.csv" or row.get("player_id") != player:
                    continue
                season, new = row["season"], fact.get("to", {})
                if "add" in fact and fact.get("rule") != "S16" or "status" in new:
                    before.pop(season, None)  # a new contract. A claim takes over the old one
                    if season == league.season and day >= amounts["full_pay_counts_from"]:
                        before[season] = "not reported"  # the job writes "yes" then, because all of it counts
                elif "guaranteed" in new and "from" in fact:
                    if move.get("note") == OURS:
                        before.setdefault(season, fact["from"]["guaranteed"])
                    elif fact.get("rule") == "S17" and day >= amounts["pay_guaranteed_from"]:
                        before[season] = "not reported"  # the day or the contract? A person has to say
                    else:
                        before.pop(season, None)  # someone found out what the contract says
    as_of = date.fromisoformat(json.loads(start["league.json"])["as_of"])
    return replace(league, as_of=as_of), [replace(s, guaranteed=before.get(s.season, s.guaranteed)) for s in contract]


def undone(records: dict[str, str], players: Collection[str], since: str) -> dict[str, str]:
    """The records without these players' guarantees from since on. The log can be late with a move from before one."""

    def is_theirs(move: dict) -> bool:
        return move.get("note") == OURS and any(_pays(move, player) for player in players)

    found = {}
    for day, text in records.items():
        kept = [move for move in _moves(text) if not is_theirs(move)]
        if day >= since and len(kept) < len(_moves(text)):
            found[day] = json.dumps({"moves": kept}, indent=2, ensure_ascii=False) + "\n"
    return records | found
