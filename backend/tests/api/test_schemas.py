"""Тесты вида ответов API: даты отдаются строками ISO. База и модели не нужны."""
import unittest
from datetime import date, datetime, timezone

from sherpa import models
from sherpa.api.schemas import project_json, source_json, turn_json

CATALOG = models.Catalog([models.Model(id="main", name="srv-main", title="Основная"),
                          models.Model(id="second", name="srv-second", title="Вторая")], "main")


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
               "embed_model": "bge-m3", "llm_model": None, "documents": 2, "chunks": 10}
        self.assertEqual(project_json(row, CATALOG)["created_at"], "2026-12-29T10:00:00+00:00")

    def model(self, chosen):
        out = project_json({"created_at": datetime(2026, 12, 29, tzinfo=timezone.utc), "llm_model": chosen}, CATALOG)
        self.assertNotIn("llm_model", out)
        return out["model"], out["model_title"], out["model_lost"]

    def test_project_without_choice_gets_default_model(self):
        self.assertEqual(self.model(None), ("main", "Основная", False))

    def test_chosen_model(self):
        self.assertEqual(self.model("second"), ("second", "Вторая", False))

    def test_model_removed_from_catalog_falls_back_to_default(self):
        self.assertEqual(self.model("gone"), ("main", "Основная", True))


class TestTurnJson(unittest.TestCase):
    ROW = {"id": 3, "created_at": datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc), "question": "вопрос",
           "answer": "ответ [#5] [#6]", "tool_calls": [{"step": 1, "name": "search", "args": {"query": "ключи"}}],
           "sources": [{"id": 5, "path": "п. 1"}, {"id": 6, "path": "п. 2"}], "unknown_citations": [9],
           "asked_at": datetime(2026, 12, 29, 10, 5, tzinfo=timezone.utc), "comment": "не та редакция",
           "resolved_at": None}

    def test_source_missing_from_project_is_stale(self):
        out = turn_json(self.ROW, alive={5}, catalog=CATALOG)
        self.assertEqual([(s["id"], s["stale"]) for s in out["sources"]], [(5, False), (6, True)])
        self.assertEqual(out["log_id"], 3)
        self.assertEqual(out["unknown_citations"], [9])
        # Автор видит под ответом, что передал вопрос владельцам и что им написал
        self.assertEqual(out["asked"], {"at": "2026-12-29T10:05:00+00:00", "text": "не та редакция", "closed": False})
        self.assertEqual(out["context"], {"note": False, "terms": []})

    def test_team_context_used_for_the_answer(self):
        used = {"note": "Мы — оператор обмена.", "terms": [{"term": "ОЦВ", "synonyms": [], "definition": "оператор"}]}
        out = turn_json({**self.ROW, "context": used}, alive=set(), catalog=CATALOG)
        self.assertEqual(out["context"], {"note": True, "terms": ["ОЦВ"]})   # сами тексты интерфейсу не нужны

    def test_model_of_the_answer_is_named_by_catalog_title(self):
        self.assertEqual(turn_json({**self.ROW, "llm_model": "second"}, set(), CATALOG)["model"], "Вторая")
        # Модель, которой в каталоге уже нет, называется так, как записана в журнале
        self.assertEqual(turn_json({**self.ROW, "llm_model": "old/model"}, set(), CATALOG)["model"], "old/model")
        self.assertIsNone(turn_json(self.ROW, set(), CATALOG)["model"])

    def test_turn_saved_before_dialogs(self):
        row = {**self.ROW, "tool_calls": None, "sources": None, "unknown_citations": None, "asked_at": None,
               "comment": None, "answer": None}
        out = turn_json(row, alive=set(), catalog=CATALOG)
        self.assertEqual((out["sources"], out["unknown_citations"], out["tool_calls"], out["answer"]), ([], [], [], ""))
        self.assertIsNone(out["asked"])

    def test_question_closed_by_the_owners(self):
        closed = {**self.ROW, "resolved_at": datetime(2026, 12, 30, tzinfo=timezone.utc)}
        self.assertTrue(turn_json(closed, alive=set(), catalog=CATALOG)["asked"]["closed"])


if __name__ == "__main__":
    unittest.main()
