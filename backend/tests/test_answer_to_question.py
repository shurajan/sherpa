"""Вопрос владельцу и ответ на него (фича 23, этапы 4–6 и 9): человек пишет вопрос рядом с чатом,
владелец отвечает, ответ становится записью знаний пространства, а спросивший видит его под своим вопросом.
Нужна база: см. tests.support.DbCase.
"""
from unittest.mock import patch

from sherpa import config
from sherpa.rag import advisor
from sherpa.storage import questions
from tests.support import DbCase, browser, call, reply, sign_in

NOT_FOUND, REFUSED = 404, 403
ASKED = "Привет! Я из отдела продаж, когда мне сдавать отчёт?"
CONTEXT = "Спрашивал про сроки отчётности: ассистент назвал 30 дней, про отдел продаж в документах нет."
QUESTION = "В какой срок направляется отчёт?"
ANSWER = "Отчёт направляется в течение 30 дней после окончания квартала."


class ReplyCase(DbCase):
    TOPICS = {"report": ["отчёт", "report"], "fee": ["комисси"]}

    def setUp(self):
        super().setUp()
        self.space = self.shared_space(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, self.space, "owner", user_id=self.id3)
        self.asked = self.owner_question(self.space, self.id2, ASKED, CONTEXT)

    def unanswered(self, client=None) -> list[dict]:
        answer = (client or self.one).get("/api/unanswered")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def waiting(self, client=None) -> int:
        spaces = (client or self.one).get("/api/spaces").json()
        return next(p["unanswered"] for p in spaces if p["id"] == self.space)

    def answer(self, client=None, question_id: int | None = None, question: str = QUESTION, answer: str = ANSWER,
               space: int | None = None, **extra):
        return (client or self.one).post(
            f"/api/spaces/{space or self.space}/unanswered/{question_id or self.asked}/answer",
            json={"question": question, "answer": answer, **extra})

    def dismiss(self, client=None, question_id: int | None = None):
        return (client or self.one).post(f"/api/spaces/{self.space}/unanswered/{question_id or self.asked}/dismiss")

    def entries(self, client=None) -> list[dict]:
        return (client or self.one).get(f"/api/spaces/{self.space}/answers").json()

    def similar(self, question: str, answer: str, client=None):
        return (client or self.one).post(f"/api/spaces/{self.space}/answers/similar",
                                         json={"question": question, "answer": answer})

    def fourth(self):
        """Четвёртый человек: пространство открыто всем, поэтому он его пользователь."""
        client = browser()
        sign_in(self.idp, client, "user4")
        return client

    def row(self, question_id: int | None = None) -> dict:
        return self.run_sql("SELECT resolution, resolved_by, answer_id FROM owner_questions WHERE id = %s",
                            (question_id or self.asked,))[0]

    def mine(self, client=None) -> list[dict]:
        """Вопросы человека владельцам пространства — его список «Вопросы владельцу»."""
        answer = (client or self.two).get(f"/api/spaces/{self.space}/questions")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def chat(self, client, question: str, conversation: int | None = None) -> dict:
        """Вопрос модели в диалоге; документов по нему не нашлось."""
        self.llm.replies.append(reply("В документах ответа нет."))
        body = {"space_id": self.space, "question": question, "conversation_id": conversation}
        done = self.events(client.post("/api/chat", json=body))[-1]
        self.assertEqual(done["type"], "done", done)
        return done


class AskerTests(ReplyCase):
    def test_owners_see_who_asked(self):
        (question,) = self.unanswered()
        self.assertEqual(question["asker"], {"name": "user2", "email": "user2@sherpa.test"})
        self.assertEqual(self.unanswered(self.three)[0]["asker"], question["asker"])

    def test_nobody_else_gets_the_question_or_the_name(self):
        """Пользователь пространства и сам спросивший владельцами не являются: очередь у них пуста."""
        self.assertEqual(self.unanswered(self.two), [])
        self.assertEqual(self.unanswered(self.fourth()), [])


