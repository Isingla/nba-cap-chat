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
    }


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root)
        self.copies = self.root / "copies"
        self.copies.mkdir()
        statuses = ["now"] * 52 + ["later"] * 16 + ["skip"] * 13
        self.good = [rule(n, status) for n, status in enumerate(statuses, 1)]
        # The copy has straight quotes and a word split over two lines, like the league's PDFs.
        self.source = " ".join(f"a player's wait is {n} da-\nys" for n in range(1, 82))
        self.save_copy(self.source)
        self.save(self.good)
        rules.record(self.root, self.copies)

    def save_copy(self, text: str) -> None:
        (self.copies / "cba.txt").write_text(text)
        (self.copies / "copies.json").write_text(json.dumps({URL: {"file": "cba.txt", "saved": "2026-12-29"}}))

    def save(self, listed: list[dict], page: bool = True) -> None:
        (self.root / "rules").mkdir(exist_ok=True)
        (self.root / "rules" / "rules.json").write_text(json.dumps({"rules": listed}))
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
            (lambda r: r[0].update(status="later"), "51 now"),
            (lambda r: r.pop(), "12 skip"),
            (lambda r: r[60].pop("why"), "why"),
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

    def test_page_must_be_up_to_date(self):
        (self.root / "rules" / "README.md").write_text("old")
        self.assertIn("README.md", "\n".join(rules.problems(self.root)))

    def test_page_shows_every_part(self):
        listed = copy.deepcopy(self.good)
        listed[0].update(not_confirmed=["The exact day"], must_block="Traded on day 1")
        self.save(listed)
        page = (self.root / "rules" / "README.md").read_text()
        for text in ["T1. A made-up rule", "a player’s wait is 1 days", URL, "The exact day", "Traded on day 1"]:
            self.assertIn(text, page)


if __name__ == "__main__":
    unittest.main()
