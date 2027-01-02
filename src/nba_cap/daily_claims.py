"""A waiver claim: the new team takes over the whole contract, and the old one owes nothing (rule S16)."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from .assets import WAIVED, FreeAgent, in_a_cell, join_wait, split_wait
from .daily_deals import (
    PAID_BY,
    Deal,
    departure,
    off_waivers,
    required_offer,
    tool_name,
    traded_away_once_waived,
    waived_after_trade,
)
from .data import HardCap, League
from .dates import after_season, claim_wait, combine_from, lock_of
from .day import AskOwner, Done, Line, Now, pay_report, rows
from .facts import FIRST, cite, figures, season_after, season_of
from .judge import Judged
from .limits import apron
from .records import league_of
from .room import hold_facts
from .sheet import cap_sheet
from .signing import MOST_SEASONS, Offer, routes


def claim_of(line: Line, now: Now) -> Line | None:
    """The claim that takes a waived player off waivers, if the log has it by now. It's the next thing he does."""
    after = [
        one
        for one in now.seen.lines
        if one.player == line.player and one.kind != "trade" and one.id != line.id and line.day <= one.day <= now.today
    ]
    first = min(after, key=lambda one: (one.day, one.kind != "claim"), default=None)
    return first if first and first.kind == "claim" else None


def traded_early(line: Line, lines: Sequence[Line]) -> str | None:
    """A trade that shows our first day for a claimed player is too late. The watch ends once rule T16 is confirmed."""
    past = [one for one in lines if one.player == line.player and one.kind != "trade" and one.day < line.day]
    last = max(past, key=lambda one: (one.day, one.kind == "claim"), default=None)
    amounts = figures(season_of(date.fromisoformat(line.day)))
    if line.kind != "trade" or not last or last.kind != "claim" or not amounts or not cite("T16")["not_confirmed"]:
        return None
    claimed, traded = date.fromisoformat(last.day), date.fromisoformat(line.day)
    if traded >= (ours := claim_wait(claimed, amounts)):
        return None
    begins = max(claimed, date.fromisoformat(amounts["regular_season_starts"]))
    days = f"{(traded - begins).days} days after {'he was claimed' if begins == claimed else 'opening night'}"
    return f"This can settle rule T16: {line.text} That is {days}, and our first day for him was {ours}"


def claim(line: Line, now: Now) -> Done:
    waived = [
        one
        for one in now.seen.lines
        if (one.kind, one.player) == ("waive", line.player) and one.team != line.team and one.day <= line.day
    ]
    if not waived:
        raise AskOwner("The log doesn't say which team waived him")
    return _Claim(line, now, max(waived, key=lambda one: one.day)).done()


