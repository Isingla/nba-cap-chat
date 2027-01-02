"""Work out what every move since the starting point should have changed: who is where, what a team owes a player it
waived, and its trade exceptions. It is given the data from before the moves and what the sites say, and nothing else.

A fact is {"about", "value", "how", ...}. One that can't be worked out has "not_checked" with the reason, and maybe
"could_be" with the least and the most. "waiting" says why even the right value can't be called confirmed yet.
"""

import json
import re
from dataclasses import dataclass, field, replace
from datetime import date

from ..facts import figures
from .besides import Besides, name_of
from .exceptions import Books, Coming, TooMany, after_move
from .gather import NEAR, TEN_DAY, in_log, players, said_of
from .hours import NOBODY_SAYS, THREE, TWO, days_on_waivers
from .plain import Files, after, apart, dollars, plain, rows

QUIET = 2  # days without a claim before he counts as cleared (#159)
ORDER = ("trade", "waive", "claim", "conversion", "signing")
UNLESS = "if a team claims him, his old team owes $0"
SECOND = "what a new deal pays is for the second trial (#187)"
TEN_DAY_PAY = "what a 10-day deal paid is an amount of a new deal, so it's for the second trial (#187)"
GOES = "on no team"
TWICE = "they waived him twice, and owe him for both deals"
TERMS = ("status", "cap_hit", "unlikely_bonus", "min_top_up", "option", "guaranteed", "checking")
LOOSE = 3  # days between Capsheets' last day of an exception and ours. It types them by hand
PLAYER = re.compile(r"\b(?:guard|forward|center|wing|big man|player)\b", re.I)  # and not a coach or the front office


@dataclass
class Deal:
    team: str
    kind: str  # regular, two-way or 10-day
    pay: dict[str, dict[str, str]] = field(default_factory=dict)  # each season's row. Empty for a deal since the start
    about: dict[str, str] = field(default_factory=dict)  # his row in trade_facts.csv
    began: str = ""  # the day, if that was during the season
    unsure: str = ""  # why his pay isn't what the rows say any more
    new: bool = False  # signed since the start, so nobody here knows what it pays
    extended: bool = False  # later seasons can be new ones

    def moved_to(self, team: str) -> "Deal":
        return replace(self, team=team)