class AskTests(ReplyCase):
    """Человек спрашивает владельцев (этап 9): вопрос и контекст уходят такими, какими были в форме."""

    def ask(self, client=None, space: int | None = None, **body):
        return (client or self.two).post(f"/api/spaces/{space or self.space}/questions", json=body)

    def test_question_leaves_with_the_text_and_the_context_of_the_form(self):
        sent = self.ask(question="  Как получить LEI в Швейцарии?\n", context=" Просил схему получения LEI. ")
        self.assertEqual(sent.status_code, 200, sent.text)
        saved = sent.json()
        self.assertEqual((saved["question"], saved["context"], saved["state"], saved["unread"], saved["answer"]),
                         ("Как получить LEI в Швейцарии?", "Просил схему получения LEI.", "waiting", False, None))
        found = next(q for q in self.unanswered() if q["id"] == saved["id"])
        self.assertEqual((found["question"], found["context"], found["asker"]["name"]),
                         ("Как получить LEI в Швейцарии?", "Просил схему получения LEI.", "user2"))

    def test_context_is_optional(self):
        """Спросить можно и без диалога: контекст пуст."""
        for context in (None, "", "   "):
            self.assertIsNone(self.ask(question="Вопрос", context=context).json()["context"])
        self.assertIsNone(self.ask(question="Вопрос").json()["context"])

    def test_question_is_needed_and_has_limits(self):
        for body in ({"question": "  "}, {"question": "а" * (questions.QUESTION_MAX + 1)},
                     {"question": "Вопрос", "context": "а" * (questions.CONTEXT_MAX + 1)}):
            self.assertEqual(self.ask(**body).status_code, 400)
        self.assertEqual(self.ask(context="без вопроса").status_code, 422)
        self.assertEqual(self.ask(question="Вопрос на пределе", context="а" * questions.CONTEXT_MAX).status_code, 200)
        self.assertEqual(self.waiting(), 2)

    def test_any_number_of_questions(self):
        for text in ("Первый", "Второй", "Третий"):
            self.assertEqual(self.ask(question=text).status_code, 200)
        self.assertEqual([q["question"] for q in self.mine()], ["Третий", "Второй", "Первый", ASKED])   # сначала поздние
        self.assertEqual(self.waiting(), 4)

    def test_owner_has_nobody_to_ask(self):
        for owner in (self.one, self.three):
            refused = self.ask(owner, question="Вопрос владельца")
            self.assertEqual((refused.status_code, refused.json()),
                             (REFUSED, {"detail": "Вы владелец этого пространства: спрашивать некого"}))
        self.assertEqual(self.waiting(), 1)

    def test_space_must_be_visible(self):
        private = self.new_space(self.one, "Личное")
        self.assertEqual(self.ask(space=private, question="Вопрос").status_code, NOT_FOUND)
        self.assertEqual(self.two.get(f"/api/spaces/{private}/questions").status_code, NOT_FOUND)

    def test_other_peoples_questions_are_not_listed(self):
        """В «Вопросы владельцу» — только свои: ни другого пользователя, ни владельца в списке нет."""
        fourth = self.fourth()
        theirs = self.ask(fourth, question="Вопрос четвёртого").json()["id"]
        self.assertEqual([q["id"] for q in self.mine()], [self.asked])
        self.assertEqual([q["id"] for q in self.mine(fourth)], [theirs])
        self.assertEqual((self.mine(self.one), self.mine(self.three)), ([], []))
        self.assertEqual(self.two.post(f"/api/questions/{theirs}/seen").status_code, NOT_FOUND)


