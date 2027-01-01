"""Владелец отвечает на вопрос без ответа (фича 23, этап 4): ответ становится записью знаний
проекта, вопрос закрывается, спросивший владельцам назван. Нужна база: см. tests.support.DbCase.
"""
from unittest.mock import patch

from sherpa import config
from sherpa.rag import advisor
from tests.support import DbCase, browser, call, reply, sign_in

NOT_FOUND, REFUSED = 404, 403
ASKED = "Привет! Я из отдела продаж, когда мне сдавать отчёт?"
QUESTION = "В какой срок направляется отчёт?"
ANSWER = "Отчёт направляется в течение 30 дней после окончания квартала."


class ReplyCase(DbCase):
    TOPICS = {"report": ["отчёт", "report"], "fee": ["комисси"]}

    def setUp(self):
        super().setUp()
        self.project = self.shared_project(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, self.project, "owner", user_id=self.id3)
        self.log = self.log_question(self.project, self.id2, ASKED)

    def unanswered(self, client=None) -> list[dict]:
        answer = (client or self.one).get("/api/unanswered")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def waiting(self, client=None) -> int:
        projects = (client or self.one).get("/api/projects").json()
        return next(p["unanswered"] for p in projects if p["id"] == self.project)

    def answer(self, client=None, log_id: int | None = None, question: str = QUESTION, answer: str = ANSWER,
               project: int | None = None, **extra):
        return (client or self.one).post(
            f"/api/projects/{project or self.project}/unanswered/{log_id or self.log}/answer",
            json={"question": question, "answer": answer, **extra})

    def entries(self, client=None) -> list[dict]:
        return (client or self.one).get(f"/api/projects/{self.project}/answers").json()

    def similar(self, question: str, answer: str, client=None):
        return (client or self.one).post(f"/api/projects/{self.project}/answers/similar",
                                         json={"question": question, "answer": answer})

    def fourth(self):
        """Четвёртый человек: проект открыт всем, поэтому он его пользователь."""
        client = browser()
        sign_in(self.idp, client, "user4")
        return client

    def log_row(self, log_id: int | None = None) -> dict:
        return self.run_sql("SELECT resolution, resolved_by, answer_id FROM query_log WHERE id = %s",
                            (log_id or self.log,))[0]


class AskerTests(ReplyCase):
    def test_owners_see_who_asked(self):
        (question,) = self.unanswered()
        self.assertEqual(question["asker"], {"name": "user2", "email": "user2@sherpa.test"})
        self.assertEqual(self.unanswered(self.three)[0]["asker"], question["asker"])

    def test_nobody_else_gets_the_question_or_the_name(self):
        """Пользователь проекта и сам спросивший владельцами не являются: список у них пуст."""
        self.assertEqual(self.unanswered(self.two), [])
        self.assertEqual(self.unanswered(self.fourth()), [])

    def test_question_of_a_person_who_is_gone_has_no_asker(self):
        self.run_sql("UPDATE query_log SET user_id = NULL WHERE id = %s RETURNING id", (self.log,))
        self.assertIsNone(self.unanswered()[0]["asker"])