class Work:
    def __init__(self, start: Files, read: dict) -> None:
        self.start, self.read, self.season, self.today = start, read, read["season"], read["day"]
        self.as_of = json.loads(start["league.json"])["as_of"]
        self.money = figures(self.season) or {}
        self.names = players(start, read["log"])
        self.facts: dict[tuple, dict] = {}
        self.deals: dict[str, Deal] = {}
        self.waived: dict[str, tuple[dict, Deal]] = {}  # his last waiver, and the deal it ended
        self.years = {row["player_id"]: row["years"] for row in rows(start, "free_agents.csv")}
        about = {row["player_id"]: row for row in rows(start, "trade_facts.csv")}
        self.years |= {player: row["years"] for player, row in about.items()}
        self.dead = [row for row in rows(start, "salaries.csv") if row["status"] == "waived"]
        for row in rows(start, "salaries.csv"):
            if row["status"] != "waived" and row["season"] >= self.season:
                kind = "two-way" if row["status"] == "two-way" else "regular"
                deal = self.deals.setdefault(
                    row["player_id"], Deal(row["team"], kind, {}, about.get(row["player_id"], {}))
                )
                deal.pay[row["season"]] = row
        for player, deal in self.deals.items():
            deal.began = self._began(player, self.as_of)
        self.before = {player: deal.team for player, deal in self.deals.items()}
        for row in rows(start, "on_waivers.csv"):  # a claim can still take over a deal that ended before the start
            line = {"id": "", "team": row["team"], "day": self.as_of}
            deal = self.waived.setdefault(row["player_id"], (line, Deal(row["team"], "regular", about=row)))[1]
            deal.pay[row["season"]] = row
            deal.kind = "two-way" if row["status"] == "two-way" else "regular"
        self.besides = Besides(start, read, self.money, self.names, self.facts, self.fact)
        self.books: dict[str, Books] = {}
        self.last: dict[str, dict] = {}  # each of those teams' last move
        self.judged_again = {
            row["player_id"]
            for row in rows(start, "bonuses.csv")
            if row["season"] == self.season and row["team_part"] != "none"
        }

    def _began(self, player: str, until: str) -> str:
        """The day his deal began, by the log. A trade, a claim or an extension doesn't start a new one."""
        days = [
            line["day"]
            for line in self.read["log"]
            if line["player"] == player
            and line["day"] <= until
            and line["kind"] in ("signing", "conversion")
            and not line["words"].rstrip(".").endswith("Extension")
        ]
        return max(days, default="")

    def fact(self, line: dict, about: tuple, **found: object) -> None:
        self.facts[about] = {
            "about": list(about),
            "move": line["id"],
            "day": line["day"],
            "kind": line.get("kind", ""),
        } | found

    # Moves

    def run(self) -> None:
        lines = [line for line in self.read["log"] if line["day"] >= self.as_of]
        unlogged = self.besides.not_in_the_log(self.as_of)
        for day in sorted({line["day"] for line in lines} | {one["day"] for one in unlogged}):
            for number, one in enumerate(one for one in unlogged if one["day"] == day):
                self.only_listed(one, number)
            todays = sorted((line for line in lines if line["day"] == day), key=lambda line: ORDER.index(line["kind"]))
            trades: dict[str, list[dict]] = {}
            for line in todays:
                if line["kind"] == "trade":
                    trades.setdefault(line["id"], []).append(line)
            for _, pieces in sorted(trades.items()):
                self.trade(pieces)
            late = []
            for line in (line for line in todays if line["kind"] != "trade"):
                deal = self.deals.get(line["player"])
                came = {
                    one["kind"]
                    for one in todays
                    if (one["player"], one["team"]) == (line["player"], line["team"])
                    and one["kind"] in ("signing", "claim", "conversion")
                }
                away = not deal or deal.team != line["team"]
                if line["kind"] == "waive" and ("conversion" in came or came and away):
                    late.append(line)  # he came and was waived on one day
                else:
                    getattr(self, line["kind"])(line)
            for line in late:
                self.waive(line)
        self.ends()
        self.settle()
        for team, books in self.books.items():
            self.exceptions(team, books)

    def only_listed(self, listed: dict, number: int) -> None:
        """A trade on Hoops Rumors' list that the log doesn't have, such as one of draft rights for cash."""
        line = {"id": f"Listed {listed['day']} {number + 1}", "day": listed["day"]}
        words = ". ".join(f"{team} acquire {what}" for team, what in listed["gets"].items())
        self.fact(line, ("listed trade", line["id"]), value=None, how=words)
        self.besides.moved(line, listed, unlogged=True)

    def place(self, line: dict, player: str, deal: Deal | None) -> None:
        if deal:
            self.deals[player] = deal
            self.facts.pop(("waivers end", player), None)
        else:
            self.deals.pop(player, None)
        self.facts.pop(("contract", player), None)
        where = f"{deal.team}, {'two-way' if deal.kind == 'two-way' else 'regular'}" if deal else GOES
        self.fact(line, ("team", player), value=where, how="the NBA's log")

    def contract(self, line: dict, player: str) -> None:
        """A trade or a claim takes the whole deal along, and an extension leaves this season as it is."""
        deal = self.deals[player]
        seasons = [[season, *(row[part] for part in TERMS)] for season, row in sorted(deal.pay.items())]
        found = {"value": seasons, "how": "the deal he had at the start"}
        if deal.unsure:
            found["not_checked"] = deal.unsure
        if deal.extended:
            found["new_after"] = self.season
        if seasons:
            self.fact(line, ("contract", player), **found)

    def waive(self, line: dict) -> None:
        player, team = line["player"], line["team"]
        deal = self.deals.get(player)
        if deal and deal.team != team:
            why = f"the log says the {team} waived him, and by our count he was with {deal.team}"
            self.fact(line, ("team", player), not_checked=why)
            return
        self.place(line, player, None)
        if not deal:  # the starting point was made after this move
            return
        self.besides.gone(line, team)
        self.waived[player] = (line, deal)
        self.fact(line, ("waivers end", player), **self._waivers_end(line))
        if deal.kind == "10-day":
            self.fact(line, ("owed", team, player, self.season), not_checked=TEN_DAY_PAY)
        elif deal.kind == "regular":
            for season in sorted(deal.pay) or [self.season]:
                about = ("owed", team, player, season)
                found = {"not_checked": TWICE} if about in self.facts else self.owed(line, deal, season)
                self.fact(line, about, **found)

    def _waivers_end(self, line: dict) -> dict:
        days, why = days_on_waivers(self.start, self.read, line)
        if days is None:
            return {"not_checked": why, "one_of": [after(line["day"], one) for one in (TWO, THREE)]}
        return {"value": after(line["day"], days), "how": f"{days} days (rule S16), because {why}"}

    def claim(self, line: dict) -> None:
        player, (old, deal) = line["player"], self.waived.pop(line["player"], ({}, None))
        if not deal:
            self.place(line, player, Deal(line["team"], "regular", unsure="we don't know the deal he had"))
            self.facts[("team", player)] = self.facts[("team", player)] | {
                "value": None,
                "not_checked": f"{line['team']} claimed him, and we don't know what kind of deal he had",
            }
            self.besides.claimed(line, room=True)
            return
        for season in sorted({*deal.pay, self.season}) if deal.kind == "regular" else []:
            about = ("owed", old["team"], player, season)
            if self.facts.get(about, {}).get("not_checked") != TWICE:
                self.fact(line, about, value=0, how="a claim takes the whole deal (rule S16)")
        new = deal.moved_to(line["team"])
        self.place(line, player, new)
        self.contract(line, player)
        self.besides.claimed(line, room=self._may_have_room(line["team"]))
        if deal.kind == "regular":
            self.book(line, line["team"], {}, [(player, new)])

    def conversion(self, line: dict) -> None:
        kind = "two-way" if "Two-Way" in line["words"] else "regular"
        self.new_deal(line, kind)

    def signing(self, line: dict) -> None:
        words = line["words"].rstrip(".")
        if words.endswith("Extension"):
            if deal := self.deals.get(line["player"]):
                deal.extended = True
                self.besides.extended(line)
                self.contract(line, line["player"])
            return
        kind = "two-way" if "Two-Way" in words else "10-day" if TEN_DAY.search(words) else "regular"
        self.new_deal(line, kind)

    def new_deal(self, line: dict, kind: str) -> None:
        old = self.deals.get(line["player"])
        if old and old.kind == "10-day":  # it was over, and nothing in the log says so
            self.fact(line, ("owed", old.team, line["player"], self.season), not_checked=TEN_DAY_PAY)
        about = {"years": self.years.get(line["player"], "")}
        was = self.waived.get(line["player"])
        self.place(line, line["player"], Deal(line["team"], kind, {}, about, line["day"], SECOND, new=True))
        self.besides.signed(line, kind)
        if kind != "two-way":
            self.fact(line, ("pay", line["team"], line["player"], self.season), not_checked=SECOND)
            old_pay = dollars(was[1].pay.get(self.season, {}).get("cap_hit", "")) if was else None
            if old_pay and old_pay > self.money["full_mid_level"]:
                why = "he was let go this season from a deal above the full mid-level (S13)"
                self.fact(line, ("may lock", line["team"], "first apron"), value=None, how=why)

    def trade(self, pieces: list[dict]) -> None:
        moves = [line for line in pieces if line["player"] != "0"]
        if moves and all(self._is_on(line["player"], line["team"]) for line in moves):
            return  # the starting point was made after this trade
        teams = list(dict.fromkeys(line[side] for line in pieces for side in ("from", "team")))
        sent: dict[str, dict] = {team: {} for team in teams}
        got: dict[str, list] = {team: [] for team in teams}
        for line in moves:
            player, deal = line["player"], self.deals.get(line["player"])
            if not deal or deal.team != line["from"]:
                deal = Deal(line["from"], "regular", unsure="by our count he wasn't on the team that sent him")
                self.place(line, player, Deal(line["team"], "regular", unsure=deal.unsure))
                self.facts[("team", player)] |= {"not_checked": deal.unsure}
            else:
                new = deal.moved_to(line["team"])
                if deal.about.get("trade_bonus") not in ("0", None):
                    new.unsure = "he can get a trade bonus, and how much isn't settled"
                elif player in self.judged_again:
                    new.unsure = "his bonuses are judged again for the new team (rule M9)"
                self.place(line, player, new)
                self.contract(line, player)
            if deal.kind != "two-way":
                name = f"Made by trading {self.names[player]} to {line['team']}"
                sent[line["from"]][(name, after_a_year(line["day"]))] = deal
                got[line["team"]].append((player, self.deals[player]))
        self.besides.trade(pieces)
        for line in moves:
            two_way = self.deals[line["player"]].kind == "two-way"
            self.besides.traded(line, two_way=two_way, room=self._may_have_room(line["team"]))
        for team in teams:
            self.may_lock(pieces[0], team, list(sent[team].values()), got[team])
            self.book(pieces[0], team, sent[team], got[team])

    def may_lock(self, line: dict, team: str, sent: list[Deal], got: list[tuple[str, Deal]]) -> None:
        """Could this trade bring a hard cap? It's only a hint for a person, in case the job has none at all."""

        def pay(deal: Deal) -> int:
            return dollars(deal.pay.get(self.season, {}).get("cap_hit", "")) or 0

        went = [pay(deal) for deal in sent]
        came = [pay(deal) for _, deal in got if deal.kind != "two-way" and deal.about.get("minimum_deal") != "yes"]
        if sum(came) > sum(went):
            self.fact(line, ("may lock", team, "first apron"), value=None, how="it took back more than it sent (T1)")
        if len(went) > 1 and max(came, default=0) > max(went):
            why = "it got someone paid more than anyone it sent, so it may have combined players (T4)"
            self.fact(line, ("may lock", team, "second apron"), value=None, how=why)

    def _may_have_room(self, team: str) -> bool:
        """Could the team have used cap room? Then it's under the cap afterwards, or barely over (T6)."""
        return self.total(team)[0][0] < self.money["cap"] + self.money["matching_extra"]

    def _is_on(self, player: str, team: str) -> bool:
        return player in self.deals and self.deals[player].team == team

    def ends(self) -> None:
        """A 10-day deal lasts ten days, or until the team's third game if that is later (rule L14)."""
        for player, deal in list(self.deals.items()):
            if deal.kind != "10-day":
                continue
            line = {"id": self.facts[("team", player)]["move"], "day": deal.began}
            last, games = after(deal.began, 9), self.read["schedules"].get(deal.team)
            if games and len(left := [day for day in games if day >= deal.began]) >= 3:
                last = max(last, left[2])
            if self.today <= last:
                continue
            self.place(line, player, None)
            no_schedule = "" if games else "we couldn't read if his team had played three games"
            self.besides.gone(line | {"player": player}, deal.team, no_schedule)
            self.fact(line, ("owed", deal.team, player, self.season), not_checked=TEN_DAY_PAY)
            if not games:
                self.facts[("team", player)]["not_checked"] = no_schedule

    # What a waived player is owed (rule S17)

    def owed(self, line: dict, deal: Deal, season: str) -> dict:
        row, on_waivers = deal.pay.get(season, {}), days_on_waivers(self.start, self.read, line)[0]
        if season > self.season:
            until = re.search(r"until (\d{4}-\d\d-\d\d)", row["guaranteed"])
            if until and line["day"] >= after(until[1], -(on_waivers or THREE)):
                return {"not_checked": "that season may have become guaranteed by the day he was waived"}
            option = row["option"].startswith("team") and "picked up" not in row["option"]
            if option or re.match(r"no\b(?! reported)", row["guaranteed"]):
                return {"value": 0, "how": "that season wasn't guaranteed"}
            most = dollars(row["cap_hit"])
            return {"not_checked": "he can have given up some of it, or it can be stretched", "could_be": [0, most]}
        old = [one for one in self.dead if (one["team"], one["player_id"]) == (deal.team, line["player"])]
        if any(one["season"] == season for one in old):
            return {"not_checked": "his team already owed him for an earlier deal"}
        opens, ends = self.money["regular_season_starts"], self.money["regular_season_ends"]
        begins = max(opens, deal.began)
        whole, length = apart(ends, opens) + 1, apart(ends, begins) + 1
        days = min(max((date.fromisoformat(after(line["day"], TWO)) - date.fromisoformat(begins)).days + 1, 0), length)
        minimums, years = self.money["full_minimum_by_years"], deal.about.get("years", "")
        own = minimums[min(int(years), 10)] if years.isdecimal() else None
        charge = dollars(row["cap_hit"]) if row else None
        known = charge is not None and not deal.unsure
        if (
            not known
        ):  # a deal since the starting point. If it's at the minimum, the days and his years give the amounts
            if own is None or not deal.new:
                return {"not_checked": deal.unsure or "we don't know what he was paid"}
            charge, pay = round_half(min(own, minimums[2]) * length, whole), round_half(own * length, whole)
        else:
            charge -= dollars(deal.about.get("likely_bonus", "")) or 0
            one_year = len(deal.pay) == 1 and deal.about.get("minimum_deal") == "yes"
            short = one_year and abs(charge - round_half(minimums[2] * length, whole)) <= 1
            if short and own is None:
                return {"not_checked": "we don't know his years in the league, which his minimum goes by"}
            # On a one-season minimum deal the league pays what is over two years' minimum, and the days go by his own.
            pay = round_half(max(own, minimums[2]) * length, whole) if short else charge
        # Someone waived after 5 p.m. ET spends a third day on waivers.
        earned, late = (min(round_half(pay * min(n, length), length), charge) for n in (days, days + 1))
        sure = self._guaranteed(row, charge, line["day"], on_waivers) if known else None
        printed = self._printed(deal.team, line["player"])
        if sure is not None and max(sure, late) == earned:  # he had been paid all of it
            return {"value": earned, "how": "he had been paid all of it"}
        if on_waivers:
            days, other = (days, late) if on_waivers == TWO else (days + 1, earned)
            earned = late = earned if on_waivers == TWO else late
            fits = printed is not None and any(abs(printed - amount) <= 1 for amount in (earned, other))
            if sure is not None and max(sure, earned) == earned and fits:  # only the days count, and they are known
                return {"value": earned, "how": f"{days} of {length} days, and nothing else was guaranteed"}
        most = charge if sure is None else max(sure, late)
        day_matters = not on_waivers and earned != late
        ways = [(earned, f"{days} of {length} days")]
        if not on_waivers:
            ways.append((late, f"{days + 1} of {length} days, if it was after 5 p.m."))
        for amount, how in (*ways, (most, "all that was guaranteed")):
            if printed is not None and abs(printed - amount) <= 1:
                if day_matters and amount < max(late, most):  # both of them may count two days by habit
                    return {"not_checked": f"{how}, by Capsheets, and {NOBODY_SAYS}", "could_be": [earned, most]}
                return {"value": amount, "how": f"{how}, and Capsheets prints the same"}
        found = {"could_be": [earned, most]} if known else {}
        if printed is None:
            return found | {"not_checked": "it could be more than one amount, and Capsheets doesn't print any"}
        return found | {"not_checked": f"only Capsheets has an amount, ${printed:,}, and our own math doesn't give it"}

    def _guaranteed(self, row: dict, charge: int, waived: str, on_waivers: int | None) -> int | None:
        """How much of this season was guaranteed on the day he was waived. Everyone's pay is once he is still on
        waivers on January 10, and full_pay_counts_from is for two days on them. None if nobody has said, or if it's too
        close to a date in his deal: "if he isn't waived by" and "from" a day aren't the same, and stories mix them."""
        text = row["guaranteed"]
        if after(waived, (on_waivers or TWO) - TWO) >= self.money["full_pay_counts_from"]:
            return charge
        if not on_waivers and after(waived, THREE - TWO) >= self.money["full_pay_counts_from"]:
            return None
        if until := re.search(r"until (\d{4}-\d\d-\d\d)", text):
            if waived >= after(until[1], 1):
                return charge
            if waived >= after(until[1], -(on_waivers or THREE)):
                return None
        if part := re.match(r"partly, \$([\d,]+)", text):
            return min(int(part[1].replace(",", "")), charge)
        if re.match(r"no\b(?! reported)", text):
            return 0
        return charge if re.match(r"yes\b(?! unless)", text) else None

    def _printed(self, team: str, player: str) -> int | None:
        """What Capsheets has as his dead money there, if it has one amount."""
        dead = self.read["sheets"].get(team, {}).get("dead", [])
        found = [amount for name, amount in dead if plain(name) == plain(self.names[player])]
        return found[0] if len(found) == 1 else None

    def settle(self) -> None:
        """Until he has cleared waivers, what his old team owes isn't certain, and nor is signing him."""
        for player, (line, deal) in self.waived.items():
            if not line["id"]:
                continue
            signed = any(
                one["kind"] == "signing"
                and one["player"] == player
                and (one["day"] > line["day"] or one["day"] == line["day"] and one["team"] != line["team"])
                for one in self.read["log"]
            )
            said = self.read["cleared"].get(line["id"])
            most = days_on_waivers(self.start, self.read, line)[0] or THREE
            sure = signed or self.today >= after(line["day"], most + QUIET)
            story = f"a story may say that he cleared waivers, and a person has to read it: {said}"
            if player not in self.deals:
                how = "another signing, or no claim in the log two days after his waivers ended (#159)"
                found = (
                    {"not_checked": story} if said and not sure else {"value": "yes" if sure else "not yet", "how": how}
                )
                self.fact(line, ("cleared", player), **found)
            if sure or deal.kind != "regular":
                continue
            for about, fact in self.facts.items():
                if about[:3] != ("owed", line["team"], player) or fact.get("not_checked"):
                    continue
                if said:
                    fact["not_checked"] = story
                elif fact.get("value") != 0:
                    fact["waiting"] = f"he hasn't cleared waivers yet, and {UNLESS}"

    # Trade exceptions (rules T1 to T8)

    def book(self, line: dict, team: str, sent: dict, got: list[tuple[str, Deal]]) -> None:
        mine = [
            row for row in rows(self.start, "exceptions.csv") if row["team"] == team and row["season"] == self.season
        ]
        if team not in self.books:
            trade = [row for row in mine if row["exception"] == "trade" and row["status"] == "available"]
            left = {(row["detail"], row["expires"]): dollars(row["amount"]) or 0 for row in trade}
            self.books[team] = Books(left)
        books = self.books[team]
        self.last[team] = line
        got = [(player, deal) for player, deal in got if deal.kind != "two-way"]
        unsure = [(player, deal.unsure) for player, deal in got if deal.unsure]
        unsure += [(name, deal.unsure) for (name, _), deal in sent.items() if deal.unsure]
        for name, deal in ((name, deal) for (name, _), deal in sent.items()):
            row = deal.pay.get(self.season, {"guaranteed": "yes"})
            if line["day"] < self.money["full_pay_counts_from"] and not re.match(
                r"yes\b(?! unless)", row["guaranteed"]
            ):
                unsure.append((name, "only what was guaranteed counts for matching until January (rule L2)"))
        for who, deal in [*((name, deal) for (name, _), deal in sent.items()), *got]:
            if deal.about.get("rookie_extension") == "yes":
                unsure.append((who, "his rookie extension counts in another way for his new team (rule L12)"))
        injured = {row.get("injured_player") for row in mine if row["exception"] == "disabled player"} - {"", None}
        injured = tuple(f"Made by trading {self.names.get(player, player)} to " for player in injured)
        unsure += [
            (name, "he may leave no trade exception, because the team got one for his injury (rule L15)")
            for name, _ in sent
            if name.startswith(injured)
        ]
        if unsure and not books.why_not:
            who, why = unsure[0]
            could = ", ".join(name for name, _ in sent)
            books.why_not = f"{self.names.get(who, who)}: {why}" + (f". It could be: {could}" if could else "")
        if books.why_not:
            return
        salary = {key: dollars(deal.pay[self.season]["cap_hit"]) for key, deal in sent.items()}
        coming = [
            Coming(dollars(deal.pay[self.season]["cap_hit"]) or 0, deal.about.get("minimum_deal") == "yes")
            for _, deal in got
        ]
        if None in salary.values():
            books.why_not = "a player in it has no pay in our data"
            return
        low, high = self.total(team)
        if low[0] < self.money["cap"]:
            books.why_not = "the team may have used cap room, which would end its exceptions (rule M7)"
            return
        # What a new deal pays can decide if the team is over an apron. Then both are tried.
        aprons = (self.money["first_apron"], self.money["second_apron"])
        could_be = [pay for pay in (low[1], *(apron + 1 for apron in aprons), high[1]) if low[1] <= pay <= high[1]]
        cases = sorted({tuple(pay > apron for apron in aprons) for pay in could_be})
        names = ("full mid-level", "room mid-level", "bi-annual")
        others = [
            dollars(row["amount"]) or 0 for row in mine if row["exception"] in names and row["status"] == "available"
        ]
        # One for an injured player can also take someone in by trade or claim. Who fits in it is more than his pay, so
        # it only makes one more way possible.
        others += [
            (dollars(row["amount"]) or 0) + self.money["injured_player_extra"]
            for row in mine
            if row["exception"] == "disabled player" and row["status"] == "available"
        ]
        tried = [Books(books.start, books.ways) for _ in cases]
        try:
            for (over_first, over_second), one in zip(cases, tried, strict=True):
                after_move(
                    one,
                    salary,
                    coming,
                    others,
                    line["day"],
                    bigger=not over_first,
                    combine=not over_second,
                    extra=self.money["matching_extra"],
                    step=self.money["bigger_matching_extra"],
                )
        except TooMany:
            books.why_not = "there are too many ways to match the players"
            return
        works = [one for one in tried if not one.why_not]
        if not works:
            books.why_not = tried[0].why_not
            return
        books.ways = list({tuple(sorted(way.items())): way for one in works for way in one.ways}.values())

    def total(self, team: str) -> tuple[tuple[int, int], tuple[int, int]]:
        """The least and the most a team can have for the cap and for the aprons after the move. What a new deal pays
        isn't known here, and during the season it's rarely more than the full mid-level."""
        here = [deal for deal in self.deals.values() if deal.team == team and deal.kind != "two-way"]
        mine = [deal.pay[self.season] for deal in here if self.season in deal.pay]
        mine += [row for row in self.dead if row["team"] == team and row["season"] == self.season]
        for about, fact in self.facts.items():
            if about[0] == "owed" and about[1] == team and about[3] == self.season:
                mine.append({"cap_hit": str(fact.get("value") or 0), "unlikely_bonus": "0", "min_top_up": "0"})
        cap = sum(dollars(row["cap_hit"]) or 0 for row in mine)
        aprons = cap + sum((dollars(row["unlikely_bonus"]) or 0) + (dollars(row["min_top_up"]) or 0) for row in mine)
        unknown = sum(
            bool(deal.unsure) or dollars(deal.pay.get(self.season, {}).get("cap_hit", "")) is None for deal in here
        )
        more = unknown * self.money["full_mid_level"]
        return (cap, aprons), (cap + more, aprons + more)

    def exceptions(self, team: str, books: Books) -> None:
        """Keep the ways that fit Capsheets' list, and write down what is new or changed if one is left."""
        line, ways = self.last[team], books.ways
        about = ("trade exceptions", team)
        if books.why_not:
            self.fact(line, about, not_checked=books.why_not)
            return
        how = "our own math, and only one way works"
        if len(ways) > 1:
            sheet = self.read["sheets"].get(team)
            if not sheet or not self._caught_up(team, sheet):
                self.fact(line, about, not_checked="it could be several ways, and Capsheets doesn't show the trade yet")
                return
            new = {key for way in ways for key in way if key not in books.start}
            ways = [way for way in ways if self._fits(way, books.start, new, sheet["exceptions"])]
            how = "our own math, and Capsheets prints the same"
            if len(ways) != 1:
                why = "none of the ways we can work out is" if not ways else "more than one way we can work out is"
                self.fact(line, about, not_checked=f"{why} what Capsheets prints")
                return
            if new and not any(key in new for key in ways[0]):
                self.fact(line, about, not_checked="there could be a new one, and Capsheets doesn't print any")
                return
        self.fact(line, about, value="worked out", how=how)
        for key, amount in ways[0].items():
            if books.start.get(key) != amount:
                self.fact(line, ("trade exception", team, *key), value=amount, how=how)

    def _caught_up(self, team: str, sheet: dict) -> bool:
        """Does the page have the players who came and not the ones who left?"""
        there = {plain(name) for name in sheet["players"]}
        moved = [player for (kind, player), fact in self._teams() if fact["kind"] in ("trade", "claim")]
        here = [player for player in moved if self._is_on(player, team) and self.deals[player].kind != "two-way"]
        gone = [player for player in moved if self.before.get(player) == team and not self._is_on(player, team)]
        return all(plain(self.names[one]) in there for one in here) and not any(
            plain(self.names[one]) in there for one in gone
        )

    def _teams(self) -> list[tuple[tuple, dict]]:
        return [(about, fact) for about, fact in self.facts.items() if about[0] == "team"]

    def _fits(self, way: dict, start: dict, new: set, printed: list[list]) -> bool:
        """new has every exception that could have been made. Names aren't used for those, because Capsheets has put a
        new one under the wrong player before."""
        for ends in {key[1] for key in new}:
            mine = sorted(amount for key, amount in way.items() if key in new and key[1] == ends)
            if mine != sorted(amount for _, last, amount in printed if apart(last, ends) <= LOOSE):
                return False
        for (detail, ends), amount in way.items():
            if (detail, ends) not in start or ends < self.today:
                continue
            maker = plain(re.sub(r" to [A-Z]{3}$", "", detail.removeprefix("Made by trading ")))
            theirs = [left for name, last, left in printed if plain(name) == maker and apart(last, ends) <= LOOSE]
            if amount != start[(detail, ends)]:
                if theirs != ([amount] if amount else []):
                    return False
            elif theirs and theirs[0] < amount:
                return False
        return True


