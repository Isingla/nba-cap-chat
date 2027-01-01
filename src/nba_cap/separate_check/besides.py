"""What a move changes besides the contract: picks, draft rights, holds, the days in trade_facts.csv, and an extension
of a rookie deal that hasn't started. Work calls this for every move, in order."""

from collections.abc import Callable, Mapping

from . import trades, waits
from .picks import Picks, at_the_start, in_words
from .plain import Files, after, apart, plain, rows

NO_LIST = "Hoops Rumors' list of trades couldn't be read, and the log never names a pick"
NOT_THERE = "this trade isn't on Hoops Rumors' list of trades, and the log never names a pick"
REPORTED = "Hoops Rumors' list doesn't have this trade as official yet"
NAMES_NONE = "the log says draft consideration, and Hoops Rumors' list names no pick or draft rights"
NO_DEAL = "no deal"
NOBODY = "nobody"
NEAR = 2  # days between the list's day for a trade and the log's
EXTENSION = ("starts", "first_pay", "total", "seasons", "most_this_season")
LATER_MONTHS = (6, 12)  # rule T12
UNPAID = "what it pays is for the second trial (#187)"


class Besides:
    def __init__(
        self,
        start: Files,
        read: dict,
        money: Mapping,
        names: Mapping[str, str],
        facts: dict[tuple, dict],
        fact: Callable,
    ) -> None:
        """facts is everything worked out so far, and fact adds one to it."""
        self.read, self.money, self.names, self.facts, self.fact = read, money, names, facts, fact
        self.season = read["season"]
        self.teams = trades.teams_by_name(rows(start, "teams.csv"))
        self.listed = list(read.get("trades") or [])
        self.picks: Picks = at_the_start(start)
        self.held = dict(self.picks.holds)
        self.deals = {row["player_id"]: dict(row) for row in rows(start, "trade_facts.csv")}
        self.rights = {row["player_id"]: dict(row) for row in rows(start, "draft_rights.csv")}
        self.away = {row["player_id"]: row.get("traded_away_by", "") for row in rows(start, "free_agents.csv")}
        self.away |= {row["player_id"]: row["traded_away_by"] for row in self.rights.values()}
        self.extensions = {row["player_id"]: dict(row) for row in rows(start, "rookie_extensions.csv")}
        self.came = [(row["player_id"], row["team"], row["traded_to"]) for row in rows(start, "last_trades.csv")]
        self.waived: dict[str, dict] = {}
        self.unpaid: set[str] = set()  # players with an extension since the start, so nobody here knows what it pays
        self.known = {plain(name) for name in names.values()}
        self.holds: dict[str, set[str]] = {}
        for row in rows(start, "holds.csv"):
            if row["season"] == self.season and row["player_id"]:
                self.holds.setdefault(row["player_id"], set()).add(row["team"])

    # Trades

    def not_in_the_log(self, as_of: str) -> list[dict]:
        """The official trades on the list that the log doesn't have."""
        logged: dict[str, list[dict]] = {}
        for line in self.read["log"]:
            if line["kind"] == "trade":
                logged.setdefault(line["id"], []).append(line)
        seen = [id(one) for pieces in logged.values() if (one := self._on_the_list(pieces)[0])]
        return [one for one in self.listed if as_of < one["day"] <= self.read["day"] and id(one) not in seen]

    def _on_the_list(self, pieces: list[dict]) -> tuple[dict | None, str]:
        """The list's words for a trade in the log, or why they can't be used."""
        if self.read.get("trades") is None:
            return None, NO_LIST
        got: dict[str, list[str]] = {line[side]: [] for line in pieces for side in ("team", "from")}
        for line in pieces:
            if line["player"] != "0":
                got[line["team"]].append(self.names[line["player"]])
        same = [one for one in self.listed if trades.same_trade(one, got, self.teams)]
        official = [one for one in same if one["day"] and apart(one["day"], pieces[0]["day"]) <= NEAR]
        if len(official) == 1:
            return official[0], ""
        return None, REPORTED if any(not one["day"] for one in same) else NOT_THERE

    def trade(self, pieces: list[dict]) -> None:
        """The picks and the draft rights in a trade that the log has."""
        listed, why = self._on_the_list(pieces)
        unnamed = {(line["from"], line["team"]) for line in pieces if line["player"] == "0"}
        for giver, taker in sorted(unnamed):
            self.picks.log_says(giver, taker)
        if not listed:
            self._open(pieces[0], unnamed, why)
            return
        known = self.moved(pieces[0], listed)
        self._open(pieces[0], unnamed - known, NAMES_NONE)

    def moved(self, line: dict, listed: dict, **extra: object) -> set[tuple[str, str]]:
        """Do what the list says. Gives back who sent something to whom. What can't be read is opened at the end, so
        that it doesn't put the picks the same trade names in doubt."""
        teams = {self.teams[name]: words for name, words in listed["gets"].items() if name in self.teams}
        known: set[tuple[str, str]] = set()
        late = []
        for taker, words in teams.items():
            others = [team for team in teams if team != taker]
            found = trades.what_moved(words, taker, self.teams, self.known)
            before = dict(self.picks.facts)
            whys = [f'it says "{one}"' for one in found["unclear"]]
            whys += [why for one in found["picks"] if (why := self.picks.give(one, others, taker))]
            whys += [
                why for one in found["swaps"] if (why := self.picks.swap(one["mine"], one["theirs"], others, taker))
            ]
            for pick, fact in self.picks.facts.items():
                if before.get(pick) is not fact:
                    known.add((fact["giver"], taker))
                    self.fact(
                        line,
                        ("pick", *pick),
                        **fact,
                        **extra,
                        could=sorted(self.picks.could[pick]),
                        how="Hoops Rumors' list of trades",
                    )
            for one in found["rights"]:
                known |= self._rights(line, one, others, taker, **extra)
            late += [({(giver, taker) for giver in others}, why) for why in whys]
        for pairs, why in late:
            self._open(line, pairs, f"Hoops Rumors' list doesn't settle which pick it was: {why}")
            known |= pairs
        return known

    def _open(self, line: dict, pairs: set[tuple[str, str]], why: str) -> None:
        for giver, taker in sorted(pairs):
            could = self.picks.open(giver, taker)
            words = f"{why}. It could be any of {len(could)}"
            self.fact(line, ("picks", line["id"], giver, taker), not_checked=words)

    def open_picks(self) -> list[dict]:
        """The picks that a trade could have moved without naming them: every team that could have each one now, if an
        earlier trade left that open, and every team that could have it going by the log alone."""
        picks = self.picks
        return [
            {
                "pick": list(pick),
                "could": sorted(teams),
                "loose": pick in picks.loose,
                "by_the_log": sorted(teams | picks.unnamed.get(pick, set())),
            }
            for pick, teams in picks.could.items()
            if pick in picks.loose or teams | picks.unnamed.get(pick, set()) != self.held[pick]
        ]

    def _rights(self, line: dict, one: dict, others: list[str], taker: str, **extra: object) -> set[tuple[str, str]]:
        """Draft rights, with the hold of a first-round pick (rules P5 and M6)."""
        who = [player for player in self.rights if plain(self.names.get(player, "")) == plain(one["name"])]
        givers = [one["giver"]] if one["giver"] else others
        if len(who) != 1 or self.rights[who[0]]["team"] not in givers:
            about = ("draft rights", who[0] if len(who) == 1 else one["name"])
            why = "by our count another team had them" if len(who) == 1 else "nobody in our data has that name"
            self.fact(line, about, not_checked=why)
            return {(giver, taker) for giver in givers}
        player, row = who[0], self.rights[who[0]]
        giver, how = row["team"], "Hoops Rumors' list of trades"
        row["team"] = taker
        extra |= {"asks": True}  # the job never does these. It asks a person to
        self.fact(line, ("draft rights", player), value=taker, how=how, **extra)
        if self.away[player]:
            self.away[player] = waits.sent_away(self.away[player], giver, line["day"], rights=True)
            self._away(line, player, self.away[player], **extra)
        if giver in self.holds.get(player, ()):
            self.holds[player] = self.holds[player] - {giver} | {taker}
            how = "a hold goes along with the draft rights (rule M6)"
            self.fact(line, ("hold", player), value=sorted(self.holds[player]), how=how, **extra)
        return {(giver, taker)}

    def traded(self, line: dict, *, two_way: bool, room: bool) -> None:
        """A player in a trade. room means that his new team may have used cap room for him."""
        player = line["player"]
        if not (row := self._row(line, player)):
            return
        if row["traded_away_by"]:
            row["traded_away_by"] = waits.sent_away(row["traded_away_by"], line["from"], line["day"])
        self.came.append((player, line["from"], line["team"]))
        self._same_days(line, player, row)
        if not two_way:
            self._combine(line, player, row, room)
        if his := self.extensions.get(player):
            his["trade_bonus"] = "0"
            self._extension(line, player, "it goes along, and its trade bonus is only for the first trade (L12, T9)")

    def _row(self, line: dict, player: str) -> dict | None:
        if player not in self.deals:
            for what in ("trade date", "traded away by"):
                self.fact(line, (what, player), not_checked="we don't know what these were before the move")
            return None
        return self.deals[player]

    def _same_days(self, line: dict, player: str, row: dict) -> None:
        """A wait, a matched offer and who traded him away stay with him wherever he goes."""
        how = "it goes along with him"
        self._day(line, player, row["tradeable_from"], how)
        if row["cannot_go_to"]:
            self.fact(line, ("cannot go to", player), value=row["cannot_go_to"], how=how)
        self._away(line, player, row["traded_away_by"])

    def _day(self, line: dict, player: str, cell: str, how: str) -> None:
        about = ("trade date", player)
        if cell:
            self.fact(line, about, value=cell, how=how)
        else:
            self.fact(line, about, not_checked="we don't know the wait he had")

    def _away(self, line: dict, player: str, cell: str, **extra: object) -> None:
        about = ("traded away by", player)
        if cell:
            self.fact(line, about, value=cell, how="every trade he was in since the Finals (rule L13)", **extra)
        else:
            self.fact(line, about, not_checked="we don't know who had traded him away before")

    def _combine(self, line: dict, player: str, row: dict, room: bool) -> None:
        opens, deadline = self.money["regular_season_starts"], self.money["trade_deadline"]
        row["combine_from"] = day = waits.combined(line["day"], opens, deadline)
        about = ("combine date", player)
        if room:
            row["combine_from"] = ""
            why = "his new team may have used cap room, and then there is no wait (rule T13)"
            self.fact(line, about, not_checked=why, either=[day, waits.NONE])
        else:
            self.fact(line, about, value=day, how="two months, or the day before the deadline (rule T13)")

    def _extension(self, line: dict, player: str, how: str) -> None:
        his = self.extensions[player]
        if player in self.unpaid:
            self.fact(line, ("rookie extension", player), not_checked=UNPAID, starts=his["starts"])
            return
        said = [his[column] for column in (*EXTENSION, "trade_bonus")]
        self.fact(line, ("rookie extension", player), value=said, how=how)

    # Everything else

    def gone(self, line: dict, team: str, unsure: str = "") -> None:
        """He was waived, or his 10-day deal ended. unsure says why it may not be over yet."""
        player = line["player"]
        row = self.deals.pop(player, None)
        if unsure:
            for what in ("trade date", "combine date", "cannot go to", "traded away by"):
                self.fact(line, (what, player), not_checked=unsure)
            return
        for what in ("combine date", "cannot go to"):
            self.facts.pop((what, player), None)
        if player in self.extensions:
            why = "it stays in the file until he is claimed or signs, because a claim takes it along"
            self.fact(line, ("rookie extension", player), not_checked=why)
        self.fact(line, ("trade date", player), value=NO_DEAL, how="he has no deal")
        if not row:
            self.away[player] = ""
            self._away(line, player, "")
            return
        self.waived[player] = row
        cell = row["traded_away_by"]
        if ":rights" in cell:
            self.away[player] = ""
            why = "only his draft rights were traded, and the log doesn't say to whom"
            self.fact(line, ("traded away by", player), not_checked=why)
            return
        senders = {giver for one, giver, taker in self.came if (one, taker) == (player, team)}
        senders |= {
            one["from"]
            for one in self.read["log"]
            if (one["kind"], one["player"], one["team"]) == ("trade", player, team)
            and self.money["last_finals_ended"] < one["day"] <= line["day"]
        }
        self.away[player] = waits.let_go(cell, senders) if cell else ""
        self._away(line, player, self.away[player])

    def claimed(self, line: dict, *, room: bool) -> None:
        """A claim takes the whole deal along (rule S16), and there is a wait (T16)."""
        player = line["player"]
        row = self.waived.pop(player, None)
        if not row:
            self._row(line, player)
            return
        self.deals[player] = row
        row["traded_away_by"] = self.away.get(player, "")
        self._same_days(line, player, row)
        if row["tradeable_from"]:
            wait = waits.claimed(line["day"], self.money["regular_season_starts"])
            row["tradeable_from"], new = waits.later(row["tradeable_from"], wait)
            how = "30 days after a claim (rule T16)" if new else "the wait he had is longer than the one for a claim"
            self._day(line, player, row["tradeable_from"], how)
        self._combine(line, player, row, room)
        if player in self.extensions:
            self._extension(line, player, "it goes along with the deal")

    def signed(self, line: dict, kind: str) -> None:
        """A new deal, which ends every team's hold and its draft rights (rules M5, M6 and P5)."""
        player, old = line["player"], self.deals.get(line["player"])
        away = old["traded_away_by"] if old else self.away.get(player, "")
        row = {"traded_away_by": away, "combine_from": waits.NONE, "cannot_go_to": waits.NONE}
        two_way = kind == "two-way"
        row["tradeable_from"] = after(line["day"], 30) if two_way else waits.signed(line["day"], self.season)
        self.deals[player] = row
        if two_way and line["kind"] == "conversion":
            why = "no rule says if a deal that became a two-way deal waits as one (T11) or as a regular one"
            either = [row["tradeable_from"], waits.signed(line["day"], self.season)]
            self.fact(line, ("trade date", player), not_checked=why, either=either)
            row["tradeable_from"] = ""
        elif not two_way and (later := waits.january(self.season)) > row["tradeable_from"]:
            why = "it's later after a big raise with Bird rights (rule T11), and what it pays is for the second trial"
            self.fact(line, ("trade date", player), not_checked=why, either=[row["tradeable_from"], later])
            row["tradeable_from"] = ""
        else:
            rule = "30 days (rule T11)" if two_way else "three months, or December 15 (rules T11 and T17)"
            self._day(line, player, row["tradeable_from"], rule)
        self.fact(line, ("combine date", player), value=waits.NONE, how="nobody traded for him (rule T13)")
        if "re-signed" in line["words"]:
            row["cannot_go_to"] = ""
            why = "his team may have matched an offer (rule T14), and the log doesn't say so"
            self.fact(line, ("cannot go to", player), not_checked=why)
        else:
            self.fact(line, ("cannot go to", player), value=waits.NONE, how="a team that signs him matched no offer")
        self._away(line, player, away)
        if self.holds.pop(player, None):
            self.fact(line, ("hold", player), value=[], how="he signed, so nobody holds him any more (rule M5)")
        if player in self.rights:
            self.rights.pop(player)
            self.fact(line, ("draft rights", player), value=NOBODY, how="he signed, so they are used up (rule P5)")
        self.unpaid.discard(player)
        if self.extensions.pop(player, None):
            self.fact(line, ("rookie extension", player), value=[], how="it was part of the deal he had")

    def extended(self, line: dict) -> None:
        """An extension of a rookie deal changes how he counts in a trade (L12). Another one can bring a wait (T12)."""
        player = line["player"]
        if not (row := self._row(line, player)):
            return
        if line["words"].rstrip(".").endswith("Rookie Scale Extension"):
            first = int(self.season[:4]) + 1
            self.extensions[player] = dict.fromkeys((*EXTENSION, "trade_bonus"), "")
            about = {"starts": f"{first}-{(first + 1) % 100:02d}"}
            self.extensions[player] |= about
            self.unpaid.add(player)
            self._extension(line, player, UNPAID)
            return
        had = row["tradeable_from"]
        either = [had, *(waits.later(had, waits.months_on(line["day"], one))[0] for one in LATER_MONTHS)] if had else []
        row["tradeable_from"] = ""
        why = "six months, a year or no wait (rule T12), by how long it is and what it pays"
        self.fact(line, ("trade date", player), not_checked=why, either=list(dict.fromkeys(either)))


def name_of(about: list) -> str:
    return in_words(tuple(about[1:4])) if about[0] == "pick" else ""
