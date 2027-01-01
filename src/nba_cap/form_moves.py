"""Turn a move on a form into the move someone would have typed, for the engine's front door.

It fills in what the form leaves open and our data knows, such as the team a player is on, and says so in assumed. What
it can't fill in is a question. Every name goes on as an id or as text that can only be a name, so nothing in a name
can become a pick, cash or another move.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction

from .data import League
from .facts import draft_year, figures, season_after
from .form import DEADLINE, in_short
from .names import find
from .pick_trades import ROUNDS
from .typed import known_names, only_a_name

MOST_TEAMS, MOST_PIECES = 10, 50  # in one trade. Our own pick, so that no form can keep us busy for long
MOST_DOLLARS = 10**10  # more than all 30 teams' payrolls together
NUMBER_OF = {name: number for number, name in ROUNDS.items()}
OPTION = {"picked_up": " with his option picked up", "turned_down": " with his option turned down"}
PROTECTED = re.compile(r"(?:top[ -]?)?(\d{1,2})(?:\s*(?:-|–|to)\s*(\d{1,2}))?(?:[ -]protected)?", re.IGNORECASE)
NOT_PROTECTED = ("none", "no", "unprotected", "not protected", "no protection")
LOTTERY = re.compile(r"lottery(?:[ -]protected)?", re.IGNORECASE)


@dataclass
class Reader:
    """Reads a form's moves one after the other, for engine.answer(read=...)."""

    assumed: list[dict] = field(default_factory=list)
    number: int = 0

    def __call__(self, league: League, move: dict, pick: Callable, questions: list[dict]) -> dict | None:
        self.number += 1
        asked = len(questions)
        typed = _Move(league, pick, questions, self._assume).read(move)
        return None if len(questions) > asked else typed

    def _assume(self, what: str, used: object) -> None:
        self.assumed.append({"move": self.number, "what": what, "used": used})