class ReplyTests(ReplyCase):
    def test_answer_becomes_an_entry_and_closes_the_question(self):
        saved = self.answer(self.three)
        self.assertEqual(saved.status_code, 200, saved.text)
        (entry,) = self.entries()
        self.assertEqual((entry["id"], entry["question"], entry["answer"], entry["kind"], entry["created_by"]),
                         (saved.json()["id"], QUESTION, ANSWER, "clarification", "Анна Третья"))
        self.assertEqual(self.log_row(), {"resolution": "answered", "resolved_by": self.id3, "answer_id": entry["id"]})
        # Из списка вопрос уходит у всех владельцев, и число на вкладке — тоже
        self.assertEqual((self.unanswered(), self.unanswered(self.three), self.waiting(), self.waiting(self.three)),
                         ([], [], 0, 0))

    def test_entry_does_not_name_the_asker(self):
        """Запись видят все пользователи проекта: в ней только то, что написал владелец."""
        self.answer()
        for client in (self.one, self.two):
            text = str(self.entries(client))
            self.assertNotIn("user2", text)
            self.assertNotIn("отдела продаж", text)
        fragment = self.run_sql("SELECT path, text FROM chunks WHERE doc_type = 'project_answer'")
        self.assertEqual(fragment, [{"path": QUESTION, "text": ANSWER}])

    def test_the_same_question_from_another_person_is_answered_with_the_entry(self):
        entry = self.answer().json()
        self.llm.replies += [reply(tool_calls=[call("search", {"query": "когда сдавать отчёт"})]),
                             reply(f"В течение 30 дней после квартала [#{entry['fragment_id']}].")]
        events = self.events(self.fourth().post("/api/chat", json={"project_id": self.project, "question": ASKED}))
        (source,) = events[-1]["sources"]
        self.assertEqual((source["answer_id"], source["path"], source["text"]), (entry["id"], QUESTION, ANSWER))
        self.assertEqual(self.unanswered(), [])   # ответ с источником владельцев не ждёт

    def test_only_an_owner_answers(self):
        self.assertEqual(self.answer(self.two).status_code, REFUSED)
        self.assertEqual(self.answer(self.fourth()).status_code, REFUSED)
        self.assertEqual((self.entries(), self.waiting()), ([], 1))

    def test_closed_question_cannot_be_answered(self):
        self.one.post(f"/api/projects/{self.project}/unanswered/{self.log}/resolve", json={"resolution": "dismissed"})
        self.assertEqual(self.answer().status_code, NOT_FOUND)
        self.assertEqual(self.entries(), [])
        self.assertEqual(self.log_row()["resolution"], "dismissed")

    def test_question_is_answered_once(self):
        self.assertEqual(self.answer().status_code, 200)
        self.assertEqual(self.answer(self.three, answer="Другой ответ.").status_code, NOT_FOUND)
        self.assertEqual([e["answer"] for e in self.entries()], [ANSWER])

    def test_question_that_does_not_wait_cannot_be_answered(self):
        """Вопрос, который человек владельцам не передал, и вопрос владельца в список не попадают:
        отвечать на них этим путём нельзя."""
        fine = self.log_question(self.project, self.id2, "не передан", asked=False)
        own = self.log_question(self.project, self.id1, "вопрос владельца")
        for log_id in (fine, own):
            self.assertEqual(self.answer(log_id=log_id).status_code, NOT_FOUND)
        self.assertEqual(self.entries(), [])

    def test_question_of_another_project_cannot_be_answered_here(self):
        other = self.shared_project(self.two, "Чужой", "Другое")
        theirs = self.log_question(other, self.id3, "без источника")
        self.assertEqual(self.answer(log_id=theirs).status_code, NOT_FOUND)
        self.assertEqual(self.answer(log_id=theirs, project=other).status_code, REFUSED)
        self.assertEqual(len(self.unanswered(self.two)), 1)

    def test_empty_or_long_answer_leaves_the_question_waiting(self):
        for body in ({"question": " ", "answer": ANSWER}, {"question": QUESTION, "answer": ""},
                     {"question": QUESTION, "answer": "а" * 2501}):
            self.assertEqual(self.answer(**body).status_code, 400)
        self.assertEqual((self.entries(), self.waiting()), ([], 1))

    def test_embedding_failure_saves_nothing(self):
        self.embedder.broken = True
        self.assertEqual(self.answer().status_code, 502)
        self.assertEqual((self.entries(), self.waiting(), self.log_row()["resolution"]), ([], 1, None))

    def test_closing_by_hand_does_not_take_answered(self):
        closed = self.one.post(f"/api/projects/{self.project}/unanswered/{self.log}/resolve",
                               json={"resolution": "answered"})
        self.assertEqual(closed.status_code, 422)
        self.assertEqual(self.waiting(), 1)

    def test_deleted_entry_leaves_the_question_closed(self):
        entry = self.answer().json()
        self.one.delete(f"/api/projects/{self.project}/answers/{entry['id']}")
        self.assertEqual(self.log_row(), {"resolution": "answered", "resolved_by": self.id1, "answer_id": None})
        self.assertEqual(self.unanswered(), [])


