"""What a signing changes, and the end of a 10-day deal.

The log says which kind of deal it is, but not what it pays or how long it is. A deal "for the rest of the season" can
also cover the next one. So a minimum deal has two amounts it can count, and only a source tells which.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from fractions import Fraction

from .assets import CLEARED, FreeAgent, in_a_cell
from .awards import higher_maximum
from .daily_deals import PAID_BY, Deal, end_holds, off_waivers, traded_away_by
from .data import League
from .dates import a_year_on, signing_wait, trade_facts_of
from .day import AskOwner, Done, Line, Now, Said, pay_report
from .dead_money import DAYS_ON_WAIVERS
from .facts import season_from, season_of
from .judge import MINIMUM, Judged, Limits, judge
from .limits import MOST_STANDARD
from .own import LONGER, Standing, hold_on
from .pages import SALARY, TOTAL
from .room import maximum
from .signing import MINIMUM as OFFER_MINIMUM
from .signing import MOST_SEASONS, Offer, minimum_deal, routes
from .ten_days import TEN_DAY, Length

TWO_WAY, REST, OTHER = "Two-Way Contract", "Rest-of-Season Contract", "Contract"
STANDARD = "NBA Contract"  # a two-way deal turned into a regular one
DEALS = {  # the log's names for the deals the job can do, and ours
    TWO_WAY: "to a two-way deal",
    TEN_DAY: "to a 10-day deal",
    REST: "for the rest of the season",
    OTHER: "",
    STANDARD: "",
}
ENDED = "10-day deal ended"  # not in the log. It's a kind of move of our own
NAMED = re.compile(r"(?:signed|claimed|contract of) [\w-]+ (.+?) (?:to an? (.+?)|off waivers)\.?$")


@dataclass(frozen=True)
class Scale:
    """What a minimum deal counts from the day it's signed, for his years in the league."""

    least: int  # the least it can count, even if we don't know his years
    exact: tuple[int, ...]  # the amounts it can count. Empty if we don't know his years
    two_years: int  # what it counts for a player with two years in the league


def _read_text(line: Line) -> tuple[str, str]:
    """His name, and the kind of deal, as the log writes them."""
    found = NAMED.search(line.text)
    return (found[1], found[2] or "") if found else ("", "")


def _share(amount: int, days: int, of: int) -> int:
    """Part of an amount, to the nearest dollar."""
    return (2 * amount * days + of) // (2 * of)


