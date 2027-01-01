"""Доступ к проекту по каждому адресу API: посторонний, пользователь проекта и владелец.

Посторонний не видит и не меняет ничего в чужом проекте — для него проекта нет. Пользователь общего
проекта спрашивает и читает документы, но ничего не меняет. Владельцы могут всё, и второй владелец —
то же, что первый. Нужна база: см. tests.support.DbCase.
"""
import re
from unittest.mock import patch

from sherpa import config, main
from sherpa.storage import answers, connection, conversations, documents, projects, query_log
from tests.support import DbCase, call, reply

NOT_FOUND, REFUSED = 404, 403

# Кому отвечает адрес: see — каждому, кто видит проект; own — только владельцу;
# personal — только автору диалога, даже если проект общий
SEE, OWN, PERSONAL = "see", "own", "personal"


class AccessCase(DbCase):
    """Проект user1 со всем, что у проекта бывает: документ, словарь, справка, описание, диалог с ответом,
    запись «вопрос — ответ»."""

    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Проект user1")
        self.doc, (self.chunk,) = self.add_document(self.project, "policy.md", "Отчёт направляется в срок до 30 дней.")
        self.describe(self.one, self.project, "Сроки отчётности")
        conn = connection.connect()
        self.conversation = conversations.create(conn, self.project, self.id1, "Диалог user1")
        self.log = query_log.add(conn, self.id1, "model", "Проект user1", "вопрос", [], [self.chunk], "ответ",
                                 self.conversation, project_id=self.project)
        conn.execute("UPDATE projects SET note = 'справка user1' WHERE id = %s", (self.project,))
        conn.execute("INSERT INTO glossary (project_id, term, definition) VALUES (%s, 'ОЦВ', 'оценка')",
                     (self.project,))
        conn.commit()
        conn.close()
        # Вопрос пользователя без ответа и запись о человеке — то, что называют адреса людей и разбора вопросов
        self.person = self.add_person(self.one, self.project, "user", email="later@sherpa.test")[-1]["id"]
        self.unanswered = self.log_question(self.project, self.id2, "вопрос без ответа")
        # Закрыть вопрос можно один раз: у ответа владельца — свой
        self.to_answer = self.log_question(self.project, self.id2, "вопрос, на который ответят")
        self.answer = self.one.post(f"/api/projects/{self.project}/answers",
                                    json={"question": "Срок отчёта?", "answer": "30 дней."}).json()["id"]

    def snapshot(self) -> dict:
        """Состояние всего, что принадлежит проекту: после запросов без права оно должно остаться прежним."""
        conn = connection.connect()
        try:
            return {
                "project": projects.get(conn, self.project, self.id1),
                "about": projects.about(conn, self.project),
                "documents": documents.list_for_project(conn, self.project),
                "answers": answers.list_for_project(conn, self.project),
                "glossary": conn.execute("SELECT term FROM glossary WHERE project_id = %s", (self.project,)).fetchall(),
                "note": conn.execute("SELECT note FROM projects WHERE id = %s", (self.project,)).fetchone(),
                "people": conn.execute("SELECT user_id, email, role FROM project_people WHERE project_id = %s "
                                       "ORDER BY id", (self.project,)).fetchall(),
                "conversation": conversations.get(conn, self.conversation, self.id1),
                "log": conn.execute("SELECT id, rating, comment, user_id, resolved_at FROM query_log ORDER BY id")
                           .fetchall(),
            }
        finally:
            conn.close()

    def requests(self) -> dict[tuple[str, str], tuple[str, dict]]:
        """Каждый адрес, который называет проект или его часть по номеру: кому он отвечает и с каким запросом.
        Порядок важен для владельца: то, что удаляет, стоит после того, что читает."""
        file = {"file": ("x.csv", b"term,definition\nA,b\n")}
        return {
            ("GET", "/api/projects/{project_id}/documents"): (SEE, {}),
            ("GET", "/api/documents/{doc_id}/chunks"): (SEE, {}),
            ("GET", "/api/chunks/{chunk_id}"): (SEE, {}),
            ("GET", "/api/projects/{project_id}/about"): (SEE, {}),
            ("GET", "/api/projects/{project_id}/answers"): (SEE, {}),
            ("GET", "/api/projects/{project_id}/conversations"): (SEE, {}),
            ("GET", "/api/conversations/{conversation_id}"): (PERSONAL, {}),
            ("PATCH", "/api/conversations/{conversation_id}"): (PERSONAL, {"json": {"title": "Захвачен"}}),
            ("GET", "/api/projects/{project_id}/access"): (OWN, {}),
            ("GET", "/api/projects/{project_id}/answers/export"): (OWN, {}),
            ("GET", "/api/projects/{project_id}/context"): (OWN, {}),
            ("GET", "/api/projects/{project_id}/search-check"): (OWN, {"params": {"q": "отчёт"}}),
            ("POST", "/api/projects/{project_id}/unanswered/{log_id}/compose"): (OWN, {}),
            ("POST", "/api/projects/{project_id}/unanswered/{log_id}/resolve"): (OWN, {"json": {"resolution": "handled"}}),
            ("POST", "/api/projects/{project_id}/unanswered/{log_id}/answer"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("POST", "/api/projects/{project_id}/answers/similar"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("PUT", "/api/projects/{project_id}/about"): (OWN, {"json": {"description": "Захвачен", "examples": []}}),
            ("POST", "/api/projects/{project_id}/about/draft"): (OWN, {}),
            ("POST", "/api/projects/{project_id}/answers/check"): (OWN, {"json": {"question": "Захвачен?"}}),
            ("PUT", "/api/projects/{project_id}/audience"): (OWN, {"json": {"audience": "listed"}}),
            ("GET", "/api/projects/{project_id}/models"): (OWN, {}),
            ("PUT", "/api/projects/{project_id}/model"): (OWN, {"json": {"model": "second"}}),
            ("POST", "/api/projects/{project_id}/model/check"): (OWN, {"json": {"model": "second"}}),
            ("POST", "/api/projects/{project_id}/people"): (OWN, {"json": {"role": "owner", "email": "x@sherpa.test"}}),
            ("PATCH", "/api/projects/{project_id}/people/{person_id}"): (OWN, {"json": {"role": "owner"}}),
            ("DELETE", "/api/projects/{project_id}/people/{person_id}"): (OWN, {}),
            ("PATCH", "/api/projects/{project_id}"): (OWN, {"json": {"name": "Захвачен"}}),
            ("POST", "/api/projects/{project_id}/documents"): (OWN, {"files": [("files", ("a.md", b"1. text"))]}),
            ("PUT", "/api/projects/{project_id}/glossary"): (OWN, {"files": file}),
            ("DELETE", "/api/projects/{project_id}/glossary"): (OWN, {}),
            ("PUT", "/api/projects/{project_id}/note"): (OWN, {"files": {"file": ("n.txt", b"note")}}),
            ("DELETE", "/api/projects/{project_id}/note"): (OWN, {}),
            ("POST", "/api/projects/{project_id}/answers"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("POST", "/api/projects/{project_id}/answers/import"):
                (OWN, {"files": {"file": ("a.csv", "question,answer\nЗахвачен файлом?,Да.\n".encode())}}),
            ("PUT", "/api/projects/{project_id}/answers/{answer_id}"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("DELETE", "/api/projects/{project_id}/answers/{answer_id}"): (OWN, {}),
            ("DELETE", "/api/documents/{doc_id}"): (OWN, {}),
            ("DELETE", "/api/conversations/{conversation_id}"): (PERSONAL, {}),
            ("DELETE", "/api/projects/{project_id}"): (OWN, {}),
        }

    def fill(self, path: str) -> str:
        ids = {"project_id": self.project, "doc_id": self.doc, "chunk_id": self.chunk,
               "conversation_id": self.conversation, "person_id": self.person,
               "log_id": self.to_answer if path.endswith("/answer") else self.unanswered,
               "answer_id": self.answer}
        return re.sub(r"\{(\w+)\}", lambda m: str(ids[m.group(1)]), path)

    def fatal(self, client, body: dict) -> str:
        events = self.events(client.post("/api/chat", json=body))
        self.assertEqual([e["type"] for e in events], ["fatal"])
        return events[0]["message"]


class StrangerTests(AccessCase):
    """user2 и личный проект user1: проекта для него нет."""

    def test_every_address_with_a_number_is_checked(self):
        with_number = {(method.upper(), path) for path, methods in main.app.openapi()["paths"].items()
                       for method in methods if "{" in path}
        self.assertEqual(with_number, set(self.requests()))

    def test_stranger_gets_not_found_and_changes_nothing(self):
        before = self.snapshot()
        for (method, path), (_, body) in self.requests().items():
            with self.subTest(method=method, path=path):
                answer = self.two.request(method, self.fill(path), **body)
                self.assertEqual(answer.status_code, NOT_FOUND, answer.text)
        self.assertEqual(self.snapshot(), before)

    def test_lists_show_only_own(self):
        self.assertEqual(self.two.get("/api/projects").json(), [])
        self.assertEqual(self.catalog(self.two), [])
        own = self.new_project(self.two, "Проект user2")
        self.assertEqual([p["id"] for p in self.two.get("/api/projects").json()], [own])
        self.assertEqual([p["id"] for p in self.one.get("/api/projects").json()], [self.project])

    def test_stranger_cannot_rate_an_answer(self):
        before = self.snapshot()
        answer = self.two.post("/api/rate", json={"log_id": self.log, "rating": "incorrect", "comment": "чужой"})
        self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.one.post("/api/rate", json={"log_id": self.log, "rating": "correct"}).status_code, 200)

    def test_stranger_cannot_comment_an_answer(self):
        """Комментарий оставляют и без оценки — и тоже только к своему вопросу."""
        before = self.snapshot()
        answer = self.two.post("/api/rate", json={"log_id": self.log, "comment": "чужой"})
        self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.one.post("/api/rate", json={"log_id": self.log, "comment": "свой"}).status_code, 200)
        saved = self.run_sql("SELECT rating, comment FROM query_log WHERE id = %s", (self.log,))[0]
        self.assertEqual((saved["rating"], saved["comment"]), (None, "свой"))
        self.assertEqual(self.one.post("/api/rate", json={"log_id": self.log}).status_code, 422)

    def test_stranger_cannot_ask_a_project(self):
        before = self.snapshot()
        message = self.fatal(self.two, {"project_id": self.project, "question": "что в документах?"})
        self.assertEqual(message, "Проект не найден: возможно, он удалён")
        self.assertEqual(self.snapshot(), before)

    def test_stranger_cannot_continue_a_conversation(self):
        own = self.new_project(self.two, "Проект user2")
        self.add_document(own, "own.md", "Свой документ.")
        before = self.snapshot()
        message = self.fatal(self.two, {"project_id": own, "conversation_id": self.conversation,
                                        "question": "а дальше?"})
        self.assertEqual(message, "Диалог не найден: возможно, он удалён. Начните новый диалог.")
        self.assertEqual(self.snapshot(), before)

    def test_question_is_logged_with_its_author_and_project(self):
        row = self.run_sql("SELECT user_id, project_id FROM query_log WHERE id = %s", (self.log,))[0]
        self.assertEqual((row["user_id"], row["project_id"]), (self.id1, self.project))

    def test_session_ends_at_its_time(self):
        self.run_sql("UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = %s", (self.id2,))
        self.assertEqual(self.two.get("/api/me").status_code, 401)
        self.assertEqual(self.one.get("/api/me").status_code, 200)

    def test_session_survives_only_in_the_database_as_a_hash(self):
        from sherpa.api.auth import SESSION_COOKIE
        token = self.one.cookies[SESSION_COOKIE]
        stored = [row["token_hash"] for row in self.run_sql("SELECT token_hash FROM sessions")]
        self.assertNotIn(token, stored)


class ProjectUserTests(AccessCase):
    """user2 и проект user1, открытый всем: спрашивать и читать можно, менять нельзя."""

    def setUp(self):
        super().setUp()
        self.open_project(self.one, self.project, "all")

    def test_user_reads_but_changes_nothing(self):
        before = self.snapshot()
        expected = {SEE: 200, OWN: REFUSED, PERSONAL: NOT_FOUND}
        for (method, path), (level, body) in self.requests().items():
            with self.subTest(method=method, path=path):
                answer = self.two.request(method, self.fill(path), **body)
                self.assertEqual(answer.status_code, expected[level], answer.text)
                if level == OWN:
                    self.assertEqual(answer.json(), {"detail": "Это может только владелец проекта"})
        self.assertEqual(self.snapshot(), before)

    def test_refusal_is_in_the_request_language(self):
        answer = self.two.delete(f"/api/projects/{self.project}", headers={"Accept-Language": "en"})
        self.assertEqual(answer.json(), {"detail": "Only a project owner can do this"})

    def test_project_is_listed_with_the_role(self):
        listed = {p["id"]: p for p in self.two.get("/api/projects").json()}
        self.assertEqual((listed[self.project]["role"], listed[self.project]["audience"]), ("user", "all"))
        self.assertEqual(self.one.get("/api/projects").json()[0]["role"], "owner")

    def test_user_asks_and_gets_an_answer_with_a_source(self):
        self.llm.replies += [reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                             reply(f"Отчёт направляется за 30 дней [#{self.chunk}].")]
        with patch.object(config, "EMBED_MODEL", self.one.get("/api/projects").json()[0]["embed_model"]):
            events = self.events(self.two.post("/api/chat", json={"project_id": self.project, "question": "Срок?"}))
        done = events[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual([s["id"] for s in done["sources"]], [self.chunk])
        row = self.run_sql("SELECT user_id, project_id FROM query_log WHERE id = %s", (done["log_id"],))[0]
        self.assertEqual((row["user_id"], row["project_id"]), (self.id2, self.project))

    def test_conversations_and_ratings_are_personal(self):
        """Двое спрашивают в одном общем проекте и не видят диалоги и оценки друг друга."""
        conn = connection.connect()
        theirs = conversations.create(conn, self.project, self.id2, "Диалог user2")
        their_log = query_log.add(conn, self.id2, "model", "Проект user1", "вопрос user2", [], [], "ответ", theirs,
                                  project_id=self.project)
        conn.commit()
        conn.close()
        mine = [c["id"] for c in self.one.get(f"/api/projects/{self.project}/conversations").json()]
        yours = [c["id"] for c in self.two.get(f"/api/projects/{self.project}/conversations").json()]
        self.assertEqual((mine, yours), ([self.conversation], [theirs]))
        # Владелец проекта — не исключение: чужой диалог и чужая оценка ему недоступны даже по номеру
        self.assertEqual(self.one.get(f"/api/conversations/{theirs}").status_code, NOT_FOUND)
        self.assertEqual(self.one.delete(f"/api/conversations/{theirs}").status_code, NOT_FOUND)
        self.assertEqual(self.one.post("/api/rate", json={"log_id": their_log, "rating": "correct"}).status_code,
                         NOT_FOUND)
        self.assertEqual(self.two.get(f"/api/conversations/{self.conversation}").status_code, NOT_FOUND)
        self.assertEqual(self.two.post("/api/rate", json={"log_id": their_log, "rating": "incorrect",
                                                          "comment": "не та редакция"}).status_code, 200)

    def test_closing_the_project_hides_it_again(self):
        self.assertEqual(self.two.get(f"/api/projects/{self.project}/documents").status_code, 200)
        self.open_project(self.one, self.project, "private")
        self.assertEqual(self.two.get(f"/api/projects/{self.project}/documents").status_code, NOT_FOUND)
        self.assertEqual(self.two.get(f"/api/chunks/{self.chunk}").status_code, NOT_FOUND)
        self.assertEqual(self.catalog(self.two), [])
        message = self.fatal(self.two, {"project_id": self.project, "question": "что в документах?"})
        self.assertEqual(message, "Проект не найден: возможно, он удалён")


class SecondOwnerTests(AccessCase):
    """user3 — второй владелец личного проекта user1: ему отвечает всё то же, что первому."""

    def setUp(self):
        super().setUp()
        self.add_person(self.one, self.project, "owner", user_id=self.id3)
        # Свой диалог: чужой не открыть и владельцу
        conn = connection.connect()
        self.conversation = conversations.create(conn, self.project, self.id3, "Диалог user3")
        conn.commit()
        conn.close()

    def test_second_owner_can_do_everything(self):
        # Модель вызывают три адреса, в порядке таблицы: набросок ответа, черновик описания, проверка ответа
        self.llm.replies += [reply(tool_calls=[call("propose", {"question": "Срок?", "answer": "30 дней."})]),
                             reply(tool_calls=[call("propose", {"description": "Черновик", "examples": ["Срок?"]})]),
                             reply("Ответ.")]
        with patch.object(config, "EMBED_MODEL", self.one.get("/api/projects").json()[0]["embed_model"]):
            for (method, path), (_, body) in self.requests().items():
                with self.subTest(method=method, path=path):
                    answer = self.three.request(method, self.fill(path), **body)
                    self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(self.one.get("/api/projects").json(), [])   # проект удалён вторым владельцем

    def test_owner_sees_who_changed_what(self):
        self.three.put(f"/api/projects/{self.project}/note", files={"file": ("n.txt", "новая справка".encode())})
        self.describe(self.three, self.project, "Описание от второго владельца")
        self.add_document(self.project, "new.md", "Новый документ.", user_id=self.id3)
        context = self.one.get(f"/api/projects/{self.project}/context").json()
        self.assertEqual((context["note"], context["note_by"]), ("новая справка", "Анна Третья"))
        self.assertIsNotNone(context["note_at"])
        self.assertEqual(self.one.get(f"/api/projects/{self.project}/about").json()["about_by"], "Анна Третья")
        added = {d["source_file"]: d["added_by"] for d in self.one.get(f"/api/projects/{self.project}/documents").json()}
        self.assertEqual(added, {"policy.md": None, "new.md": "Анна Третья"})


if __name__ == "__main__":
    import unittest
    unittest.main()
