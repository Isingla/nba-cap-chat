"""What every new deal has in common: what the sources say it pays, what the team used, and the lock that comes with it.

Signings, waiver claims and extensions build on this.
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from fractions import Fraction

from . import dates
from .assets import DISABLED, INJURED_PLAYER, RIGHTS, CapException, TradedAway, from_a_cell
from .data import NEW_DEAL, HardCap, League, Player, Salary, layout
from .day import AskOwner, Done, Line, Now, RightsTrade, rows
from .departures import as_cells, leaving, to_ask
from .facts import FIRST, figures, season_of
from .judge import BALLDONTLIE, OURS, ROUNDING, Claim, Judged, Limits, Settled, judge, settle
from .pages import SALARY, TOTAL
from .required_offers import FILE as OFFERS
from .required_offers import once_waived
from .trade_back import after_waiver, traded_away

TOOLS = {  # the rule behind each way to pay a player, and what the data calls it
    "S4": "full mid-level",
    "S5": "taxpayer mid-level",
    "S6": "room mid-level",
    "S7": "bi-annual",
    "L15": "disabled player",
    "S1": "cap room",
    "S8": "minimum",
    "T3": "trade",
}
RAISE = Fraction(8, 100)  # rule S10: the most a season can go up or down, as a share of the first one
HAS_IT = ("trade_facts.csv", "free_agents.csv")  # the files that say who traded a player away
PAID_BY = {name: rule for rule, name in TOOLS.items()}


class Deal:
    """One new deal from the log. verb and past are what the team did, for a reason or a report."""

    verb, past = "sign", "signed"

    def __init__(self, line: Line, now: Now, name: str = "") -> None:
        self.line, self.now = line, now
        self.season, self.day = now.league.season, date.fromisoformat(line.day)
        if season_of(self.day) != self.season:
            raise AskOwner("It's from another season than our data")
        self.league = replace(now.league, day=self.day)
        self.amounts = figures(self.season)
        if not self.amounts:
            raise AskOwner(f"We don't have the pay scale for {self.season}")
        known = now.league.players.get(line.player)
        self.name, self.new = known.name if known else name, known is None
        if self.new:
            self.league = replace(self.league, players=self.league.players | {line.player: Player(line.player, name)})
        self.team = now.league.teams[line.team].name
        self.checked = {"sources": [now.seen.log_link], "checked": now.today}
        self.facts, self.pay, self.to_check = [], [], []

    def _finish(self, what: str, log: list[str]) -> Done:
        move = {"what": what, "log": log, "official": [self.now.seen.log_link], "facts": self.facts}
        about = {"what": what, "day": self.line.day, "team": self.line.team, "player": self.line.player}
        return Done(move, about | {"pay": self.pay}, self.to_check)

    def _fact(self, file: str, action: str, row: dict, rule: str, confirmed: bool = True) -> None:
        state = "confirmed" if confirmed else "being checked"
        self.facts.append({"file": file, action: row, "state": state, "rule": rule} | self.checked)

    def _two_way_season(self) -> None:
        if row := two_way_season(self.line.player, self.line.team, self.league):
            self._fact("two_way_seasons.csv", "add", row, "L19")

    def _claims(self, season: str) -> list[Claim]:
        about = (self.line.player, self.line.team, season, SALARY)
        return [one.claim for one in self.now.seen.said if (one.player, one.team, one.season, one.what) == about]

    def _who(self) -> tuple[str, str]:
        return self.line.player, self.line.team

    def _term(self, what: str, season: str) -> Settled | None:
        about = (*self._who(), season, what)
        terms = self.now.seen.terms
        return settle([(t.says, t.claim) for t in terms if (t.player, t.team, t.season, t.what) == about])

    def _printed_total(self, seasons: list[str]) -> Claim | None:
        """The best source for what all these seasons pay together."""
        about = (*self._who(), seasons[0], len(seasons), TOTAL)
        said = self.now.seen.said
        claims = [one.claim for one in said if (one.player, one.team, one.season, one.seasons, one.what) == about]
        found = judge(claims, Limits())
        return next((claim for claim in claims if claim.amount == found.amount), claims[0] if claims else None)

    def _split(self, seasons: list[str], judged: list[Judged], share: Fraction = Fraction(1)) -> list[Judged]:
        """What each season pays, with the total to check it or to fill it in. share is the part of the first season
        that the deal pays for. If only the total is printed, or the total and the first season, the split is ours."""
        total = self._printed_total(seasons)
        if not total:
            return judged
        about = f"The {total.named} says ${total.amount:,} over {len(seasons)} seasons"
        amounts = [one.amount for one in judged]
        if None not in amounts:
            if abs(sum(amounts) - total.amount) <= total.rounded_to / 2 + len(
                seasons
            ):  # each can round to its own dollar
                return judged
            note = f"{about}, but the seasons add up to ${sum(amounts):,}"
            return [replace(one, confirmed=False, by_rule=False, notes=(*one.notes, note)) for one in judged]
        if any(amount is not None for amount in amounts[1:]):
            return judged
        ours = _with_raises(total.amount, len(seasons), share, amounts[0])
        if not ours:
            note = f"{about}, and that doesn't fit the first season"
            return [replace(one, notes=(*one.notes, note)) for one in judged]
        note = f"{about}, and nobody printed each season"
        split = [Judged(amount, False, OURS, (total.link,), notes=(note,)) for amount in ours]
        return split if amounts[0] is None else [judged[0], *split[1:]]

    def _fair_raises(self, seasons: list[str], judged: list[Judged], share: Fraction = Fraction(1)) -> list[Judged]:
        """Rule S10: no season can be more than 8% of the first one away from the season before it."""
        amounts = [one.amount for one in judged]
        if amounts[0] is None:
            return judged
        first = amounts[0] / share
        steps = zip([first, *amounts[1:]], amounts[1:], strict=False)
        slack = 2 * ROUNDING / share
        if all(None in (a, b) or abs(b - a) <= RAISE * first + slack for a, b in steps):
            return judged
        note = "A season is more than 8% of the first one away from the season before it"
        self.to_check.append(f"What {self.name} is paid from {seasons[0]} to {seasons[-1]}. {note} (rule S10)")
        return [replace(one, confirmed=False, by_rule=False, notes=(*one.notes, note)) for one in judged]

    def _pay_cells(self, season: str, judged: Judged) -> dict:
        """A guarantee that one source gives isn't written down, because a waiver would count on it."""
        option, guaranteed = self._term("option", season), self._term("guaranteed", season)
        return {
            "cap_hit": "" if judged.amount is None else judged.amount,
            "option": "" if not option or option.says == "none" else option.says,
            "guaranteed": guaranteed.says if guaranteed and guaranteed.confirmed else "not reported",
            "checking": "" if judged.confirmed else judged.source,
            "just_changed": NEW_DEAL if judged.source and not judged.confirmed else "",
        }

    def _pay_fact(self, season: str, judged: Judged, rule: str) -> dict:
        """What the pay rests on, and the option and the guarantee with it."""
        fact, notes = judged_fact(judged, rule, self.checked), []
        for what in ("option", "guaranteed"):
            term = self._term(what, season)
            if term and term.confirmed:
                fact["sources"] = list(dict.fromkeys([*fact["sources"], *term.links]))
            elif term:
                notes += [f"{term.source} says {term.says} ({what})", *term.notes]
            if term and term.disputed:
                self.to_check.append(
                    f"The {what} in {self.name}'s {season}. {'. '.join(notes[-1 - len(term.notes) :])}"
                )
        if notes:
            fact["note"] = ". ".join(filter(None, [fact.get("note"), *notes]))
        return fact

    def _sure(self, named: Settled | None, only: bool) -> bool:
        """Is it settled what the team used? Two sources say so, or one does and nothing else could have paid for it."""
        if not named:
            return False
        return named.confirmed or (only and named.source != BALLDONTLIE and not named.disputed)

    def _not_allowed(self) -> None:
        self.to_check.append(f"The {self.team} {self.past} {self.name}, and our rules say they couldn't have")

    def _why(self) -> str:
        return f"What the {self.team} used to {self.verb} {self.name} on {self.line.day} is still being checked"

    def _use(self, rule: str, after: League, sure: bool, links: list[str]) -> None:
        """Write down how the league after the signing differs in its exceptions and locks."""
        unclear = {} if sure else {"unclear": self._why()}
        about = {"state": "confirmed" if sure else "being checked", "rule": rule}
        about |= self.checked | {"sources": links or self.checked["sources"]}
        before, ours = self.league.exceptions, self.now.rows("exceptions.csv")
        changed = dict(enumerate(after.exceptions))
        for i, new in enumerate(after.exceptions[len(before) :], len(before)):
            for j, old in enumerate(before):  # a team has one row for its mid-level, whichever one it is
                same = (old.team, old.season) == (new.team, new.season)
                if same and new.kind.endswith("mid-level") and old.kind.endswith("mid-level"):
                    changed[j] = changed.pop(i)
        for i, new in changed.items():
            if i < len(before) and new == before[i]:
                continue
            cells = _exception_cells(new) | ({"unclear": new.unclear} if new.kind == DISABLED else {}) | unclear
            if i >= len(before):
                cells = {
                    "team": new.team,
                    "season": new.season,
                    "locks_under": "",
                    "unclear": "",
                    INJURED_PLAYER: "",
                } | cells
                self.facts.append({"file": "exceptions.csv", "add": cells} | about)
            else:
                old = {column: ours[i][column] for column in cells if str(cells[column]) != ours[i][column]}
                find = _finds(ours[i])
                change = {"change": find, "from": old, "to": {column: cells[column] for column in old}}
                self.facts.append({"file": "exceptions.csv"} | change | about)
            self._on_january_10(before[i] if i < len(before) else None, new, about)
        if gone := [h.player for h in self.league.holds if h not in after.holds and h.player != self.line.player]:
            names = " and ".join(self.league.players[player].name for player in gone if player)
            self.to_check.append(f"The {self.team} had to give up its rights to {names} to {self.verb} {self.name}")
        new = [lock for lock in after.hard_caps if lock not in self.league.hard_caps and lock.line]
        always = [lock for lock in new if lock.rule == "S13"]  # it comes with him, however he was paid for
        if sure or always:
            self._lock(new if sure else always, about if sure else self.checked, rule)
        elif new:
            self._maybe_locked(about)
            line = new[0].line.replace("_", " ")
            what = f"used the {tool_name(rule)} to {self.verb} {self.name}, and are then locked under the {line}"
            self.to_check.append(f"The {self.team} probably {what}. It isn't in our data until someone checks")

    def _maybe_locked(self, about: dict) -> None:
        """hard_caps.csv can't say that a lock isn't sure. So the team only stops showing as having none."""
        if any(fact["file"] == "hard_caps.csv" for fact in self.facts):
            return
        for row in self.now.rows("hard_caps.csv", team=self.line.team, season=self.season, hard_cap="none"):
            find = {column: value for column, value in row.items() if column != "source"}
            fact = {"file": "hard_caps.csv", "remove": find} | about
            self.facts.append(fact | {"state": "being checked", "rule": "M4"})

    def _lock(self, new: list[HardCap], about: dict, rule: str = "") -> None:
        """Rule M4: the line this signing holds the team under, in place of the row that says it has none."""
        if not new:
            return
        for row in self.now.rows("hard_caps.csv", team=self.line.team, season=self.season, hard_cap="none"):
            find = {column: value for column, value in row.items() if column != "source"}
            self.facts.append({"file": "hard_caps.csv", "remove": find} | {"state": "confirmed", "rule": "M4"} | about)
        for lock in new:
            if lock.rule != "S13":
                cause = f"Used the {tool_name(rule)} to {self.verb} {self.name}"
            else:
                cause = f"Signed {self.name} after he was waived this season from a deal above the full mid-level"
            row = {"team": lock.team, "season": lock.season, "hard_cap": lock.line.replace("_", " ")}
            row |= {"rule_id": lock.rule, "cause": cause, "date": self.line.day}
            self.facts.append(
                {"file": "hard_caps.csv", "add": row}
                | about
                | {"state": about.get("state", "confirmed"), "rule": lock.rule}
            )

    def _on_january_10(self, old: CapException | None, new: CapException, about: dict) -> None:
        """Rule S12 needs what was left that day, once some of it is used later."""
        find = {"team": new.team, "season": new.season, "exception": (old or new).kind}
        if old and old.on_january_10 is not None and old.on_january_10 != new.on_january_10:
            self.facts.append({"file": "january_10.csv", "remove": find} | about)
        if new.on_january_10 is not None and (not old or old.on_january_10 != new.on_january_10):
            row = find | {"exception": new.kind, "amount": new.on_january_10}
            self.facts.append({"file": "january_10.csv", "add": row} | about)

    def _unknown(self, rules: set[str | None], trade_from: int = 0) -> None:
        """Every exception that could have paid for it shows as being checked, and none gets smaller.

        trade_from is the least a trade exception has to hold.
        """
        kinds = {TOOLS[rule] for rule in rules if rule in TOOLS}
        kinds |= {"full mid-level", "taxpayer mid-level"} if kinds & {"full mid-level", "taxpayer mid-level"} else set()
        marked = []
        for row in self.now.rows("exceptions.csv", team=self.line.team, season=self.season, status="available"):
            fits = row["exception"] != "trade" or int(row["amount"] or 0) >= trade_from
            if row["exception"] in kinds and fits:
                find = _finds(row)
                old = row["unclear"]
                change = {"change": find, "from": {"unclear": old}}
                change |= {"to": {"unclear": f"{old}. {self._why()}" if old else self._why()}}
                self.facts.append({"file": "exceptions.csv"} | change | {"state": "being checked"} | self.checked)
                marked.append(row["exception"])
        marked = list(dict.fromkeys("trade exception" if kind == "trade" else kind for kind in marked))
        locked = any((h.team, h.season, h.line) == (self.line.team, self.season, FIRST) for h in self.league.hard_caps)
        if not locked and (not rules or rules - {"S8", "S1"}):
            could = f"It could be the {' or the '.join(marked)}" if marked else "None that we know of fits"
            what = f"What the {self.team} used to {self.verb} {self.name}"
            self.to_check.append(f"{what}. {could}, so the team could be locked under an apron")
            self._maybe_locked(self.checked)


