"""Check the draft picks and cash in a trade, and work out who has each pick after it. Rules P1 to P6.

A pick whose owner is still open is kept as every way it can turn out, together with the picks it is settled with. The
Stepien rule asks what could happen, so it looks for a way that leaves a team with no first two years in a row.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from functools import reduce
from itertools import product

from .assets import PLACES, LinkedFirsts, OnceOwned, Pick
from .data import League
from .draft_rights import drafted
from .facts import draft_year
from .landings import MAYBE, SURE, UNKNOWN, Box, Places, places, stretches
from .leans import LEGAL, settled
from .matching import Doubt
from .parcels import Asset, Cash, Deal, Key, Parcel, PickSent, Rights
from .trade_back import CBAGUIDE
from .unconfirmed import Fact

DRAFTS_AHEAD = 7  # rule P2
ROUNDS = {1: "first", 2: "second"}
FIRST_PLACES = (1, 31)  # where each round starts
GONE_FIRST = Doubt("P5", "what is owed if older terms send a pick to another team before its protection counts", True)
NOT_LINKED = Doubt("P5", "how the picks it could still get are linked", missing=True)
NO_PLACES = Doubt("P5", "where the picks land when older terms decide who gets them", missing=True)
NOT_TOGETHER = Doubt("P5", "if two picks in the same draft can land that way together", missing=True)
CAN, NEVER, NOT_KNOWN = "can", "never", "not known"  # can a pick ever arrive?
CBA_101 = "https://sportsbusinessclassroom.com/wp-content/uploads/2026/09/CBA-101-2.pdf"  # question 100
TWO_GUIDES = "two cap guides with nearly the same words, so probably from one league source, and no official text"
FIRST_BACK = "P6-first-back-and-cash"  # a question in rules/rules.json that we have a lean on


@dataclass(frozen=True)
class _Way:
    """One way some picks can turn out: who gets each one without this trade, and with it. boxes is where they land."""

    before: dict[Key, str]
    after: dict[Key, str]
    doubt: Doubt | None = None
    boxes: tuple[Box, ...] = (Box(),)


@dataclass
class _Group:
    """settled_with has the picks that older terms settle together, for each group this one was made from."""

    ways: list[_Way]
    settled_with: tuple[frozenset[Key], ...] = ()
    touched: bool = field(default=False)


def find_pick(league: League, key: Key) -> Pick | None:
    return next((p for p in league.picks if (p.team, p.year, p.round) == key), None)


def draft_may_be_over(day: date, amounts: dict) -> bool:
    """The league hasn't set the day of the next draft, so the figures have our own guess: a week before last year's."""
    return day.isoformat() >= amounts["draft_not_before"]


def and_(names: Sequence[str], word: str = "and") -> str:
    return f" {word} ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _owner(league: League, team: str) -> str:
    name = league.teams[team].name
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _whose(league: League, pick: Pick) -> str:
    return f"{_owner(league, pick.team)} {pick.year} {ROUNDS[pick.round]}"


def name_of(league: League, team: str, asset: Asset, for_other: bool = False) -> str:
    """What the team sending it calls it. for_other is for the team that gets it, so it says whose it is."""
    if isinstance(asset, Cash):
        return "cash" if asset.amount is None else f"${asset.amount:,} in cash"
    if isinstance(asset, Rights):
        return f"the draft rights to {asset.name}"
    others = [league.teams[t].name for t in asset.of]
    which = ROUNDS[asset.round]
    name = f"the right to swap {asset.year} {which}s" if asset.swap else f"{asset.year} {which}"
    if len(others) > 1:
        name += f", whichever of the {and_(others, 'or')} picks it gets"
    elif for_other or asset.of != (team,):
        name += f" from the {others[0]}"
    if asset.protected:
        low, high = asset.protected
        name += f", {f'top-{high}' if low in FIRST_PLACES else f'{low}-{high}'} protected"
    if later := _later(asset):
        name += f", then {and_([name_of(league, team, one, for_other) for one in later])}"
    return name


def _later(asset: PickSent) -> list[Asset]:
    """What goes if this pick stays."""
    return [*asset.otherwise, *asset.cash]


def _bare_name(league: League, team: str, asset: PickSent | Cash, for_other: bool = False) -> str:
    """Only which pick it is, without a swap, protection or fallback."""
    if isinstance(asset, PickSent):
        asset = replace(asset, swap=False, protected=None, otherwise=(), cash=())
    return name_of(league, team, asset, for_other)


def shown(league: League, team: str, asset: Asset, for_other: bool = False) -> dict:
    about = {"name": name_of(league, team, asset, for_other)}
    if isinstance(asset, Cash):
        return about | {"kind": "cash", "amount": asset.amount}
    if isinstance(asset, Rights):
        his = league.draft_rights.get(asset.player)
        return about | {"kind": "draft rights", "player": asset.player, "drafted": drafted(his) if his else None}
    found = [pick for key in asset.keys() if (pick := find_pick(league, key))]
    return about | {
        "kind": "swap" if asset.swap else "pick",
        "year": asset.year,
        "round": asset.round,
        "from": [{"id": t, "name": league.teams[t].full_name} for t in asset.of],
        "protected": list(asset.protected) if asset.protected else None,
        "then": [shown(league, team, one, for_other) for one in _later(asset)],
        "ways": [[_bare_name(league, team, one, for_other) for one in way] for way in asset.outcomes()],
        "pick": _bare_name(league, team, asset, for_other),
        "swaps_for": [{"id": t, "name": league.teams[t].full_name} for t in asset.theirs or ()],
        "terms": list(dict.fromkeys(p.terms for p in found if p.terms and team in p.could_go_to)),
    }


# Who could end up with each pick


def _groups(league: League) -> list[_Group]:
    """Every pick, in the groups that are settled together. A pick with a known owner is a group with one way."""
    groups, linked = [], set()
    for group in league.linked_firsts:
        keys = [(team, year, 1) for team, year in group.picks]
        linked.update(keys)
        open_ = [p for key in keys if (p := find_pick(league, key)) and p.unclear]
        whose = and_([_whose(league, p) for p in open_ or filter(None, (find_pick(league, key) for key in keys))])
        doubt = Doubt("P5", f"who gets the {whose}. {' '.join(p.unclear for p in open_)}".rstrip(". "), missing=True)
        ways = [dict(zip(keys, owners, strict=True)) for owners, _ in group.ways]
        lands = group.lands or [(Box(),)] * len(ways)
        every = zip(ways, group.ways, lands, strict=True)
        found = [_Way(w, w, doubt if unclear else None, boxes) for w, (_, unclear), boxes in every]
        groups.append(_Group(found, (frozenset(keys),)))
    for pick in league.picks:
        key = (pick.team, pick.year, pick.round)
        if key not in linked:
            settled = pick.owner or pick.taken_away
            doubt = None if settled or pick.round == 2 else NOT_LINKED  # only rule P1 asks, and it's about firsts
            owners = [pick.owner or ""] if settled else pick.could_go_to
            ways = [{key: owner} for owner in owners]
            groups.append(_Group([_Way(w, w, doubt, (_where(pick, *w.values()),)) for w in ways]))
    return groups


def _where(pick: Pick, owner: str) -> Box:
    """Where a pick lands when this team gets it, for one that isn't in linked_firsts.csv."""
    key = (pick.team, pick.year, pick.round)
    if not pick.could_go_to:
        return Box(((key, places(*PLACES[pick.round])),))
    his = _mine(pick, owner) if owner != pick.team else None
    return Box(((key, places(*his.still_at)),), frozenset({key})) if his and his.still_at else Box()


