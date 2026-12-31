"""Common words are left out when finding passages in a very big pack, never when ranking them."""
import unittest

from kb import retrieve


class _Pack:
    def __init__(self, n_chunks, counts):
        self.n_chunks, self.counts = n_chunks, counts

    def doc_freq(self, term):
        return self.counts.get(term, 0)


class FindWordsTests(unittest.TestCase):
    counts = {"water": 900_000, "minutes": 400_000, "keep": 800_000, "rolling": 60_000, "giardia": 700, "creek": 90_000}

    def test_a_big_pack_is_searched_by_its_rarer_words(self):
        big = _Pack(10_000_000, self.counts)
        self.assertEqual(retrieve.find_words(big, ["keep", "creek", "water", "rolling", "giardia", "minutes"]),
                         ["creek", "rolling", "giardia"])

    def test_a_small_pack_is_searched_with_every_word(self):
        words = list(self.counts)
        self.assertEqual(retrieve.find_words(_Pack(5_000, self.counts), words), words)

    def test_a_question_of_only_common_words_is_still_searched(self):
        big = _Pack(10_000_000, {"water": 900_000, "make": 950_000, "good": 700_000, "time": 990_000})
        self.assertEqual(sorted(retrieve.find_words(big, ["water", "make", "good", "time"])), ["good", "make", "water"])

    def test_words_the_pack_does_not_have_are_not_the_only_ones_kept(self):
        big = _Pack(10_000_000, {"water": 900_000})
        self.assertEqual(retrieve.find_words(big, ["water", "xyzzy", "plugh", "frobnicate"]), ["water"])


if __name__ == "__main__":
    unittest.main()
