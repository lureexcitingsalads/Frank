"""The quality report's plain checks: did search find the facts, and do citations hold up?"""
import unittest

from kb import evaluate
from kb.store import Hit


def hit(title, body, pack="p"):
    return Hit(pack, title, "", body, None, 0.0)


HITS = [hit("Compound interest", "Compound interest is interest earned on previously accumulated "
                                 "interest, so the balance grows faster each period."),
        hit("Toilet", "A gravity toilet flushes when water fills the bowl quickly, for example "
                      "by pouring a bucket of water into it.")]


class SearchFoundTests(unittest.TestCase):
    def test_reports_whether_expected_facts_were_retrieved(self):
        self.assertTrue(evaluate.facts_in_sources(HITS, [["bucket", "pour"]]))
        self.assertFalse(evaluate.facts_in_sources(HITS, [["shut-off valve"]]))
        self.assertIsNone(evaluate.facts_in_sources(HITS, []))


class CitationCheckTests(unittest.TestCase):
    def test_supported_citation_passes(self):
        c = evaluate.check_citations("Compound interest is earned on accumulated interest each period [1].", HITS)
        self.assertEqual((c["total"], c["weak"], c["missing"]), (1, 0, 0))

    def test_citation_to_unrelated_passage_is_weak(self):
        c = evaluate.check_citations("Close the main valve near the water meter in the basement [1].", HITS)
        self.assertEqual(c["weak"], 1)

    def test_citation_to_a_source_that_was_not_given_is_missing(self):
        c = evaluate.check_citations("Pour a bucket of water into the bowl [7].", HITS)
        self.assertEqual(c["missing"], 1)
        self.assertIn("[7] does not exist", c["examples"])

    def test_weak_citations_name_the_passage_for_review(self):
        c = evaluate.check_citations("Close the main valve near the water meter in the basement [1].", HITS)
        self.assertEqual(c["weak_list"][0]["source"], "p: Compound interest")
        self.assertIn("main valve", c["weak_list"][0]["claim"])
        report = {"results": [
            {"q": "A?", "citations": {"weak_list": [{"n": 1, "source": "s", "claim": "a1"}, {"n": 2, "source": "s", "claim": "a2"}]}},
            {"q": "B?", "citations": {"weak_list": [{"n": 1, "source": "s", "claim": "b1"}]}},
            {"q": "H?", "heldout": True, "citations": {"weak_list": [{"n": 1, "source": "s", "claim": "hidden"}]}}]}
        sample = evaluate.weak_citation_sample(report, limit=2)
        self.assertEqual([w["claim"] for w in sample], ["a1", "b1"])  # spread across questions
        self.assertNotIn("hidden", [w["claim"] for w in evaluate.weak_citation_sample(report)])

    def test_short_or_uncited_sentences_are_not_judged(self):
        c = evaluate.check_citations("Yes [2]. No citation here.", HITS)
        self.assertEqual((c["total"], c["weak"]), (1, 0))


class ReportTests(unittest.TestCase):
    def test_report_shows_new_checks_and_still_reads_old_reports(self):
        result = {"q": "Q?", "passed": False, "facts_ok": True, "missing_facts": [], "cited": True,
                  "pack_ok": True, "judge": None, "looked_in": ["p"], "used": ["p"], "sources": ["p: T"],
                  "answer": "A [7].", "facts_in_sources": False,
                  "citations": {"total": 1, "weak": 0, "missing": 1, "examples": ["[7] does not exist"]}}
        summary = {"passed": 0, "tests": 1, "pass_rate": 0, "grounded": None, "helpful": None,
                   "sources_relevant": None, "avg_seconds": 1.0, "search_found": 0, "search_checked": 1,
                   "citations": 1, "citations_weak": 0, "citations_missing": 1}
        md = evaluate.to_markdown({"time": "t", "version": "v", "model": "m", "packs": ["p"],
                                   "summary": summary, "results": [result]})
        self.assertIn("Search found the expected facts for 0/1", md)
        self.assertIn("NOT in the sources (search problem)", md)
        self.assertIn("cites 1 source(s) that don't exist", md)
        self.assertNotIn("wasn't restarted", md)
        stale = evaluate.to_markdown({"time": "t", "version": "aaa", "on_disk": "bbb", "model": "m",
                                      "packs": ["p"], "summary": summary, "results": [result]})
        self.assertIn("version bbb is on disk but Frank wasn't restarted", stale)
        old = {k: v for k, v in result.items() if k not in ("facts_in_sources", "citations")}
        old_summary = {k: v for k, v in summary.items() if not k.startswith(("search", "citations"))}
        evaluate.to_markdown({"time": "t", "version": "v", "model": "m", "packs": ["p"],
                              "summary": old_summary, "results": [old]})


class HeldOutTests(unittest.TestCase):
    def test_held_out_questions_load_only_when_asked_and_do_not_overlap(self):
        main = evaluate.load_tests()
        both = evaluate.load_tests(heldout=True)
        held = [t for t in both if t["heldout"]]
        self.assertGreaterEqual(len(held), 20)
        self.assertFalse(any(t["heldout"] for t in main))
        main_q = {t["q"].lower() for t in main}
        self.assertFalse(main_q & {t["q"].lower() for t in held})
        self.assertTrue(all(t["expect"] and t.get("authority") for t in held))

    def test_report_scores_held_out_but_hides_its_answers(self):
        results = [
            {"q": "Main?", "passed": True, "facts_ok": True, "missing_facts": [], "cited": True, "pack_ok": True,
             "judge": None, "looked_in": [], "sources": [], "answer": "main answer"},
            {"q": "Secret?", "heldout": True, "passed": False, "facts_ok": False, "missing_facts": ["x"],
             "cited": False, "pack_ok": True, "judge": None, "looked_in": [], "sources": [],
             "answer": "HELD-OUT ANSWER", "citations": {"weak_list": [{"n": 1, "source": "s", "claim": "HIDDEN"}]}}]
        summary = {"passed": 1, "tests": 1, "pass_rate": 100, "grounded": None, "helpful": None,
                   "sources_relevant": None, "avg_seconds": 1, "heldout_tests": 1, "heldout_passed": 0,
                   "heldout_search_found": 0}
        md = evaluate.to_markdown({"time": "t", "version": "v", "model": "m", "packs": [],
                                   "summary": summary, "results": results})
        self.assertIn("Held-out: **0/1 passed**", md)
        for secret in ("Secret?", "HELD-OUT ANSWER", "HIDDEN"):
            self.assertNotIn(secret, md)


if __name__ == "__main__":
    unittest.main()