def _unique(ways: list[_Way]) -> list[_Way]:
    kept: dict[tuple, _Way] = {}
    for way in ways:
        same = tuple(way.before.items()), tuple(way.after.items()), way.doubt
        boxes = kept[same].boxes + way.boxes if same in kept else way.boxes
        kept[same] = replace(way, boxes=tuple(dict.fromkeys(boxes)))
    return list(kept.values())


def _join(groups: list[_Group], keys: Sequence[Key]) -> _Group:
    """One group that holds all these picks. Until now they had nothing to do with each other."""
    parts = [g for g in groups if any(key in g.ways[0].before for key in keys)]
    if len(parts) > 1:
        ways = [
            _Way(
                {k: v for w in chosen for k, v in w.before.items()},
                {k: v for w in chosen for k, v in w.after.items()},
                next((w.doubt for w in chosen if w.doubt), None),
                tuple(_all_of(boxes) for boxes in product(*(w.boxes for w in chosen))),
            )
            for chosen in product(*(part.ways for part in parts))
        ]
        groups[:] = [g for g in groups if g not in parts] + [
            _Group(ways, tuple(one for part in parts for one in part.settled_with))
        ]
        parts = groups[-1:]
    return parts[0]


def _all_of(boxes: Sequence[Box]) -> Box:
    return reduce(Box.and_, boxes)


def _landing(group: _Group, way: _Way, asked: Sequence[tuple[Key, Places]]) -> list[tuple[_Way, bool]]:
    """The part of a way where each of these picks lands in the places asked for, and if we know where they can land.
    Nothing if it can't happen. It's in two if some of it is sure and some isn't."""
    found: dict[str, list[Box]] = {}
    for box in way.boxes:
        how_sure = {SURE}
        for key, to in asked:
            if not (part := box.narrow(key, to, group.settled_with)):
                break
            box = part[0]
            how_sure.add(part[1])
        else:
            found.setdefault(max(how_sure, key=(SURE, MAYBE, UNKNOWN).index), []).append(box)
    doubts = {SURE: None, MAYBE: NOT_TOGETHER, UNKNOWN: NO_PLACES}
    return [
        (replace(way, doubt=way.doubt or doubts[how], boxes=tuple(boxes)), how == SURE) for how, boxes in found.items()
    ]


def _kept_at(asset: PickSent) -> Places:
    return places(*asset.protected) if asset.protected else 0