def tool_name(rule: str) -> str:
    return "trade exception" if rule == "T3" else TOOLS[rule]


def _exception_cells(e: CapException) -> dict:
    return {
        "exception": e.kind,
        "status": e.status,
        "amount": "" if e.amount is None else e.amount,
        "expires": e.expires.isoformat() if e.expires else "",
        "detail": e.detail,
    }


def _finds(row: dict[str, str]) -> dict[str, str]:
    """What names a row of exceptions.csv. A person can fill in the injured player later, so he isn't part of it."""
    return {column: value for column, value in row.items() if column not in ("source", INJURED_PLAYER)}


def end_holds(player: str, now: Now, checked: dict) -> list[dict]:
    """Rule M5: once he signs, no team holds him any more. One with no other hold is then known to have none."""
    season, facts = now.league.season, []
    about = {"state": "confirmed", "rule": "M5"} | checked
    for row in now.rows("holds.csv", season=season, player_id=player):
        find = {"team": row["team"], "season": season, "player_id": player}
        facts.append({"file": "holds.csv", "remove": find} | about)
        if len(now.rows("holds.csv", season=season, team=row["team"])) == 1:
            blank = dict.fromkeys(("pay", "years", "offer", "declined_rookie_option", "rights"), "")
            none = find | {"player_id": "", "hold": "none"} | blank
            facts.append({"file": "holds.csv", "add": none} | about)
    return facts


