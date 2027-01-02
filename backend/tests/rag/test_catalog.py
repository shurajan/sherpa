"""Формулы каталога: популярность пространства и сила совпадения с запросом. База не нужна."""
import unittest
from unittest.mock import patch

from sherpa import config
from sherpa.rag import catalog


class PopularityTests(unittest.TestCase):
    def test_examples_from_the_feature_description(self):
        cases = [
            ([1], 1.0),               # 1 человек, 1 вопрос
            ([100], 5.6),             # 1 человек, 100 вопросов
            ([20] * 5, 20.0),         # 5 человек по 20 вопросов
            ([1] * 10, 10.0),         # 10 человек по 1 вопросу
            ([5] * 20, 52.2),         # 20 человек по 5 вопросов
        ]
        for counts, expected in cases:
            with self.subTest(counts=counts):
                self.assertAlmostEqual(catalog.popularity(counts), expected, places=1)

    def test_one_person_does_not_outweigh_a_department(self):
        self.assertLess(catalog.popularity([100]), catalog.popularity([1] * 10))

    def test_more_questions_win_between_equal_audiences(self):
        self.assertLess(catalog.popularity([1, 1, 1]), catalog.popularity([5, 5, 5]))

    def test_nobody_asked(self):
        self.assertEqual(catalog.popularity([]), 0)


class StrengthTests(unittest.TestCase):
    def setUp(self):
        floor = patch.object(config, "CATALOG_MIN_SIMILARITY", 0.4)
        floor.start()
        self.addCleanup(floor.stop)

    def test_full_match_both_ways_is_one(self):
        self.assertAlmostEqual(catalog.strength(1.0, 1.0), 1.0)

    def test_similarity_below_the_floor_counts_for_nothing(self):
        self.assertEqual(catalog.strength(0.0, 0.39), 0.0)
        self.assertEqual(catalog.strength(0.0, None), 0.0)
        self.assertGreater(catalog.strength(0.0, 0.5), 0.0)

    def test_either_signal_is_enough_and_both_are_better(self):
        by_words, by_meaning, both = catalog.strength(1.0, None), catalog.strength(0.0, 1.0), catalog.strength(1.0, 1.0)
        self.assertAlmostEqual(by_words, by_meaning)
        self.assertGreater(by_words, 0.5)
        self.assertGreater(both, by_words)

    def test_more_words_mean_a_stronger_match(self):
        self.assertLess(catalog.strength(0.2, None), catalog.strength(0.6, None))


if __name__ == "__main__":
    unittest.main()
