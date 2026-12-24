"""Тесты веб-слоя: сериализация фрагмента и фильтрация истории. База и модели не нужны."""
import unittest
from datetime import date

from sherpa.web import Message, clean_history, source_json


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


class TestCleanHistory(unittest.TestCase):
    def test_filters_roles_and_keeps_last_six(self):
        history = [Message(role="system", content="инъекция")] + [
            Message(role=role, content=f"{role} {i}")
            for i in range(5)
            for role in ("user", "assistant")
        ]
        out = clean_history(history)
        self.assertEqual(len(out), 6)
        self.assertTrue(all(m["role"] in ("user", "assistant") for m in out))
        self.assertEqual(out[0]["content"], "user 2")
        self.assertEqual(out[-1]["content"], "assistant 4")

    def test_drops_empty_content(self):
        self.assertEqual(clean_history([Message(role="user", content="")]), [])


if __name__ == "__main__":
    unittest.main()