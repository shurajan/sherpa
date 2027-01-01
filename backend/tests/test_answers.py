"""Записи «вопрос — ответ» как знания проекта (фича 23): хранение записи и её фрагмента.

Запись — фрагмент служебного документа проекта: вопрос в пути, ответ в тексте. Служебный документ
не считается загруженным. Нужна база: см. tests.support.DbCase.
"""
from unittest.mock import patch

from sherpa import config
from sherpa.storage import answers
from tests.support import DbCase

QUESTION = "В какой срок направляется отчёт?"
ANSWER = "Отчёт направляется в течение 30 дней после окончания квартала."


class AnswerCase(DbCase):
    TOPICS = {"report": ["отчёт", "report"], "fee": ["комисси"]}

    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Отчётность")
        self.url = f"/api/projects/{self.project}/answers"

    def add(self, question: str = QUESTION, answer: str = ANSWER, client=None) -> dict:
        saved = (client or self.one).post(self.url, json={"question": question, "answer": answer})
        self.assertEqual(saved.status_code, 200, saved.text)
        return saved.json()

    def fragments(self) -> list[dict]:
        return self.run_sql(
            """SELECT c.id, c.doc_id, c.seq, c.section, c.path, c.text, c.doc_type, c.embedding::text AS embedding
               FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE d.project_id = %s ORDER BY c.id""",
            (self.project,))

    def summary(self, client=None) -> dict:
        return next(p for p in (client or self.one).get("/api/projects").json() if p["id"] == self.project)


class StorageTests(AnswerCase):
    def test_entry_is_one_fragment_of_the_service_document(self):
        saved = self.add()
        (fragment,) = self.fragments()
        self.assertEqual((fragment["id"], fragment["path"], fragment["section"], fragment["text"], fragment["doc_type"]),
                         (saved["fragment_id"], QUESTION, QUESTION, ANSWER, "project_answer"))
        doc = self.run_sql("SELECT id, doc_type, source_file FROM documents WHERE project_id = %s", (self.project,))
        self.assertEqual(doc, [{"id": f"p{self.project}:answers", "doc_type": "project_answer", "source_file": None}])

    def test_vector_is_of_the_question_and_the_answer_together(self):
        self.add()
        expected = self.embedder.vector(answers.embed_text(QUESTION, ANSWER))
        stored = [float(x) for x in self.fragments()[0]["embedding"].strip("[]").split(",")]
        self.assertEqual(len(stored), len(expected))
        for got, want in zip(stored, expected):
            self.assertAlmostEqual(got, want, places=5)

    def test_entries_share_one_service_document(self):
        first, second = self.add(), self.add("Какая комиссия?", "Комиссия — 1 %.")
        rows = self.fragments()
        self.assertEqual([r["id"] for r in rows], [first["fragment_id"], second["fragment_id"]])
        self.assertEqual(len({r["doc_id"] for r in rows}), 1)
        self.assertEqual([r["seq"] for r in rows], [0, 1])

    def test_saved_entry(self):
        saved = self.add("  В какой   срок\nнаправляется отчёт? ", f"\n{ANSWER}  ")
        self.assertEqual((saved["question"], saved["answer"], saved["kind"], saved["lang"]),
                         (QUESTION, ANSWER, "clarification", "ru"))
        self.assertEqual((saved["created_by"], saved["updated_by"]), ("user1", "user1"))
        self.assertEqual(self.one.get(self.url).json(), [saved])

    def test_change_replaces_the_fragment(self):
        """Номер фрагмента значит один и тот же текст: у изменённой записи фрагмент новый."""
        saved = self.add()
        self.add_person(self.one, self.project, "owner", user_id=self.id3)
        changed = self.three.put(f"{self.url}/{saved['id']}", json={"question": QUESTION, "answer": "В течение 45 дней."})
        self.assertEqual(changed.status_code, 200, changed.text)
        changed = changed.json()
        self.assertEqual((changed["id"], changed["answer"]), (saved["id"], "В течение 45 дней."))
        self.assertNotEqual(changed["fragment_id"], saved["fragment_id"])
        self.assertEqual((changed["created_by"], changed["updated_by"]), ("user1", "Анна Третья"))
        self.assertGreater(changed["updated_at"], saved["updated_at"])
        (fragment,) = self.fragments()
        self.assertEqual((fragment["id"], fragment["text"]), (changed["fragment_id"], "В течение 45 дней."))

    def test_same_text_changes_nothing(self):
        saved = self.add()
        self.embedder.broken = True   # вектор пересчитывать незачем: сервис эмбеддингов не нужен
        again = self.one.put(f"{self.url}/{saved['id']}", json={"question": f" {QUESTION} ", "answer": ANSWER})
        self.assertEqual((again.status_code, again.json()), (200, saved))

    def test_delete_removes_the_fragment(self):
        first, second = self.add(), self.add("Какая комиссия?", "Комиссия — 1 %.")
        self.assertEqual(self.one.delete(f"{self.url}/{first['id']}").json(), {"ok": True})
        self.assertEqual([r["id"] for r in self.fragments()], [second["fragment_id"]])
        self.assertEqual([a["id"] for a in self.one.get(self.url).json()], [second["id"]])
        self.assertEqual(self.one.delete(f"{self.url}/{first['id']}").status_code, 404)

    def test_new_entries_come_first(self):
        first, second = self.add(), self.add("Какая комиссия?", "Комиссия — 1 %.")
        self.assertEqual([a["id"] for a in self.one.get(self.url).json()], [second["id"], first["id"]])

    def test_deleting_the_project_removes_entries(self):
        self.add()
        self.assertEqual(self.one.delete(f"/api/projects/{self.project}").status_code, 200)
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM answers")[0]["n"], 0)
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM chunks")[0]["n"], 0)