def round_half(top: int, bottom: int = 1) -> int:
    return (2 * top + bottom) // (2 * bottom)


def after_a_year(day: str) -> str:
    year, rest = int(day[:4]) + 1, day[4:]
    return f"{year}{'-02-28' if rest == '-02-29' else rest}"


def outside_log(read: dict, names: dict[str, str]) -> list[dict]:
    """Stories about a move that the log doesn't have within four days."""
    found = []
    for story in read["stories"]:
        words = story["sentence"] or story["title"]
        said = {player: said_of(words, names[player]) for player in story["players"]}
        missing = [
            player for player, kinds in said.items() if kinds and not in_log(read["log"], player, story["day"], kinds)
        ]
        about = {key: story[key] for key in ("where", "team", "title", "link", "day", "sentence")}
        nobody = not story["players"] and (story["where"] != "team" or PLAYER.search(story["sentence"]))
        if missing or nobody or story.get("unknown"):
            found.append(
                about
                | {"players": {one: sorted(said[one]) for one in missing}, "names": [names[one] for one in missing]}
                | {"unknown": bool(nobody or story.get("unknown"))}  # does it have someone we can't name?
            )
    return found


def work_out(start: Files, read: dict) -> dict:
    """Every move and fact since the starting point, as plain data."""
    if not read["log"]:
        return {"start": json.loads(start["league.json"])["as_of"], "moves": None, "facts": [], "outside_log": []}
    work = Work(start, read)
    work.run()
    moves = {}
    for line in read["log"]:
        if line["day"] >= work.as_of:
            one = moves.setdefault(
                line["id"],
                {
                    "id": line["id"],
                    "day": line["day"],
                    "kind": line["kind"],
                    "words": [],
                    "players": [],
                    "teams": [],
                    "where": ["the NBA's log"],
                }
                | {part: line[part] for part in ("logged",) if part in line},
            )
            one["words"].append(line["words"])
            one["players"].append(line["player"])
            one["teams"] += [line[side] for side in ("team", "from") if side in line]
            for story in read["stories"]:
                if line["player"] in story["players"] and apart(story["day"], line["day"]) <= NEAR:
                    one["where"].append(story["link"])
    for one in moves.values():
        one["where"] = list(dict.fromkeys(one["where"]))
    facts = [fact | {"name": _name(fact["about"], work.names)} for fact in work.facts.values()]
    return {
        "start": work.as_of,
        "today": work.today,
        "moves": list(moves.values()),
        "facts": facts,
        "outside_log": outside_log(read, work.names),
        "open_picks": work.besides.open_picks(),
    }


def _name(about: list, names: dict[str, str]) -> str:
    return name_of(about) or next((names[part] for part in about[1:3] if part in names), "")
