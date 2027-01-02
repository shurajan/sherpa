"""Доступ к пространству по каждому адресу API: посторонний, пользователь пространства и владелец.

Посторонний не видит и не меняет ничего в чужом пространстве — для него пространства нет. Пользователь общего
пространства спрашивает и читает документы, но ничего не меняет. Владельцы могут всё, и второй владелец —
то же, что первый. Нужна база: см. tests.support.DbCase.
"""
import re
from unittest.mock import patch

from sherpa import config, main
from sherpa.storage import answers, connection, conversations, documents, spaces, query_log
from tests.support import DbCase, call, reply

NOT_FOUND, REFUSED = 404, 403

# Кому отвечает адрес: see — каждому, кто видит пространство; own — только владельцу;
# personal — только автору диалога или вопроса владельцу, даже если пространство общее;
# ask — тому, кто пространство видит, но не владеет им: владельцу спрашивать некого
SEE, OWN, PERSONAL, ASK = "see", "own", "personal", "ask"


class AccessCase(DbCase):
    """Пространство user1 со всем, что у пространства бывает: документ, словарь, справка, описание, диалог с ответом,
    запись «вопрос — ответ»."""

    def setUp(self):
        super().setUp()
        self.space = self.new_space(self.one, "Пространство user1")
        self.doc, (self.chunk,) = self.add_document(self.space, "policy.md", "Отчёт направляется в срок до 30 дней.")
        self.describe(self.one, self.space, "Сроки отчётности")
        conn = connection.connect()
        self.conversation = conversations.create(conn, self.space, self.id1, "Диалог user1")
        self.log = query_log.add(conn, self.id1, "model", "Пространство user1", "вопрос", [], [self.chunk], "ответ",
                                 self.conversation, space_id=self.space)
        conn.execute("UPDATE spaces SET note = 'справка user1' WHERE id = %s", (self.space,))
        conn.execute("INSERT INTO glossary (space_id, term, definition) VALUES (%s, 'ОЦВ', 'оценка')",
                     (self.space,))
        conn.commit()
        conn.close()
        # Вопрос владельцам и запись о человеке — то, что называют адреса людей и открытых вопросов.
        # Вопросы задал user3: в тестах он то посторонний, то пользователь, то второй владелец пространства
        self.person = self.add_person(self.one, self.space, "user", email="later@sherpa.test")[-1]["id"]
        self.unanswered = self.owner_question(self.space, self.id3, "вопрос владельцам")
        # Закрыть вопрос можно один раз: у ответа владельца — свой
        self.to_answer = self.owner_question(self.space, self.id3, "вопрос, на который ответят")
        self.answer = self.one.post(f"/api/spaces/{self.space}/answers",
                                    json={"question": "Срок отчёта?", "answer": "30 дней."}).json()["id"]

    def snapshot(self) -> dict:
        """Состояние всего, что принадлежит пространству: после запросов без права оно должно остаться прежним."""
        conn = connection.connect()
        try:
            return {
                "space": spaces.get(conn, self.space, self.id1),
                "about": spaces.about(conn, self.space),
                "documents": documents.list_for_space(conn, self.space),
                "answers": answers.list_for_space(conn, self.space),
                "glossary": conn.execute("SELECT term FROM glossary WHERE space_id = %s", (self.space,)).fetchall(),
                "note": conn.execute("SELECT note FROM spaces WHERE id = %s", (self.space,)).fetchone(),
                "people": conn.execute("SELECT user_id, email, role FROM space_people WHERE space_id = %s "
                                       "ORDER BY id", (self.space,)).fetchall(),
                "conversation": conversations.get(conn, self.conversation, self.id1),
                "log": conn.execute("SELECT id, user_id, question FROM query_log ORDER BY id").fetchall(),
                "questions": conn.execute("SELECT id, user_id, question, context, resolved_at, seen_at "
                                          "FROM owner_questions ORDER BY id").fetchall(),
            }
        finally:
            conn.close()

    def requests(self) -> dict[tuple[str, str], tuple[str, dict]]:
        """Каждый адрес, который называет пространство или его часть по номеру: кому он отвечает и с каким запросом.
        Порядок важен для владельца: то, что удаляет, стоит после того, что читает."""
        file = {"file": ("x.csv", b"term,definition\nA,b\n")}
        return {
            ("GET", "/api/spaces/{space_id}/documents"): (SEE, {}),
            ("GET", "/api/documents/{doc_id}/chunks"): (SEE, {}),
            ("GET", "/api/chunks/{chunk_id}"): (SEE, {}),
            ("GET", "/api/spaces/{space_id}/about"): (SEE, {}),
            ("GET", "/api/spaces/{space_id}/answers"): (SEE, {}),
            ("GET", "/api/spaces/{space_id}/conversations"): (SEE, {}),
            ("GET", "/api/conversations/{conversation_id}"): (PERSONAL, {}),
            ("PATCH", "/api/conversations/{conversation_id}"): (PERSONAL, {"json": {"title": "Захвачен"}}),
            ("GET", "/api/spaces/{space_id}/access"): (OWN, {}),
            ("GET", "/api/spaces/{space_id}/answers/export"): (OWN, {}),
            ("GET", "/api/spaces/{space_id}/context"): (OWN, {}),
            ("GET", "/api/spaces/{space_id}/search-check"): (OWN, {"params": {"q": "отчёт"}}),
            ("GET", "/api/spaces/{space_id}/questions"): (SEE, {}),
            ("GET", "/api/spaces/{space_id}/personal-context"): (SEE, {}),
            ("PUT", "/api/spaces/{space_id}/personal-context"): (SEE, {"json": {"text": "Я из продаж"}}),
            ("POST", "/api/spaces/{space_id}/questions/context"): (ASK, {"json": {}}),
            ("POST", "/api/spaces/{space_id}/questions"): (ASK, {"json": {"question": "Захвачен?"}}),
            ("POST", "/api/questions/{question_id}/seen"): (PERSONAL, {}),
            ("POST", "/api/spaces/{space_id}/unanswered/{question_id}/compose"): (OWN, {}),
            ("POST", "/api/spaces/{space_id}/unanswered/{question_id}/dismiss"): (OWN, {}),
            ("POST", "/api/spaces/{space_id}/unanswered/{question_id}/answer"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("POST", "/api/spaces/{space_id}/answers/similar"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("PUT", "/api/spaces/{space_id}/about"): (OWN, {"json": {"description": "Захвачен", "examples": []}}),
            ("POST", "/api/spaces/{space_id}/about/draft"): (OWN, {}),
            ("POST", "/api/spaces/{space_id}/answers/check"): (OWN, {"json": {"question": "Захвачен?"}}),
            ("PUT", "/api/spaces/{space_id}/audience"): (OWN, {"json": {"audience": "listed"}}),
            ("GET", "/api/spaces/{space_id}/models"): (OWN, {}),
            ("PUT", "/api/spaces/{space_id}/model"): (OWN, {"json": {"model": "second"}}),
            ("POST", "/api/spaces/{space_id}/model/check"): (OWN, {"json": {"model": "second"}}),
            ("POST", "/api/spaces/{space_id}/people"): (OWN, {"json": {"role": "owner", "email": "x@sherpa.test"}}),
            ("PATCH", "/api/spaces/{space_id}/people/{person_id}"): (OWN, {"json": {"role": "owner"}}),
            ("DELETE", "/api/spaces/{space_id}/people/{person_id}"): (OWN, {}),
            ("PATCH", "/api/spaces/{space_id}"): (OWN, {"json": {"name": "Захвачен"}}),
            ("POST", "/api/spaces/{space_id}/documents"): (OWN, {"files": [("files", ("a.md", b"1. text"))]}),
            ("PUT", "/api/spaces/{space_id}/glossary"): (OWN, {"files": file}),
            ("DELETE", "/api/spaces/{space_id}/glossary"): (OWN, {}),
            ("PUT", "/api/spaces/{space_id}/note"): (OWN, {"files": {"file": ("n.txt", b"note")}}),
            ("DELETE", "/api/spaces/{space_id}/note"): (OWN, {}),
            ("POST", "/api/spaces/{space_id}/answers"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("POST", "/api/spaces/{space_id}/answers/import"):
                (OWN, {"files": {"file": ("a.csv", "question,answer\nЗахвачен файлом?,Да.\n".encode())}}),
            ("PUT", "/api/spaces/{space_id}/answers/{answer_id}"): (OWN, {"json": {"question": "Захвачен?", "answer": "Да."}}),
            ("DELETE", "/api/spaces/{space_id}/answers/{answer_id}"): (OWN, {}),
            ("DELETE", "/api/documents/{doc_id}"): (OWN, {}),
            ("DELETE", "/api/conversations/{conversation_id}"): (PERSONAL, {}),
            ("DELETE", "/api/spaces/{space_id}"): (OWN, {}),
        }

    def fill(self, path: str) -> str:
        ids = {"space_id": self.space, "doc_id": self.doc, "chunk_id": self.chunk,
               "conversation_id": self.conversation, "person_id": self.person,
               "question_id": self.to_answer if path.endswith("/answer") else self.unanswered,
               "answer_id": self.answer}
        return re.sub(r"\{(\w+)\}", lambda m: str(ids[m.group(1)]), path)

    def fatal(self, client, body: dict) -> str:
        events = self.events(client.post("/api/chat", json=body))
        self.assertEqual([e["type"] for e in events], ["fatal"])
        return events[0]["message"]


class StrangerTests(AccessCase):
    """user2 и личное пространство user1: пространства для него нет."""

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
        self.assertEqual(self.two.get("/api/spaces").json(), [])
        self.assertEqual(self.catalog(self.two), [])
        own = self.new_space(self.two, "Пространство user2")
        self.assertEqual([p["id"] for p in self.two.get("/api/spaces").json()], [own])
        self.assertEqual([p["id"] for p in self.one.get("/api/spaces").json()], [self.space])

    def test_stranger_cannot_ask_a_space(self):
        before = self.snapshot()
        message = self.fatal(self.two, {"space_id": self.space, "question": "что в документах?"})
        self.assertEqual(message, "Пространство не найдено: возможно, оно удалено")
        self.assertEqual(self.snapshot(), before)

    def test_stranger_cannot_continue_a_conversation(self):
        own = self.new_space(self.two, "Пространство user2")
        self.add_document(own, "own.md", "Свой документ.")
        before = self.snapshot()
        message = self.fatal(self.two, {"space_id": own, "conversation_id": self.conversation,
                                        "question": "а дальше?"})
        self.assertEqual(message, "Диалог не найден: возможно, он удалён. Начните новый диалог.")
        self.assertEqual(self.snapshot(), before)

    def test_question_is_logged_with_its_author_and_space(self):
        row = self.run_sql("SELECT user_id, space_id FROM query_log WHERE id = %s", (self.log,))[0]
        self.assertEqual((row["user_id"], row["space_id"]), (self.id1, self.space))

    def test_session_ends_at_its_time(self):
        self.run_sql("UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = %s", (self.id2,))
        self.assertEqual(self.two.get("/api/me").status_code, 401)
        self.assertEqual(self.one.get("/api/me").status_code, 200)

    def test_session_survives_only_in_the_database_as_a_hash(self):
        from sherpa.api.auth import SESSION_COOKIE
        token = self.one.cookies[SESSION_COOKIE]
        stored = [row["token_hash"] for row in self.run_sql("SELECT token_hash FROM sessions")]
        self.assertNotIn(token, stored)


class SpaceUserTests(AccessCase):
    """user2 и пространство user1, открытое всем: спрашивать и читать можно, менять нельзя."""

    def setUp(self):
        super().setUp()
        self.open_space(self.one, self.space, "all")

    def test_user_reads_but_changes_nothing(self):
        before = self.snapshot()
        expected = {SEE: 200, OWN: REFUSED, PERSONAL: NOT_FOUND}
        for (method, path), (level, body) in self.requests().items():
            if level == ASK:
                continue    # спросить владельцев пользователь может: см. test_user_asks_the_owners
            with self.subTest(method=method, path=path):
                answer = self.two.request(method, self.fill(path), **body)
                self.assertEqual(answer.status_code, expected[level], answer.text)
                if level == OWN:
                    self.assertEqual(answer.json(), {"detail": "Это может только владелец пространства"})
        self.assertEqual(self.snapshot(), before)

    def test_user_asks_the_owners(self):
        """Вопрос владельцам задаёт пользователь пространства; он пополняет только список вопросов."""
        before = self.snapshot()
        for (method, path), (level, body) in self.requests().items():
            if level == ASK:
                with self.subTest(method=method, path=path):
                    self.assertEqual(self.two.request(method, self.fill(path), **body).status_code, 200)
        after = self.snapshot()
        known = before.pop("questions")
        added = [q for q in after.pop("questions") if q not in known]
        self.assertEqual([(q["user_id"], q["question"], q["context"]) for q in added], [(self.id2, "Захвачен?", None)])
        # У владельца стало на один открытый вопрос больше; остальное в пространстве прежнее
        self.assertEqual(after["space"].pop("unanswered"), before["space"].pop("unanswered") + 1)
        self.assertEqual(after, before)
        self.assertEqual(self.llm.requests, [])               # без диалога модель не вызывалась

    def test_questions_to_the_owners_are_personal(self):
        """Свои вопросы владельцам видит только спросивший — и владельцы в своей очереди."""
        mine = self.two.post(f"/api/spaces/{self.space}/questions", json={"question": "Вопрос user2"}).json()["id"]
        listed = lambda client: [q["id"] for q in client.get(f"/api/spaces/{self.space}/questions").json()]
        self.assertEqual((listed(self.two), listed(self.three), listed(self.one)),
                         ([mine], [self.to_answer, self.unanswered], []))
        self.assertEqual(self.three.post(f"/api/questions/{mine}/seen").status_code, NOT_FOUND)
        self.assertEqual(self.one.post(f"/api/questions/{mine}/seen").status_code, NOT_FOUND)
        self.assertEqual(self.two.post(f"/api/questions/{mine}/seen").status_code, 200)
        self.assertIn(mine, [q["id"] for q in self.one.get("/api/unanswered").json()])
        self.assertEqual(self.two.get("/api/unanswered").json(), [])

    def test_refusal_is_in_the_request_language(self):
        answer = self.two.delete(f"/api/spaces/{self.space}", headers={"Accept-Language": "en"})
        self.assertEqual(answer.json(), {"detail": "Only a space owner can do this"})

    def test_space_is_listed_with_the_role(self):
        listed = {p["id"]: p for p in self.two.get("/api/spaces").json()}
        self.assertEqual((listed[self.space]["role"], listed[self.space]["audience"]), ("user", "all"))
        self.assertEqual(self.one.get("/api/spaces").json()[0]["role"], "owner")

    def test_user_asks_and_gets_an_answer_with_a_source(self):
        self.llm.replies += [reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                             reply(f"Отчёт направляется за 30 дней [#{self.chunk}].")]
        with patch.object(config, "EMBED_MODEL", self.one.get("/api/spaces").json()[0]["embed_model"]):
            events = self.events(self.two.post("/api/chat", json={"space_id": self.space, "question": "Срок?"}))
        done = events[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual([s["id"] for s in done["sources"]], [self.chunk])
        row = self.run_sql("SELECT user_id, space_id FROM query_log WHERE id = %s", (done["log_id"],))[0]
        self.assertEqual((row["user_id"], row["space_id"]), (self.id2, self.space))

    def test_conversations_and_ratings_are_personal(self):
        """Двое спрашивают в одном общем пространстве и не видят диалоги и оценки друг друга."""
        conn = connection.connect()
        theirs = conversations.create(conn, self.space, self.id2, "Диалог user2")
        query_log.add(conn, self.id2, "model", "Пространство user1", "вопрос user2", [], [], "ответ", theirs,
                      space_id=self.space)
        conn.commit()
        conn.close()
        mine = [c["id"] for c in self.one.get(f"/api/spaces/{self.space}/conversations").json()]
        yours = [c["id"] for c in self.two.get(f"/api/spaces/{self.space}/conversations").json()]
        self.assertEqual((mine, yours), ([self.conversation], [theirs]))
        # Владелец пространства — не исключение: чужой диалог ему недоступен даже по номеру, и краткое
        # содержание чужого диалога для вопроса владельцу никто не получит
        self.assertEqual(self.one.get(f"/api/conversations/{theirs}").status_code, NOT_FOUND)
        self.assertEqual(self.one.delete(f"/api/conversations/{theirs}").status_code, NOT_FOUND)
        self.assertEqual(self.two.get(f"/api/conversations/{self.conversation}").status_code, NOT_FOUND)
        for conversation in (self.conversation, 99999):
            answer = self.two.post(f"/api/spaces/{self.space}/questions/context",
                                   json={"conversation_id": conversation})
            self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(self.llm.requests, [])

    def test_closing_the_space_hides_it_again(self):
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/documents").status_code, 200)
        self.open_space(self.one, self.space, "private")
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/documents").status_code, NOT_FOUND)
        self.assertEqual(self.two.get(f"/api/chunks/{self.chunk}").status_code, NOT_FOUND)
        self.assertEqual(self.catalog(self.two), [])
        message = self.fatal(self.two, {"space_id": self.space, "question": "что в документах?"})
        self.assertEqual(message, "Пространство не найдено: возможно, оно удалено")


class SecondOwnerTests(AccessCase):
    """user3 — второй владелец личного пространства user1: ему отвечает всё то же, что первому."""

    def setUp(self):
        super().setUp()
        self.add_person(self.one, self.space, "owner", user_id=self.id3)
        # Свой диалог: чужой не открыть и владельцу
        conn = connection.connect()
        self.conversation = conversations.create(conn, self.space, self.id3, "Диалог user3")
        conn.commit()
        conn.close()

    def test_second_owner_can_do_everything(self):
        # Модель вызывают три адреса, в порядке таблицы: набросок ответа, черновик описания, проверка ответа
        self.llm.replies += [reply(tool_calls=[call("propose", {"question": "Срок?", "answer": "30 дней."})]),
                             reply(tool_calls=[call("propose", {"description": "Черновик", "examples": ["Срок?"]})]),
                             reply("Ответ.")]
        with patch.object(config, "EMBED_MODEL", self.one.get("/api/spaces").json()[0]["embed_model"]):
            for (method, path), (level, body) in self.requests().items():
                with self.subTest(method=method, path=path):
                    answer = self.three.request(method, self.fill(path), **body)
                    if level == ASK:      # владельцу спрашивать некого
                        self.assertEqual((answer.status_code, answer.json()),
                                         (REFUSED, {"detail": "Вы владелец этого пространства: спрашивать некого"}))
                    else:
                        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(self.one.get("/api/spaces").json(), [])   # пространство удалено вторым владельцем

    def test_owner_sees_who_changed_what(self):
        self.three.put(f"/api/spaces/{self.space}/note", files={"file": ("n.txt", "новая справка".encode())})
        self.describe(self.three, self.space, "Описание от второго владельца")
        self.add_document(self.space, "new.md", "Новый документ.", user_id=self.id3)
        context = self.one.get(f"/api/spaces/{self.space}/context").json()
        self.assertEqual((context["note"], context["note_by"]), ("новая справка", "Анна Третья"))
        self.assertIsNotNone(context["note_at"])
        self.assertEqual(self.one.get(f"/api/spaces/{self.space}/about").json()["about_by"], "Анна Третья")
        added = {d["source_file"]: d["added_by"] for d in self.one.get(f"/api/spaces/{self.space}/documents").json()}
        self.assertEqual(added, {"policy.md": None, "new.md": "Анна Третья"})


if __name__ == "__main__":
    import unittest
    unittest.main()