class ContextTests(ReplyCase):
    """Краткое содержание диалога для вопроса владельцу: его пишет модель пространства, когда открывается форма."""
    SUMMARY = "Спрашивал, когда сдавать отчёт. Ассистент ответа в документах не нашёл."

    def setUp(self):
        super().setUp()
        self.first = self.chat(self.two, "Когда сдавать отчёт?")
        self.conversation = self.first["conversation"]["id"]
        self.llm.requests.clear()

    def context(self, client=None, conversation: int | None = None, space: int | None = None):
        return (client or self.two).post(f"/api/spaces/{space or self.space}/questions/context",
                                         json={"conversation_id": conversation})

    def test_summary_of_the_open_dialog(self):
        self.chat(self.two, "А отделу продаж?", self.conversation)
        self.llm.requests.clear()
        self.llm.replies.append(reply(f"<think>думаю</think>  {self.SUMMARY}\n"))
        found = self.context(conversation=self.conversation)
        self.assertEqual((found.status_code, found.json()), (200, {"context": self.SUMMARY}))
        (system, user), = self.llm.requests
        self.assertEqual(system["content"], advisor.SUMMARY_PROMPT)
        for part in ("Вопрос сотрудника: Когда сдавать отчёт?", "Вопрос сотрудника: А отделу продаж?",
                     "Ответ ассистента: В документах ответа нет."):
            self.assertIn(part, user["content"])
        self.assertNotIn("user2", user["content"])            # имя спросившего модели не нужно
        self.assertEqual(self.llm.models, ["fake-main"] * 3)  # модель пространства — та же, что отвечает в диалоге

    def test_no_dialog_no_summary_and_no_model_call(self):
        found = self.context()
        self.assertEqual((found.status_code, found.json()), (200, {"context": ""}))
        self.assertEqual(self.llm.requests, [])

    def test_summary_saves_nothing(self):
        self.llm.replies.append(reply(self.SUMMARY))
        before = self.run_sql("SELECT (SELECT count(*) FROM query_log) AS log, "
                              "(SELECT count(*) FROM owner_questions) AS questions")
        self.context(conversation=self.conversation)
        after = self.run_sql("SELECT (SELECT count(*) FROM query_log) AS log, "
                             "(SELECT count(*) FROM owner_questions) AS questions")
        self.assertEqual(after, before)

    def test_long_summary_is_cut(self):
        self.llm.replies.append(reply("слово " * 400))
        text = self.context(conversation=self.conversation).json()["context"]
        self.assertLessEqual(len(text), advisor.SUMMARY_MAX + 1)
        self.assertTrue(text.endswith("слово…"))

    def test_failed_summary_is_reported_and_the_question_still_goes(self):
        """Модель недоступна: содержания нет, а форма работает — вопрос уходит с пустым контекстом."""
        for bad in (RuntimeError("модель недоступна"), reply(""), reply(None)):
            self.llm.replies.append(bad)
            failed = self.context(conversation=self.conversation)
            self.assertEqual(failed.status_code, 502)
            self.assertIn("Краткое содержание составить не удалось", failed.json()["detail"])
        sent = self.two.post(f"/api/spaces/{self.space}/questions", json={"question": "Вопрос", "context": ""})
        self.assertEqual((sent.status_code, sent.json()["context"]), (200, None))

    def test_only_own_dialog_of_this_space(self):
        other = self.shared_space(self.one, "Отпуска", "Отпуска и больничные")
        self.assertEqual(self.context(self.fourth(), self.conversation).status_code, NOT_FOUND)   # чужой диалог
        self.assertEqual(self.context(conversation=self.conversation, space=other).status_code, NOT_FOUND)
        self.assertEqual(self.context(conversation=99999).status_code, NOT_FOUND)
        self.assertEqual(self.context(self.one, None).status_code, REFUSED)                      # владелец
        self.assertEqual(self.llm.requests, [])