class _Claim(Deal):
    verb, past = "claim", "claimed"

    def __init__(self, line: Line, now: Now, waived: Line) -> None:
        super().__init__(line, now)
        self.waived, self.then, self.log = waived, now.files, [waived.id, line.id]
        self.offer_to_check: list[str] = []
        contract = now.contract(line.player)
        if not contract or contract[0].team != waived.team:  # his waiver is in our data already
            self.then, self.log = now.before(waived.id), [line.id]
        if self.then is None:
            raise AskOwner("We can't get back the contract he had before he was waived")
        self.contract = self._his("salaries.csv", team=waived.team, status="active")
        self.contract += self._his("salaries.csv", team=waived.team, status="two-way")
        if not self.contract:
            raise AskOwner("We don't have the contract he had before he was waived")
        self.contract.sort(key=lambda row: row["season"])
        if self._his("bonuses.csv") or any(row["unlikely_bonus"] not in ("", "0") for row in self.contract):
            raise AskOwner("He has bonuses, and which ones count can change with the team")
        if self.contract[0]["status"] == "active" and not self.contract[0]["cap_hit"]:
            raise AskOwner("We don't know what he is paid")

    def _his(self, name: str, **where: str) -> list[dict[str, str]]:
        found = rows(self.then, name, player_id=self.line.player, **where)
        return [row for row in found if row.get("season", self.season) >= self.season]

    def done(self) -> Done:
        self._contract()
        if self.now.rows("free_agents.csv", player_id=self.line.player):
            self._fact("free_agents.csv", "remove", {"player_id": self.line.player}, "S16")
        for row in off_waivers(self.line.player, self.now):
            self._fact("on_waivers.csv", "remove", row, "S16")
        for row in self.now.rows("let_go.csv", player_id=self.line.player, team=self.waived.team):
            if row["ended"] >= self.waived.day:  # he was claimed, so that deal never ended
                self._fact("let_go.csv", "remove", {k: row[k] for k in ("team", "player_id", "ended")}, "S16")
        self._departure()
        if self.then is self.now.files:  # his waiver is one move with this
            contract = self.now.contract(self.line.player)
            if trade := waived_after_trade(self.line.player, self.waived.team, self.waived.day, contract, self.now):
                self.facts.append({"file": "last_trades.csv", **trade, "state": "confirmed", "rule": "L13"})
                self.facts[-1] |= self.checked
        if self.contract[0]["status"] == "two-way":
            self._two_way_season()
        used = self._paid_with() if self.contract[0]["status"] == "active" else None
        self._trade_facts(used)
        self.to_check += self.offer_to_check
        old = self.league.teams[self.waived.team].name
        return self._finish(f"The {self.team} claimed {self.name} off waivers from the {old}", self.log)

    def _departure(self) -> None:
        """Rule L14: what his contract guaranteed still counts for the team that waived him."""
        row = {"team": self.waived.team, "player_id": self.line.player, "how": WAIVED}
        day = date.fromisoformat(self.waived.day)
        # The row of this waiver is the one its record brought. An announced one can have another day than the log's.
        before = [one["day"] for one in rows(self.then, "departures.csv", **row)]
        known = self.now.rows("departures.csv", **row)
        its = [one for one in known if one["day"] not in before or one["day"] == self.waived.day]
        if its:
            last = max(its, key=lambda one: one["day"])
            cells = {"from": {"claimed_by": last["claimed_by"]}, "to": {"claimed_by": self.line.team}}
            self._fact("departures.csv", "change", row | {"day": last["day"]}, "L14")
            self.facts[-1] |= cells
            return
        league = self.now.league if self.then is self.now.files else league_of(self.then)
        contract = league.contract_rows(self.line.player)
        cells, sure, asks = departure(self.now, replace(league, day=day), contract, WAIVED)
        self._fact("departures.csv", "add", cells | {"claimed_by": self.line.team}, "L14", sure)
        self.to_check += asks
        offer, self.offer_to_check = required_offer(self.now, league, contract, self.checked)
        self.facts += offer

    def _contract(self) -> None:
        """His rows go over as they were, in place of the dead money if his waiver is already in."""
        if self.then is self.now.files:
            gone = self.contract
        else:
            mine = {"player_id": self.line.player, "team": self.waived.team, "status": "waived"}
            before = rows(self.then, "salaries.csv", **mine)
            gone = [row for row in self.now.rows("salaries.csv", **mine) if row not in before]
        for row in gone:
            find = {column: value for column, value in row.items() if column != "source"}
            self._fact("salaries.csv", "remove", find, "S16")
        for row in self.contract:
            links = [link for link in row["source"].split() if link.startswith("http")]
            new = {column: value for column, value in row.items() if column != "source"} | {"team": self.line.team}
            self._fact("salaries.csv", "add", new, "S16", not row["checking"])
            self.facts[-1]["sources"] = list(dict.fromkeys([*links, *self.checked["sources"]]))
            if row["status"] == "active":
                amount = int(row["cap_hit"]) if row["cap_hit"].isdecimal() else None  # or a share of the cap
                self.pay.append(pay_report(row["season"], None, Judged(amount, not row["checking"], row["checking"])))

    def _trade_facts(self, used: dict[str, bool] | None) -> None:
        """Rules T16 and T13. A wait he already had goes on if it's longer. used is what _paid_with found: someone who
        came with cap room can be combined with others at once."""
        old = self._his("trade_facts.csv")
        if not old:
            return
        if self.now.rows("trade_facts.csv", player_id=self.line.player):
            self._fact("trade_facts.csv", "remove", {"player_id": self.line.player}, "S16")
        row = {column: value for column, value in old[0].items() if column != "source"}
        wait = claim_wait(self.day, self.amounts).isoformat()
        had, maybe = split_wait(row["tradeable_from"])
        if had == "none" or "" < had < wait:
            row |= {"tradeable_from": join_wait(wait, maybe), "wait_rule": "T16"}
        combine = combine_from(self.day, self.amounts).isoformat()
        if used and "S1" in used:
            combine = "none" if used["S1"] else ""
        away = traded_away_once_waived(self.now, self.line, self.waived.team, self.then)
        row |= {"combine_from": combine, "traded_away_by": in_a_cell(away)}
        row["years"] = row["years"] or self.now.years(self.line.player)
        if not row["years"]:
            self.to_check.append(self.now.ask_years(self.name))
        self._fact("trade_facts.csv", "add", row, "T16", confirmed=False)

    def _free(self) -> League:
        """The league with him on no team, for what the new one could have used."""
        salaries = tuple(s for s in self.league.salaries if s.player != self.line.player)
        free = self.league.free_agents | {self.line.player: FreeAgent(self.line.player)}
        return replace(self.league, salaries=salaries, free_agents=free)

    def _paid_with(self) -> dict[str, bool]:
        """What the new team can have used, and if that is sure: cap room or one exception. A minimum deal of up to two
        seasons needs neither."""
        pays, seasons = int(self.contract[0]["cap_hit"]), len(self.contract)
        facts = self._his("trade_facts.csv")
        if facts and facts[0]["minimum_deal"] == "yes" and seasons <= MOST_SEASONS["S8"]:
            return {"S8": True}
        league, ways, fits, in_full = self._free(), {}, set(), []
        for rule, result, after in routes(league, Offer(self.line.team, self.line.player, pays, seasons)):
            if rule in ("S5", "S8"):  # the taxpayer mid-level can only sign players
                continue
            if after not in ways.setdefault(rule, []):  # cap room comes twice while a pick's hold isn't settled
                ways[rule].append(after)
            if result == "works":
                fits.add(rule)
                in_full.append(after)
        gave_up = {}
        for rule, afters in ways.items():
            if len({(after.exceptions, after.hard_caps) for after in afters}) > 1:
                continue
            most = max(afters, key=lambda after: len(after.holds))  # the same but for whose rights it gave up (rule M5)
            ways[rule] = [most]
            if most not in in_full:
                gone = {h.player for after in afters for h in most.holds if h not in after.holds}
                gave_up[rule] = sorted(player for player in gone if player)
        # Cap room that is only there if a pick's hold has got smaller, which is our own reading (rule M6)
        by_our_reading = {"S1", "S6"} - fits if hold_facts(league, [self.line.team], self.amounts) else set()
        if trades := self._trade_exceptions(league, pays):
            ways["T3"] = trades
        named = self._term("exception", self.season)
        rule = PAID_BY.get(named.says) if named else next(iter(ways)) if len(ways) == 1 else None
        if rule in ways and len(ways[rule]) == 1:
            (after,) = ways[rule]
            if gave_up.get(rule):
                names = " and ".join(self.league.players[player].name for player in gave_up[rule])
                ask = f"The {self.team} may have had to give up its rights to {names} to {self.verb} {self.name}"
                self.to_check.append(ask)
            new = [replace(h, rule="S16") if h not in league.hard_caps else h for h in after.hard_caps]
            if after_season(self.day, self.amounts):  # rule L1
                added = [h for h in new if h.line and h.rule == "S16" and h not in league.hard_caps]
                new += [replace(h, season=season_after(h.season)) for h in added if h.season == self.season]
            sure = self._sure(named, len(ways) == 1 and rule not in by_our_reading)
            self._use(rule, replace(after, hard_caps=tuple(new)), sure, list(named.links) if named else [])
            return {rule: sure}
        if ways:
            if named and rule not in ways:
                used = tool_name(rule) if rule else named.says
                what = f"How the {self.team} could {self.verb} {self.name} is given as {used}"
                self.to_check.append(f"{what}, and by our data that doesn't fit")
            self._unknown({rule} if rule in ways else set(ways), pays - self._extra(league, pays)[0])
        else:
            self._not_allowed()
        return dict.fromkeys(ways, False)

    def _trade_exceptions(self, league: League, pays: int) -> list[League]:
        """The league after each trade exception that is big enough for him (rule T3)."""
        extra, after = self._extra(league, pays)
        held = {h.line for h in league.hard_caps if (h.team, h.season) == (self.line.team, self.season) and h.line}
        found = []
        for i, e in enumerate(league.exceptions):
            mine = (e.team, e.season, e.kind, e.status) == (self.line.team, self.season, "trade", "available")
            lock = lock_of(e, self.day, self.amounts) if mine else None
            if not mine or (e.amount or 0) + extra < pays or (e.expires and e.expires < self.day):
                continue
            if any(after > self.amounts[line] for line in held | ({lock} if lock else set())):
                continue
            left = max(0, (e.amount or 0) - pays)
            used = replace(e, amount=left) if left else replace(e, amount=0, status="used up")
            caps = (
                (*league.hard_caps, HardCap(e.team, e.season, lock, "S16", "", self.day)) if lock else league.hard_caps
            )
            changed = (*league.exceptions[:i], used, *league.exceptions[i + 1 :])
            found.append(replace(league, exceptions=changed, hard_caps=caps))
        return found

    def _extra(self, league: League, pays: int) -> tuple[int, int]:
        """How much more than a trade exception he can cost, and what the team then counts for the aprons."""
        after = apron(cap_sheet(league, league.teams[self.line.team]), ()).usual + pays
        return (0 if after > self.amounts[FIRST] else self.amounts["matching_extra"]), after
