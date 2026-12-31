"""Изоляция пользователей: user2 не видит и не меняет ничего из того, что принадлежит user1.

Нужна база: проверяются настоящие запросы. Тест выполняется, когда задан адрес тестовой базы,
и сам пересоздаёт в ней таблицы:

    SHERPA_TEST_DATABASE_URL=postgresql://sherpa:sherpa@localhost:5433/sherpa_test \\
        .venv/bin/python -m unittest tests.test_isolation -v      (из каталога backend)
"""
import json
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sherpa import config, main
from sherpa.auth.store import Store
from sherpa.storage import connection, conversations, documents, projects, query_log
from tests.support import browser, install, sign_in

DATABASE_URL = os.environ.get("SHERPA_TEST_DATABASE_URL")
NOT_FOUND = 404


def fragment(text: str) -> SimpleNamespace:
    return SimpleNamespace(section="Раздел 1", path="Раздел 1 > п. 1", text=text)


@unittest.skipUnless(DATABASE_URL, "нужна тестовая база: задайте SHERPA_TEST_DATABASE_URL")
class IsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        patcher = patch.object(config, "DATABASE_URL", DATABASE_URL)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        conn = connection.connect()
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        connection.init_schema(conn)
        conn.close()

    def setUp(self):
        # Каждый тест начинает с пустой базы: пользователи, а каскадом — всё, чем они владеют
        conn = connection.connect()
        conn.execute("TRUNCATE users, query_log RESTART IDENTITY CASCADE")
        conn.commit()
        conn.close()
        # Модели до отказа в доступе не вызываются: вопрос к чужому проекту отклоняется раньше
        main.app.state.llm = main.app.state.embedder = None
        self.idp = install(self, Store(session_hours=1))
        self.one, self.two = browser(), browser()
        sign_in(self.idp, self.one, "user1")
        sign_in(self.idp, self.two, "user2")
        self.id1 = self.one.get("/api/me").json()["id"]
        self.id2 = self.two.get("/api/me").json()["id"]
        # Всё, чем владеет user1: проект с документом, словарём и справкой, диалог с ответом
        self.project = self.one.post("/api/projects", json={"name": "Проект user1"}).json()["id"]
        self.doc, self.chunk = self.add_document(self.project, "policy.md", "Отчёт направляется в срок до 30 дней.")
        conn = connection.connect()
        self.conversation = conversations.create(conn, self.project, self.id1, "Диалог user1")
        self.log = query_log.add(conn, self.id1, "model", "Проект user1", "вопрос", [], [self.chunk], "ответ",
                                 self.conversation)
        conn.execute("UPDATE projects SET note = 'справка user1' WHERE id = %s", (self.project,))
        conn.execute("INSERT INTO glossary (project_id, term, definition) VALUES (%s, 'ОЦВ', 'оценка')",
                     (self.project,))
        conn.commit()
        conn.close()

    def add_document(self, project_id: int, name: str, text: str) -> tuple[str, int]:
        conn = connection.connect()
        conn.autocommit = True
        meta = {"title": name, "doc_type": "unknown", "issuer": None, "number": None, "edition_date": None,
                "source_file": name}
        documents.save(conn, project_id, meta, [fragment(text)], [[0.1, 0.2, 0.3]])
        row = conn.execute(
            "SELECT d.id AS doc, c.id AS chunk FROM documents d JOIN chunks c ON c.doc_id = d.id "
            "WHERE d.project_id = %s AND d.source_file = %s", (project_id, name)).fetchone()
        conn.close()
        return row["doc"], row["chunk"]

    def snapshot(self) -> dict:
        """Состояние всего, что принадлежит user1: после запросов user2 оно должно остаться прежним."""
        conn = connection.connect()
        try:
            return {
                "project": projects.get(conn, self.project, self.id1),
                "documents": documents.list_for_project(conn, self.project),
                "glossary": conn.execute("SELECT term FROM glossary WHERE project_id = %s", (self.project,)).fetchall(),
                "note": conn.execute("SELECT note FROM projects WHERE id = %s", (self.project,)).fetchone(),
                "conversation": conversations.get(conn, self.conversation, self.id1),
                "log": conn.execute("SELECT rating, comment, user_id FROM query_log WHERE id = %s",
                                    (self.log,)).fetchone(),
                "log_rows": conn.execute("SELECT count(*) AS n FROM query_log").fetchone(),
            }
        finally:
            conn.close()

    def requests(self) -> dict[tuple[str, str], dict]:
        """Запрос user2 к каждому адресу, который называет чужую вещь по номеру."""
        file = {"file": ("x.csv", b"term,definition\nA,b\n")}
        return {
            ("PATCH", "/api/projects/{project_id}"): {"json": {"name": "Захвачен"}},
            ("DELETE", "/api/projects/{project_id}"): {},
            ("GET", "/api/projects/{project_id}/documents"): {},
            ("POST", "/api/projects/{project_id}/documents"): {"files": [("files", ("a.md", b"1. text"))]},
            ("DELETE", "/api/documents/{doc_id}"): {},
            ("GET", "/api/documents/{doc_id}/chunks"): {},
            ("GET", "/api/chunks/{chunk_id}"): {},
            ("GET", "/api/projects/{project_id}/context"): {},
            ("PUT", "/api/projects/{project_id}/glossary"): {"files": file},
            ("DELETE", "/api/projects/{project_id}/glossary"): {},
            ("PUT", "/api/projects/{project_id}/note"): {"files": {"file": ("n.txt", b"note")}},
            ("DELETE", "/api/projects/{project_id}/note"): {},
            ("GET", "/api/projects/{project_id}/conversations"): {},
            ("GET", "/api/conversations/{conversation_id}"): {},
            ("PATCH", "/api/conversations/{conversation_id}"): {"json": {"title": "Захвачен"}},
            ("DELETE", "/api/conversations/{conversation_id}"): {},
        }

    def fill(self, path: str) -> str:
        ids = {"project_id": self.project, "doc_id": self.doc, "chunk_id": self.chunk,
               "conversation_id": self.conversation}
        return re.sub(r"\{(\w+)\}", lambda m: str(ids[m.group(1)]), path)

    def test_every_address_with_a_number_is_checked(self):
        with_number = {(method.upper(), path) for path, methods in main.app.openapi()["paths"].items()
                       for method in methods if "{" in path}
        self.assertEqual(with_number, set(self.requests()))

    def test_owner_reaches_everything(self):
        """Те же адреса у владельца работают: иначе «не найдено» для чужого ничего бы не доказывало."""
        for (method, path), _ in self.requests().items():
            if method != "GET":
                continue
            with self.subTest(path=path):
                self.assertEqual(self.one.request(method, self.fill(path)).status_code, 200)

    def test_stranger_gets_not_found_and_changes_nothing(self):
        before = self.snapshot()
        for (method, path), body in self.requests().items():
            with self.subTest(method=method, path=path):
                answer = self.two.request(method, self.fill(path), **body)
                self.assertEqual(answer.status_code, NOT_FOUND, answer.text)
        self.assertEqual(self.snapshot(), before)

    def test_lists_show_only_own(self):
        self.assertEqual(self.two.get("/api/projects").json(), [])
        own = self.two.post("/api/projects", json={"name": "Проект user2"}).json()["id"]
        self.assertEqual([p["id"] for p in self.two.get("/api/projects").json()], [own])
        self.assertEqual([p["id"] for p in self.one.get("/api/projects").json()], [self.project])

    def test_stranger_cannot_rate_an_answer(self):
        before = self.snapshot()
        answer = self.two.post("/api/rate", json={"log_id": self.log, "rating": "incorrect", "comment": "чужой"})
        self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.one.post("/api/rate", json={"log_id": self.log, "rating": "correct"}).status_code, 200)

    def fatal(self, client, body: dict) -> str:
        answer = client.post("/api/chat", json=body)
        self.assertEqual(answer.status_code, 200)
        events = [json.loads(line[6:]) for line in answer.text.split("\n") if line.startswith("data: ")]
        self.assertEqual([e["type"] for e in events], ["fatal"])
        return events[0]["message"]

    def test_stranger_cannot_ask_a_project(self):
        before = self.snapshot()
        message = self.fatal(self.two, {"project_id": self.project, "question": "что в документах?"})
        self.assertEqual(message, "Проект не найден: возможно, он удалён")
        self.assertEqual(self.snapshot(), before)

    def test_stranger_cannot_continue_a_conversation(self):
        own = self.two.post("/api/projects", json={"name": "Проект user2"}).json()["id"]
        self.add_document(own, "own.md", "Свой документ.")
        before = self.snapshot()
        with patch.object(config, "EMBED_MODEL", self.two.get("/api/projects").json()[0]["embed_model"]):
            message = self.fatal(self.two, {"project_id": own, "conversation_id": self.conversation,
                                            "question": "а дальше?"})
        self.assertEqual(message, "Диалог не найден: возможно, он удалён. Начните новый диалог.")
        self.assertEqual(self.snapshot(), before)

    def test_question_is_logged_with_its_author(self):
        self.assertEqual(self.snapshot()["log"]["user_id"], self.id1)

    def test_session_ends_at_its_time(self):
        conn = connection.connect()
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = %s", (self.id2,))
        conn.commit()
        conn.close()
        self.assertEqual(self.two.get("/api/me").status_code, 401)
        self.assertEqual(self.one.get("/api/me").status_code, 200)

    def test_session_survives_only_in_the_database_as_a_hash(self):
        from sherpa.api.auth import SESSION_COOKIE
        token = self.one.cookies[SESSION_COOKIE]
        conn = connection.connect()
        stored = [row["token_hash"] for row in conn.execute("SELECT token_hash FROM sessions").fetchall()]
        conn.close()
        self.assertNotIn(token, stored)


if __name__ == "__main__":
    unittest.main()