class ReplyTests(ReplyCase):
    def test_answer_becomes_an_entry_and_closes_the_question(self):
        saved = self.answer(self.three)
        self.assertEqual(saved.status_code, 200, saved.text)
        (entry,) = self.entries()
        self.assertEqual((entry["id"], entry["question"], entry["answer"], entry["kind"], entry["created_by"]),
                         (saved.json()["id"], QUESTION, ANSWER, "clarification", "Анна Третья"))
        self.assertEqual(self.row(), {"resolution": "answered", "resolved_by": self.id3, "answer_id": entry["id"]})
        # Из списка вопрос уходит у всех владельцев, и число на вкладке — тоже
        self.assertEqual((self.unanswered(), self.unanswered(self.three), self.waiting(), self.waiting(self.three)),
                         ([], [], 0, 0))

    def test_entry_gets_the_owners_question_and_not_the_context_or_the_asker(self):
        """Запись видят все пользователи пространства: в ней только то, что написал владелец.
        Ни имени спросившего, ни его формулировки, ни контекста из диалога в знаниях нет."""
        self.answer()
        for client in (self.one, self.two):
            text = str(self.entries(client))
            for private in ("user2", "отдела продаж", "ассистент назвал"):
                self.assertNotIn(private, text)
        fragment = self.run_sql("SELECT path, text FROM chunks WHERE doc_type = 'space_answer'")
        self.assertEqual(fragment, [{"path": QUESTION, "text": ANSWER}])

    def test_the_same_question_from_another_person_is_answered_with_the_entry(self):
        entry = self.answer().json()
        self.llm.replies += [reply(tool_calls=[call("search", {"query": "когда сдавать отчёт"})]),
                             reply(f"В течение 30 дней после квартала [#{entry['fragment_id']}].")]
        events = self.events(self.fourth().post("/api/chat", json={"space_id": self.space, "question": ASKED}))
        (source,) = events[-1]["sources"]
        self.assertEqual((source["answer_id"], source["path"], source["text"]), (entry["id"], QUESTION, ANSWER))
        self.assertEqual(self.unanswered(), [])   # вопрос модели владельцев не ждёт

    def test_only_an_owner_answers(self):
        self.assertEqual(self.answer(self.two).status_code, REFUSED)
        self.assertEqual(self.answer(self.fourth()).status_code, REFUSED)
        self.assertEqual((self.entries(), self.waiting()), ([], 1))

    def test_closed_question_cannot_be_answered(self):
        self.assertEqual(self.dismiss().status_code, 200)
        self.assertEqual(self.answer().status_code, NOT_FOUND)
        self.assertEqual(self.entries(), [])
        self.assertEqual(self.row()["resolution"], "dismissed")

    def test_question_is_answered_once(self):
        self.assertEqual(self.answer().status_code, 200)
        self.assertEqual(self.answer(self.three, answer="Другой ответ.").status_code, NOT_FOUND)
        self.assertEqual(self.dismiss().status_code, NOT_FOUND)
        self.assertEqual([e["answer"] for e in self.entries()], [ANSWER])

    def test_question_to_the_model_cannot_be_answered_this_way(self):
        """Отвечают на вопрос владельцу. Вопрос модели из журнала сюда не подставить."""
        turn = self.chat(self.two, "Вопрос модели")["log_id"] + 1000
        self.assertEqual(self.answer(question_id=turn).status_code, NOT_FOUND)
        self.assertEqual(self.entries(), [])

    def test_question_of_another_space_cannot_be_answered_here(self):
        other = self.shared_space(self.two, "Чужой", "Другое")
        theirs = self.owner_question(other, self.id3)
        self.assertEqual(self.answer(question_id=theirs).status_code, NOT_FOUND)
        self.assertEqual(self.answer(question_id=theirs, space=other).status_code, REFUSED)
        self.assertEqual(len(self.unanswered(self.two)), 1)

    def test_empty_or_long_answer_leaves_the_question_waiting(self):
        for body in ({"question": " ", "answer": ANSWER}, {"question": QUESTION, "answer": ""},
                     {"question": QUESTION, "answer": "а" * 2501}):
            self.assertEqual(self.answer(**body).status_code, 400)
        self.assertEqual((self.entries(), self.waiting()), ([], 1))

    def test_embedding_failure_saves_nothing(self):
        self.embedder.broken = True
        self.assertEqual(self.answer().status_code, 502)
        self.assertEqual((self.entries(), self.waiting(), self.row()["resolution"]), ([], 1, None))

    def test_deleted_entry_leaves_the_question_closed(self):
        entry = self.answer().json()
        self.one.delete(f"/api/spaces/{self.space}/answers/{entry['id']}")
        self.assertEqual(self.row(), {"resolution": "answered", "resolved_by": self.id1, "answer_id": None})
        self.assertEqual(self.unanswered(), [])