def _plays(group: _Group, asset: PickSent, giver: str) -> list[tuple[_Way, list[Key], bool]]:
    """Every way a pick and what comes after it can turn out: which picks go each time, and if we know that they can.

    A pick lands in one place. Older terms say who would have it there, and its protection says if it stays."""
    found = []
    for way, (goes, stays) in product(group.ways, asset.plays()):

        def his(pick: PickSent, way: _Way = way) -> list[Key]:
            return [key for key in pick.keys() if way.before.get(key) == giver]

        picks = [one for one in goes if isinstance(one, PickSent)]
        every = places(*PLACES[1]) | places(*PLACES[2])
        asked = [(key, every & ~_kept_at(pick)) for pick in picks if pick.protected for key in his(pick)]
        asked += [(key, _kept_at(pick)) for pick in stays for key in his(pick)]
        give = [key for pick in picks for key in his(pick)]
        # Staying because of its protection is one thing. No source says what happens if it was never the team's
        gone = give and any(giver not in [way.before.get(k, giver) for k in pick.keys()] for pick in stays)
        for part, known in _landing(group, way, asked):
            found.append((replace(part, doubt=GONE_FIRST if gone and not way.doubt else part.doubt), give, known))
    return found


def _swaps(group: _Group, asset: PickSent, giver: str, taker: str) -> list[tuple[_Way, dict[Key, str], bool]]:
    """Every way a swap can happen: who has both picks after it, and if we know that they can land like that."""
    found = []
    for way in group.ways:
        give = [key for key in asset.keys() if way.before.get(key) == giver][:1]
        back = [key for key in asset.keys(theirs=True) if way.before.get(key) == taker][:1]
        if give and back:
            outside = places(*PLACES[asset.round]) & ~_kept_at(asset)
            asked = [(give[0], outside)] if asset.protected else []
            moves = dict.fromkeys(give, taker) | dict.fromkeys(back, giver)
            found += [(part, moves, known) for part, known in _landing(group, way, asked)]
    return found


def _move(groups: list[_Group], asset: PickSent, giver: str, taker: str) -> None:
    theirs = asset.keys(theirs=True)
    ours = [key for step in asset.steps() for key in step.keys()]
    known = {key for g in groups for key in g.ways[0].before}
    if asset.swap and not (theirs and set(ours + theirs) <= known) or not known & set(ours):
        return
    group, ways = _join(groups, [key for key in ours + theirs if key in known]), []
    group.touched = True
    if not asset.swap:
        for way, give, _ in _plays(group, asset, giver):
            ways.append(replace(way, after=way.after | dict.fromkeys(give, taker)))
        group.ways = _unique(ways)
        return
    for way, moves, _ in _swaps(group, asset, giver, taker):
        ways.append(replace(way, after=way.after | moves))
    ways += group.ways
    group.ways = _unique(ways)


def _can_arrive(league: League, groups: list[_Group], giver: str, taker: str, asset: PickSent) -> dict[PickSent, str]:
    """Can each of these picks ever reach the other team, by older terms and the new protection together? A pick with
    older terms can be protected exactly where the team still has it, and then it never goes. Nor does a swap."""
    steps = asset.steps()
    found = dict.fromkeys(steps, CAN)
    open_ = [step for step in steps if _on_older_terms(league, giver, taker, step)]
    if not open_ or not (asset.theirs if asset.swap else any(step.protected for step in steps)):
        return found
    group = _join([*groups], asset.every_key())
    if asset.swap:
        goes = [known for _, _, known in _swaps(group, asset, giver, taker)]
        return {asset: _can(goes)}
    plays = _plays(group, asset, giver)
    for step in open_:
        found[step] = _can([known for _, give, known in plays if set(give) & set(step.keys())])
    return found


def _can(goes: list[bool]) -> str:
    """From every way it goes, and if we know that the picks land like that."""
    return CAN if any(goes) else NOT_KNOWN if goes else NEVER


def _on_older_terms(league: League, giver: str, taker: str, asset: PickSent) -> bool:
    sides = ((giver, asset.keys()), (taker, asset.keys(theirs=True)))
    return any(team in pick.could_go_to for team, keys in sides for key in keys if (pick := find_pick(league, key)))


def can_arrive(league: League, giver: str, taker: str, asset: PickSent) -> str:
    """CAN, NEVER or NOT_KNOWN, for a pick and everything it can turn into together, or for a swap."""
    if asset.promised() or not (asset.protected or asset.swap):  # promised cash still goes if the pick stays
        return CAN
    every = _can_arrive(league, _groups(league), giver, taker, asset).values()
    return next(one for one in (CAN, NOT_KNOWN, NEVER) if one in every)


