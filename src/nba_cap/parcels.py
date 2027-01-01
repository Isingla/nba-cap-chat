"""Who sends what to whom in a trade. Every part of the engine that looks at a trade gets it like this."""

from dataclasses import dataclass
from itertools import product

Key = tuple[str, int, int]  # the team whose pick it was at first, the draft and the round


@dataclass(frozen=True)
class PickSent:
    """A pick, or the right to swap one. of is whose pick it was at first: several if it's whichever one the team gets.

    theirs is what the other team would swap for it: empty if it has none, and None if we can't tell which it is.
    """

    year: int
    round: int
    of: tuple[str, ...]
    swap: bool = False
    theirs: tuple[str, ...] | None = ()
    protected: tuple[int, int] | None = None  # the places where the pick doesn't go
    otherwise: tuple["PickSent", ...] = ()  # what goes instead if it lands there. Nothing if it's empty
    cash: tuple["Cash", ...] = ()  # cash that goes too then, or by itself

    def keys(self, theirs: bool = False) -> list[Key]:
        """The picks it's about, or the ones the other team would swap for them. Only a swap has those."""
        return [(team, self.year, self.round) for team in (self.theirs or () if theirs else self.of)]

    def every_key(self) -> list[Key]:
        """All the picks it could move, with the other team's if it's a swap."""
        return [key for step in self.steps() for key in step.keys()] + self.keys(theirs=True)

    def steps(self) -> list["PickSent"]:
        """This pick and every pick it can turn into, in order. promised() has the cash."""
        return [self, *(step for pick in self.otherwise for step in pick.steps())]

    def promised(self) -> list["Cash"]:
        """The cash that only goes if a pick stays."""
        return [cash for step in self.steps() for cash in step.cash]

    def plays(self) -> list[tuple[list["PickSent | Cash"], list["PickSent"]]]:
        """Every way it can turn out: what goes each time, and the protected picks that stay for it."""
        if not self.protected:
            return [([self], [])]
        found: list[tuple[list[PickSent | Cash], list[PickSent]]] = [([self], [])]
        for way in product(*(pick.plays() for pick in self.otherwise)):
            goes = [one for went, _ in way for one in went]
            found.append(([*goes, *self.cash], [self, *(one for _, stayed in way for one in stayed)]))
        return found

    def outcomes(self) -> list[list["PickSent | Cash"]]:
        """What goes in every way it can turn out. Protected with nothing after it can end with nothing."""
        return [goes for goes, _ in self.plays()]


@dataclass(frozen=True)
class Cash:
    amount: int | None  # None if nobody said how much


@dataclass(frozen=True)
class Rights:
    """The draft rights to a player who was picked but hasn't signed. player is None if he isn't on our list."""

    name: str
    player: str | None = None


Asset = PickSent | Cash | Rights


@dataclass(frozen=True)
class Parcel:
    """What one team gives one other team. assets are picks, swaps, draft rights and cash."""

    giver: str
    taker: str
    players: tuple[str, ...]
    assets: tuple[Asset, ...] = ()

    def cash(self) -> list[Cash]:
        """The cash that goes whatever happens."""
        return [asset for asset in self.assets if isinstance(asset, Cash)]

    def promised(self) -> list[Cash]:
        """The cash that only goes if a protected pick stays. It counts on the day of the trade too (rule L11)."""
        return [cash for asset in self.assets if isinstance(asset, PickSent) for cash in asset.promised()]


PICKED_UP, TURNED_DOWN = "picks up", "turns down"


@dataclass(frozen=True)
class Deal:
    """A whole trade. The teams and parcels are kept in one order, so it doesn't matter how the trade was typed.

    teams has every team in the trade, even one that sends or gets nothing. options has the players whose option is
    PICKED_UP or TURNED_DOWN as part of the trade.
    """

    teams: tuple[str, ...]
    parcels: tuple[Parcel, ...]
    options: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "teams", tuple(sorted(self.teams)))
        object.__setattr__(self, "parcels", tuple(sorted(self.parcels, key=lambda p: (p.giver, p.taker))))

    @property
    def is_multi_team(self) -> bool:
        """Three or more teams. Rules T18 and T19 are only about these."""
        return len(self.teams) > 2

    def out_of(self, team: str) -> tuple[Parcel, ...]:
        return tuple(p for p in self.parcels if p.giver == team)

    def into(self, team: str) -> tuple[Parcel, ...]:
        return tuple(p for p in self.parcels if p.taker == team)