class ExtendTests(ReplyCase):
    """Похожая запись уже есть: владелец дополняет её, а не заводит вторую о том же."""

    def setUp(self):
        super().setUp()
        saved = self.one.post(f"/api/spaces/{self.space}/answers", json={"question": QUESTION, "answer": ANSWER})
        self.entry = saved.json()
        self.fee = self.one.post(f"/api/spaces/{self.space}/answers",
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
        self.assertEqual(self.row(), {"resolution": "answered", "resolved_by": self.id1,
                                      "answer_id": self.entry["id"]})

    def test_entry_that_already_answers_is_linked_as_it_is(self):
        """Запись подошла слово в слово: менять её и считать вектор заново незачем."""
        self.embedder.broken = True
        saved = self.answer(answer_id=self.entry["id"])
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["fragment_id"], self.entry["fragment_id"])
        self.assertEqual(self.row()["answer_id"], self.entry["id"])

    def test_unknown_entry_leaves_the_question_waiting(self):
        other = self.new_space(self.one, "Другой")
        theirs = self.one.post(f"/api/spaces/{other}/answers", json={"question": "Чужой?", "answer": "Да."}).json()
        for answer_id in (99999, theirs["id"]):
            self.assertEqual(self.answer(answer_id=answer_id).status_code, NOT_FOUND)
        self.assertEqual(self.waiting(), 1)


class AnswerViewTests(ReplyCase):
    """Спросивший видит ответ владельца под своим вопросом (этап 9), а в ленте чата про владельца ничего нет."""

    def setUp(self):
        super().setUp()
        # Настоящий вопрос модели в диалоге и вопрос владельцу по смежной теме — они друг с другом не связаны
        self.turn = self.chat(self.two, "Нарисуй схему сдачи отчёта")
        self.conversation = self.turn["conversation"]["id"]

    def dialog(self, client=None) -> dict:
        answer = (client or self.two).get(f"/api/conversations/{self.conversation}")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def question(self, client=None) -> dict:
        return next(q for q in self.mine(client) if q["id"] == self.asked)

    def seen(self, client=None, question_id: int | None = None):
        return (client or self.two).post(f"/api/questions/{question_id or self.asked}/seen")

    def test_question_waits_with_its_text_and_context(self):
        found = self.question()
        self.assertEqual(set(found), {"id", "space_id", "question", "context", "created_at", "state", "unread",
                                      "answer"})
        self.assertEqual((found["question"], found["context"], found["state"], found["unread"], found["answer"]),
                         (ASKED, CONTEXT, "waiting", False, None))

    def test_answer_is_under_the_question_signed_by_the_owner(self):
        """Спросивший видит свою формулировку и ответ владельца с его именем и датой."""
        entry = self.answer(self.three).json()
        found = self.question()
        self.assertEqual((found["question"], found["state"], found["unread"]), (ASKED, "answered", True))
        self.assertEqual(found["answer"], {"text": ANSWER, "by": "Анна Третья", "at": entry["updated_at"]})

    def test_chat_feed_does_not_change(self):
        """В ленте чата про владельца ничего нет — ни до ответа, ни после: вопрос к ходу диалога не привязан."""
        before = self.dialog()
        listed = self.two.get(f"/api/spaces/{self.space}/conversations").json()
        self.answer()
        self.assertEqual(self.dialog(), before)
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/conversations").json(), listed)
        text = str(before)
        for word in ("asked", "clarification", "unread", ANSWER):
            self.assertNotIn(word, text)

    def test_mark_stays_until_the_asker_opens_the_question(self):
        self.assertEqual(self.seen().status_code, 200)        # вопрос ещё ждёт: отмечать нечего
        self.answer()
        self.assertTrue(self.question()["unread"])            # открыт до ответа — отметка всё равно появляется
        self.assertEqual(self.seen(self.one).status_code, NOT_FOUND)    # владелец отметку не снимает
        self.assertTrue(self.question()["unread"])
        self.assertEqual(self.seen().status_code, 200)
        self.assertFalse(self.question()["unread"])
        self.assertEqual(self.seen(question_id=99999).status_code, NOT_FOUND)

    def test_question_closed_without_an_answer(self):
        """Владельцы закрыли вопрос без ответа: спросивший это видит, причины нет."""
        self.assertEqual(self.dismiss(self.three).status_code, 200)
        found = self.question()
        self.assertEqual((found["state"], found["answer"], found["unread"]), ("closed", None, True))
        self.seen()
        self.assertFalse(self.question()["unread"])
        self.assertNotIn("Анна Третья", str(self.mine()))

    def test_edited_entry_shows_its_new_text_without_a_new_mark(self):
        entry = self.answer().json()
        self.seen()
        changed = self.three.put(f"/api/spaces/{self.space}/answers/{entry['id']}",
                                 json={"question": QUESTION, "answer": "Отчёт направляется в течение 45 дней."}).json()
        found = self.question()
        self.assertEqual((found["answer"]["text"], found["answer"]["at"], found["unread"]),
                         ("Отчёт направляется в течение 45 дней.", changed["updated_at"], False))
        self.assertEqual(found["answer"]["by"], "user1")      # подписан тот, кто ответил на вопрос

    def test_deleted_entry_leaves_the_question_closed_without_an_answer(self):
        entry = self.answer().json()
        self.one.delete(f"/api/spaces/{self.space}/answers/{entry['id']}")
        found = self.question()
        self.assertEqual((found["state"], found["answer"]), ("closed", None))

    def test_entry_extended_for_the_question_answers_it_whole(self):
        """Владелец дополнил существующую запись: спросивший видит её целиком."""
        existing = self.one.post(f"/api/spaces/{self.space}/answers",
                                 json={"question": QUESTION, "answer": ANSWER}).json()
        longer = ANSWER + "\n\nОтдел продаж — в тот же срок."
        self.answer(answer=longer, answer_id=existing["id"])
        self.assertEqual(self.question()["answer"]["text"], longer)

    def test_deleted_conversation_does_not_touch_the_question(self):
        self.assertEqual(self.two.delete(f"/api/conversations/{self.conversation}").status_code, 200)
        self.assertEqual(self.answer().status_code, 200)
        self.assertEqual(self.question()["state"], "answered")

    def test_model_history_is_unchanged_by_the_answer(self):
        """Ответ владельца — запись знаний: в следующий вопрос он попадает поиском, а не историей диалога."""
        self.answer()
        self.chat(self.two, "А дальше?", self.conversation)
        history = [m["content"] for m in self.llm.requests[-1] if m["role"] in ("user", "assistant")]
        self.assertNotIn(ANSWER, " ".join(str(c) for c in history))