def _never_arrives(
    league: League, groups: list[_Group], giver: str, taker: str, asset: PickSent
) -> dict[PickSent, dict]:
    """Rule P5 for every pick here that can't reach the other team, or that we can't tell for."""
    found = {}
    for step, can in _can_arrive(league, groups, giver, taker, asset).items():
        if can == CAN:
            continue
        name, team = _bare_name(league, giver, step), league.teams[giver].name
        if can == NOT_KNOWN:
            what = f"whether the {name} can ever arrive: our data doesn't say exactly where it lands when older terms "
            what += f"leave it with the {team}"
            if asset.swap:
                what = f"whether this swap of {step.year} {ROUNDS[step.round]}s can ever happen: our data doesn't say "
                what += "exactly where the picks land when older terms leave them with these teams"
            found[step] = _result("P5", unclear=[Doubt("P5", what, missing=True)])
            continue
        picks = [pick for key in step.keys() if (pick := find_pick(league, key)) and giver in pick.could_go_to]
        others = sorted({league.teams[t].name for pick in picks for t in pick.could_go_to if t != giver})
        left = _left(groups, giver, step)
        what = f"whether it can send a {'swap that can never happen' if asset.swap else 'pick that can never arrive'}"
        if picks and left and not left & ~_kept_at(step):
            what += f": it only still has the {name} at {and_(stretches(left), 'or')}, and the protection keeps all of "
            what += f"that. Anywhere else, older terms send it to the {and_(others, 'or')}"
        elif asset.swap:
            what += f": older terms never leave both teams with a {step.year} {ROUNDS[step.round]} to swap"
            what += " where the protection would let it happen" * bool(asset.protected)
        else:
            what += f": whenever the {name} would go here, older terms send it to the {and_(others, 'or')}"
        found[step] = _result("P5", unclear=[Doubt("P5", f"{what}. No source covers it", missing=True)])
    return found


def _left(groups: list[_Group], team: str, asset: PickSent) -> Places:
    """Every place where the team still has this pick, as far as we know."""
    found = 0
    for group in groups:
        for way in group.ways:
            for key in (key for key in asset.keys() if way.before.get(key) == team):
                for box in way.boxes:
                    found |= box.of(key) or 0
    return found


def _new_terms(league: League, pick: Pick, moved: list[tuple[str, str, PickSent]]) -> str:
    said = [pick.terms] if pick.terms else []
    already_open = not pick.owner
    for giver, taker, asset in moved:
        key = (pick.team, pick.year, pick.round)
        if key not in asset.every_key():
            continue
        if asset.otherwise:  # only cash after it changes nothing about who gets the pick
            said.append(_fallback_terms(league, pick, giver, taker, asset))
            continue
        names = league.teams[giver].name, league.teams[taker].name
        if asset.swap:
            unless = (
                f", unless the {names[0]} pick lands {asset.protected[0]}-{asset.protected[1]}"
                if asset.protected
                else ""
            )
            said.append(f"The {names[1]} may swap picks with the {names[0]}{unless}.")
        elif asset.protected:
            low, high = asset.protected
            owe = f" and owe {_owed(league, giver, asset)}" if asset.cash else ""
            its = f"If it would have gone to the {names[0]}, the" if already_open else "The"
            said.append(f"{its} {names[1]} get it unless it lands {low}-{high}. Then the {names[0]} keep it{owe}.")
        else:
            said.append(f"The {names[1]} get it if it would have gone to the {names[0]}.")
    return " ".join(said)


def _fallback_terms(league: League, pick: Pick, giver: str, taker: str, asset: PickSent) -> str:
    """When the team gets this pick, if it's one that has a fallback or is one."""
    steps = asset.steps()
    at = next(i for i, step in enumerate(steps) if (pick.team, pick.year, pick.round) in step.keys())
    step, kept = steps[at], [before for before in steps[:at] if before.protected]
    names = league.teams[giver].name, league.teams[taker].name
    said = f"The {names[1]} get it"
    if kept:
        bare = [_bare_name(league, giver, s, True) for s in kept]
        landed = [f"the {name} lands {s.protected[0]}-{s.protected[1]}" for name, s in zip(bare, kept, strict=True)]
        said += f" only if {and_(landed)}"
    if step.protected:
        said += f", unless this one lands {step.protected[0]}-{step.protected[1]}"
    if pick.owner:
        said += f". Otherwise the {names[0]} keep it."
    else:  # older terms can still send it to someone else
        said += f". That counts only if it would have gone to the {names[0]}."
    # The cash is named on the pick it comes after. With a pick before that one, both have to stay
    if step.cash:
        said += f" If this one stays{' too' if kept else ''}, the {names[0]} owe {_owed(league, giver, step)}."
    return said


def _owed(league: League, giver: str, step: PickSent) -> str:
    return and_([name_of(league, giver, cash) for cash in step.cash])


def _mine(pick: Pick, team: str) -> OnceOwned | None:
    """The team's place in once_owned, or None if we know it only ever had the pick on terms."""
    if pick.once_owned is None:
        return OnceOwned(team, None)
    return next((one for one in pick.once_owned if one.team == team), None)


def _put_terms_on(team: str, on_terms: Sequence[Pick]) -> bool:
    """Do we know that it once owned all of these outright and put the terms on them itself?"""
    return all((one := _mine(pick, team)) and one.still_at for pick in on_terms)


def _overlap(one: tuple[int, int], other: tuple[int, int]) -> tuple[int, int] | None:
    low, high = max(one[0], other[0]), min(one[1], other[1])
    return (low, high) if low <= high else None


