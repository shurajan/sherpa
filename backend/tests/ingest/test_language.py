"""Тесты определения языка документа. База и модели не нужны."""
import unittest

from sherpa.ingest import language


class DetectTests(unittest.TestCase):
    def test_russian_text(self):
        self.assertEqual(language.detect("Статья 1. Контрагенты передают сведения о деривативах."), "ru")

    def test_english_text(self):
        self.assertEqual(language.detect("Article 9. Counterparties shall report the details of any contract."), "en")

    def test_russian_text_with_latin_abbreviations(self):
        self.assertEqual(language.detect("Требования EMIR и ESMA к отчётности в торговый репозитарий (Trade Repository)"),
                         "ru")

    def test_english_text_with_a_russian_name(self):
        self.assertEqual(language.detect("The Bank of Russia (Банк России) issued guidance on digital currencies."), "en")

    def test_text_without_letters_is_default(self):
        self.assertEqual(language.detect(""), language.DEFAULT)
        self.assertEqual(language.detect("1.2 — 3,4 %"), language.DEFAULT)


if __name__ == "__main__":
    unittest.main()