def departure(now: Now, league: League, contract: Sequence[Salary], how: str) -> tuple[dict, bool, list[str]]:
    """A player's row in departures.csv when his team lets him go, if it's confirmed, and what a person has to look up
    (rule L14). league is as of that day."""
    gone = leaving(*now.in_writing(league, contract), how)
    ask = to_ask(league, gone)
    return as_cells(gone), not gone.going_by, [ask] if ask else []


def required_offer(now: Now, league: League, contract: Sequence[Salary], checked: dict) -> tuple[list[dict], list[str]]:
    """The fact that a waived newcomer never signed a second-round pick's required offer, if his deal shows it, and else
    what a person has to look up (rule L14)."""
    player = contract[0].player
    converted = any(line.kind == "conversion" and line.player == player for line in now.seen.lines)
    row, sure, ask = once_waived(league, contract, now.years(player), converted)
    fact = {"file": OFFERS, "add": row, "state": "confirmed" if sure else "being checked", "rule": "L14"}
    return [fact | checked] if row else [], [ask] if ask else []


def two_way_season(player: str, team: str, league: League) -> dict | None:
    """The row that says he was on a two-way deal with this team this season (rule L19), unless it's there already."""
    if any((one.player, one.team, one.season) == (player, team, league.season) for one in league.two_way_seasons):
        return None
    return {"player_id": player, "team": team, "season": league.season, "going_by": ""}