def _once_owned_after(
    pick: Pick, could: Sequence[str], moved: list[tuple[str, str, PickSent]]
) -> tuple[OnceOwned, ...] | None:
    """once_owned for a pick that is open after this trade. Only protection on the pick itself surely counts as terms: a
    swap, or a pick that only goes if another one stays, leaves it open whether that team can add protection later."""
    key = (pick.team, pick.year, pick.round)
    involved = [(giver, taker, asset) for giver, taker, asset in moved if key in asset.every_key()]
    before = (OnceOwned(pick.owner, PLACES[pick.round]),) if pick.owner else pick.once_owned
    if before is None:
        return None
    after = []
    for one in before:
        if one.team == pick.team:
            continue
        if one.team not in could:  # it put the terms on, so if it ever gets some back we can't say it never did
            after.append(OnceOwned(one.team, None))
            continue
        for giver, taker, asset in involved:
            if one.team not in (giver, taker):
                continue
            protects = giver == one.team and key in asset.keys() and not asset.swap and len(asset.of) == 1
            kept = _overlap(one.still_at, asset.protected) if protects and one.still_at and asset.protected else None
            one = OnceOwned(one.team, kept)
        after.append(one)
    return tuple(after)


def _settle(league: League, groups: list[_Group], moved: list[tuple[str, str, PickSent]]) -> League:
    """The league with every pick on one team again, or with the teams that could get it."""
    changed, dropped, new = {}, set(), []
    for group in (g for g in groups if g.touched):
        keys = list(group.ways[0].before)
        dropped.update(keys)
        still_open = []
        for key in keys:
            owners = sorted({way.after[key] for way in group.ways})
            pick = find_pick(league, key)
            if len(owners) == 1:
                changed[key] = replace(
                    pick, owner=owners[0] or None, could_go_to=(), terms="", unclear="", once_owned=None
                )
            else:
                still_open.append(key)
                terms = _new_terms(league, pick, moved)
                once = _once_owned_after(pick, owners, moved)
                changed[key] = replace(pick, owner=None, could_go_to=tuple(owners), terms=terms, once_owned=once)
        unlinked = any(way.doubt == NOT_LINKED for way in group.ways)
        # A first that is settled now can still decide who gets an open one
        firsts = [key for key in keys if key[2] == 1]
        gone = [way.before for way in group.ways if way.doubt == GONE_FIRST]  # nobody knows what is owed then
        if any(key in still_open for key in firsts) and not unlinked:
            ends: dict[tuple[tuple[str, ...], bool], dict[Box, None]] = {}
            for way in group.ways:
                end = tuple(way.after[key] for key in firsts), way.doubt is not None or way.before in gone
                ends.setdefault(end, {}).update(dict.fromkeys(box.only(firsts) for box in way.boxes))
            new.append(LinkedFirsts(tuple(key[:2] for key in firsts), tuple(ends), tuple(map(tuple, ends.values()))))
    kept = [g for g in league.linked_firsts if (*g.picks[0], 1) not in dropped]
    picks = tuple(changed.get((p.team, p.year, p.round), p) for p in league.picks)
    return replace(league, picks=picks, linked_firsts=(*kept, *new))


# The rules


def _result(
    rule: str,
    what: str | None = None,
    result: str = "pass",
    unclear: Sequence[Doubt] = (),
    rests_on: Sequence[Doubt] = (),
) -> dict:
    """The result can also be "likely broken". rests_on is then why it isn't certain."""
    return {
        "rule": rule,
        "about": "draft pick",
        "result": "unclear" if unclear else result,
        "what": what,
        "unclear": list(unclear),
        "rests_on": list(rests_on),
    }


def _stepien(league: League, groups: list[_Group], team: str, amounts: dict) -> dict:
    """Rule P1. It asks about the result of this trade, so a gap that was already there isn't held against it."""
    broken, doubts = [], []
    next_draft = draft_year(league.season)
    for year in range(next_draft, max((p.year for p in league.picks), default=0)):
        sure, caused, caused_for_sure, whys = True, False, False, []
        for group in groups:
            keys = [key for key in group.ways[0].before if key[2] == 1 and key[1] in (year, year + 1)]
            if not keys:
                continue
            without = [way for way in group.ways if all(way.after[key] != team for key in keys)]
            if not without:
                break
            clear = [way for way in without if not way.doubt]
            lost = [way for way in without if any(way.before[key] == team for key in keys)]
            settled = bool(clear) or len(without) == len(group.ways)  # whatever happens, or in a way we're sure of
            sure = sure and settled
            caused = caused or bool(lost)
            caused_for_sure = caused_for_sure or any(not way.doubt for way in lost)
            whys += [way.doubt for way in ([] if settled else without) + lost if way.doubt]
        else:
            if sure and caused_for_sure and year == next_draft and draft_may_be_over(league.day, amounts):
                doubts.append(_draft_day(year, "P1"))
            elif sure and caused_for_sure:
                broken.append([year, year + 1])
            elif caused:
                what = f"whether it could be left with no first in {year} and {year + 1}, because we don't know "
                doubts += [Doubt("P1", what + doubt.what, missing=True) for doubt in whys]
    if broken:
        years = and_([f"{one} and {two}" for one, two in broken], "or in")
        what = f"it could be left with no first-round pick in {years}, two drafts in a row"
        return _result("P1", what, "broken") | {"years": broken}
    return _result("P1", unclear=tuple(dict.fromkeys(doubts))) | {"years": []}


