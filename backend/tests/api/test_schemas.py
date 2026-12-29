"""Тесты вида ответов API: даты отдаются строками ISO. База и модели не нужны."""
import unittest
from datetime import date, datetime, timezone

from sherpa.api.schemas import project_json, source_json, turn_json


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

class TestTurnJson(unittest.TestCase):
    ROW = {"id": 3, "created_at": datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc), "question": "вопрос",
           "answer": "ответ [#5] [#6]", "tool_calls": [{"step": 1, "name": "search", "args": {"query": "ключи"}}],
           "sources": [{"id": 5, "path": "п. 1"}, {"id": 6, "path": "п. 2"}], "unknown_citations": [9],
           "rating": "correct", "comment": "не та редакция"}

    def test_source_missing_from_project_is_stale(self):
        out = turn_json(self.ROW, alive={5})
        self.assertEqual([(s["id"], s["stale"]) for s in out["sources"]], [(5, False), (6, True)])
        self.assertEqual(out["log_id"], 3)
        self.assertEqual(out["unknown_citations"], [9])
        self.assertTrue(out["commented"])
        self.assertNotIn("comment", out)          # текст комментария интерфейсу не нужен
        self.assertEqual(out["context"], {"note": False, "terms": []})

    def test_team_context_used_for_the_answer(self):
        used = {"note": "Мы — оператор обмена.", "terms": [{"term": "ОЦВ", "synonyms": [], "definition": "оператор"}]}
        out = turn_json({**self.ROW, "context": used}, alive=set())
        self.assertEqual(out["context"], {"note": True, "terms": ["ОЦВ"]})   # сами тексты интерфейсу не нужны

    def test_turn_saved_before_dialogs(self):
        row = {**self.ROW, "tool_calls": None, "sources": None, "unknown_citations": None, "rating": None,
               "comment": None, "answer": None}
        out = turn_json(row, alive=set())
        self.assertEqual((out["sources"], out["unknown_citations"], out["tool_calls"], out["answer"]), ([], [], [], ""))
        self.assertFalse(out["commented"])


if __name__ == "__main__":
    unittest.main()
