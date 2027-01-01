"""Which of the NBA's players another site means. A link is made once, from the name, and kept in player_links.csv.
A name that fits nobody, or more than one player, is reported and never guessed. A person can then add the link by hand.
"""

import csv
import io

from .data import BadData
from .names import exact

FILE = "player_links.csv"
# theirs is the site's id for him, or the name if it has no ids. For Hoops Rumors it's the end of his page's
# address, and only a person adds one.
COLUMNS = ("source", "theirs", "player_id", "how")
BY_NAME, BY_HAND = "name", "by hand"


class Links:
    """names has every player who could be meant, by the NBA's id. teams has the teams each one is on in our data."""

    def __init__(self, text: str, names: dict[str, str], teams: dict[str, set[str]]) -> None:
        self.names, self.teams = names, teams
        self.rows = self._rows(text)
        self.unmatched: list[str] = []

    def settle(self, text: str) -> None:
        """Take over the links a person made in another copy of the file. They win, and one that isn't there is gone."""
        self.rows = {key: value for key, value in self.rows.items() if value[1] != BY_HAND}
        self.rows |= {key: value for key, value in self._rows(text).items() if value[1] == BY_HAND}

    @staticmethod
    def _rows(text: str) -> dict[tuple[str, str], tuple[str, str]]:
        found: dict[tuple[str, str], tuple[str, str]] = {}
        reader = csv.DictReader(io.StringIO(text, newline=""))
        problems = (
            [] if tuple(reader.fieldnames or ()) == COLUMNS else [f"{FILE}: the columns are {', '.join(COLUMNS)}"]
        )
        for number, row in enumerate([] if problems else reader, 2):
            key = row["source"], row["theirs"]
            if not all(row.get(column) for column in COLUMNS) or None in row or row["how"] not in (BY_NAME, BY_HAND):
                problems.append(f"{FILE} line {number}: fill in {', '.join(COLUMNS)}. how is {BY_NAME} or {BY_HAND}")
            elif key in found:
                problems.append(f"{FILE} line {number}: {row['theirs']} is there twice for {row['source']}")
            else:
                found[key] = row["player_id"], row["how"]
        if problems:
            raise BadData(problems)
        return found

    def player(self, source: str, theirs: str, name: str, team: str) -> str | None:
        """The NBA's id for him, or None after saying why not. team is where the page has him."""
        same, close = exact(name, self.names)
        kept, how = self.rows.get((source, theirs), ("", ""))
        if kept and (how == BY_HAND or theirs != name or same in ([], [kept])):
            return kept
        fits = same or close
        # He also has to be on that team, because someone we don't have yet can share a name, such as a father and son.
        there = [id_ for id_ in fits if team in self.teams.get(id_, ())]
        if len(fits) == 1 and there:
            self.rows[source, theirs] = fits[0], BY_NAME
            return fits[0]
        why = f"fits {len(fits)} players ({', '.join(fits)})" if fits else "fits no player"
        if len(fits) == 1:
            why = f"fits only player {fits[0]}, who isn't on that team in our data"
        self.unmatched.append(f"{source} has {name} on {team}, and that {why}. Add him to {FILE} by hand as {theirs}")
        return None

    def page(self, source: str, player: str) -> str | None:
        """The page a person gave for him on a site without ids, or None if nobody had to."""
        return next((key[1] for key, kept in self.rows.items() if key[0] == source and kept == (player, BY_HAND)), None)

    def anyone(self, source: str, theirs: str, name: str) -> str:
        """Who the site most likely means, on whatever team, or empty. Only for saying that our data may be wrong."""
        if kept := self.rows.get((source, theirs)):
            return kept[0]
        same, close = exact(name, self.names)
        fits = same or close
        return fits[0] if len(fits) == 1 else ""

    def keep_only(self, players: str) -> None:
        """Forget the links the job made to someone who isn't in players.csv, such as when his move didn't go in."""
        ids = {row["player_id"] for row in csv.DictReader(io.StringIO(players, newline=""))}
        self.rows = {key: value for key, value in self.rows.items() if value[0] in ids or value[1] == BY_HAND}

    def text(self) -> str:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerows([COLUMNS, *(sorted((*key, *value) for key, value in self.rows.items()))])
        return out.getvalue()
