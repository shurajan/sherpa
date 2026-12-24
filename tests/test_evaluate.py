"""Тесты сравнения эталонного пути с путём фрагмента (без базы и моделей)."""
import unittest

from sherpa.evaluate import expected_pairs, matches


class MatchesTests(unittest.TestCase):
    DOC = "ukazanie-100u"

    def row(self, path: str) -> dict:
        return {"doc_id": self.DOC, "path": path}

    def test_exact_clause(self):
        self.assertTrue(matches(self.row("2. Уведомление > п. 2.1"), self.DOC, "п. 2.1"))

    def test_longer_clause_number_not_matched(self):
        self.assertFalse(matches(self.row("2. Уведомление > п. 2.10"), self.DOC, "п. 2.1"))

    def test_subclause_not_matched(self):
        self.assertFalse(matches(self.row("Раздел > п. 2.1.5"), self.DOC, "п. 2.1"))

    def test_article_with_title_matched(self):
        self.assertTrue(matches(self.row("Статья 2. Основные понятия"), self.DOC, "Статья 2"))

    def test_longer_article_number_not_matched(self):
        self.assertFalse(matches(self.row("Статья 20. Прочее"), self.DOC, "Статья 2"))

    def test_part_suffix_matched(self):
        self.assertTrue(matches(self.row("Раздел > п. 2.1 (часть 1 из 2)"), self.DOC, "п. 2.1"))

    def test_case_insensitive(self):
        self.assertTrue(matches(self.row("Статья 2. Понятия"), self.DOC, "статья 2"))

    def test_wrong_document_not_matched(self):
        self.assertFalse(matches(self.row("Статья 2. Понятия"), "zakon-1uz", "Статья 2"))


class ExpectedPairsTests(unittest.TestCase):
    def test_single_pair(self):
        self.assertEqual(expected_pairs("282-fz", "Статья 2"), [("282-fz", "Статья 2")])

    def test_comparison_pairs(self):
        self.assertEqual(
            expected_pairs("282-fz;890-p", "Статья 49;п. 1.3"),
            [("282-fz", "Статья 49"), ("890-p", "п. 1.3")],
        )

    def test_mismatched_counts_rejected(self):
        with self.assertRaises(SystemExit):
            expected_pairs("282-fz;890-p", "Статья 49")


if __name__ == "__main__":
    unittest.main()