def off_waivers(player: str, now: Now) -> list[dict]:
    """The rows of on_waivers.csv that go once he has a team again."""
    return [
        {"player_id": player, "team": row["team"], "season": row["season"]}
        for row in now.rows("on_waivers.csv", player_id=player)
    ]


def waived_after_trade(player: str, team: str, day: str, contract: Sequence[Salary], now: Now) -> dict | None:
    """Rule L13: what changes on his last trade once the team that got him waives him. The team that traded him away
    then has to wait to get him back. An option nobody has picked up leaves the last season of his deal unclear."""
    if not (trades := now.rows("last_trades.csv", player_id=player, traded_to=team, waived="")):
        return None
    ends = dates.deal_ends(contract) or ""
    return {
        "change": {"player_id": player, "team": trades[0]["team"], "traded_to": team},
        "from": {"waived": ""} | ({"deal_ends": ""} if ends else {}),
        "to": {"waived": day} | ({"deal_ends": ends} if ends else {}),
    }


def traded_away_by(now: Now, line: Line, let_go: str = "") -> tuple[TradedAway, ...] | None:
    """Rule L13: the teams that traded him away since the last Finals game, from what we started with, the log's own
    words and what the log leaves out. let_go is the day he was waived, if only our own list has that. If we started
    without knowing, the log can't tell us either, so it's what a person filled in since then, or None."""
    if "" in _at_the_start(now, line.player):
        cells = [row["traded_away_by"] for name in HAS_IT for row in now.rows(name, player_id=line.player)]
        filled_in = next(filter(None, cells), "")
        return from_a_cell(filled_in) if filled_in else None
    return _trades_and_waivers(now, line, let_go)[0]