def _draft_day(year: int, rule: str) -> Doubt:
    return Doubt(rule, f"whether the {year} draft is over by then. Its day isn't set yet", missing=True)


def _owns(league: League, team: str, asset: PickSent, later: bool) -> dict:
    """Rule P5: does the team have what it promises? later is for a pick that only goes if one before it stays."""
    name = _bare_name(league, team, asset)
    found = [find_pick(league, key) for key in asset.keys()]
    if None in found:
        return _result("P5", unclear=[Doubt("P5", f"who owns the {asset.year} picks", missing=True)])
    ours = [pick for pick in found if team in (pick.owner, *pick.could_go_to)]
    if not ours:
        (pick,) = found
        to = and_([league.teams[t].name for t in ([pick.owner] if pick.owner else pick.could_go_to)] or [""], "or")
        gone = "the league took it away" if pick.taken_away else f"it goes to the {to}"
        return _result("P5", f"it doesn't have the {name}: {gone}", "broken")
    doubts = [Doubt("P5", f"who owns the {name}. {p.unclear.rstrip('.')}", missing=True) for p in ours if p.unclear]
    on_terms = [pick for pick in ours if not pick.owner and pick.team != team]
    if doubts or not on_terms:
        return _result("P5", unclear=doubts)
    if asset.protected and (found := _cannot_protect(league, team, asset, ours, on_terms)):
        return found
    if later:
        what = f"whether the {name} can come after a protected pick. It's another team's pick that this one only gets "
        what += "on terms, and no source says if that counts as adding protection"
        return _result("P5", unclear=[Doubt("P5", what, missing=True)])
    return _result("P5")


def _cannot_protect(
    league: League, team: str, asset: PickSent, ours: Sequence[Pick], on_terms: Sequence[Pick]
) -> dict | None:
    """Rule P5 for protection on another team's pick that this one only gets on terms. None if it can add it."""
    name, mine = _bare_name(league, team, asset), [_mine(pick, team) for pick in on_terms]
    if None in mine:
        what = f"it can't add protection to the {name}, which came from another team and which it only gets on terms"
        basis = "Two cap guides say a team can if it once owned that pick outright and protected it itself, and "
        basis += (
            "our list says it didn't. No official text says it, and no source says outright that other teams can't. "
        )
        basis += "If the pick had this protection already, leave it out: passing on what it has is fine"
        return _result("P5", what, "likely broken", rests_on=[Doubt("P5", basis)])
    if not _put_terms_on(team, on_terms):
        what = f"whether it can add protection to the {name}, which came from another team. It can if it once owned "
        what += "that pick outright and protected it itself, and "
        known = all(pick.once_owned is not None for pick in on_terms)
        what += "no source covers what happened to this one since" if known else "our data doesn't say if it did"
        return _result("P5", unclear=[Doubt("P5", what, missing=True)])
    low, high = asset.protected
    if len(on_terms) == len(ours) and all(low <= one.still_at[0] and one.still_at[1] <= high for one in mine):
        left = and_([f"{first}-{last}" for first, last in dict.fromkeys(one.still_at for one in mine)], "or")
        what = f"whether it can send a pick that can never arrive: it only still has the {name} at {left}, and the "
        what += "protection keeps all of that. An earlier trade already sent the rest. No source covers it"
        return _result("P5", unclear=[Doubt("P5", what, missing=True)])
    fact = _added_protection(league, team, asset, on_terms)
    return None if fact.key in league.trusted else _result("P5", unclear=[Doubt("P5", fact.what, missing=True)])


def _added_protection(league: League, team: str, asset: PickSent, on_terms: Sequence[Pick]) -> Fact:
    """That the team can add protection, which no official text says."""
    key = ("once owned", team, *(f"{pick.team}-{pick.year}-{pick.round}" for pick in on_terms))
    what = "that a team can add protection to another team's pick if it once owned that pick outright and "
    what += f"protected it itself, as the {league.teams[team].name} did with the {_bare_name(league, team, asset)}"
    return Fact(key, "P5", what, None, TWO_GUIDES, (CBAGUIDE, CBA_101))


def facts(league: League, deal: Deal) -> list[Fact]:
    """What isn't confirmed about the picks in a trade."""
    found = []
    for parcel in deal.parcels:
        for step in (s for asset in parcel.assets if isinstance(asset, PickSent) for s in asset.steps() if s.protected):
            picks = [pick for key in step.keys() if (pick := find_pick(league, key))]
            giver = parcel.giver
            on_terms = [p for p in picks if giver in p.could_go_to and p.team != giver]
            if on_terms and _put_terms_on(giver, on_terms):
                found.append(_added_protection(league, giver, step, on_terms))
    return found


