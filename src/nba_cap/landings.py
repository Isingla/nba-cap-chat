"""Where picks land in the draft. Older terms and new protection on a pick are both about the one place it lands, so
they have to be compared there."""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from .parcels import Key

Places = int  # a set of places. Bit 5 is on if 5th is one of them

SURE, MAYBE, UNKNOWN = "sure", "maybe", "unknown"


def places(low: int, high: int) -> Places:
    return (1 << high + 1) - (1 << low)


def read_places(text: str, first: int, last: int) -> Places | None:
    """Places like "1" or "1-3+6-30". None if they can't be right."""
    found = 0
    for part in text.split("+"):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        low, high = (int(match[1]), int(match[2] or match[1])) if match else (0, 0)
        if not first <= low <= high <= last:
            return None
        found |= places(low, high)
    return found


def stretches(found: Places) -> list[str]:
    """The places as people write them, such as ["1-3", "6-30"]."""
    on = [place for place in range(found.bit_length()) if found >> place & 1]
    starts = [place for place in on if place - 1 not in on]
    ends = [place for place in on if place + 1 not in on]
    return [f"{low}-{high}" if low < high else f"{low}" for low, high in zip(starts, ends, strict=True)]


@dataclass(frozen=True)
class Box:
    """Where some picks can land at the same time.

    at has the places for each pick, and a pick that isn't there is one we know nothing about. Each place really can
    happen, and picks in different drafts go together freely. Two in the same draft may not, such as when one has to
    land before the other. rough has the picks whose places may be too many.
    """

    at: tuple[tuple[Key, Places], ...] = ()
    rough: frozenset[Key] = frozenset()

    def of(self, key: Key) -> Places | None:
        return next((found for one, found in self.at if one == key), None)

    def and_(self, other: "Box") -> "Box":
        """Both, for picks that have nothing to do with each other."""
        return Box(self.at + other.at, self.rough | other.rough)

    def only(self, keys: Collection[Key]) -> "Box":
        return Box(tuple(one for one in self.at if one[0] in keys), self.rough & set(keys))

    def narrow(self, key: Key, to: Places, settled_with: Sequence[frozenset[Key]]) -> tuple["Box", str] | None:
        """The part where this pick lands in these places, and how sure it is that it can. None if it can't.

        settled_with has the groups of picks that older terms settle together."""
        now = self.of(key)
        if now is None:
            return self, UNKNOWN
        left = now & to
        if left == now:
            return self, SURE
        if not left:
            return None
        # What the others in its draft can do may depend on where it lands
        others = {one for group in settled_with if key in group for one in group if one != key and one[1:] == key[1:]}
        at = tuple((one, left if one == key else found) for one, found in self.at)
        return replace(self, at=at, rough=self.rough | others), MAYBE if key in self.rough else SURE
