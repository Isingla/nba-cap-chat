"""What to tell the owner each day, and the report at the end."""

from collections.abc import Sized
from datetime import date

from ..separate_check.table import CHECKING, NOT_CHECKED, PERSON, SAME
from .record import DAYS, MOVES, PAGES, POSSIBLE, RUMORS, UNKNOWN, WORDING, Item, Official, Standing, tickets

MOST = 5  # of one kind in a message
SAYS = {
    PAGES: "The team's news page had no story about it",
    WORDING: "The story was on the team's page, and the finder didn't understand it",
    RUMORS: "Only Hoops Rumors had it",
    UNKNOWN: "Why isn't known, because not every story that could be about it was read",
}
NEXT = {
    PAGES: "look for another source",
    WORDING: "add the wording, with the sentence as a test",
    RUMORS: "add these to the report",
}
NOT_TESTED = (
    "Dollar amounts that come from news stories. That's the second trial (#187)",
    "Trade bonuses, and trade exceptions when one was paid",
    "Hard caps that went to a person",
    "A mistake in the NBA's log or on Capsheets. Both programs read the same pages, so it would be in both",
)


def said(day: str) -> str:
    shown = date.fromisoformat(day)
    return f"{shown:%B} {shown.day}"


def daily(found: Standing, before: Standing, *, counting: bool) -> str:
    """The trial's part of the day's message. before is how it stood without this run."""
    run, compared = found.runs[-1], found.runs[-1].compared
    lines = []
    if found.passed:
        title = f"Trial: passed, {len(found.days)} days and {len(found.counted)} moves"
        lines.append("Saving by itself isn't on. That starts only after a message with the results")
    elif counting:
        title = f"Trial: {len(found.days)} of {DAYS} days, {len(found.counted)} of {MOVES} moves"
    else:
        title = "Trial: a practice run, so it doesn't count yet"
    lines += [f"Today doesn't count, because {one}" for one in run.why_not]
    if compared.get("compared"):
        counts = compared["counts"]
        lines.append(
            f"Checked separately: {counts.get(SAME, 0)} facts are the same, {counts.get(CHECKING, 0)} are still being "
            f"checked, {counts.get(NOT_CHECKED, 0)} can't be worked out, "
            f"and {counts.get(PERSON, 0)} for a person"
        )
        lines += [f"Not read by the check: {one}" for one in compared.get("not_read", [])]
    had = {one.code for one in before.items}
    wrong = [one for one in found.open if one.what == POSSIBLE]
    look = [one for one in found.open if one.what != POSSIBLE]
    lines += _some("Could be a serious mistake", [one.words for one in wrong if one.code not in had])
    if old := [one for one in wrong if one.code in had]:
        lines.append(f"{len(old)} possible {_s('mistake', old)} from earlier still {_has(old)} to be looked at")
    if not wrong and compared.get("compared"):
        lines.append("No serious mistake found")
    lines += _some("To look at by hand", [one.words for one in look if one.code not in had])
    if old := [one for one in look if one.code in had]:
        lines.append(f"{len(old)} {_s('thing', old)} from earlier still {_has(old)} to be looked at by hand")
    if found.enough and not found.passed:
        held = len(found.open) + len(found.waiting)
        lines.append(
            f"Two weeks and {MOVES} moves are in. It isn't passed while {held} {_s('thing', range(held))} can change"
        )
    told = {one.key for one in before.missed}
    lines += _some("The announcement finder missed", [_missed(one) for one in found.missed if one.key not in told])
    was = tickets(before)
    lines += [f"A ticket is due: {NEXT[why]}" for why, one in tickets(found).items() if one["due"] > was[why]["due"]]
    claimed = {one["words"] for one in before.claims}
    lines += [_claim(one) for one in found.claims if one["words"] not in claimed]
    return "\n".join([f"**{title}**", *(f"- {line}" for line in lines)])


def _s(word: str, many: Sized) -> str:
    return word if len(many) == 1 else f"{word}s"


def _has(many: Sized) -> str:
    return "has" if len(many) == 1 else "have"


def _some(title: str, lines: list[str]) -> list[str]:
    more = len(lines) - MOST
    return [f"{title}: {one}" for one in lines[:MOST]] + ([f"{title}: {more} more"] if more > 0 else [])


def _missed(one: Official) -> str:
    log = {True: "The log had it by the second day", False: "The log didn't have it by the second day either"}
    parts = [f"{one.words}, {said(one.day)}", SAYS.get(one.why, SAYS[UNKNOWN])]
    parts.append(log.get(one.in_time, "Nobody looked at the log on the second day"))
    if one.sentence:
        parts.append(f'"{one.title}": "{one.sentence}"')
    return ". ".join(parts) + (f". {one.link}" if one.link else "")