class ExtendTests(ReplyCase):
    """Похожая запись уже есть: владелец дополняет её, а не заводит вторую о том же."""

    def setUp(self):
        super().setUp()
        saved = self.one.post(f"/api/projects/{self.project}/answers", json={"question": QUESTION, "answer": ANSWER})
        self.entry = saved.json()
        self.fee = self.one.post(f"/api/projects/{self.project}/answers",
                                 json={"question": "Какая комиссия?", "answer": "Комиссия — 1 %."}).json()

    def test_similar_entries_are_those_about_the_same(self):
        found = self.similar("Когда сдавать отчёт отделу продаж?", "До 30-го числа.")
        self.assertEqual(found.status_code, 200, found.text)
        self.assertEqual(found.json(), [{"id": self.entry["id"], "question": QUESTION, "answer": ANSWER,
                                         "updated_at": self.entry["updated_at"]}])

    def test_nothing_similar_about_another_topic(self):
        self.assertEqual(self.similar("Сколько дней отпуска?", "28 дней.").json(), [])

    def test_threshold_comes_from_settings(self):
        with patch.object(config, "ANSWERS_SIMILAR_MIN", -1.0):
            found = self.similar("Когда сдавать отчёт?", "До 30-го числа.").json()
        self.assertEqual([e["id"] for e in found], [self.entry["id"], self.fee["id"]])   # сначала самая близкая

    def test_similar_is_for_owners_and_changes_nothing(self):
        self.assertEqual(self.similar(QUESTION, ANSWER, self.two).status_code, REFUSED)
        self.assertEqual(self.similar(" ", ANSWER).status_code, 400)
        self.similar(QUESTION, ANSWER)
        self.assertEqual(len(self.entries()), 2)

    def test_answer_extends_an_entry(self):
        longer = ANSWER + "\n\nОтдел продаж сдаёт его в тот же срок."
        saved = self.answer(answer=longer, answer_id=self.entry["id"])
        self.assertEqual(saved.status_code, 200, saved.text)
        extended = next(e for e in self.entries() if e["id"] == self.entry["id"])
        self.assertEqual((extended["answer"], extended["updated_by"], len(self.entries())), (longer, "user1", 2))
        self.assertNotEqual(extended["fragment_id"], self.entry["fragment_id"])   # правка заменяет фрагмент
        self.assertEqual(self.log_row(), {"resolution": "answered", "resolved_by": self.id1,
                                          "answer_id": self.entry["id"]})

    def test_entry_that_already_answers_is_linked_as_it_is(self):
        """Запись подошла слово в слово: менять её и считать вектор заново незачем."""
        self.embedder.broken = True
        saved = self.answer(answer_id=self.entry["id"])
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["fragment_id"], self.entry["fragment_id"])
        self.assertEqual(self.log_row()["answer_id"], self.entry["id"])

    def test_unknown_entry_leaves_the_question_waiting(self):
        other = self.new_project(self.one, "Другой")
        theirs = self.one.post(f"/api/projects/{other}/answers", json={"question": "Чужой?", "answer": "Да."}).json()
        for answer_id in (99999, theirs["id"]):
            self.assertEqual(self.answer(answer_id=answer_id).status_code, NOT_FOUND)
        self.assertEqual(self.waiting(), 1)