def _can_swap(league: League, taker: str, asset: PickSent) -> dict:
    """Rule P5 for what the other team would swap."""
    name, which = league.teams[taker].name, f"{asset.year} {ROUNDS[asset.round]}"
    if asset.theirs == ():
        return _result("P5", f"the {name} have no {which} to swap for it", "broken")
    found = [find_pick(league, key) for key in asset.keys(theirs=True)]
    if asset.theirs is None or None in found:
        return _result("P5", unclear=[Doubt("P5", f"which {which} the {name} would swap", missing=True)])
    why = [p.unclear.rstrip(".") for p in found if p.unclear]
    whose = f"{_owner(league, taker)} {which}"
    return _result("P5", unclear=[Doubt("P5", f"who owns the {whose}. {w}", missing=True) for w in why])


def _frozen(league: League, team: str, taker: str, asset: PickSent, later: bool) -> dict:
    """Rule P3. The CBA bars trading it "either conditionally or unconditionally", so protection and swaps count too."""
    held = [(team, key) for key in asset.keys()] + [(taker, key) for key in asset.keys(theirs=True)]
    doubts = []
    for who, key in held:
        pick = find_pick(league, key)
        if not pick or not pick.frozen or who not in (pick.owner, *pick.could_go_to):
            continue
        name = _whose(league, pick)
        if who != pick.team:
            doubts.append(Doubt("P3", f"whether the freeze on the {name} still counts on another team", missing=True))
        else:
            how = ". By the CBA's wording and a cap site, a swap counts as trading it" if asset.swap else ""
            how = ". We read the CBA's wording as covering a pick that only goes if another one stays" if later else how
            return _result("P3", f"the {name} is frozen, so it can't be traded{how}", "broken")
    return _result("P3", unclear=doubts)


def _how_far(league: League, asset: PickSent, amounts: dict) -> dict:
    """Rule P2."""
    next_draft = draft_year(league.season)
    last = next_draft + DRAFTS_AHEAD - 1
    if asset.year == last + 1 and draft_may_be_over(league.day, amounts):
        return _result("P2", unclear=[_draft_day(next_draft, "P2")])
    if asset.year > last:
        what = f"a {asset.year} pick is too far away. The last draft a team can trade now is {last}"
        return _result("P2", what, "broken")
    return _result("P2")


def _protection(asset: PickSent, amounts: dict, later: bool) -> dict:
    """Rule P4. Each pick a protected one can turn into is judged by its own year. later is for one of those."""
    low, high = asset.protected
    ban = amounts["no_new_protection"]
    first, last = min(ban["top"]), max(ban["top"])
    if low > last or high < first or (low == 1 and high > last):
        return _result("P4")
    named = f"{low}-{high}" if low > 1 else f"top-{high}"
    what = f"whether {named} protection is allowed"
    if asset.year not in ban["drafts"]:
        what += (
            f" on a {asset.year} first{' swap' * asset.swap}. The league banned top-{first} to top-{last} protection "
        )
        what += f"on newly traded picks, but hasn't clearly said if that lasts past the {max(ban['drafts'])} draft"
        return _result("P4", unclear=[Doubt("P4", what, missing=True)])
    if high > last or low > 1 or asset.swap:
        what += f"{' on a swap' * asset.swap}. The league only names top-{first} to top-{last}"
        what += " on newly traded picks" * asset.swap
        return _result("P4", unclear=[Doubt("P4", what, missing=True)])
    what = f"top-{high} protection isn't allowed on a newly traded first"
    if later:
        basis = f"The league bans top-{first} to top-{last} protection on newly traded picks and doesn't mention picks "
        basis += "that another one turns into. This is our reading"
        return _result("P4", what, "likely broken", rests_on=[Doubt("P4", basis)])
    return _result("P4", what, "broken")


def _has_first(asset: PickSent) -> bool:
    return any(step.round == 1 for step in asset.steps())


def _firsts(asset: PickSent, count: Callable[[Iterable[int]], int]) -> int:
    """How many firsts, or swaps of one, go here: the most or the least of every way it can turn out."""
    return count(sum(isinstance(one, PickSent) and one.round == 1 for one in way) for way in asset.outcomes())


def _gets_as_many_firsts(league: League, gives: Sequence[Parcel], takes: Sequence[Parcel]) -> bool:
    """Does it get a first that is sure to come, or the right to swap one, for each first it gives up? In the one trade
    like that we know of, the cash came from the team that gave the swap. So every team that pays has to give one."""
    out = [asset for p in gives for asset in p.assets if isinstance(asset, PickSent)]
    back = [
        (p.giver, _firsts(asset, min))
        for p in takes
        for asset in p.assets
        if isinstance(asset, PickSent) and sure_to_go(league, p.giver, replace(asset, swap=False))
    ]
    paid_by, gave_one = {p.giver for p in takes if p.cash()}, {giver for giver, firsts in back if firsts}
    return paid_by <= gave_one and sum(_firsts(asset, max) for asset in out) <= sum(firsts for _, firsts in back)


