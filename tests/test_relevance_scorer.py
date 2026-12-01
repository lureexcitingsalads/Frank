import unittest

try:
    # diagnostics/ lives outside the repository (on the developer's PC, see PROJECT_LOG.md),
    # so this test can only run there. Elsewhere (GitHub's Windows/Linux tests) it is skipped
    # instead of failing the whole suite and blocking every update.
    from diagnostics.score_relevance_review import metrics
except ImportError:  # pragma: no cover
    metrics = None


def row(labels, split="development"):
    candidates = []
    for i, label in enumerate(labels, 1):
        candidates.append({
            "candidate_id": str(i),
            "baseline_rank": i,
            "all_packs_rank": i,
            "relevance": label,
            "review_note": ""
        })
    return {"question_id": "q1", "split": split, "candidates": candidates}


@unittest.skipIf(metrics is None, "diagnostics/score_relevance_review.py is not in the repository")
class RelevanceMetricsTests(unittest.TestCase):
    def test_complete_judgments_compute_rank_metrics(self):
        result = metrics([row([0, 3, 2, 0, 1])], "baseline_rank", 3)
        self.assertEqual(result["questions_with_complete_top_k"], 1)
        self.assertEqual(result["questions_with_complete_candidate_pool"], 1)
        self.assertAlmostEqual(result["precision_at_k"], 2 / 3, places=4)
        self.assertAlmostEqual(result["mrr"], 0.5, places=4)
        self.assertAlmostEqual(result["mean_judged_pool_recall_at_k"], 1.0, places=4)
        self.assertIsNotNone(result["ndcg_at_k"])

    def test_partial_top_k_does_not_fabricate_precision(self):
        result = metrics([row([0, None, 3, 0, 1])], "baseline_rank", 2)
        self.assertEqual(result["questions_with_complete_top_k"], 0)
        self.assertIsNone(result["precision_at_k"])
        self.assertIsNone(result["mrr"])
        self.assertIsNone(result["ndcg_at_k"])

    def test_mrr_is_known_if_relevant_result_precedes_unjudged_result(self):
        result = metrics([row([3, None, 1])], "baseline_rank", 2)
        self.assertAlmostEqual(result["mrr"], 1.0, places=4)
        self.assertIsNone(result["precision_at_k"])

    def test_no_candidates_is_zero_precision_and_zero_mrr(self):
        empty = {"question_id": "empty", "candidates": []}
        result = metrics([empty], "baseline_rank", 5)
        self.assertEqual(result["precision_at_k"], 0.0)
        self.assertEqual(result["mrr"], 0.0)
        self.assertIsNone(result["ndcg_at_k"])


if __name__ == "__main__":
    unittest.main()