class ClarificationTests(ReplyCase):
    """Спросивший видит ответ владельца в своём диалоге (этап 5): блок под ответом модели
    и отметка на диалоге, пока он его не открыл."""

    def setUp(self):
        super().setUp()
        # Настоящий вопрос в диалоге; человек нажал под ответом «Уточнить у владельца» —
        # без этого владельцы вопроса не видят
        self.asked = self.ask(self.two, ASKED)
        self.turn, self.conversation = self.asked["log_id"], self.asked["conversation"]["id"]
        self.assertEqual(self.two.post("/api/ask", json={"log_id": self.turn, "text": "а по факту как?"}).status_code,
                         200)

    def ask(self, client, question: str, conversation: int | None = None) -> dict:
        self.llm.replies.append(reply("В документах ответа нет."))
        body = {"project_id": self.project, "question": question, "conversation_id": conversation}
        done = self.events(client.post("/api/chat", json=body))[-1]
        self.assertEqual(done["type"], "done", done)
        return done

    def conversations(self, client=None) -> dict[int, bool]:
        """Диалоги человека в проекте: стоит ли на каждом отметка о новом разъяснении."""
        found = (client or self.two).get(f"/api/projects/{self.project}/conversations").json()
        return {c["id"]: c["unread"] for c in found}

    def opened(self, client=None, conversation: int | None = None) -> dict:
        answer = (client or self.two).get(f"/api/conversations/{conversation or self.conversation}")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def clarifications(self) -> list[dict | None]:
        return [turn["clarification"] for turn in self.opened()["turns"]]

    def test_nothing_before_the_owner_answers(self):
        self.assertFalse(self.asked["conversation"]["unread"])
        self.assertEqual(self.conversations(), {self.conversation: False})
        self.assertEqual(self.clarifications(), [None])
        asked = self.opened()["turns"][0]["asked"]
        self.assertEqual((asked["text"], asked["closed"]), ("а по факту как?", False))

    def test_asker_sees_that_the_owners_closed_the_question_without_an_answer(self):
        closed = self.one.post(f"/api/projects/{self.project}/unanswered/{self.turn}/resolve",
                               json={"resolution": "dismissed"})
        self.assertEqual(closed.status_code, 200)
        turn = self.opened()["turns"][0]
        self.assertEqual((turn["asked"]["closed"], turn["clarification"]), (True, None))

    def test_answer_appears_under_the_question_it_answers(self):
        later = self.ask(self.two, "А комиссия какая?", self.conversation)
        entry = self.answer(log_id=self.turn).json()
        first, second = self.opened()["turns"]
        self.assertEqual(first["clarification"], {"answer_id": entry["id"], "question": QUESTION, "text": ANSWER,
                                                  "updated_at": entry["updated_at"]})
        self.assertEqual((second["log_id"], second["clarification"]), (later["log_id"], None))

    def test_block_does_not_name_the_owner(self):
        self.answer(self.three, log_id=self.turn)
        self.assertNotIn("Анна Третья", str(self.opened()))
        self.assertNotIn("Анна Третья", str(self.two.get(f"/api/projects/{self.project}/conversations").json()))

    def test_conversation_is_marked_until_its_author_opens_it(self):
        other = self.ask(self.two, "Другой вопрос")["conversation"]["id"]
        self.answer(log_id=self.turn)
        self.assertEqual(self.conversations(), {self.conversation: True, other: False})
        self.opened(conversation=other)                       # открыт другой диалог: отметка на месте
        self.assertEqual(self.conversations()[self.conversation], True)
        self.assertFalse(self.opened()["unread"])             # открытый диалог уже прочитан
        self.assertEqual(self.conversations(), {self.conversation: False, other: False})
        self.assertIsNotNone(self.clarifications()[0])        # блок остаётся, отметки больше нет

    def test_mark_is_only_for_the_asker(self):
        """Диалог личный: владельцу он не открывается, и отметку владелец снять не может."""
        mine = self.ask(self.one, "Вопрос владельца")["conversation"]["id"]
        self.answer(log_id=self.turn)
        self.assertEqual(self.conversations(self.one), {mine: False})
        self.assertEqual(self.one.get(f"/api/conversations/{self.conversation}").status_code, NOT_FOUND)
        self.assertEqual(self.conversations(), {self.conversation: True})

    def test_next_question_in_a_marked_conversation_keeps_the_mark(self):
        self.answer(log_id=self.turn)
        done = self.ask(self.two, "Ещё вопрос", self.conversation)
        self.assertTrue(done["conversation"]["unread"])

    def test_edited_entry_shows_its_new_text_without_a_new_mark(self):
        entry = self.answer(log_id=self.turn).json()
        self.opened()
        changed = self.one.put(f"/api/projects/{self.project}/answers/{entry['id']}",
                               json={"question": QUESTION, "answer": "Отчёт направляется в течение 45 дней."}).json()
        (block,) = self.clarifications()
        self.assertEqual((block["text"], block["updated_at"]), ("Отчёт направляется в течение 45 дней.",
                                                                changed["updated_at"]))
        self.assertEqual(self.conversations(), {self.conversation: False})

    def test_deleted_entry_takes_the_block_and_the_mark_away(self):
        entry = self.answer(log_id=self.turn).json()
        self.one.delete(f"/api/projects/{self.project}/answers/{entry['id']}")
        self.assertEqual(self.conversations(), {self.conversation: False})
        self.assertEqual(self.clarifications(), [None])

    def test_closing_without_an_answer_leaves_no_mark(self):
        self.one.post(f"/api/projects/{self.project}/unanswered/{self.turn}/resolve", json={"resolution": "handled"})
        self.assertEqual(self.conversations(), {self.conversation: False})
        self.assertEqual(self.clarifications(), [None])

    def test_entry_extended_for_one_question_answers_it_too(self):
        """Владелец дополнил существующую запись: спросивший видит её целиком."""
        existing = self.one.post(f"/api/projects/{self.project}/answers",
                                 json={"question": QUESTION, "answer": ANSWER}).json()
        self.answer(log_id=self.turn, answer=ANSWER + "\n\nОтдел продаж — в тот же срок.", answer_id=existing["id"])
        (block,) = self.clarifications()
        self.assertEqual((block["answer_id"], block["text"]), (existing["id"], ANSWER + "\n\nОтдел продаж — в тот же срок."))

    def test_deleted_conversation_does_not_break_the_answer(self):
        self.assertEqual(self.two.delete(f"/api/conversations/{self.conversation}").status_code, 200)
        self.assertEqual(self.answer(log_id=self.turn).status_code, 200)
        self.assertEqual(self.conversations(), {})
        self.assertEqual(self.log_row(self.turn)["resolution"], "answered")

    def test_model_history_is_unchanged_by_the_clarification(self):
        """Разъяснение — запись знаний: в следующий вопрос оно попадает поиском, а не историей диалога."""
        self.answer(log_id=self.turn)
        self.ask(self.two, "А дальше?", self.conversation)
        history = [m["content"] for m in self.llm.requests[-1] if m["role"] in ("user", "assistant")]
        self.assertNotIn(ANSWER, " ".join(str(c) for c in history))