def traded_away_once_waived(now: Now, line: Line, by: str, files: dict[str, str]) -> tuple[TradedAway, ...] | None:
    """The same once the team called by has waived him. files are from before that. His row in them says
    what it was until then, and last_trades.csv who sent him to that team: a trade the log missed is only there."""
    cell = next((row["traded_away_by"] for row in rows(files, "trade_facts.csv", player_id=line.player)), "")
    if not cell:
        return traded_away_by(now, line)
    sent_there = {row["team"] for row in rows(files, "last_trades.csv", player_id=line.player, traded_to=by)}
    return after_waiver(from_a_cell(cell), sent_there | sent_to_waiver(now, line))


def _at_the_start(now: Now, player: str) -> list[str]:
    """What the data we started with says about it, in its one row about him. "" is not known. His row among the free
    agents doesn't count while a team holds his draft rights, because that list says it then. Nor does it in data from
    before that file had the column: it says nothing about him, and the log does."""
    found = [row["traded_away_by"] for row in rows(now.start, "trade_facts.csv", player_id=player)]
    if (
        found
        or not _free_at_the_start(now, player)
        or "traded_away_by" in layout(now.start).not_known.get("free_agents.csv", {})
    ):
        return found
    return [row["traded_away_by"] for row in rows(now.start, "free_agents.csv", player_id=player)]


def _free_at_the_start(now: Now, player: str) -> bool:
    """Was he a free agent in the data we started with, and nobody had his draft rights?"""
    held = player in now.league.draft_rights or rows(now.start, "draft_rights.csv", player_id=player)
    return not held and bool(rows(now.start, "free_agents.csv", player_id=player))


def sent_to_waiver(now: Now, line: Line) -> set[str]:
    """Rule L13: the teams that sent him, or his draft rights, to the team that waived him last."""
    return _trades_and_waivers(now, line)[1]


def _trades_and_waivers(now: Now, line: Line, let_go: str = "") -> tuple[tuple[TradedAway, ...], set[str]]:
    """What traded_away_by and sent_to_waiver say. They have to agree, so both come from here."""
    names = {team.full_name: team.id for team in now.league.teams.values()}
    since = figures(now.league.season)["last_finals_ended"]
    his = [one for one in now.seen.lines if one.player == line.player and since < one.day <= line.day]
    rights = [one for one in _rights_trades(now, line.player) if since < one.day <= line.day]
    away, sent_to = _not_in_log(now, line, his, names, rights)
    senders: set[str] = set()
    holder = ""  # who has him, for a waiver that only our list knows about
    for day in sorted({one.day for one in his} | ({let_go} if since < let_go <= line.day else set())):
        for team, to in _in_order([(_sent_by(one, names), one.team) for one in his if _is(one, "trade", day)]):
            holder = to
            if team:
                away, sent_to[team] = traded_away(away, team, date.fromisoformat(day)), to
        waived_by = [one.team for one in his if _is(one, "waive", day)] or [holder] * (day == let_go)
        for by in waived_by:
            senders = {team for team, to in sent_to.items() if to == by}
            away, sent_to = after_waiver(away, senders), {}
        holder = next((one.team for one in his if one.id != line.id and _is(one, "signing", day)), holder)
    return away, senders


