"""Тесты вида ответов API: даты отдаются строками ISO. База и модели не нужны."""
import unittest
from datetime import date, datetime, timezone

from sherpa.api.schemas import project_json, source_json


class TestSourceJson(unittest.TestCase):
    def test_edition_date_iso(self):
        row = {"id": 12, "title": "282-ФЗ", "doc_type": "law", "number": "282-ФЗ",
               "edition_date": date(2026, 8, 1), "path": "Ст. 56", "text": "текст пункта"}
        out = source_json(row)
        self.assertEqual(out["edition_date"], "2026-08-01")
        self.assertEqual(out["text"], "текст пункта")
        self.assertEqual(out["path"], "Ст. 56")

    def test_missing_edition_and_number(self):
        row = {"id": 1, "title": "Документ", "doc_type": "unknown", "number": None,
               "edition_date": None, "path": "п. 1", "text": "x"}
        out = source_json(row)
        self.assertIsNone(out["edition_date"])
        self.assertIsNone(out["number"])


class TestProjectJson(unittest.TestCase):
    def test_created_at_iso(self):
        row = {"id": 1, "name": "Проект", "created_at": datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
               "embed_model": "bge-m3", "documents": 2, "chunks": 10}
        self.assertEqual(project_json(row)["created_at"], "2026-12-29T10:00:00+00:00")

if __name__ == "__main__":
    unittest.main()
