"""The message for one run, made from its report. It says each thing once: what was said before is kept in told.json."""

import re
from collections.abc import Collection
from datetime import date, timedelta

from .dead_money import NOT_CLEARED
from .judge import MINIMUM, OURS, STORY

DAYS = 3  # how long a fact can be checked before it goes to the owner
CHANGED, NEEDS_YOU, WRONG = "What changed", "Needs you", "What went wrong"
# Each of these is in every report until someone settles it.
ONCE = ("needs_owner", "to_check", "ahead_of_the_log", "rosters", "announcements", "unmatched")
SITES_DIFFER = ("payrolls", "locks")  # a site is often a day behind, so these get the same days to settle
SAID_BY = {STORY: "a news story", OURS: "our own estimate", MINIMUM: "the minimum for his experience"}

Sections = list[tuple[str, list[str]]]


def news(report: dict, told: dict, teams: Collection[str] = ()) -> tuple[Sections, dict]:
    """What to say about this run, and what has been told after it. teams are the names of those whose page was read."""
    said = {part: list(told.get("said", {}).get(part, [])) for part in (*ONCE, "not_read")}
    asked = []
    for part in ONCE:
        new = [one for one in dict.fromkeys(report[part]) if one not in said[part]]
        asked += new
        said[part] += new
    open_facts, late = _open(report, told.get("open", {}))
    differ, more = _sites_differ(report, told.get("differ", {}), teams)
    late += more
    down = list(dict.fromkeys(report["not_read"]))
    wrong = [*report["failed"], *(one for one in down if one not in said["not_read"])]
    said["not_read"] = down  # a site that comes back and goes down again is news
    changed = _together([_changed(one) for one in report["changed"]])
    changed += [
        f"{'Now confirmed' if one['settled'] else 'New number'}: {_changed(one)}"
        for one in report["looked_again"]
        if one["settled"] or not one.get("same_pay")  # he cleared waivers, and the amount is as open as it was
    ]
    sections = [(CHANGED, changed), (NEEDS_YOU, asked + late), (WRONG, wrong)]
    return [(title, lines) for title, lines in sections if lines], {
        "open": open_facts,
        "differ": differ,
        "said": said,
    }


def in_words(day: str, where: str, sections: Sections, more: str = "") -> str:
    """where is the copy it was saved to, for the first line. more is a last line."""
    shown = date.fromisoformat(day)
    lines = [f"**Daily update, {shown:%B} {shown.day}, {where}**"]
    for title, items in sections:
        lines += ["", f"{title}:", *(f"- {item}" for item in items)]
    if not sections:
        lines += ["", "Nothing new."]
    return "\n".join(lines + (["", more] if more else []))


def _together(lines: list[str]) -> list[str]:
    """One line for everyone whose pay is guaranteed now. On January 10 that is about 25 players."""
    found = [re.fullmatch(r"(.+)'s pay for (\S+) is now guaranteed", line) for line in lines]
    kept = [line for line, one in zip(lines, found, strict=True) if not one]
    for season in dict.fromkeys(one[2] for one in found if one):
        names = [one[1] for one in found if one and one[2] == season]
        kept.append(f"Pay for {season} is now guaranteed for {', '.join(names)}")
    return kept


def _open(report: dict, before: dict) -> tuple[dict, list[str]]:
    """Every move that isn't settled, with the day we first saw that, and the ones to ask about now."""
    now, late = {}, []
    for one in report["open"]:
        if not one["facts"]:  # only picks, and those were asked about at once
            continue
        key = " ".join([one["day"], *(one["log"] or [one["what"]])])
        seen = dict(before.get(key, {"since": report["day"], "asked": False}))
        if _due(seen, report["day"]):
            late.append(f"Still being checked after {DAYS} days: {one['what']}. {'. '.join(one['facts'])}")
        now[key] = seen
    return now, late


def _due(seen: dict, today: str) -> bool:
    """True once, on the first run after the days are over."""
    over = date.fromisoformat(seen["since"]) + timedelta(days=DAYS) <= date.fromisoformat(today)
    due, seen["asked"] = over and not seen["asked"], over
    return due


def _sites_differ(report: dict, before: dict, teams: Collection[str]) -> tuple[dict, list[str]]:
    """Where a site has a team at another total or lock. It isn't read every day, so what it said last counts until its
    page is read again. The total can change, and it's still the same question."""
    now = {key: dict(seen) for key, seen in before.items() if not any(key.startswith(_about(team)) for team in teams)}
    for part in SITES_DIFFER:
        for text in report[part]:
            site, _, rest = text.partition(" has the ")
            team = next((team for team in teams if rest.startswith(f"{team} ")), rest)
            key = f"{_about(team)}{part} {site}"
            now[key] = before.get(key, {"since": report["day"], "asked": False}) | {"says": text}
    late = [seen["says"] for seen in now.values() if _due(seen, report["day"])]
    return now, late


def _about(team: str) -> str:
    return f"{team}: "


def _changed(one: dict) -> str:
    pay = []
    for part in one["pay"]:
        whose = f"{part['name']}'s " if "name" in part else ""  # in a trade it isn't clear who
        pay.append(f"{whose}{part['season']} pay {_amount(part)}")
    return ". ".join([one["what"], *pay, *(_part(part) for part in one.get("parts", []))])


def _amount(part: dict) -> str:
    if part["now"] is None:
        return "isn't known yet"
    amount = f"{'at least ' if part['at_least'] else ''}${part['now']:,}"
    if part["state"] == "confirmed":
        return f"{amount}, confirmed"
    waits = f". {NOT_CLEARED}" if NOT_CLEARED in part["notes"] else ""
    return f"{amount}, still being checked, from {SAID_BY.get(part['source'], part['source'])}{waits}"


def _part(part: dict) -> str:
    """Something a trade changed besides pay. what is a sentence, and most have no amount."""
    amount = "" if part["amount"] is None else f": ${part['amount']:,}"
    return f"{part['what']}{amount}" + (", still being checked" if part["state"] != "confirmed" else "")