class HelpTests(ReplyCase):
    """Модель помогает владельцу (этап 6): набросок ответа и проверка того, что она ответит теперь.
    Оба — по кнопке, без записи в журнал и в диалоги."""
    SOURCE = {"id": 7, "title": "Регламент", "doc_type": "internal_policy", "number": None, "edition_date": None,
              "path": "п. 4", "text": "Отчёт направляется в течение 30 дней после окончания квартала."}

    def setUp(self):
        super().setUp()
        self.noted = self.log_question(self.project, self.id2, ASKED, sources=[self.SOURCE],
                                       comment="а для отдела продаж?")

    def compose(self, client=None, log_id: int | None = None):
        return (client or self.one).post(f"/api/projects/{self.project}/unanswered/{log_id or self.noted}/compose")

    def check(self, question: str = ASKED, client=None):
        return (client or self.one).post(f"/api/projects/{self.project}/answers/check", json={"question": question})

    def log_size(self) -> int:
        return self.run_sql("SELECT count(*) AS n FROM query_log")[0]["n"]

    def test_draft_is_the_question_and_the_answer_the_model_proposed(self):
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": f"  {QUESTION}\n", "answer": f"{ANSWER} "})]))
        found = self.compose()
        self.assertEqual((found.status_code, found.json()), (200, {"question": QUESTION, "answer": ANSWER}))

    def test_draft_saves_nothing(self):
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": QUESTION, "answer": ANSWER})]))
        size = self.log_size()
        self.compose()
        self.assertEqual((self.entries(), self.waiting(), self.log_size()), ([], 2, size))

    def test_model_gets_what_the_person_asked_and_what_was_found(self):
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": QUESTION, "answer": ANSWER})]))
        self.compose()
        system, user = self.llm.requests[-1]
        self.assertEqual(system["content"], advisor.COMPOSE_PROMPT)
        for part in (ASKED, "а для отдела продаж?", "Ответ ассистента: ответ", "Регламент — п. 4: Отчёт направляется"):
            self.assertIn(part, user["content"])
        self.assertNotIn("user2", user["content"])            # имя спросившего модели не нужно

    def test_question_without_sources_says_so_to_the_model(self):
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": QUESTION, "answer": ""})]))
        found = self.compose(log_id=self.log)
        self.assertEqual(found.json(), {"question": QUESTION, "answer": ""})   # ответа модель не выдумала
        self.assertIn("ассистент ни на что не сослался", self.llm.requests[-1][1]["content"])

    def test_draft_written_as_text_is_accepted(self):
        self.llm.replies.append(reply('Вот набросок: {"question": "Срок отчёта?", "answer": "30 дней."}'))
        self.assertEqual(self.compose().json(), {"question": "Срок отчёта?", "answer": "30 дней."})

    def test_failed_draft_is_reported(self):
        for bad in (RuntimeError("модель недоступна"), reply("Не знаю."),
                    reply(tool_calls=[call("propose", {"question": " ", "answer": ANSWER})])):
            self.llm.replies.append(bad)
            self.assertEqual(self.compose().status_code, 502)

    def test_draft_is_for_owners_and_waiting_questions(self):
        self.assertEqual(self.compose(self.two).status_code, REFUSED)
        self.one.post(f"/api/projects/{self.project}/unanswered/{self.noted}/resolve", json={"resolution": "handled"})
        self.assertEqual(self.compose().status_code, NOT_FOUND)
        self.assertEqual(self.llm.requests, [])               # модель не вызывалась

    def test_check_answers_with_the_saved_entry(self):
        entry = self.answer().json()
        self.llm.replies += [reply(tool_calls=[call("search", {"query": "когда сдавать отчёт"})]),
                             reply(f"В течение 30 дней после квартала [#{entry['fragment_id']}].")]
        found = self.check()
        self.assertEqual(found.status_code, 200, found.text)
        body = found.json()
        self.assertEqual((body["answer"], body["unknown_citations"], body["model"]),
                         (f"В течение 30 дней после квартала [#{entry['fragment_id']}].", [], "Основная"))
        self.assertEqual([(s["id"], s["answer_id"]) for s in body["sources"]], [(entry["fragment_id"], entry["id"])])

    def test_check_leaves_no_trace(self):
        self.answer()
        size = self.log_size()
        self.llm.replies.append(reply("Ответ."))
        self.assertEqual(self.check().status_code, 200)
        self.assertEqual(self.log_size(), size)
        self.assertEqual(self.one.get(f"/api/projects/{self.project}/conversations").json(), [])
        self.assertEqual(self.waiting(), 1)                    # ответ без источников в список не попал

    def test_check_asks_as_a_new_question(self):
        """Без прошлых ходов: модель получает системный промпт и один вопрос."""
        self.llm.replies.append(reply("Ответ."))
        self.check("Когда сдавать отчёт?")
        self.assertEqual([m["role"] for m in self.llm.requests[-1]], ["system", "user"])
        self.assertIn("Когда сдавать отчёт?", self.llm.requests[-1][1]["content"])

    def test_check_is_for_owners(self):
        self.assertEqual(self.check(client=self.two).status_code, REFUSED)
        self.assertEqual(self.check(" ").status_code, 400)
        self.assertEqual(self.llm.requests, [])

    def test_failed_check_is_reported(self):
        self.llm.replies.append(RuntimeError("модель недоступна"))
        self.assertEqual(self.check().status_code, 502)
