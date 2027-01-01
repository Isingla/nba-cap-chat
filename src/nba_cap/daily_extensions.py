"""An extension: this season stays as it is, and the new seasons come after the old deal (rule L8)."""

from fractions import Fraction

from .assets import MAYBE, join_wait, split_wait
from .daily_deals import Deal
from .dates import in_season, months_after
from .day import AskOwner, Done, Line, Now, pay_report
from .facts import season_from
from .judge import ROUNDING, Judged, Limits, judge
from .pages import SALARY, TOTAL

VETERAN, ROOKIE = "Veteran Extension", "Rookie Scale Extension"


def extension(line: Line, now: Now) -> Done:
    contract = now.contract(line.player)
    if not contract or contract[0].team != line.team or contract[0].status != "active":
        raise AskOwner("He isn't on that team in our data, on a regular deal")
    return _Extension(line, now).done()


def _next(season: str, by: int = 1) -> str:
    return season_from(int(season[:4]) + by)


class _Extension(Deal):
    def done(self) -> Done:
        old = self.now.contract(self.line.player)
        said = [one for one in self.now.seen.said if (one.player, one.team) == self._who()]
        last, totals = old[-1], [one for one in said if one.what == TOTAL]
        first = _next(last.season)
        if last.option and last.season > self.season:  # an extension can take the place of a season he could opt out of
            printed = judge(self._claims(last.season), Limits()).amount
            changed = None not in (printed, last.cap_hit) and abs(printed - last.cap_hit) > ROUNDING
            if changed or any(one.season == last.season for one in totals):
                first, old = last.season, old[:-1]
        totals = [one for one in totals if one.season == first]
        ends = [one.season for one in said if one.what == SALARY and one.season >= first]
        ends += [_next(one.season, one.seasons - 1) for one in totals]
        if not ends:
            raise AskOwner("Nobody says what it pays yet")
        seasons = [first]
        while seasons[-1] < max(ends):
            seasons.append(_next(seasons[-1]))
        judged = self._split(seasons, [judge(self._claims(season), Limits()) for season in seasons])
        judged = self._fair_raises(seasons, judged)
        for season, one in zip(seasons, judged, strict=True):
            self._season(season, one)
        if self.now.rows("trade_facts.csv", player_id=self.line.player):
            self._trade_facts(old[-1].cap_hit, seasons, judged)
        return self._finish(f"The {self.team} extended {self.name}", [self.line.id])

    def _season(self, season: str, judged: Judged) -> None:
        about = {"team": self.line.team, "season": season, "player_id": self.line.player, "status": "active"}
        row = {"unlikely_bonus": "", "min_top_up": ""} | self._pay_cells(season, judged)
        option = self.now.rows("salaries.csv", **about)
        fact = self._pay_fact(season, judged, "L8")
        for old in option:
            find = {column: value for column, value in old.items() if column != "source"}
            self.facts.append({"file": "salaries.csv", "remove": find} | fact)
        self.facts.append({"file": "salaries.csv", "add": about | row} | fact)
        was = int(option[0]["cap_hit"]) if option and option[0]["cap_hit"].isdecimal() else None
        self.pay.append(pay_report(season, was, judged))

    def _trade_facts(self, last_pay: int | None, seasons: list[str], judged: list[Judged]) -> None:
        (row,) = self.now.rows("trade_facts.csv", player_id=self.line.player)
        sure, rule = True, "L12"
        if self.line.text.endswith(f"{ROOKIE}."):
            new = {"rookie_extension": "yes"}
            self._rookie_extension(seasons, judged)
        else:
            self.to_check.append(
                f"If {self.name}'s extension has a trade bonus. Put it in trade_bonus in trade_facts.csv right away, "
                "with its limit in dollars if it has one. He gets it in the first trade from today on, even before "
                "the extension starts. If he signed it as part of a trade, it's the next trade (rule T9)"
            )
            wait, rule = self._wait(last_pay, seasons, [one.amount for one in judged]), "T12"
            sure = all(one.confirmed for one in judged)
            had, maybe = split_wait(row["tradeable_from"])
            if wait == "none" or not had or wait and wait <= had != "none":
                return
            if maybe and not wait:  # an empty cell can't hold it
                self.to_check.append(
                    f"When {self.name} can be traded after his extension. Once that is known, keep "
                    f'"{MAYBE}{maybe}" after it in trade_facts.csv unless it is that day or later (rule T11)'
                )
            new = {"tradeable_from": join_wait(wait, maybe), "wait_rule": "T12" if wait else ""}
        old = {column: row[column] for column in new if row[column] != new[column]}
        if old:
            change = {"change": {"player_id": self.line.player}, "from": old, "to": {c: new[c] for c in old}}
            state = {"state": "confirmed" if sure else "being checked", "rule": rule}
            self.facts.append({"file": "trade_facts.csv"} | change | state | self.checked)

    def _rookie_extension(self, seasons: list[str], judged: list[Judged]) -> None:
        """Rule L12: what the extension pays in all, which decides who can trade for him before it starts."""
        amounts, printed = [one.amount for one in judged], self._printed_total(seasons)
        total = sum(amounts) if None not in amounts else printed.amount if printed else None
        sure = total is not None and all(one.confirmed for one in judged)
        whose = next((one.source for one in judged if one.source and not one.confirmed), "nobody yet")
        row = {
            "player_id": self.line.player,
            "starts": seasons[0],
            "first_pay": "" if amounts[0] is None else amounts[0],
        }
        row |= {"total": "" if total is None else total, "seasons": len(seasons), "trade_bonus": ""}
        row |= {"most_this_season": "", "going_by": "" if sure else whose}
        self._fact("rookie_extensions.csv", "add", row, "L12", sure)
        self.to_check.append(
            f"{self.name}'s row in rookie_extensions.csv (rule L12): whether his extension is a maximum deal, and "
            "if it has a trade bonus. If only one source says it has none, write 0, only and its name. "
            "With a bonus, 120% of his rookie scale amount this season goes in most_this_season"
        )

    def _wait(self, last_pay: int | None, seasons: list[str], amounts: list[int | None]) -> str:
        """Rule T12: the first day he can be traded, or "none". Empty if we can't tell."""
        half = months_after(self.day, 6).isoformat()
        first, usual = amounts[0], self.amounts["estimated_average_salary"]
        known = first is not None and last_pay is not None
        supermax = known and first > Fraction(140, 100) * max(
            last_pay, usual
        )  # little else can start that high (rule L8)
        if supermax and not in_season(self.day, self.amounts):  # and a team can't give one during the season
            return months_after(self.day, 12).isoformat()
        if int(seasons[-1][:4]) - int(self.season[:4]) + 1 >= 5:  # this season counts as one
            return half
        if not known or None in amounts:
            return ""
        steps = [abs(b - a) for a, b in zip(amounts, amounts[1:], strict=False)]
        if first > Fraction(120, 100) * max(last_pay, usual) or any(step > Fraction(5, 100) * first for step in steps):
            return half
        return "none"
