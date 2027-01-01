"""Compare the picks, holds, draft rights, dates and rookie extensions: what besides.py works out."""

import re
from collections import Counter
from functools import lru_cache

from .besides import EXTENSION, NO_DEAL, NOBODY
from .picks import Pick, held_by, in_words
from .plain import Files, rows
from .table import CHECKING, DIFFERENT, NOT_CHECKED, ONLY_CHECK, ONLY_JOB, PERSON, SAME, Table
from .trades import teams_by_name
from .waits import over
from .work import GOES

CELLS = {"trade date": "tradeable_from", "combine date": "combine_from", "cannot go to": "cannot_go_to"}
CELLS |= {"traded away by": "traded_away_by"}
OURS = ("pick", "picks", "hold", "draft rights", "rookie extension", "listed trade", *CELLS)
# The columns that this looks at, and the source, which can always change. The others count as rows nothing looks at.
LOOKED_AT = {
    "picks.csv": {"owner", "could_go_to", "unclear", "terms", "once_owned", "source"},
    "draft_rights.csv": {"team", "traded_away_by", "source"},
    "rookie_extensions.csv": {*EXTENSION, "trade_bonus", "source"},
    "trade_facts.csv": {*CELLS.values(), "rookie_extension"},
    "free_agents.csv": {"traded_away_by"},
}
# The words between a team and a place
GETS_IT = r"(?: (?:keeps?|gets?|has|have))?(?: it)?(?: only)?(?: at| if it lands(?: at)?)"
ASKS = "the job asks a person about it, and nobody has written it down yet"
NO_MOVE = "the check has no move that changes it"
UNLOGGED = "the log doesn't have this trade, only Hoops Rumors' list"


def compare_rest(table: Table, facts: list[dict], missed: dict[str, str], names: dict[str, str], today: str) -> None:
    mine = {tuple(fact["about"]): fact for fact in facts if fact["about"][0] in OURS}
    moves = {fact["about"][1]: fact["move"] for fact in facts if fact["about"][0] == "team"}  # each player's last one
    _Rest(table, mine, moves, missed, names, today).run()


def _by(files: Files, name: str, *columns: str) -> dict[tuple, dict[str, str]]:
    return _indexed(files.get(name, ""), columns)


@lru_cache(maxsize=32)
def _indexed(text: str, columns: tuple[str, ...]) -> dict[tuple, dict[str, str]]:
    return {tuple(row[column] for column in columns): row for row in rows({"": text}, "")}


