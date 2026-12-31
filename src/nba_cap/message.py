"""The message for one run, made from its report. It says each thing once: what was said before is kept in told.json."""

from datetime import date, timedelta

DAYS = 3  # how long a fact can be checked before it goes to the owner
CHANGED, NEEDS_YOU, WRONG = "What changed", "Needs you", "What went wrong"
# Each of these is in every report until someone settles it.
ONCE = ("needs_owner", "to_check", "ahead_of_the_log", "payrolls", "unmatched")
SAID_BY = {
    "news story": "a news story",
    "our estimate": "our own estimate",
    "minimum": "the minimum for his experience",
}

Sections = list[tuple[str, list[str]]]


def news(report: dict, told: dict) -> tuple[Sections, dict]:
    """What to say about this run, and what has been told after it."""
    said = {part: list(told.get("said", {}).get(part, [])) for part in (*ONCE, "not_read")}
    asked = []
    for part in ONCE:
        new = [one for one in dict.fromkeys(report[part]) if one not in said[part]]
        asked += new
        said[part] += new
    open_facts, late = _open(report, told.get("open", {}))
    down = list(dict.fromkeys(report["not_read"]))
    wrong = [*report["failed"], *(one for one in down if one not in said["not_read"])]
    said["not_read"] = down  # a site that comes back and goes down again is news
    changed = [_changed(one) for one in report["changed"]]
    changed += [f"{'Settled' if one['settled'] else 'New number'}: {_changed(one)}" for one in report["looked_again"]]
    sections = [(CHANGED, changed), (NEEDS_YOU, asked + late), (WRONG, wrong)]
    return [(title, lines) for title, lines in sections if lines], {"open": open_facts, "said": said}


def in_words(day: str, where: str, sections: Sections, more: str = "") -> str:
    """where is the copy it was saved to, for the first line. more is a last line."""
    shown = date.fromisoformat(day)
    lines = [f"**Daily update, {shown:%B} {shown.day}, {where}**"]
    for title, items in sections:
        lines += ["", f"{title}:", *(f"- {item}" for item in items)]
    if not sections:
        lines += ["", "Nothing new."]
    return "\n".join(lines + (["", more] if more else []))


def _open(report: dict, before: dict) -> tuple[dict, list[str]]:
    """Every move that isn't settled, with the day we first saw that, and the ones to ask about now."""
    now, late = {}, []
    for one in report["open"]:
        if not one["facts"]:  # only picks, and those were asked about at once
            continue
        key = " ".join([one["day"], *(one["log"] or [one["what"]])])
        seen = dict(before.get(key, {"since": report["day"], "asked": False}))
        due = date.fromisoformat(seen["since"]) + timedelta(days=DAYS)
        if not seen["asked"] and date.fromisoformat(report["day"]) >= due:
            seen["asked"] = True
            late.append(f"Still not settled after {DAYS} days: {one['what']}. {'. '.join(one['facts'])}")
        now[key] = seen
    return now, late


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
    return f"{amount}, still being checked, from {SAID_BY.get(part['source'], part['source'])}"


def _part(part: dict) -> str:
    """Something a trade changed besides pay. what is a sentence, and most have no amount."""
    amount = "" if part["amount"] is None else f": ${part['amount']:,}"
    return f"{part['what']}{amount}" + (", still being checked" if part["state"] != "confirmed" else "")