def _rights_trades(now: Now, player: str) -> list[RightsTrade]:
    """The trades of his draft rights that a person wrote down: in the list for that, or in his row of draft_rights.csv.
    That row is gone once he signs, and then the teams are in his trade_facts.csv row. Both have the teams that sent
    his rights, in order, and each sent them to the next. The last one sent them to the team he first signed with."""
    written = [one for one in now.seen.rights_trades if one.player == player]
    if _free_at_the_start(now, player):  # whoever got his rights let him go, so it isn't the team he signed with
        return written
    if his := now.league.draft_rights.get(player):
        away, holder = his.traded_away_by, his.team
    else:
        away = dates.trade_facts_of(now.league, player).traded_away_by or ()
        away = tuple(one for one in away if one.but == RIGHTS and one.day)
        signed = [one for one in now.seen.lines if one.player == player and away and one.day >= str(away[-1].day)]
        first = min(signed, key=lambda one: one.day, default=None)
        holder = first.team if first and first.kind == "signing" else ""
    if not away or not holder:
        return written
    got = [*(one.team for one in away[1:]), holder]
    row = [RightsTrade(player, one.team, to, one.day.isoformat()) for one, to in zip(away, got, strict=True)]
    return written + [one for one in row if (one.team, one.day) not in {(old.team, old.day) for old in written}]


def _not_in_log(
    now: Now, line: Line, his: Sequence[Line], names: dict[str, str], rights: Sequence[RightsTrade]
) -> tuple[tuple[TradedAway, ...], dict[str, str]]:
    """The trades we started with that the log hasn't got, and who got him in each. The job reads the log from July 1,
    and the league leaves trades of draft rights out of it. rights are the ones a person wrote down. For a player we
    started with they are in his row already, so there they only say who got him."""
    logged = {(_sent_by(one, names), day) for one in his if one.kind == "trade" for day in (one.day, "")}
    cells = _at_the_start(now, line.player)
    sent = {one.team: one for one in rights}  # nobody's rights went through one team twice so far
    written = [TradedAway(one.team, date.fromisoformat(one.day), RIGHTS) for one in sent.values()]
    began = [one for cell in cells for one in from_a_cell(cell)] if cells else written
    away = tuple(one for one in began if (one.team, str(one.day or "")) not in logged)
    got = {row["team"]: row["traded_to"] for row in rows(now.start, "last_trades.csv", player_id=line.player)}
    # Whoever got his draft rights last is the first team the log has him with.
    first = min(his, key=lambda one: one.day, default=line)
    had = _sent_by(first, names) if first.kind == "trade" else first.team
    had = "" if _free_at_the_start(now, line.player) else had
    return away, {
        one.team: (sent[one.team].traded_to if one.team in sent else had)
        if one.but == RIGHTS
        else got.get(one.team, "")
        for one in away
    }


def _is(line: Line, kind: str, day: str) -> bool:
    return (line.kind, line.day) == (kind, day)


def _sent_by(line: Line, names: dict[str, str]) -> str:
    """The team that traded him. The log's own code for it comes first, because its words can call a team something
    else, such as "LA Clippers"."""
    found = re.search(r" from (?:the )?(.+?)\.?$", line.text)
    return line.giver or names.get(found[1] if found else "", "")


def _in_order(trades: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """One day's trades of one player, each as who sent him and who got him. The log can have the last one first."""
    left, found = list(trades), []
    while left:
        first = next((one for one in left if one[0] not in {to for _, to in left}), left[0])
        left.remove(first)
        found.append(first)
    return found


def _with_raises(total: int, seasons: int, share: Fraction, first: int | None) -> list[int]:
    """The total split with the biggest raises, or with the raises that fit what the first season pays. Empty if no
    raise that is allowed fits. The last season takes what rounding leaves."""
    steps = Fraction(seasons * (seasons - 1), 2)
    if first is None:
        full, raises = total / (share + seasons - 1 + RAISE * steps), RAISE
    elif not first or seasons == 1:
        return []
    else:
        full = first / share
        raises = ((total - first) / full - (seasons - 1)) / steps
        if abs(raises) > RAISE:
            return []
    amounts = [round(full * share), *(round(full * (1 + raises * i)) for i in range(1, seasons))]
    return [*amounts[:-1], total - sum(amounts[:-1])]


def judged_fact(judged: Judged, rule: str, checked: dict) -> dict:
    fact = {"state": "confirmed" if judged.confirmed else "being checked"} | checked
    fact |= {"sources": list(judged.links)} if judged.links else {}
    fact |= {"rule": rule} if judged.by_rule else {}
    return fact | ({"note": ". ".join(judged.notes)} if judged.notes else {})