class RefusalTests(AnswerCase):
    def refused(self, question: str, answer: str) -> str:
        reply = self.one.post(self.url, json={"question": question, "answer": answer})
        self.assertEqual(reply.status_code, 400, reply.text)
        self.assertEqual(self.fragments(), [])
        return reply.json()["detail"]

    def test_empty_question_and_answer(self):
        self.assertEqual(self.refused("  \n ", ANSWER), "Напишите вопрос")
        self.assertEqual(self.refused(QUESTION, "   "), "Напишите ответ")

    def test_too_long(self):
        self.assertEqual(self.refused("в" * 501, ANSWER),
                         "Вопрос длиннее 500 знаков: сейчас 501. Оставьте в нём суть")
        self.assertIn("Ответ длиннее 2500 знаков: сейчас 2501.", self.refused(QUESTION, "о" * 2501))
        self.add("в" * 500, "о" * 2500)

    def test_other_embedding_model(self):
        """Вектор другой модели с запросом не сравнить: запись в такой проект не добавляется."""
        with patch.object(config, "EMBED_MODEL", "another-model"):
            self.assertIn("another-model", self.refused(QUESTION, ANSWER))

    def test_no_embeddings_service(self):
        self.embedder.broken = True
        reply = self.one.post(self.url, json={"question": QUESTION, "answer": ANSWER})
        self.assertEqual(reply.status_code, 502)
        self.assertEqual(reply.json()["detail"], "Запись не сохранена: сервис эмбеддингов не ответил. Попробуйте ещё раз")
        self.assertEqual((self.fragments(), self.one.get(self.url).json()), ([], []))

    def test_failed_change_keeps_the_entry(self):
        saved = self.add()
        self.embedder.broken = True
        reply = self.one.put(f"{self.url}/{saved['id']}", json={"question": QUESTION, "answer": "Иначе."})
        self.assertEqual(reply.status_code, 502)
        self.assertEqual(self.one.get(self.url).json(), [saved])

    def test_entry_of_another_project_is_not_found(self):
        saved = self.add()
        other = self.new_project(self.one, "Другой проект")
        body = {"question": QUESTION, "answer": "Иначе."}
        self.assertEqual(self.one.put(f"/api/projects/{other}/answers/{saved['id']}", json=body).status_code, 404)
        self.assertEqual(self.one.delete(f"/api/projects/{other}/answers/{saved['id']}").status_code, 404)
        self.assertEqual(self.one.get(self.url).json(), [saved])

    def test_refusal_is_in_the_request_language(self):
        reply = self.one.post(self.url, json={"question": "", "answer": ANSWER}, headers={"Accept-Language": "en"})
        self.assertEqual(reply.json(), {"detail": "Write the question"})


