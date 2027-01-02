"""Plant mistakes in the rules list and confirm its check catches them."""

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "checks"))

import rules  # noqa: E402

URL = "https://example.com/cba.html"


def rule(number: int, status: str) -> dict:
    return {
        "id": f"T{number}",
        "name": "A made-up rule",
        "kind": "trade date",
        "status": status,
        "season": "2026-27",
        "summary": "Wait thirty days.",
        "why": "Rare",
        "quotes": [{"text": f"a player’s wait is {number} days", "url": URL}],
        "sources": [{"name": "CBA", "url": URL}],
        "second_check": {"result": "agrees", "date": "2026-12-29"},
        "explanation": {"text": "He has to wait thirty days.", "compared": "2027-01-01"},
    }


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root)
        self.copies = self.root / "copies"
        self.copies.mkdir()
        statuses = ["now"] * 64 + ["later"] * 9 + ["skip"] * 12
        self.good = [rule(n, status) for n, status in enumerate(statuses, 1)]
        # The copy has straight quotes and a word split over two lines, like the league's PDFs.
        self.source = " ".join(f"a player's wait is {n} da-\nys" for n in range(1, 86))
        self.save_copy(self.source)
        self.save(self.good)
        rules.record(self.root, self.copies)

    def save_copy(self, text: str) -> None:
        (self.copies / "cba.txt").write_text(text)
        (self.copies / "copies.json").write_text(json.dumps({URL: {"file": "cba.txt", "saved": "2026-12-29"}}))

    def save(self, listed: list[dict], page: bool = True) -> None:
        (self.root / "rules").mkdir(exist_ok=True)
        (self.root / "rules" / "rules.json").write_text(json.dumps({"rules": listed}))
        (self.root / "rules" / "scorecard.json").write_text(json.dumps({"calls": []}))
        if page:
            rules.write_page(self.root)

    def problems_after(self, change) -> str:
        listed = copy.deepcopy(self.good)
        change(listed)
        self.save(listed, page=False)
        return "\n".join(rules.problems(self.root))

    def test_good_list_passes(self):
        self.assertEqual(rules.problems(self.root), [])

    def test_catches_missing_parts(self):
        for field in ["id", "name", "kind", "status", "season", "summary", "quotes", "sources", "second_check"]:
            for change in (lambda r, f=field: r[0].pop(f), lambda r, f=field: r[0].update({f: ""})):
                with self.subTest(field):
                    self.assertIn(field.rstrip("s"), self.problems_after(change))

    def test_catches_bad_values(self):
        for change, message in [
            (lambda r: r[0].update(season="2026-28"), "season"),
            (lambda r: r[0].update(season=2026), "season"),
            (lambda r: r[0]["sources"][0].update(url="https://"), "link"),
            (lambda r: r[0]["sources"][0].update(url=None), "link"),
            (lambda r: r[0].update(kind="other"), "kind"),
            (lambda r: r[0].update(status="soon"), "status"),
            (lambda r: r[0]["sources"][0].update(url="cbaguide.com"), "link"),
            (lambda r: r[0]["sources"].append({"name": "Blog", "url": ""}), "link"),
            (lambda r: r[0]["quotes"][0].update(url="https://example.com/other"), "sources"),
            (lambda r: r[0]["quotes"][0].update(text=" "), "quote"),
            (lambda r: r[1].update(id="T1"), "used twice"),
            (lambda r: r[0].update(status="later"), "63 now"),
            (lambda r: r.pop(), "12 skip"),
            (lambda r: r[64].pop("why"), "why"),
            (lambda r: r[0].update(summary="See T99."), "T99"),
            (lambda r: r[0].update(second_check={"result": "agrees"}), "second_check"),
            (lambda r: r[0].update(second_check={"result": "not done"}), "second_check"),
        ]:
            with self.subTest(message):
                self.assertIn(message, self.problems_after(change))

    def test_no_quote_needs_a_reason(self):
        listed = copy.deepcopy(self.good)
        listed[0].update(quotes=[], no_quote="In no official text we found")
        self.save(listed)
        self.assertEqual(rules.problems(self.root), [])

    def test_changed_quote_must_be_matched_again(self):
        found = self.problems_after(lambda r: r[0]["quotes"][0].update(text="a player’s wait is 2 weeks"))
        self.assertIn("T1", found)
        self.assertIn("not matched", found)

    def test_quote_that_is_not_in_the_source_is_never_recorded(self):
        listed = copy.deepcopy(self.good)
        listed[0]["quotes"][0]["text"] = "a player’s wait is 2 weeks"
        self.save(listed)
        self.assertIn("T1", "\n".join(rules.record(self.root, self.copies)))
        self.assertIn("not matched", "\n".join(rules.problems(self.root)))

    def test_quote_with_no_copy_needs_a_reason(self):
        listed = copy.deepcopy(self.good)
        other = "https://example.com/news"
        listed[0]["sources"].append({"name": "News", "url": other})
        listed[0]["quotes"].append({"text": "a release", "url": other})
        self.save(listed)
        self.assertIn("not matched", "\n".join(rules.problems(self.root)))
        listed[0]["quotes"][1]["unmatched"] = "The page can't be saved from here"
        self.save(listed)
        self.assertEqual(rules.problems(self.root), [])

    def test_quote_with_a_saved_copy_cannot_skip_matching(self):
        made_up = {"text": "a made-up quote", "unmatched": "Couldn't save it"}
        self.assertIn("saved copy", self.problems_after(lambda r: r[0]["quotes"][0].update(made_up)))

    def test_our_own_call_needs_both_sides_and_an_agreeing_second_check(self):
        def lean(**change):
            good = {
                "id": "T1-two-groups",
                "question": "Can it be done twice?",
                "leans": "legal",
                "for": [{"text": "A site says so", "url": URL}],
                "against": [{"text": "No real trade shows it"}],
                "would_settle": "A real trade",
                "second_check": {"leans": "legal", "date": "2026-12-30", "note": "Probably"},
                "agreed": None,
            }
            return lambda listed: listed[0].update(leans=[good | change])

        self.assertNotIn("lean", self.problems_after(lean()))
        for change, message in [
            ({"second_check": {"leans": "not legal", "date": "2026-12-30"}}, "doesn't lean the same way"),
            ({"second_check": {"leans": None, "date": "2026-12-30"}}, "doesn't lean the same way"),
            ({"second_check": {}}, "doesn't lean the same way"),
            ({"second_check": {"leans": "legal"}}, "needs a date"),
            ({"for": []}, "for is missing"),
            ({"against": [{"text": " "}]}, "against is missing"),
            ({"against": [{"text": "x", "url": "a site"}]}, "a link in against"),
            ({"would_settle": ""}, "would_settle is missing"),
            ({"question": ""}, "question is missing"),
            ({"leans": "likely"}, "leans must be"),
            ({"id": "T2-two-groups"}, "id must look like"),
            ({"agreed": "yes"}, "agreed must be"),
        ]:
            with self.subTest(message):
                self.assertIn(message, self.problems_after(lean(**change)))

    def test_a_likely_reading_needs_both_sides_and_the_sure_way(self):
        good = {
            "id": "T1-two-groups",
            "question": "Can it be done twice?",
            "likely": "legal",
            "for": [{"text": "A site says so", "url": URL}],
            "against": [{"text": "Another line can be read against it"}],
            "would_settle": "A real trade",
            "sure_way": "do it once",
            "second_check": {"likely": "legal", "date": "2026-12-31", "note": "Probably"},
        }

        def likely(**change):
            return lambda listed: listed[0].update(likely=[good | change])

        self.assertNotIn("likely T1", self.problems_after(likely()))
        for change, message in [
            ({"second_check": {"likely": "not legal", "date": "2026-12-31"}}, "doesn't lean the same way"),
            ({"against": []}, "against is missing"),
            ({"sure_way": ""}, "sure_way is missing"),
            ({"likely": "yes"}, "likely must be"),
        ]:
            with self.subTest(message):
                self.assertIn(message, self.problems_after(likely(**change)))

    def test_what_the_cba_settles_needs_its_words_and_a_second_reader(self):
        self.addCleanup(setattr, rules, "THE_CBA", rules.THE_CBA)
        rules.THE_CBA = URL
        good = {
            "id": "T1-half-days",
            "question": "Does half a day count?",
            "says": "half a day counts",
            "article": "Article VII 1",
            "url": URL,
            "quotes": [self.good[0]["quotes"][0]],
            "second_reader": {"result": "outright", "date": "2027-01-01", "note": "It says so"},
        }

        def outright(**change):
            return lambda listed: listed[0].update(outright=[good | change])

        self.assertNotIn("outright", self.problems_after(outright()))
        by = "no second reader called it outright"
        for change, message in [
            ({"second_reader": None}, by),
            ({"second_reader": {"result": "a reading", "date": "2027-01-01"}}, by),
            ({"second_reader": {"result": "outright"}}, by),
            ({"article": "cbaguide"}, "article must name"),
            ({"quotes": []}, "give the CBA's exact words"),
            ({"quotes": [{"text": "something else", "url": URL}]}, "not matched to its source"),
            ({"url": "https://cbaguide.com/signings/"}, "has to be to the CBA itself"),
            ({"says": ""}, "says is missing"),
        ]:
            with self.subTest(message):
                self.assertIn(message, self.problems_after(outright(**change)))

    def test_the_code_only_names_questions_that_are_on_the_list(self):
        code = self.root / "src"
        code.mkdir()
        (code / "one.py").write_text('SETTLED = "T1-half-days"\n')
        listed = copy.deepcopy(self.good)
        self.assertIn("T1-half-days: the code names this", "\n".join(rules.code_problems(self.root, listed)))
        listed[0]["outright"] = [{"id": "T1-half-days"}]
        self.assertEqual(rules.code_problems(self.root, listed), [])
        listed[1]["outright"] = [{"id": "T2-never-used"}]
        self.assertIn("nothing in the code uses it", "\n".join(rules.code_problems(self.root, listed)))

    def test_the_scorecard_starts_empty_and_every_call_in_it_is_whole(self):
        good = {
            "question": "Can it be done twice?",
            "call": "we say legal",
            "called": "2026-12-31",
            "settled_by": "A real trade",
            "settled": "2027-02-04",
            "right": True,
        }
        card = self.root / "rules" / "scorecard.json"
        card.write_text(json.dumps({"calls": [good]}))
        self.assertEqual(rules.problems(self.root), [])
        for change in [{"question": ""}, {"call": "legal"}, {"settled": "2026-12-01"}, {"right": "yes"}]:
            card.write_text(json.dumps({"calls": [good | change]}))
            with self.subTest(change):
                self.assertIn("scorecard.json, call 1", "\n".join(rules.problems(self.root)))
        card.unlink()
        self.assertIn("scorecard.json is missing", "\n".join(rules.problems(self.root)))

    def test_every_rule_an_answer_can_name_needs_an_explanation(self):
        self.assertIn("T1: explanation is missing", self.problems_after(lambda r: r[0].pop("explanation")))
        self.assertNotIn("explanation", self.problems_after(lambda r: r[64].pop("explanation")))
        found = self.problems_after(lambda r: [r[66].update(likely=[{"id": "x"}]), r[66].pop("explanation")])
        self.assertIn("T67: explanation is missing", found)
        code = self.root / "src" / "nba_cap"
        (code / "separate_check").mkdir(parents=True)
        (code / "trade.py").write_text('{"rule": "T65"}')
        (code / "daily_trades.py").write_text('{"rule": "T66"}')
        found = self.problems_after(lambda r: [one.pop("explanation") for one in r[64:66]])
        self.assertIn("T65: explanation is missing", found)
        self.assertNotIn("T66: explanation", found)

    def test_a_name_on_the_site_never_uses_our_own_words(self):
        said = self.problems_after(lambda r: r[0].update(name="Hard caps"))
        self.assertIn('T1: its name says "Hard caps"', said)
        fixed = self.problems_after(lambda r: r[0].update(name="Hard caps", screen_name="Hard spending limits"))
        self.assertNotIn("its name says", fixed)
        self.assertIn(
            "its name says", self.problems_after(lambda r: r[0].update(name="Trades", screen_name="Trade exception"))
        )

    def test_an_explanation_is_short_plain_and_honest(self):
        (self.root / "rules").mkdir(exist_ok=True)
        (self.root / "rules" / "figures.json").write_text(json.dumps({"2026-27": {"cap": 1_000_000}}))

        def explained(text, compared="2027-01-01", **change):
            about = {"text": text, "compared": compared}
            return self.problems_after(lambda r: r[0].update({"explanation": about} | change))

        self.assertNotIn("explanation", explained("A team under {cap} at 3 p.m. ET can. Others can't. That's all."))
        self.assertNotIn("explanation", explained("This isn't confirmed.", not_confirmed=["The day"]))
        for text, message in [
            (" ", "explanation is missing"),
            ("One. Two. Three. Four.", "one to three sentences"),
            ("A very long one " * 40, "too long"),
            ("It uses an exception.", "exception"),
            ("It gets a Hard Cap.", "Hard Cap"),
            ("It is hard-capped.", "hard-capped"),
            ("It needs cap space.", "cap space"),
            ("See T2.", "T2"),
            ("It costs $5,000.", "typed in"),
            ("It costs 8.5 million.", "typed in"),
            ("It costs 8495000 dollars.", "typed in"),
            ("It costs {tax}.", "figure"),
            ("It costs {cap.", "figure"),
            ("The day isn't confirmed.", "nothing open"),
        ]:
            with self.subTest(text):
                self.assertIn(message, explained(text))
        for field in ("not_confirmed", "leans", "likely"):
            with self.subTest(field):
                self.assertIn("has to say what isn't confirmed", explained("Wait.", **{field: [{"id": "x"}]}))
                self.assertIn("has to say what isn't confirmed", explained("It's confirmed.", **{field: [{"id": "x"}]}))
        self.assertIn("compared", explained("Wait.", compared=None))

    def test_page_must_be_up_to_date(self):
        (self.root / "rules" / "README.md").write_text("old")
        self.assertIn("README.md", "\n".join(rules.problems(self.root)))

    def test_page_shows_every_part(self):
        listed = copy.deepcopy(self.good)
        listed[0].update(not_confirmed=["The exact day"], must_block="Traded on day 1")
        self.save(listed)
        page = (self.root / "rules" / "README.md").read_text()
        for text in [
            "T1. A made-up rule",
            "He has to wait thirty days.",
            "a player’s wait is 1 days",
            URL,
            "The exact day",
            "Traded on day 1",
        ]:
            self.assertIn(text, page)


if __name__ == "__main__":
    unittest.main()