@dataclass(frozen=True)
class _Move:
    league: League
    pick: Callable
    questions: list[dict]
    assume: Callable[[str, object], None]

    def read(self, move: dict) -> dict | None:
        if move["move"] == "reported":
            return {"kind": "reported", "name": move["name"]} if self._is_name(move["name"]) else None
        day = in_short(move["when"]) or None
        if day == DEADLINE:
            day = figures(self.league.season)["trade_deadline"]
        read = self._trade if move["move"] == "trade" else self._signing
        typed = read(move)
        return typed and typed | {"day": day}

    def _ask(self, typed: object, about: str, problem: str, options: list[dict] | None = None) -> None:
        question = {"asked": in_short(str(typed)), "about": about, "problem": problem, "options": options or []}
        self.questions.append(question)

    def _is_name(self, typed: str) -> bool:
        if not typed.strip():
            self._ask("a player", "player", "has no name")
        elif not only_a_name(typed.strip()):
            self._ask(typed, "player", "isn't a player's name we can read. Type only his name")
        else:
            return True
        return False

    def _team(self, typed: str) -> str | None:
        """The one team with this name, or None after asking."""
        if len(typed) > 60:
            self._ask(typed, "team", "not found")
            return None
        return next(iter(self.pick(typed, "team", known_names(self.league)[0])), None)

    def _full_name(self, team: str) -> str:
        return self.league.teams[team].full_name

    def _dollars(self, dollars: int) -> bool:
        if 0 <= dollars <= MOST_DOLLARS:
            return True
        self._ask(dollars, "amount", "isn't an amount we can read. Use whole dollars")
        return False

    # Trades

    def _trade(self, move: dict) -> dict | None:
        sides = move["sides"]
        if len(sides) < 2:
            self._ask("the trade", "trade", "needs at least two teams. Say who sends what")
            return None
        if len(sides) > MOST_TEAMS or sum(len(side["sends"]) for side in sides) > MOST_PIECES:
            return self._too_big()
        named = {number: self._team(side["team"]) for number, side in enumerate(sides) if side["team"].strip()}
        players = [piece["player"] for side in sides for piece in side["sends"] if "player" in piece]
        if not all(map(self._is_name, players)) or not all(named.values()):
            return None
        takers = {piece["to"]: None for side in sides for piece in side["sends"] if piece["to"].strip()}
        takers = {typed: self._team(typed) for typed in takers}
        if not all(takers.values()):
            return None
        teams = []
        for number, side in enumerate(sides):
            others = {team for other, team in named.items() if other != number} if len(sides) == 2 else set()
            gets = set(takers.values()) - set(named.values())
            only_gets = next(iter(gets)) if not side["sends"] and len(gets) == 1 else None
            if not (team := named.get(number) or only_gets or self._whose(side["sends"], others)):
                return None
            teams.append(team)
        if len(set(teams)) == 1:
            self._ask(
                self._full_name(teams[0]), "team", "is on every side of this trade. Say which other team is in it"
            )
            return None
        sent = [(team, side["sends"]) for team, side in zip(teams, sides, strict=True)]
        if len(sides) > 2:  # a team's players can be on two sides if nobody said who sends them
            sent = [(team, [piece for one, sends in sent if one == team for piece in sends]) for team in dict(sent)]
        sent += [(team, []) for team in dict.fromkeys(takers.values()) if team not in teams]  # it only gets something
        if len(sent) > MOST_TEAMS:
            return self._too_big()
        return {"kind": "trade", "sends": [(team, self._pieces(team, sends, takers)) for team, sends in sent]}

    def _too_big(self) -> None:
        problem = f"is too big. We check up to {MOST_TEAMS} teams and {MOST_PIECES} players, picks and amounts"
        self._ask("the trade", "trade", problem)

    def _whose(self, sends: list[dict], others: set[str]) -> str | None:
        """The team that has all of this, when nobody said which one it is. None after asking."""
        people = [piece for piece in sends if "player" in piece]
        if not people:
            what = "one side" if not sends else "a pick or cash"
            self._ask(what, "team", "has no team with it. Say which team sends it" if sends else "has no team")
            return None
        everyone = known_names(self.league)[1]
        could: list[dict[str, list[str]]] = []  # for each name, the players it can mean by team
        for piece in people:
            name, by_team = piece["player"], {}
            fits = find(name, everyone)[0]
            if not fits:
                self.pick(name, "player", everyone)  # asks, with close spellings
                return None
            signed = {player: held.team for player in fits if (held := self.league.contract(player))}
            rights = {player: held.team for player in fits if (held := self.league.draft_rights.get(player))}
            for player, team in (rights if piece["what"] == "draft_rights" else signed or rights).items():
                by_team.setdefault(team, []).append(player)
            if not by_team and piece["what"] == "draft_rights":
                self._ask(
                    name, "draft rights", "has no draft rights that we know a team holds. Say which team sends them"
                )
                return None
            if not by_team:
                self._ask(name, "player", "isn't on a team, so he can't be traded", self._options(fits))
                return None
            could.append({team: his for team, his in by_team.items() if team not in others} or by_team)
        together = set.intersection(*map(set, could))
        enough = {team for team in together if len({one for his in could for one in his[team]}) >= len(could)}
        together = enough or together  # two names that only fit one man aren't two players
        sole = next(iter(together)) if len(together) == 1 else None
        if sole and any(len(by_team) == 1 for by_team in could):
            self.assume("team", {"id": sole, "name": self._full_name(sole)})
            return sole
        if not together:
            names = ", ".join(piece["player"] for piece in people)
            self._ask(names, "player", "aren't on one team together. Say which team sends each of them")
            return None
        # Every name fits players on more than one team. If only one team has them all it's likely that one, not surely
        his = [player for team, them in could[0].items() if sole or team in together for player in them]
        self.pick(people[0]["player"], "player", {player: everyone[player] for player in his})
        if sole:
            self.questions[-1]["likeliest"] = could[0][sole][0] if len(could[0][sole]) == 1 else None
        return None

    def _options(self, players: list[str]) -> list[dict]:
        everyone = self.league.players
        return [{"id": player, "name": everyone[player].name, "team": None} for player in players]

    def _pieces(self, team: str, sends: list[dict], takers: dict[str, str]) -> list[str]:
        typed = []
        for piece in sends:
            taker = takers.get(piece["to"])
            if taker == team:
                self._ask(piece["to"], "team", "can't send something to itself. Say who gets it")
                continue
            if text := self._piece(team, piece):
                typed.append(text + f" to {taker}" * bool(taker))
        return typed

    def _piece(self, team: str, piece: dict) -> str | None:
        what = piece["what"]
        if what == "player":
            return piece["player"].strip() + OPTION.get(piece["option"], "")
        if what == "draft_rights":
            return f"draft rights to {piece['player'].strip()}"
        if what == "cash":
            return self._cash(piece["dollars"])
        if not self._year(team, piece["year"], piece["round"]):
            return None
        pick = f"{piece['year']} {piece['round']}"
        return f"{pick} swap" if what == "swap" else self._pick(pick, piece)

    def _cash(self, dollars: int) -> str | None:
        if not self._dollars(dollars):
            return None
        return f"${dollars:,}" if dollars else "cash"

    def _year(self, team: str, year: int, round_: str) -> bool:
        """Whether the draft is known. If not, it asks, with the picks the team has in that round."""
        if _is_year(year):
            return True
        if year:
            self._ask(year, "pick", "isn't a year we can read. Write it like 2029")
            return False
        drafts, number = self.league.picks, NUMBER_OF[round_]
        has = [p for p in drafts if (p.owner, p.round) == (team, number) and p.year >= draft_year(self.league.season)]
        options = [
            {"id": f"{p.team} {p.year} {round_}", "name": f"{p.year} {round_} from the {self._full_name(p.team)}"}
            for p in sorted(has, key=lambda p: (p.year, p.team))
        ]
        self._ask(f"a {round_}", "pick", "doesn't say which year", options)
        return False

    def _pick(self, pick: str, piece: dict) -> str | None:
        if of := piece["of"].strip():
            if not (team := self._team(of)):
                return None
            pick += f" from {team}"
        protected = piece["protected"].strip()
        if protected and protected.lower() not in NOT_PROTECTED:
            places = PROTECTED.fullmatch(protected)
            if not places and not LOTTERY.fullmatch(protected):
                self._ask(protected, "pick", 'isn\'t protection we can read. Write it like "1-4" or "lottery"')
                return None
            if not places:
                pick += " lottery protected"
            elif places[2]:
                pick += f" protected {places[1]}-{places[2]}"
            else:
                pick += f" top-{places[1]} protected"
        then = piece["then"]
        if not self._then_fits(then):
            return None
        if then["what"] in NUMBER_OF:
            if not _is_year(then["year"]):
                self._ask(f"then a {then['what']}", "pick", "doesn't say which year we can read. Write it like 2030")
                return None
            return f"{pick}, then {then['year']} {then['what']}"
        if then["what"] == "cash":
            cash = self._cash(then["dollars"])
            return cash and f"{pick}, then {cash}"
        return f"{pick}, then nothing" if then["what"] else pick

    def _then_fits(self, then: dict) -> bool:
        """Whether what comes after the protection is one thing. If not, it asks."""
        what, said = then["what"], {"a year": then["year"], "an amount": then["dollars"]}
        said.pop("a year" if what in NUMBER_OF else "an amount" if what == "cash" else "", None)
        extra = [name for name, value in said.items() if value]
        if not extra:
            return True
        problem = f"has both {'a ' * (what in NUMBER_OF)}{what} and {extra[0]}. Say which one it is"
        if not what:
            problem = f"has {extra[0]}, but doesn't say what the pick turns into. Say a first, a second or cash"
        self._ask("what comes after the protection", "pick", problem)
        return False

    # Signings

    def _signing(self, move: dict) -> dict | None:
        name = self._is_name(move["player"])
        if not move["team"].strip():
            self._ask("the signing", "team", "doesn't say which team signs him")
        team = move["team"].strip() and self._team(move["team"])
        if not name or not team or not self._dollars(move["dollars"]):
            return None
        pay, dollars = move["pay"], move["dollars"]
        if (pay == "amount") != bool(dollars):
            problem = "has to be more than $0" if pay == "amount" else f"doesn't go with pay that is the {pay}"
            self._ask(f"${dollars:,}", "salary", problem.replace("_", "-"))
            return None
        seasons, last = move["seasons"], max(move["not_guaranteed"], default=0)
        if pay == "amount" and move["dollars_for"] == "all_seasons" and not seasons:
            self._ask(f"${dollars:,}", "seasons", "is for the whole deal, but it doesn't say how many seasons that is")
            return None
        if seasons == 1 and move["raise"]:
            self._ask(f"{move['raise']}%", "raise", "needs a season after this one, and this deal has one season")
            return None
        if not seasons and pay != "most":  # the shortest deal that has everything they said
            seasons = max(2 if move["option"] != "none" or move["raise"] else 1, min(last, 99))
            self.assume("seasons", seasons)
        if move["not_guaranteed"] and not (1 <= min(move["not_guaranteed"]) and last <= min(seasons or 99, 99)):
            self._ask("not guaranteed", "guarantee", f"is about a season that this deal of {seasons} doesn't have")
            return None
        salary: int | str = {"amount": dollars, "two_way": "two-way"}.get(pay, pay)
        if pay == "amount" and move["dollars_for"] == "all_seasons" and seasons != 1:
            if not (salary := _first_season(dollars, seasons, move["raise"])):
                self._ask(f"${dollars:,}", "salary", "can't be split over those seasons with that raise")
                return None
            self.assume("salary", salary)
        when = self.league.season
        guaranteed = []
        for number in range(1, last + 1):
            if number in move["not_guaranteed"]:
                guaranteed.append((when, "no"))
            when = season_after(when)
        typed = {"kind": "sign", "team": team, "player": move["player"].strip(), "salary": salary}
        typed |= {"seasons": seasons or None, "raise": move["raise"], "option": move["option"] != "none"}
        return typed | {"guaranteed": guaranteed}


def _is_year(year: int) -> bool:
    return 2000 <= year <= 2099


def _first_season(total: int, seasons: int, raise_percent: int) -> int | None:
    """This season's pay, from what the whole deal pays. A raise is a percent of the first season's pay (rule S10)."""
    shares = sum(1 + Fraction(raise_percent * i, 100) for i in range(seasons)) if 0 < seasons < 100 else 0
    return int(total / shares) if shares > 0 else None