def _sold(league: League, gives: Sequence[Parcel], takes: Sequence[Parcel]) -> dict | None:
    """Rule P6. None if no first is given for money."""
    firsts = [(p.taker, a) for p in gives for a in p.assets if isinstance(a, PickSent) and _has_first(a)]
    paid_by = {p.giver for p in takes if p.cash() or p.promised()}
    if not firsts or not paid_by:
        return None
    if players_from := {p.giver for p in takes if p.players}:
        if all(taker in players_from for taker, _ in firsts):
            return _result("P6")
        what = (
            "whether a first can go to a team that gives no player for it, when the team sending it gets cash and its "
        )
        what += "player comes from another team"
        return _result("P6", unclear=[Doubt("P6", what, missing=True)])
    if _gets_as_many_firsts(league, gives, takes) and not any(p.promised() for p in takes):
        if our_call := settled(league, FIRST_BACK):
            what = "it gives up a first for another first, or the right to swap one, and cash"
            return _result("P6") if our_call == LEGAL else _result("P6", what, "broken")
        what = "whether a first can go for another first, or the right to swap one, and cash, with no player"
        return _result("P6", unclear=[Doubt("P6", what, missing=True, question=FIRST_BACK)])
    if any(not isinstance(asset, Cash) for p in takes for asset in p.assets):
        what = (
            "whether a first can go for cash and other picks, with no player. One report says it can't, and no trade "
        )
        what += "we found settles it"
        return _result("P6", unclear=[Doubt("P6", what, missing=True)])
    if all(asset.swap for _, asset in firsts):
        return _result("P6", unclear=[Doubt("P6", "whether the right to swap a first can be sold for cash", True)])
    return _result("P6", "it gives up a first and only gets cash for it", "broken")


def might_go(league: League, team: str, asset: PickSent) -> bool:
    """Is this a pick we know the team has, or gets on terms? Not one whose owner is unclear, or that isn't its own."""
    found = [pick for step in asset.steps() for key in step.keys() if (pick := find_pick(league, key))]
    return any(team in (pick.owner, *pick.could_go_to) and not pick.unclear for pick in found)


def sure_to_go(league: League, team: str, asset: PickSent) -> bool:
    """Does this pick, or one it turns into, change hands whatever happens? A swap might not."""
    if asset.swap or asset.protected and not any(sure_to_go(league, team, pick) for pick in asset.otherwise):
        return False
    if any(pick.owner == team for key in asset.keys() if (pick := find_pick(league, key))):
        return True
    of = {(origin, asset.year) for origin in asset.of}
    return asset.round == 1 and any(
        all(
            any(pick in of and owner == team for pick, owner in zip(group.picks, owners, strict=True))
            for owners, _ in group.ways
        )
        for group in league.linked_firsts
    )


def surely_has(league: League, team: str, asset: PickSent) -> bool:
    """Does the team have this pick and every one it can turn into, whatever older terms do?"""
    return all(sure_to_go(league, team, replace(step, protected=None)) for step in asset.steps())


def _may_be_gone(groups: list[_Group], asset: PickSent, giver: str) -> bool:
    """Could older terms send a pick with a fallback to someone else? One the team never has is rule P5's business."""
    for step in (s for s in asset.steps() if s.otherwise):
        ways = [way for g in groups for way in g.ways if any(key in way.before for key in step.keys())]
        has = [giver in [way.before.get(key) for key in step.keys()] for way in ways]
        if any(has) and not all(has):
            return True
    return False


def _step_checks(
    league: League, giver: str, taker: str, asset: PickSent, later: bool, never: dict | None, amounts: dict
) -> list[dict]:
    """Rules P2 to P5 for one pick. later is for one that only goes if a pick before it stays, and never is the check
    for one that may never arrive."""
    found = [_how_far(league, asset, amounts)]
    if found[0]["result"] == "pass":
        owns = _owns(league, giver, asset, later)
        found.append(never if never and owns["result"] == "pass" else owns)
        found += [_can_swap(league, taker, asset)] if asset.swap else []
    if asset.round == 1:
        found.append(_frozen(league, giver, taker, asset, later))
        found += [_protection(asset, amounts, later)] if asset.protected else []
    if asset.year == draft_year(league.season) and draft_may_be_over(league.day, amounts):
        found.append(_result("P5", unclear=[_draft_day(asset.year, "P5")]))
    return found


def check(league: League, deal: Deal, amounts: dict) -> tuple[dict[str, list[dict]], League]:
    """The pick checks for each team, and the league with the picks moved."""
    moved = [(p.giver, p.taker, a) for p in deal.parcels for a in p.assets if isinstance(a, PickSent)]
    groups = _groups(league)
    never = [_never_arrives(league, groups, giver, taker, asset) for giver, taker, asset in moved]
    for giver, taker, asset in moved:
        _move(groups, asset, giver, taker)
    checks: dict[str, list[dict]] = {team: [] for team in deal.teams}
    for (giver, taker, asset), stuck in zip(moved, never, strict=True):
        for step in asset.steps():
            checks[giver] += _step_checks(league, giver, taker, step, step is not asset, stuck.get(step), amounts)
        if _may_be_gone(groups, asset, giver):
            checks[giver].append(_result("P5", unclear=[GONE_FIRST]))
    for team in deal.teams:
        if any(giver == team and _has_first(asset) for giver, _, asset in moved):
            checks[team].append(_stepien(league, groups, team, amounts))
        if sold := _sold(league, deal.out_of(team), deal.into(team)):
            checks[team].append(sold)
    return checks, _settle(league, groups, moved)