def scale(league: League, years: int | None, amounts: dict, days: int | None = None) -> Scale:
    """Rule S8. A deal signed during the season pays for the days that are left, with the day it's signed.

    days is how long a 10-day deal lasts. It pays for those.
    """
    opens, ends = (date.fromisoformat(amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
    if league.day > ends:
        raise AskOwner("The regular season is over, and the job doesn't handle a signing after it")

    def counts(years: int, seasons: int) -> int:
        if days:
            return _share(amounts["full_minimum_by_years"][min(years, 2)], days, (ends - opens).days + 1)
        return minimum_deal(years, seasons, league, amounts)[1]

    if years is None:
        return Scale(counts(0, 1), (), counts(2, 1))
    # On a deal of one season the league pays the part above two years' minimum. On a longer one the team pays it all.
    one, longer = counts(years, 1), counts(years, 2)
    return Scale(one, (one,) if days else tuple(dict.fromkeys((one, longer))), counts(2, 1))


def signing(line: Line, now: Now) -> Done:
    """A signing, or a two-way deal turned into a regular one."""
    name, deal = _read_text(line)
    if deal not in DEALS or (line.kind == "conversion") != (deal == STANDARD):
        todo = (
            ". Add his row in two_way_seasons.csv too (rule L19), and if he is new to the league one in "
            "required_offers.csv (rule L14)"
            if (line.kind, deal) == ("conversion", TWO_WAY)
            else ""
        )
        raise AskOwner(f"The job doesn't handle this kind of deal yet{todo}")
    contract = now.contract(line.player)
    ends_first, who = [], (line.player, line.team, line.day, line.id)
    if contract and contract[0].team == line.team and contract[0].status == "active" and on_10_days(now, line):
        ends_first, contract = _ended_facts(_latest_deal(now, *who), now, line.day), []
    from_two_way = bool(contract) and contract[0].status == "two-way" and contract[0].team == line.team
    if (contract and not from_two_way) or (from_two_way and deal in (TWO_WAY, TEN_DAY)):
        raise AskOwner(f"He already plays for the {now.league.teams[contract[0].team].name} in our data")
    if deal == STANDARD and not from_two_way:
        raise AskOwner("He isn't on a two-way deal with that team in our data")
    done = _Signing(line, now, name, STANDARD if from_two_way else deal, ends_first).done()
    if ends_first and line.day < (last := now.seen.lengths[_latest_deal(now, *who).id]).over:
        done.to_check.append(
            f"When {name}'s 10-day deal ended. By the schedule that was {last.ends}, and he signed again before it was "
            "over, so some days could count twice (rule L14)"
        )
    return done


def _latest_deal(now: Now, player: str, team: str, before: str, but: str = "") -> Line | None:
    """The last deal he signed with that team, as the log has it."""
    lines = [one for one in now.seen.lines if (one.player, one.team, one.kind) == (player, team, "signing")]
    return max((one for one in lines if one.day <= before and one.id != but), key=lambda one: one.day, default=None)


def on_10_days(now: Now, line: Line) -> bool:
    """Is his deal with that team a 10-day one? The league ends those without waivers (rule L14)."""
    last = _latest_deal(now, line.player, line.team, line.day, line.id)
    return last is not None and _read_text(last)[1] == TEN_DAY


def last_days(lines: Iterable[Line], lengths: Mapping[str, Length]) -> list[Line]:
    """The day after each 10-day deal, as a line of our own. The log doesn't say when one ends."""
    return [replace(one, day=lengths[one.id].over, kind=ENDED) for one in lines if one.id in lengths]


def signed_before(deal: Line, over: str, lines: Iterable[Line]) -> bool:
    """Did he sign again before this 10-day deal was over? He may do that only to stay for the season (CBA II 9(h))."""
    again = [one for one in lines if one.player == deal.player and deal.day < one.day < over]
    stays = (deal.team, REST)
    return any(one.kind in ("signing", "claim") and (one.team, _read_text(one)[1]) != stays for one in again)


def same_day_game(line: Line, length: Length, name: str) -> str:
    """What to ask about a game on the day he signed, if it matters. The CBA doesn't say if it counts when he signed
    after it."""
    if not length.without:
        return ""
    return (
        f"If {name} signed before his team's game on {line.day}. We count that game, so his 10-day deal ends on "
        f"{length.ends}. If it doesn't count, it's {length.without} (rule L14)"
    )


def ended(line: Line, now: Now) -> Done | None:
    """A 10-day deal that is over. None if it was already taken care of, or he has signed again since."""
    contract = now.contract(line.player)
    deals = [one for one in now.seen.lines if (one.player, one.team, one.kind) == (line.player, line.team, "signing")]
    deals = [one for one in deals if one.day <= line.day or one.id in now.recorded]
    last = max(deals, key=lambda one: one.day)  # a later run has the deals he has signed since
    if not contract or contract[0].team != line.team or contract[0].status != "active" or last.id != line.id:
        return None
    team, name = now.league.teams[line.team].name, now.league.players[line.player].name
    what = f"{name}'s 10-day deal with the {team} ended"
    move = {"what": what, "official": [_deal_link(line, now)], "facts": _ended_facts(line, now, line.day)}
    about = {"what": what, "day": line.day, "team": line.team, "player": line.player, "pay": []}
    known = now.league.trade_facts.get(line.player)
    last_pay = None if known is None else known.pay_last_season
    row = {"player_id": line.player, "years": now.years(line.player)}
    row |= {"pay_last_season": "" if last_pay is None else last_pay}
    row |= _last_waiver(line, now)
    sure = known is not None and "traded_away_by" not in known.unknown  # who traded him away since the Finals (L13)
    row["traded_away_by"] = in_a_cell(known.traded_away_by if sure else None)
    checked = {"sources": [now.seen.log_link], "checked": now.today}
    read, to_check = now.seen.lengths[line.id].read, []
    state = "confirmed" if read else "being checked"
    move["facts"].append({"file": "free_agents.csv", "add": row, "state": state, "rule": "L14"} | checked)
    if not read:
        to_check.append(
            f"If {name}'s 10-day deal with the {team} is over. We couldn't read their schedule today, and it lasts "
            f"longer if a game was moved or they haven't played three (rule L14)"
        )
    return Done(move, about, to_check)


def _last_waiver(line: Line, now: Now) -> dict:
    """Rule S13 asks about the deal he was waived from this season. A 10-day deal since then doesn't change that."""
    past = [one for one in now.seen.lines if (one.player, one.kind) == (line.player, "waive") and one.day <= line.day]
    past = [one for one in past if season_of(date.fromisoformat(one.day)) == now.league.season]
    if not past:
        return {"waived": "none", "free_from": "", "old_salary": "", "cleared": ""}
    last = max(past, key=lambda one: one.day)
    clears = (date.fromisoformat(last.day) + timedelta(days=DAYS_ON_WAIVERS)).isoformat()
    # A two-way deal leaves no pay behind. Any other old deal's full pay isn't in the data any more.
    paid = now.rows("salaries.csv", player_id=line.player, team=last.team, season=now.league.season, status="waived")
    row = {"waived": last.day, "free_from": clears, "old_salary": "" if paid else "two-way"}
    return row | {"cleared": CLEARED}  # he couldn't have signed the 10-day deal otherwise


def _deal_link(line: Line, now: Now) -> str:
    """The log, at this deal. Two 10-day deals in a row can cost the same, and this tells their rows apart."""
    return f"{now.seen.log_link}#{line.id.replace(' ', '-')}"


def _ended_facts(deal: Line, now: Now, over: str) -> list[dict]:
    """What a 10-day deal paid still counts once it's over. over is the first day he isn't on it."""
    player, team = deal.player, deal.team
    (row,) = now.rows("salaries.csv", player_id=player, team=team, season=now.league.season, status="active")
    about = {"sources": [_deal_link(deal, now)], "checked": now.today}
    find = {"team": team, "season": now.league.season, "player_id": player, "status": "active"}
    state = {"state": "being checked" if row["checking"] else "confirmed", "rule": "L14"}
    paid = {"file": "salaries.csv", "change": find, "from": {"status": "active"}, "to": {"status": "waived"}}
    gone = {"file": "trade_facts.csv", "remove": {"player_id": player}, "state": "confirmed", "rule": "L14"}
    # It ended by itself, so there was nothing to buy out or stretch (rule L9)
    last = (date.fromisoformat(over) - timedelta(days=1)).isoformat()
    how = {"team": team, "player_id": player, "ended": last, "stretched": "no", "bought_out": "no"}
    how |= {"deal_ends": now.league.season, "going_by": ""}
    left = {"file": "let_go.csv", "add": how, "state": "confirmed", "rule": "L14"}
    return [paid | state | about, left | about] + ([gone | about] if player in now.league.trade_facts else [])


def _last_of(total: Said) -> str:
    """The last season that a printed total covers."""
    return season_from(int(total.season[:4]) + total.seasons - 1)


class _Signing(Deal):
    def __init__(self, line: Line, now: Now, name: str, deal: str, facts: list[dict]) -> None:
        super().__init__(line, now, name)
        self.deal, self.facts = deal, list(facts)
        self.length = now.seen.lengths[line.id] if deal == TEN_DAY else None
        if self.length and self.length.last_game:
            self._needs_hardship()
        self.free = now.league.free_agents.get(line.player) or FreeAgent(line.player)
        self.free = replace(self.free, years=now.sure_years(line.player), years_by="")
        if deal == STANDARD:  # rule M3: what he adds for the tax goes by how he signed his two-way deal
            self.free = replace(
                self.free, signed_as_free_agent=trade_facts_of(now.league, line.player).two_way_free_agent
            )

    def done(self) -> Done:
        if self.new:
            self._fact("players.csv", "add", {"player_id": self.line.player, "name": self.name}, "M2")
        if self.line.player in self.league.free_agents:
            self._fact("free_agents.csv", "remove", {"player_id": self.line.player}, "M2")
        if not self.now.contract(self.line.player):  # the deal he was traded on ran out
            for row in self.now.rows("last_trades.csv", player_id=self.line.player, waived=""):
                self._fact("last_trades.csv", "remove", {k: row[k] for k in ("player_id", "team", "traded_to")}, "L13")
        if his := self.league.draft_rights.get(self.line.player):
            if his.team != self.line.team:
                self.to_check.append(
                    f"How the {self.team} could sign {self.name}. We had his draft rights with the "
                    f"{self.league.teams[his.team].name}. If they traded them, that trade is missing, and the "
                    f"{self.league.teams[his.team].name} belong in traded_away_by with :rights (rules P5 and L13)"
                )
            self._fact("draft_rights.csv", "remove", {"player_id": self.line.player}, "P5")
        for row in off_waivers(self.line.player, self.now):
            self._fact("on_waivers.csv", "remove", row, "M2")
        self.facts += end_holds(self.line.player, self.now, self.checked)
        if self.deal in (TWO_WAY, STANDARD):
            self._two_way_season()
        if self.deal == TWO_WAY:
            self._two_way()
        else:
            self._standard()
        what = f"The {self.team} signed {self.name} {DEALS[self.deal]}".strip()
        if self.deal == STANDARD:
            what = f"The {self.team} moved {self.name} from a two-way deal to a regular one"
        done = self._finish(what, [self.line.id])
        if self.length:
            done.move["note"] = self.length.note
        return done

    def _needs_hardship(self) -> None:
        """The log doesn't say which deals are hardship ones. A team with a full roster can only sign one of those."""
        others = {
            one.player
            for one in self.league.salaries
            if (one.team, one.season, one.status) == (self.line.team, self.season, "active")
        } - {self.line.player}
        for one in self.now.seen.lines:  # who left that same day made room for him
            if one.day == self.line.day and self.line.team in ((one.team,) if one.kind == "waive" else (one.giver,)):
                others.discard(one.player)
        if len(others) < MOST_STANDARD:
            raise AskOwner(
                f"A 10-day deal can't run up to the {self.team}'s last game, unless it's a hardship one. They have "
                f"{len(others)} other players in our data, so it doesn't look like one (rule L14)"
            )
        self.to_check.append(
            f"If {self.name}'s 10-day deal is a hardship one. They already have {len(others)} players and it "
            f"runs up to their last game, so we take it as one, and it ends on {self.length.ends} (rule L14)"
        )

    def _two_way(self) -> None:
        row = {"team": self.line.team, "season": self.season, "player_id": self.line.player, "status": "two-way"}
        blank = {
            "cap_hit": "",
            "unlikely_bonus": 0,
            "min_top_up": 0,
            "option": "",
            "guaranteed": "",
            "checking": "",
            "just_changed": "",
        }
        self._fact("salaries.csv", "add", row | blank, "M2")
        self._trade_facts(self.day + timedelta(days=30), "T11", "no", 0)

    def _standard(self) -> None:
        on_scale = scale(self.league, self.free.years, self.amounts, self.length and self.length.days)
        limits = Limits(least=on_scale.least, exact=on_scale.exact)
        seasons, share = [self.season, *self._later()], self._share()
        judged = judge(self._claims(self.season), limits, on_scale.least)
        by_days = self.length and self.length.sure and on_scale.exact
        if by_days and not judged.confirmed and not limits.settles(judged.amount):  # it can't pay anything else
            said = tuple(f"{one.named} says ${one.amount:,}" for one in self._claims(self.season))
            judged = Judged(on_scale.least, False, MINIMUM, notes=said)
        rest = [judge(self._claims(season), Limits()) for season in seasons[1:]]
        printed = judged if judged.source != MINIMUM else Judged(None, False, "")
        split = self._split(seasons, [printed, *rest], share)
        if split[0].amount is not None and split[0].amount >= on_scale.least:  # else a total can't tell us more
            judged, *rest = split
        minimum = judged.source != MINIMUM and limits.settles(judged.amount) and len(seasons) <= MOST_SEASONS["S8"]
        # For someone whose years we don't know, less than two years' minimum can only be his own.
        young = self.free.years is None and judged.source != MINIMUM and judged.amount < on_scale.two_years
        by_scale = minimum or young or self.deal == TEN_DAY
        by_scale = by_scale or (self.line.kind == "conversion" and judged.source == MINIMUM)
        if not by_scale and judged.source != MINIMUM:  # on the minimum each season goes by his years
            judged, *rest = self._fair_raises(seasons, [judged, *rest], share)
        paid = judged
        if self.length and not self.length.sure:  # then we don't know how many days it pays for
            paid = replace(judged, confirmed=False, by_rule=False)
            self.to_check.append(
                f"When {self.name}'s 10-day deal with the {self.team} ends. We couldn't read their schedule, so we "
                f"say {self.length.ends}. It lasts longer if they don't play three games by then (rule L14)"
            )
        if self.length and (asked := same_day_game(self.line, self.length, self.name)):
            self.to_check.append(asked)
        self._salary(self.season, paid, self._top_up(judged.amount, on_scale))
        for season, one in zip(seasons[1:], rest, strict=True):
            self._salary(season, one, "")
        rule = "T17" if self.deal == STANDARD else "T11"
        if not minimum and self._waits_a_year(judged):
            rule, free = "T12", a_year_on(self.day)
        else:
            free = signing_wait(self.day) if minimum else self._wait(judged)
        self._trade_facts(free, rule, "yes" if minimum else "", 0 if minimum else "", judged.confirmed)
        self._paid_with(judged, len(seasons), by_scale)
        if self.free.signed_as_free_agent is None and on_scale.two_years > judged.amount and (self.free.years or 0) < 2:
            self.to_check.append(
                f"What {self.name} adds for the tax. "
                f"It's 0 if the {self.team} held his draft rights when he first signed"
            )

    def _later(self) -> list[str]:
        """Every later season up to the last one anybody mentions."""
        mine = [one for one in self.now.seen.said if (one.player, one.team) == self._who()]
        last = max((one.season for one in mine if one.what == SALARY), default=self.season)
        last = max([last, *(_last_of(one) for one in mine if one.what == TOTAL and one.season == self.season)])
        return [season_from(year) for year in range(int(self.season[:4]) + 1, int(last[:4]) + 1)]

    def _share(self) -> Fraction:
        """The part of this season that the deal pays for. One signed before it starts pays for all of it."""
        opens, ends = (date.fromisoformat(self.amounts[f"regular_season_{part}"]) for part in ("starts", "ends"))
        return Fraction((ends - max(self.day, opens)).days + 1, (ends - opens).days + 1)

    def _waits_a_year(self, judged: Judged) -> bool:
        """Whether awards made his deal bigger than his usual maximum after eight or nine years (rule T12)."""
        years, last = self.free.years, self.free.pay_last_season
        if years not in (8, 9):
            return False
        paid = None if judged.source == MINIMUM else judged.amount
        if paid is not None and paid <= maximum(last or 0, years, self.amounts):
            return False
        own = Standing(hold=hold_on(self.league, self.line.player))
        awards = higher_maximum(self.league, own, self.line.player, years, LONGER, LONGER, self.amounts)
        good = awards is not None and not awards.because
        if paid is None and not good:
            return False
        if paid is not None and last is not None and good and not awards.doubts and judged.confirmed:
            return True
        self.to_check.append(
            f"If {self.name}'s deal pays over his usual maximum because of his awards, and not because he can "
            f"always get 105% of his last pay. Then he can't be traded before {a_year_on(self.day)} (rule T12)"
        )
        return paid is not None and good and last is not None

    def _wait(self, judged: Judged) -> date | None:
        """The first day he can be traded (rule T11). None if a raise with Bird rights could make it later."""
        named, longer = self._term("exception", self.season), signing_wait(self.day, big_raise=True)
        rights = any((h.player, h.team) == self._who() for h in self.league.holds)
        if longer == signing_wait(self.day) or not (named.says == "bird rights" if named else rights):
            return signing_wait(self.day)
        last = self.free.pay_last_season
        paid = None if judged.source == MINIMUM else judged.amount
        if None not in (last, paid) and paid <= Fraction(120, 100) * last:
            return signing_wait(self.day)
        if named and None not in (last, paid):
            return longer
        self.to_check.append(
            f"If {self.name} got a raise of over 20% with Bird rights. Then he can't be traded before "
            f"{longer} (rule T11)"
        )
        return None

    def _top_up(self, amount: int, on_scale: Scale) -> int | str:
        """Rule M8: a free agent with under two years in the league counts for the tax as if he had two.

        So does a two-way player who was one when he signed that deal. For a draft pick his own team signed it's 0. If
        we don't know which, it counts and a person is asked.
        """
        if self.free.signed_as_free_agent is False:
            return 0
        gap = max(0, on_scale.two_years - amount)
        if self.free.years is None:
            return "" if gap else 0
        return gap if self.free.years < 2 else 0

    def _salary(self, season: str, judged: Judged, top_up: int | str) -> None:
        now = season == self.season
        sure = self.deal == TEN_DAY or (now and self.line.day >= self.amounts["full_pay_counts_from"])
        row = self._pay_cells(season, judged) | {"unlikely_bonus": 0 if now else "", "min_top_up": top_up}
        row |= {"guaranteed": "yes"} if sure else {}
        about = {"team": self.line.team, "season": season, "player_id": self.line.player}
        old = self.now.rows("salaries.csv", **about, status="two-way") if self.deal == STANDARD else []
        if old:
            new = {"status": "active"} | {column: str(value) for column, value in row.items()}
            changed = {column: old[0][column] for column in new if new[column] != old[0][column]}
            change = {"change": about | {"status": "two-way"}, "from": changed}
            self.facts.append({"file": "salaries.csv"} | change | {"to": {c: new[c] for c in changed}})
        else:
            self.facts.append({"file": "salaries.csv", "add": about | {"status": "active"} | row})
        self.facts[-1] |= self._pay_fact(season, judged, "S8")
        self.pay.append(pay_report(season, None, judged))

    def _trade_facts(
        self, free: date | None, rule: str, minimum: str, likely: int | str, confirmed: bool = True
    ) -> None:
        if self.line.player in self.league.trade_facts:  # from the deal before this one
            if self.deal == STANDARD:
                self._fact("trade_facts.csv", "remove", {"player_id": self.line.player}, rule)
        if self.now.rows("rookie_extensions.csv", player_id=self.line.player):  # it went with that deal
            self._fact("rookie_extensions.csv", "remove", {"player_id": self.line.player}, rule)
        last, known = self.free.pay_last_season, self.league.trade_facts.get(self.line.player)
        if last is None and known:
            last = known.pay_last_season
        let_go = self.free.waived.isoformat() if self.free.waived else ""
        away = traded_away_by(self.now, self.line, let_go)
        for listed in self.now.rows("free_agents.csv", player_id=self.line.player):
            if (said := listed["traded_away_by"]) and away is not None and said != in_a_cell(away):
                self.to_check.append(
                    f"Who traded {self.name} away this season. The list of free agents had {said!r}, and the trades we "
                    f"know of give {in_a_cell(away)!r}, which is what we wrote down (rule L13)"
                )
        row = {"player_id": self.line.player, "minimum_deal": minimum, "likely_bonus": likely}
        row |= {"trade_bonus": likely, "rookie_extension": "no"}
        row |= {"tradeable_from": free.isoformat() if free else "", "wait_rule": rule if free else ""}
        row |= {"combine_from": "none"}
        again = "re-signed" in self.line.text  # then he may have a veto, or his team may have matched an offer (T14)
        row |= {"can_veto": "" if again else "no", "cannot_go_to": "" if again else "none"}
        row |= {"traded_away_by": in_a_cell(away), "max_percent": "", "two_way_ends": ""}
        row |= {"two_way_free_agent": ""}
        row |= {"years": (years := self.now.years(self.line.player))}
        if not years:
            self.to_check.append(self.now.ask_years(self.name))
        self._fact("trade_facts.csv", "add", row | {"pay_last_season": "" if last is None else last}, rule, confirmed)

    def _paid_with(self, judged: Judged, seasons: int, by_scale: bool) -> None:
        """What the team used to sign him, and the lock that comes with it."""
        named = self._term("exception", self.season)
        nobody_said = judged.source == MINIMUM and not by_scale
        league = replace(self.league, free_agents=self.league.free_agents | {self.line.player: self.free})
        offer = Offer(
            self.line.team, self.line.player, OFFER_MINIMUM if by_scale or nobody_said else judged.amount, seasons
        )
        ways = {}
        for rule, result, after in routes(league, offer):
            ways.setdefault(rule, (result, after))
        rule = "S8" if by_scale and not named else PAID_BY.get(named.says) if named else None
        if named and named.says == "bird rights":
            return
        rights = any(h.player == self.line.player and h.team == self.line.team for h in self.league.holds)
        only = len(ways) == 1 and not rights and not nobody_said
        if not named and not by_scale and only:
            (rule,) = ways
        if rule in ways:
            sure = (by_scale and rule == "S8") or self._sure(named, only and ways[rule][0] == "works")
            links = list(named.links) if named else []
            self._use(rule, ways[rule][1], sure and judged.confirmed, links)
            return
        if by_scale or (not ways and not rights and not nobody_said):
            self._not_allowed()
            return
        locks = [[lock for lock in after.hard_caps if lock not in self.league.hard_caps] for _, after in ways.values()]
        if locks and all(locks):  # it comes with him, however he was paid for (rule S13)
            self._lock([lock for new in locks for lock in new if lock.rule == "S13"][:1], self.checked)
        self._unknown(set(ways) if not named else {rule})