def _claim(one: dict) -> str:
    story = f"A story had it on {said(one['story'])}" if one["story"] else "We found no story about it"
    log = f"The log had it in the run of {said(one['log'])}"
    if one["runs_before"]:
        log += f", and not in {one['runs_before']} earlier {_s('run', range(one['runs_before']))}"
    return f"Waiver claim: {one['words']}, {said(one['day'])}. {story}. {log}"


def still_open(items: list[Item]) -> str:
    """For whoever looks at them: each with the code that settles it."""
    return "\n".join(f"{one.code} {one.what} {one.day}: {one.words}" for one in items) or "Nothing is open"


def report(found: Standing, settings: dict) -> str:
    """The end report. It can be made at any time, and says so if the trial isn't passed."""
    result = "Passed" if found.passed else "Not passed" if found.mistakes else "Not finished"
    lines = [f"# The first trial of the daily update: {result.lower()}", ""]
    lines.append(
        f"{result}. {len(found.days)} days that count from {settings['first_day']} on, of {DAYS}. "
        f"{len(found.counted)} official moves, of {MOVES}. The code was version {settings['code']}."
    )
    for earlier in settings["earlier"]:
        lines.append(f"An earlier try began on {earlier['first_day']} and ended: {earlier['over']}")
    lines += ["", "## Serious mistakes", ""]
    lines += [f"- {one.words}" for one in found.mistakes] or ["None."]
    suspects = [one for one in found.items if one.what == POSSIBLE and one not in found.mistakes]
    lines += _list("Looked like one:", [f"{one.words}. {_verdict(found, one)}" for one in suspects])
    lines += ["", "## Official moves", ""]
    lines += [f"- {one.day}: {one.words}" for one in found.counted] or ["None."]
    left = [f"{one.day}: {one.words}" for one in found.left]
    lines += _list("Left to a person, or added by one, so not counted:", left)
    outside = [one for one in found.official if not one.logged]
    lines += _list("Only in a story, so not counted:", [f"{one.day}: {one.words}, {one.link}" for one in outside])
    lines += ["", "## What the announcement finder missed", ""]
    lines.append(
        f"{len(found.official)} moves were looked at. Two weeks can be too few to show something rare. "
        "Training camp signings aren't in the log and don't count."
    )
    for why, one in tickets(found).items():
        met = f"Met, so a ticket is due: {NEXT[why]}" if one["due"] else "Not met, so no ticket"
        lines.append(f"- {why}: {one['all']} missed, {one['late']} of them not in the log by the second day. {met}")
    if unknown := [one for one in found.missed if one.why not in SAYS or one.why == UNKNOWN]:
        lines.append(
            f"- {len(unknown)} more missed, and why isn't known: not every story that could be about it was read"
        )
    lines += _list(
        "Too soon to say:", [f"{one.day}: {one.words}" for one in found.official if not one.found and not one.until]
    )
    lines += _list("Each one:", [_missed(one) for one in found.missed])
    lines += ["", "## Waiver claims", ""]
    lines += [f"- {_claim(one)}" for one in found.claims] or [
        "There was no claim, so how late one shows up is still not known."
    ]
    quiet = [one for one in found.cleared if one["quiet"]]
    shown = [f"{one['what']}, {one['waived']}. Called cleared in the run of {one['run']}{_later(one)}" for one in quiet]
    lines += _list("Cleared because of two days without a claim:", shown)
    lines += [f"{len(found.cleared) - len(quiet)} more cleared because a story said so or he signed somewhere."]
    lines += ["", "## Looked at by hand", ""]
    look = [one for one in found.items if one.what != POSSIBLE]
    lines += [f"- {one.words}. {_verdict(found, one)}" for one in look] or ["Nothing."]
    lines += ["", "## Runs", ""]
    shown = [f"{run.day}: {'; '.join(run.why_not) or 'counts'}" for run in found.runs]
    lines += [f"- {one}" for one in shown] + [f"- {day}: no run" for day in found.gaps]
    lines += ["", "## What this trial didn't test", "", *(f"- {one}" for one in NOT_TESTED)]
    last = next((run.compared for run in reversed(found.runs) if run.counts), {"facts": []})
    for status, title in ((PERSON, "For a person:"), (NOT_CHECKED, "The check couldn't work these out:")):
        rows = [row for row in last["facts"] if row["status"] == status]
        lines += _list(title, [f"{row['name']} ({' '.join(map(str, row['about']))}): {row['note']}" for row in rows])
    return "\n".join(lines) + "\n"


def _list(title: str, lines: list[str]) -> list[str]:
    return ["", title, *(f"- {line}" for line in lines)] if lines else []


def _later(one: dict) -> str:
    return f", and claimed on {one['claimed']}" if one["claimed"] else ", and no claim came later"


def _verdict(found: Standing, one: Item) -> str:
    row = found.looked.get(one.code)
    return (
        f"{row['verdict'].capitalize()}: {row['why']} {row['link']}".strip() if row else "Nobody has looked at it yet"
    )