class _Rest:
    def __init__(self, table: Table, facts: dict, moves: dict, missed: dict, names: dict, today: str) -> None:
        self.table, self.facts, self.missed, self.names, self.today = table, facts, missed, names, today
        self.start, self.files = table.start, table.job.files
        self.moves = moves
        self.left_open: list[Pick] = []  # the job says any of them can have been in a trade, and no list names them

    def run(self) -> None:
        for about, fact in self.facts.items():
            if about[0] == "listed trade":
                self.add(about, PERSON, "nothing", fact["how"], UNLOGGED)
            elif about[0] == "picks":
                self.add(about, NOT_CHECKED, None, None, fact["not_checked"])
        self.picks()
        self.cells()
        self.holds()
        self.rights()
        self.extensions()

    def add(self, about: tuple, status: str, job: object, check: object, note: str = "", *, serious=False) -> None:
        name = in_words(about[1:]) if about[0] == "pick" else self.names.get(about[1], "")
        self.table.add(list(about), name, status, job, check, note, serious=serious)

    def judge(self, about: tuple, fact: dict, job: object, check: object, *, right: bool, was: object = None) -> None:
        """A fact with one answer. What the job left empty is for a person to fill in. was is what the start has."""
        if fact["move"] in self.missed:
            self.add(about, SAME if right else ONLY_CHECK, job, check, self.missed[fact["move"]])
        elif right:
            self.add(about, SAME, job, check, fact["how"])
        elif job == "":
            self.add(about, CHECKING, "not known", check, "the job leaves it open")
        elif fact.get("asks") and job == was:
            self.add(about, CHECKING, job, check, ASKS)
        elif fact.get("unlogged"):
            self.add(about, PERSON, job, check, UNLOGGED)
        else:
            self.add(about, DIFFERENT, job, check, fact["how"], serious=True)

    # Picks

    def picks(self) -> None:
        old, new = (_by(files, "picks.csv", "team", "year", "round") for files in (self.start, self.files))
        for pick in sorted(old.keys() | new.keys()):
            about, fact = ("pick", *pick), self.facts.get(("pick", *pick))
            if pick not in new or pick not in old:
                there = ["there" if pick in one else "missing" for one in (new, old)]
                self.add(about, ONLY_JOB, *there, "a pick can't come or go", serious=True)
            elif fact:
                self.named(pick, fact, new[pick], sorted(held_by(old[pick])))
            elif any(old[pick][part] != new[pick][part] for part in ("owner", "could_go_to", "unclear", "once_owned")):
                self.not_named(pick, old[pick], new[pick])
            elif old[pick]["terms"] != new[pick]["terms"]:
                self.add(about, PERSON, new[pick]["terms"], old[pick]["terms"], "only the words of its terms changed")
        if self.left_open:
            note = f"no list of trades names {', '.join(map(in_words, self.left_open))}, so they probably didn't move"
            self.add(("picks", "left open"), CHECKING, f"{len(self.left_open)} picks left open", None, note)
        self.linked()

    def linked(self) -> None:
        """A row in linked_firsts.csv says how some first-round picks can turn out together. Once one of them is traded
        it's wrong, so it has to go until a person writes a new one. What the new one says isn't checked."""
        moved = {
            f"{about[1]}-{about[2]}"
            for about, fact in self.facts.items()
            if about[0] == "pick" and about[3] == "1" and fact["move"] not in self.missed and "unlogged" not in fact
        }
        new = {row["picks"]: row for row in rows(self.files, "linked_firsts.csv")}
        for row in rows(self.start, "linked_firsts.csv"):
            if not moved & set(row["picks"].split()):
                continue
            about, now = ("linked firsts", row["picks"]), new.get(row["picks"])
            if now is None:
                self.add(about, SAME, "gone", "gone", "one of them was traded (rule P1)")
            elif now["ways"] == row["ways"]:
                note = "one of them was traded, and the row is still the old one"
                self.add(about, DIFFERENT, now["ways"], "gone", note, serious=True)
            else:
                self.add(about, NOT_CHECKED, "a new row", "gone", "it comes from the picks' terms (rule P1)")

    def named(self, pick: Pick, fact: dict, row: dict[str, str], was: list[str]) -> None:
        """A pick that Hoops Rumors' list names."""
        about, has, value = ("pick", *pick), sorted(held_by(row)), fact["value"]
        job, check = " ".join(has), " ".join(value)
        said = f"{fact['giver']} sent it to {fact['taker']}, by {fact['how']}"
        if fact["move"] in self.missed:
            self.add(about, SAME if has == value else ONLY_CHECK, job, check, self.missed[fact["move"]])
        elif row["unclear"]:
            wrong = not set(value) <= set(has)
            note = f"{said}. The job leaves it open" + (
                ", and not even for every team that could have it" if wrong else ""
            )
            self.add(about, CHECKING, job, check, note)
        elif fact.get("unread") and {fact["taker"]} <= set(has) <= set(fact["could"]):
            self.add(about, PERSON, job, check, f"{said}. Something in its words can't be read, such as its protection")
        elif has == value:
            self.terms(pick, fact, row)
        elif fact.get("asks") and has == was:
            self.add(about, CHECKING, job, check, f"{said}. {ASKS[0].upper()}{ASKS[1:]}")
        elif has == fact.get("maybe") or fact.get("loose") and set(has) <= set(fact["could"]):
            self.add(about, PERSON, job, check, f"{said}. Its words fit both")
        elif fact.get("unlogged"):
            self.add(about, PERSON, job, check, f"{said}. {UNLOGGED}")
        else:
            self.add(about, DIFFERENT, job, check, said, serious=True)

    def terms(self, pick: Pick, fact: dict, row: dict[str, str]) -> None:
        """The right teams. Is the protection right too?"""
        about, teams = ("pick", *pick), " ".join(fact["value"])
        if not (keeps := fact.get("keeps")):
            self.add(about, SAME, teams, teams, fact["how"])
            was = _by(self.start, "picks.csv", "team", "year", "round")[pick]
            changed = any(row[part] != was[part] for part in ("terms", "once_owned"))
            if row["terms"] and not changed and held_by(row) != held_by(was):
                note = "other teams can get it now, and its terms are still the old ones"
                self.add(("pick terms", *pick), PERSON, _of(row), _of(was), note)
            elif row["terms"] or changed:
                note = "the list says which pick it was, and not how it goes together with others"
                self.add(("pick terms", *pick), NOT_CHECKED, _of(row), _of(was), note)
            return
        first, last = keeps
        giver, taker, end = fact["giver"], fact["taker"], 30 * int(pick[2])
        part, rest = f"{first}-{last}", (f"{last + 1}-{end}" if last < end else "")
        job, check = f"{teams}. {row['terms']} {row['once_owned']}".strip(), f"{teams}, and {giver} keeps it at {part}"
        cell = row["once_owned"]
        if fact.get("outright") and giver != pick[0]:  # that column can only be read one way
            if cell and f"{giver}:{part}" not in cell.split():
                self.add(about, DIFFERENT, job, check, "what the giver keeps, in once_owned", serious=True)
                return
        said = self.places(row["terms"])
        if said and said.items() <= {giver: part, taker: rest}.items():
            self.add(about, SAME, job, check, fact["how"])
        else:
            note = "the teams are right. Its terms have another protection, or words that the check can't read"
            self.add(about, PERSON, job, check, note)

    def places(self, terms: str) -> dict[str, str]:
        """The places at which each team gets a pick, as in "Goes to the Foxes at 1-10 and to the Goats at 11-30".
        Nothing if any place is said another way, or if another team is in the terms, because then they can mean more.
        "The Miners' 2028 second" names a pick and not a team that gets one."""
        names = teams_by_name(rows(self.files, "teams.csv"))
        team = rf"\b({'|'.join(map(re.escape, sorted(names, key=len, reverse=True)))})\b"
        found = re.findall(rf"{team}{GETS_IT} (\d+-\d+)(?=$|[.,;]| and (?!\d)| or (?!\d))", terms)
        places = {names[name]: place for name, place in found}
        every = len(places) == len(re.findall(r"\d+-\d+", terms))
        return places if every and {names[name] for name in re.findall(rf"{team}(?!')", terms)} == set(places) else {}

    def not_named(self, pick: Pick, was: dict[str, str], row: dict[str, str]) -> None:
        """A pick that changed and that no trade names. Only what a trade can have done by itself is for a person."""
        about, before, has = ("pick", *pick), set(held_by(was)), set(held_by(row))
        job, check = " ".join(sorted(has)), " ".join(sorted(before))
        could = (self.by_the_log() if row["unclear"] else self.could()).get(pick, before)
        if row["owner"] == "none":
            self.add(about, PERSON, job, check, "the league took it away, and the log never shows that")
        elif not has <= could and not self.instead(pick, before, has):
            self.add(about, ONLY_JOB, job, check, "no trade could have given it to that team", serious=True)
        elif row["unclear"]:
            self.left_open.append(pick)
        elif before == has:
            self.add(about, PERSON, _of(row), _of(was), "the teams are the same, and its terms changed")
        elif self.instead(pick, before, has):
            self.add(about, PERSON, job, check, "it can be what a protected pick in the same trade turns into")
        elif before <= has or pick in self.loose():
            self.add(about, PERSON, job, check, "a trade can have done it, and the words about the trade don't name it")
        else:
            self.add(about, ONLY_JOB, job, check, NO_MOVE, serious=True)

    def could(self) -> dict[Pick, set[str]]:
        return {tuple(one["pick"]): set(one["could"]) for one in self.table.open_picks}

    def by_the_log(self) -> dict[Pick, set[str]]:
        return {tuple(one["pick"]): set(one["by_the_log"]) for one in self.table.open_picks}

    def loose(self) -> set[Pick]:
        return {tuple(one["pick"]) for one in self.table.open_picks if one["loose"]}

    def instead(self, pick: Pick, before: set[str], has: set[str]) -> bool:
        """What a team gets if a protected pick never arrives. The list leaves that out. It goes between the
        same two teams, and it's a second-round pick or a later first of the
        same team."""
        # Until the protected pick lands, both teams can get this one. Or it was so, and the pick went back home.
        if len(has) < 2 and len(before) < 2:
            return False
        for (what, *named), one in self.facts.items():
            # If the list doesn't say how the pick is protected, the giver can still have had it on older terms.
            terms = what == "pick" and ("keeps" in one or "unread" in one or one.get("outright") is False)
            later = pick[2] == "2" or pick[0] == named[0] and pick[1] > named[1]
            if terms and later and has - before <= {one["taker"]} and before - has <= {one["giver"]}:
                return True
        return False

    # The cells about a player

    def cell(self, files: Files, what: str, player: str) -> str | None:
        """None if the data has nothing about him. Who traded away a player without a deal is in another file."""
        row = _by(files, "trade_facts.csv", "player_id").get((player,))
        if what == "traded away by" and not row:
            others = ("draft_rights.csv", "free_agents.csv")
            row = next((one for name in others if (one := _by(files, name, "player_id").get((player,)))), None)
        if not row:
            return None
        cell = row.get(CELLS[what], "")
        return over(cell, self.today) if what in ("trade date", "combine date") and cell else cell

    def cells(self) -> None:
        everyone = {row["player_id"] for one in (self.start, self.files) for row in rows(one, "trade_facts.csv")}
        others = ("free_agents.csv", "draft_rights.csv")
        everyone |= {row["player_id"] for name in others for row in rows(self.files, name)}
        for about, fact in self.facts.items():
            if about[0] in CELLS:
                self.known(about, fact)
        for player in sorted(everyone):
            move = self.moves.get(player)
            # Someone waived on the start's own day was already gone then, so nothing about him can change.
            left = self.table.where.get(player) == GOES and (player,) in _by(self.start, "trade_facts.csv", "player_id")
            for what in CELLS:
                if (what, player) in self.facts or left:
                    continue
                was, now = (self.cell(one, what, player) for one in (self.start, self.files))
                if was == now:
                    continue
                if move in self.missed:
                    self.add((what, player), PERSON, now, was, self.missed[move])
                elif not was:  # a free agent who wasn't on the list, or a cell that was empty
                    self.add((what, player), PERSON, now, was, "it wasn't known at the start")
                else:
                    self.add((what, player), ONLY_JOB, now, was, NO_MOVE, serious=True)

    def known(self, about: tuple, fact: dict) -> None:
        what, player = about
        job = self.cell(self.files, what, player)
        job = NO_DEAL if job is None else job
        days = what in ("trade date", "combine date")
        if why := fact.get("not_checked"):
            either = list(dict.fromkeys(over(one, self.today) for one in fact.get("either", ())))
            if either and job not in ("", *either) and fact["move"] not in self.missed:
                self.add(about, DIFFERENT, job, " or ".join(either), why, serious=True)
            else:
                self.add(about, NOT_CHECKED, job, " or ".join(either) or None, why)
            return
        check = fact["value"]
        if days and check != NO_DEAL:
            check = over(check, self.today)
        was = self.cell(self.start, what, player)
        self.judge(about, fact, job, check, right=job == check, was=was)

    # Holds, draft rights and rookie extensions

    def holds(self) -> None:
        def them(files: Files) -> tuple[dict[str, dict[str, tuple]], set[str]]:
            """Each player's holds by team, and the teams whose holds are known."""
            found: dict[str, dict[str, tuple]] = {}
            mine = [row for row in rows(files, "holds.csv") if row["season"] == self.table.season]
            for row in mine:
                if row["player_id"]:
                    rest = tuple(value for column, value in row.items() if column not in ("team", "source"))
                    found.setdefault(row["player_id"], {})[row["team"]] = rest
            return found, {row["team"] for row in mine}

        (old, known), (new, _) = them(self.start), them(self.files)
        for player in sorted(old.keys() | new.keys() | {about[1] for about in self.facts if about[0] == "hold"}):
            about, was, now = ("hold", player), old.get(player, {}), new.get(player, {})
            job = " ".join(sorted(now)) or NOBODY
            if fact := self.facts.get(about):
                check = " ".join(fact["value"]) or NOBODY
                same = not now or list(now.values()) == list(was.values())
                right = job == check and same
                note = fact if same else fact | {"how": "what it counts for changed too"}
                self.judge(about, note, job, check, right=right, was=" ".join(sorted(was)))
            elif was != now:
                check = " ".join(sorted(was)) or NOBODY
                if now.keys() - was.keys() - known:
                    self.add(about, NOT_CHECKED, job, check, "nobody knew this team's holds at the start")
                elif not now.keys() - was.keys() and all(was[team] == now[team] for team in now):
                    self.add(about, PERSON, job, check, "a team can give up a hold, and the log never shows that")
                else:
                    self.add(about, ONLY_JOB, job, check, NO_MOVE, serious=True)

    def rights(self) -> None:
        old, new = (_by(files, "draft_rights.csv", "player_id") for files in (self.start, self.files))
        for about, fact in self.facts.items():
            if about[0] == "draft rights":
                was, job = (one.get((about[1],), {}).get("team", NOBODY) for one in (old, new))
                if why := fact.get("not_checked"):
                    self.add(about, NOT_CHECKED, job, None, why)
                else:
                    self.judge(about, fact, job, fact["value"], right=job == fact["value"], was=was)
        for (player,) in sorted(old.keys() | new.keys()):
            was, now = (one.get((player,), {}).get("team", NOBODY) for one in (old, new))
            if was != now and ("draft rights", player) not in self.facts:
                gone = now == NOBODY
                note = "a team can give them up, and the log never shows that" if gone else NO_MOVE
                self.add(("draft rights", player), PERSON if gone else ONLY_JOB, now, was, note, serious=not gone)

    def extensions(self) -> None:
        columns = (*EXTENSION, "trade_bonus")

        def them(files: Files) -> dict[str, list[str]]:
            marked = {row["player_id"] for row in rows(files, "trade_facts.csv") if row["rookie_extension"] == "yes"}
            found = {row["player_id"]: [row[one] for one in columns] for row in rows(files, "rookie_extensions.csv")}
            return {
                player: found.get(player, ["no row"]) if player in marked else ["not marked"]
                for player in marked | set(found)
            }

        old, new = them(self.start), them(self.files)
        asked = {about[1] for about in self.facts if about[0] == "rookie extension"}
        for player in sorted(old.keys() | new.keys() | asked):
            about, was, now = ("rookie extension", player), old.get(player, []), new.get(player, [])
            fact, job = self.facts.get(about), _listed(now)
            if fact and (why := fact.get("not_checked")):
                if "starts" not in fact:
                    self.add(about, NOT_CHECKED, job, None, why)
                    continue
                right = bool(now) and now[0] == fact["starts"]
                if right or fact["move"] in self.missed:
                    self.add(about, NOT_CHECKED, job, f"starts {fact['starts']}", why)
                else:
                    note = "he signed one, and the job doesn't have it like that"
                    self.add(about, DIFFERENT, job, f"starts {fact['starts']}", note, serious=True)
            elif fact:
                self.judge(about, fact, job, _listed(fact["value"]), right=now == fact["value"])
            elif was != now and self.table.where.get(player) != GOES:
                filled = len(was) == len(now) and all(one in ("", other) for one, other in zip(was, now, strict=True))
                note = "a person filled in what wasn't known" if filled else NO_MOVE
                self.add(about, PERSON if filled else ONLY_JOB, job, _listed(was), note, serious=not filled)


def _listed(said: list[str]) -> str:
    return ", ".join(one or "not known" for one in said) or "none"


def _of(row: dict[str, str]) -> str:
    return f"{' '.join(held_by(row))}. {row['terms']} {row['once_owned']}".strip()


def not_looked_at(start: Files, files: Files, name: str, season: str) -> int:
    """How many rows of a file changed in a way that nothing here looks at."""
    skip = LOOKED_AT.get(name, set())
    old, new = (
        Counter(
            tuple(value for column, value in row.items() if column not in skip)
            for row in rows(one, name)
            if name != "holds.csv" or row["season"] != season  # every column of this season's holds is compared
        )
        for one in (start, files)
    )
    return (new - old).total() + (old - new).total()
