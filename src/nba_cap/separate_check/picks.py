"""Who can get each pick after the trades. The league's log only says "draft consideration", so which picks moved and on
what terms comes from Hoops Rumors' list. Whatever that doesn't settle stays open, and then this only says which teams a
trade could have given the pick to."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from .plain import Files, rows

Pick = tuple[str, str, str]  # whose pick it was at first, the year and the round


@dataclass
class Picks:
    """facts has the last trade each pick was named in: who has it or could get it now, and who gave it to whom. maybe
    is another answer that the words allow. loose means that an earlier trade already left its teams open."""

    holds: dict[Pick, frozenset[str]]  # the one team that has it, or every team that still could
    taken: set[Pick] = field(default_factory=set)  # by the league
    could: dict[Pick, set[str]] = field(default_factory=dict)  # every team that a trade could have given it to as well
    loose: set[Pick] = field(default_factory=set)
    unnamed: dict[Pick, set[str]] = field(default_factory=dict)  # the same, for someone who has only read the log
    facts: dict[Pick, dict] = field(default_factory=dict)

    def give(self, pick: dict, givers: list[str], taker: str) -> str:
        """A pick, or the best or worst of some. Gives back why it can't be settled, if it can't."""
        mine = [(team, pick["year"], pick["round"]) for team in pick["teams"]]
        if missing := [one for one in mine if one not in self.holds]:
            return f"{in_words(missing[0])} isn't in our data"
        who = [
            team
            for team in ([pick["giver"]] if pick["giver"] else givers)
            if all(team in self.holds[one] for one in mine)
        ]
        if len(who) != 1:
            nobody = "nobody in the trade" if not who else "more than one team in it"
            return f"by our count {nobody} could send {in_words(mine[0])}"
        giver = who[0]
        for one in mine:
            was = self.holds[one]
            whole, some = sorted(was - {giver} | {taker}), sorted(was | {taker})
            fact = {"giver": giver, "taker": taker, "outright": was == {giver}}
            # A team that owns a pick keeps a part of it if it protects it, or if it gives the best or worst of several.
            # If it only had it on terms, the words can be about those, and then it has nothing left.
            if was == {giver} and (pick["keeps"] or len(mine) > 1):
                fact["value"] = some
                if not pick["keeps"]:
                    fact["maybe"] = whole
            else:
                fact["value"] = whole
                if len(was) > 1:
                    fact["maybe"] = some
            if pick["keeps"]:
                fact["keeps"] = pick["keeps"]
            if pick.get("unread"):
                fact["unread"] = True
            self._now(one, fact)
        self._same_group(mine[0], taker, giver)
        return ""

    def swap(self, mine: list[dict], theirs: list[dict], givers: list[str], taker: str) -> str:
        """The taker can give one of its own picks for one of theirs. Afterwards either team can have each of them."""
        sides = [
            [(team, one["year"], one["round"]) for one in side for team in one["teams"]] for side in (mine, theirs)
        ]
        if not all(sides):
            return "nobody can tell which picks it's about"
        if missing := [one for side in sides for one in side if one not in self.holds]:
            return f"{in_words(missing[0])} isn't in our data"
        said = {one["giver"] for one in theirs} - {None}
        who = [team for team in (said or givers) if all(team in self.holds[one] for one in sides[1])]
        if len(who) != 1 or not all(taker in self.holds[one] for one in sides[0]):
            return f"by our count they can't swap {in_words(sides[0][0])} for {in_words(sides[1][0])}"
        for side, picks, new in zip(sides, (mine, theirs), (who[0], taker), strict=True):
            keeps = next((one["keeps"] for one in picks if one["keeps"]), None)
            for one in side:
                fact = {"value": sorted(self.holds[one] | {new}), "giver": who[0], "taker": taker}
                fact |= {"keeps": keeps, "outright": False} if keeps else {}
                # In the log only the giver's picks show. So for the other one the job asks a person.
                fact |= {"asks": True} if new != taker else {}
                fact |= {"unread": True} if any(one.get("unread") for one in picks) else {}
                self._now(one, fact)
                self._same_group(one, taker, who[0])
        return ""

    def _now(self, pick: Pick, fact: dict) -> None:
        if pick in self.loose:
            fact["loose"] = True
        if "maybe" in fact:
            self.loose.add(pick)
        self.holds[pick] = frozenset(fact["value"])
        self.could[pick] |= self.holds[pick] | set(fact.get("maybe", ()))
        self.facts[pick] = fact

    def _same_group(self, pick: Pick, taker: str, giver: str) -> None:
        """A team that gets the worse of two picks and swaps it gives a share of both. So the other picks of that round
        that one of the two could get can go to the other one now too."""
        for one, teams in self.could.items():
            if one[1:] == pick[1:] and teams & {taker, giver} and one not in self.taken:
                teams |= {taker, giver}

    def log_says(self, giver: str, taker: str) -> None:
        """Draft consideration. Going by the log alone, that can be any pick the giver could send, or a swap."""
        for pick, held in self.holds.items():
            teams = self.unnamed.setdefault(pick, set(held))
            if teams & {giver, taker}:
                teams |= {giver, taker}

    def open(self, giver: str, taker: str) -> list[Pick]:
        """Any pick the giver could send can have moved, and in a swap the taker's can have too."""
        sent = [pick for pick, teams in self.could.items() if giver in teams and pick not in self.taken]
        back = [pick for pick, teams in self.could.items() if taker in teams and pick not in self.taken]
        for pick in {*sent, *back}:
            self.could[pick] |= {giver, taker}
            self.loose.add(pick)
        return sent


def at_the_start(start: Files) -> Picks:
    holds, taken = {}, set()
    for row in rows(start, "picks.csv"):
        pick = row["team"], row["year"], row["round"]
        holds[pick] = frozenset(held_by(row))
        if row["owner"] == "none":
            taken.add(pick)
    return Picks(holds, taken, {pick: set(teams) for pick, teams in holds.items()})


def held_by(row: Mapping[str, str]) -> list[str]:
    """The team that has it, or every team that could get it."""
    return [row["owner"]] if row["owner"] else row["could_go_to"].split()


def in_words(pick: Pick) -> str:
    return f"{pick[0]}'s {pick[1]} {'first' if pick[2] == '1' else 'second'}"
