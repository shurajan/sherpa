"""Тесты идентификаторов документов. База не нужна."""
import unittest

from sherpa.storage import documents


class SlugTests(unittest.TestCase):
    def test_slug_keeps_extension(self):
        # a.pdf и a.txt — разные документы одного пространства
        self.assertEqual(documents.slug("Положение 890-П (ред.).pdf"), "положение-890-п-ред-pdf")
        self.assertNotEqual(documents.slug("a.pdf"), documents.slug("a.txt"))
        self.assertEqual(documents.slug("---"), "doc")


if __name__ == "__main__":
    unittest.main()