class NotADocumentTests(AnswerCase):
    """Служебный документ — не загруженный: в списках и счётчиках документов его нет."""

    def setUp(self):
        super().setUp()
        self.doc, self.chunks = self.add_document(self.project, "policy.md", "Отчёт направляется раз в квартал.")
        self.entry = self.add()

    def test_not_in_the_list_or_the_counts(self):
        listed = self.one.get(f"/api/projects/{self.project}/documents").json()
        self.assertEqual([d["id"] for d in listed], [self.doc])
        found = self.summary()
        self.assertEqual((found["documents"], found["chunks"], found["answers"]), (1, 1, 1))

    def test_not_in_the_catalog_count(self):
        self.describe(self.one, self.project, "Сроки отчётности")
        self.assertEqual(self.catalog(self.one)[0]["documents"], 1)

    def test_cannot_be_deleted_or_browsed_as_a_document(self):
        service = f"p{self.project}:answers"
        self.assertEqual(self.one.delete(f"/api/documents/{service}").status_code, 404)
        self.assertEqual(self.one.get(f"/api/documents/{service}/chunks").status_code, 404)
        self.assertEqual(len(self.one.get(self.url).json()), 1)

    def test_survives_reloading_and_deleting_documents(self):
        self.add_document(self.project, "policy.md", "Отчёт направляется раз в год.")
        listed = self.one.get(f"/api/projects/{self.project}/documents").json()
        self.assertEqual(self.one.delete(f"/api/documents/{listed[0]['id']}").status_code, 200)
        self.assertEqual(self.one.get(self.url).json(), [self.entry])
        found = self.summary()
        self.assertEqual((found["documents"], found["chunks"], found["answers"]), (0, 0, 1))

    def test_a_file_named_like_the_service_document(self):
        doc, _ = self.add_document(self.project, "answers", "Файл с таким же именем.")
        self.assertEqual(doc, f"p{self.project}-answers")
        self.assertEqual(len(self.one.get(f"/api/projects/{self.project}/documents").json()), 2)
        self.assertEqual(self.one.get(self.url).json(), [self.entry])

    def test_project_without_uploaded_documents_cannot_be_opened(self):
        """Открыть можно проект с документами; одних записей для этого мало."""
        empty = self.new_project(self.one, "Только записи")
        self.one.post(f"/api/projects/{empty}/answers", json={"question": QUESTION, "answer": ANSWER})
        self.describe(self.one, empty, "Описание")
        self.assertEqual(self.one.put(f"/api/projects/{empty}/audience", json={"audience": "all"}).status_code, 400)


class LanguageTests(AnswerCase):
    def languages(self) -> list[str]:
        from sherpa.storage import connection, documents
        conn = connection.connect()
        try:
            return documents.languages(conn, self.project)
        finally:
            conn.close()

    def test_language_is_detected_like_a_document(self):
        self.assertEqual(self.add()["lang"], "ru")
        self.assertEqual(self.add("When is the report due?", "Within 30 days after the quarter ends.")["lang"], "en")

    def test_entry_language_counts_as_a_project_language(self):
        self.add_document(self.project, "policy.md", "Отчёт направляется раз в квартал.")
        self.assertEqual(self.languages(), ["ru"])
        english = self.add("When is the report due?", "Within 30 days after the quarter ends.")
        self.assertEqual(self.languages(), ["en", "ru"])
        self.one.delete(f"{self.url}/{english['id']}")
        self.assertEqual(self.languages(), ["ru"])

    def test_service_document_adds_no_language_of_its_own(self):
        self.add("When is the report due?", "Within 30 days after the quarter ends.")
        self.assertEqual(self.languages(), ["en"])


class AccessTests(AnswerCase):
    def setUp(self):
        super().setUp()
        self.add_document(self.project, "policy.md", "Отчёт направляется раз в квартал.")
        self.entry = self.add()
        self.describe(self.one, self.project, "Сроки отчётности")

    def test_project_user_reads_without_names_and_changes_nothing(self):
        self.open_project(self.one, self.project)
        (seen,) = self.two.get(self.url).json()
        self.assertEqual((seen["question"], seen["answer"]), (QUESTION, ANSWER))
        self.assertEqual((seen["created_by"], seen["updated_by"]), (None, None))
        body = {"question": "Чужой вопрос?", "answer": "Чужой ответ."}
        self.assertEqual(self.two.post(self.url, json=body).status_code, 403)
        self.assertEqual(self.two.put(f"{self.url}/{self.entry['id']}", json=body).status_code, 403)
        self.assertEqual(self.two.delete(f"{self.url}/{self.entry['id']}").status_code, 403)
        self.assertEqual(self.one.get(self.url).json(), [self.entry])

    def test_stranger_sees_nothing(self):
        self.assertEqual(self.two.get(self.url).status_code, 404)
        self.assertEqual(self.two.get(f"/api/chunks/{self.entry['fragment_id']}").status_code, 404)

    def test_answers_count_is_in_the_project_summary(self):
        self.open_project(self.one, self.project)
        self.assertEqual(self.summary(self.two)["answers"], 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