class HelpTests(ReplyCase):
    """Модель помогает владельцу (этап 6): набросок ответа и проверка того, что она ответит теперь.
    Оба — по кнопке, без записи в журнал и в диалоги."""

    def compose(self, client=None, question_id: int | None = None):
        return (client or self.one).post(f"/api/spaces/{self.space}/unanswered/{question_id or self.asked}/compose")

    def check(self, question: str = ASKED, client=None):
        return (client or self.one).post(f"/api/spaces/{self.space}/answers/check", json={"question": question})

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
        self.assertEqual((self.entries(), self.waiting(), self.log_size()), ([], 1, size))

    def test_model_gets_the_question_the_context_and_what_the_documents_say(self):
        """Набросок строится по вопросу владельцу и контексту; фрагменты документов находит поиск по вопросу."""
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": QUESTION, "answer": ANSWER})]))
        self.compose()
        system, user = self.llm.requests[-1]
        self.assertEqual(system["content"], advisor.COMPOSE_PROMPT)
        for part in (f"Вопрос сотрудника: {ASKED}", f"Контекст от сотрудника: {CONTEXT}",
                     "policy.md", "Отчёт направляется в срок до 30 дней."):
            self.assertIn(part, user["content"])
        self.assertNotIn("user2", user["content"])            # имя спросившего модели не нужно

    def test_question_without_context_or_fragments_says_so_to_the_model(self):
        bare = self.owner_question(self.space, self.id2, "Сколько дней отпуска?")
        self.embedder.broken = True                           # поиск не удался: набросок вопроса всё равно нужен
        self.llm.replies.append(reply(tool_calls=[call("propose", {"question": "Сколько дней отпуска?", "answer": ""})]))
        found = self.compose(question_id=bare)
        self.assertEqual(found.json(), {"question": "Сколько дней отпуска?", "answer": ""})   # ответа модель не выдумала
        asked = self.llm.requests[-1][1]["content"]
        self.assertIn("по вопросу ничего не найдено", asked)
        self.assertNotIn("Контекст от сотрудника", asked)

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
        self.dismiss()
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
        self.assertEqual(self.one.get(f"/api/spaces/{self.space}/conversations").json(), [])
        self.assertEqual(self.waiting(), 0)                    # проверка вопросов владельцам не заводит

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
