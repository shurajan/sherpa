"""Записи «вопрос — ответ» в ответах (фича 23, этап 2): поиск находит запись, модель ссылается
на неё, источник ответа называет её вид и дату. Нужна база: см. tests.support.DbCase.
"""
import unittest
from datetime import date

from sherpa.rag import advisor, agent, catalog, search
from tests.support import DbCase, call, reply

QUESTION = "В какой срок направляется отчёт?"
ANSWER = "Отчёт направляется в течение 30 дней после окончания квартала."


class FormatTests(unittest.TestCase):
    """Как модель видит запись. База не нужна."""
    ENTRY = {"id": 7, "title": "Q&A", "doc_type": "project_answer", "number": None, "edition_date": None,
             "path": QUESTION, "text": ANSWER, "answer_id": 3, "answer_kind": "clarification",
             "answer_date": date(2027, 1, 5)}
    CLAUSE = {"id": 8, "title": "Политика", "doc_type": "internal_policy", "number": "12",
              "edition_date": date(2026, 3, 1), "path": "п. 2", "text": "Текст.", "answer_id": None,
              "answer_kind": None, "answer_date": None}

    def test_entry_is_labelled_with_its_kind_and_date(self):
        self.assertEqual(search.format_fragment(self.ENTRY),
                         f"[#7] Вопросы и ответы проекта (разъяснение владельца, 05.01.2027) — {QUESTION}\n{ANSWER}")

    def test_clause_of_a_document_is_labelled_as_before(self):
        self.assertEqual(search.format_source(self.CLAUSE),
                         "Политика (внутренняя политика, № 12, ред. 01.03.2026) — п. 2")

    def test_rule_about_entries_is_given_only_when_there_are_entries(self):
        self.assertNotIn("Вопросы и ответы проекта", agent.system_prompt())
        prompt = agent.system_prompt(answers=True, languages=["ru"])
        self.assertIn(agent.ANSWERS_RULES, prompt)
        self.assertLess(prompt.index(agent.SYSTEM_PROMPT), prompt.index(agent.ANSWERS_RULES))
        self.assertIn("Если дата редакции у документа не указана, о том, что новее, не говори", prompt)

    def test_catalog_advice_names_an_entry_as_an_entry(self):
        found = catalog.Found(1, 0.5, 0.0, 0.5, chunks=[
            {"title": "Q&A", "doc_type": "project_answer", "path": QUESTION, "text": ANSWER},
            {"title": "Политика", "doc_type": "unknown", "path": "п. 2", "text": "Текст."}])
        lines = advisor.format_candidate({"id": 1, "name": "Отчётность", "description": "", "examples": ""}, found)
        self.assertEqual(lines.split("\n")[1:], [f"Найдено в вопросах и ответах проекта: {QUESTION} — {ANSWER}",
                                                 "Найдено в документах: Политика — п. 2: Текст."])



class ChatCase(DbCase):
    TOPICS = {"report": ["отчёт", "report"], "fee": ["комисси"]}

    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Отчётность")
        self.doc, (self.clause,) = self.add_document(self.project, "policy.md", "Комиссия за перевод — 1 %.")
        self.url = f"/api/projects/{self.project}/answers"
        self.entry = self.add()

    def add(self, question: str = QUESTION, answer: str = ANSWER, project: int | None = None) -> dict:
        saved = self.one.post(f"/api/projects/{project or self.project}/answers",
                              json={"question": question, "answer": answer})
        self.assertEqual(saved.status_code, 200, saved.text)
        return saved.json()

    def ask(self, question: str, *replies, client=None, project: int | None = None, conversation: int | None = None):
        self.llm.replies += list(replies)
        body = {"project_id": project or self.project, "question": question, "conversation_id": conversation}
        return self.events((client or self.one).post("/api/chat", json=body))

    def tool_output(self, request: int = -1) -> str:
        """Что модель получила от инструмента перед запросом номер request."""
        return next(m["content"] for m in reversed(self.llm.requests[request]) if m["role"] == "tool")


class AnswerTests(ChatCase):
    def test_answer_cites_the_entry(self):
        fragment = self.entry["fragment_id"]
        events = self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                          reply(f"В течение 30 дней после квартала [#{fragment}]."))
        done = events[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual(done["unknown_citations"], [])
        (source,) = done["sources"]
        self.assertEqual((source["id"], source["doc_type"], source["path"], source["text"]),
                         (fragment, "project_answer", QUESTION, ANSWER))
        self.assertEqual((source["answer_id"], source["answer_kind"], source["answer_date"]),
                         (self.entry["id"], "clarification", self.entry["updated_at"][:10]))

    def test_model_sees_the_entry_with_its_kind_and_date(self):
        self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]), reply("Ответ."))
        written = date.fromisoformat(self.entry["updated_at"][:10])
        self.assertIn(f"[#{self.entry['fragment_id']}] Вопросы и ответы проекта "
                      f"(разъяснение владельца, {written:%d.%m.%Y}) — {QUESTION}\n{ANSWER}", self.tool_output())

    def test_entry_is_found_by_the_words_of_its_question_and_by_meaning(self):
        """Слова вопроса лежат в пути фрагмента; близкий по смыслу запрос находит запись без общих слов."""
        for query in ("срок", "report deadline"):
            with self.subTest(query=query):
                events = self.ask("Вопрос", reply(tool_calls=[call("search", {"query": query})]), reply("Ответ."))
                rows = next(e["rows"] for e in events if e["type"] == "fragments")
                self.assertEqual(rows[0]["id"], self.entry["fragment_id"])

    def test_document_type_filter_keeps_entries(self):
        events = self.ask("Вопрос", reply(tool_calls=[call("search", {"query": "срок отчёта", "doc_type": "law"})]),
                          reply("Ответ."))
        rows = next(e["rows"] for e in events if e["type"] == "fragments")
        self.assertEqual([r["id"] for r in rows], [self.entry["fragment_id"]])

    def test_rule_about_entries_reaches_the_model(self):
        self.ask("Вопрос", reply("Ответ."))
        self.assertIn(agent.ANSWERS_RULES, self.llm.requests[-1][0]["content"])
        empty = self.new_project(self.one, "Без записей")
        self.add_document(empty, "a.md", "Текст.")
        self.ask("Вопрос", reply("Ответ."), project=empty)
        self.assertNotIn(agent.ANSWERS_RULES, self.llm.requests[-1][0]["content"])

    def test_project_with_entries_only_can_be_asked(self):
        only = self.new_project(self.one, "Только записи")
        saved = self.add(project=only)
        events = self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                          reply(f"Через 30 дней [#{saved['fragment_id']}]."), project=only)
        self.assertEqual([s["answer_id"] for s in events[-1]["sources"]], [saved["id"]])
        nothing = self.new_project(self.one, "Пустой")
        events = self.ask("Вопрос", project=nothing)
        self.assertEqual([e["type"] for e in events], ["fatal"])

    def test_entry_of_another_project_is_not_found(self):
        other = self.new_project(self.one, "Другой проект")
        self.add_document(other, "a.md", "Отчёт сдаётся раз в год.")
        events = self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                          reply(f"Через 30 дней [#{self.entry['fragment_id']}]."), project=other)
        rows = next(e["rows"] for e in events if e["type"] == "fragments")
        self.assertNotIn(self.entry["fragment_id"], [r["id"] for r in rows])
        self.assertEqual((events[-1]["sources"], events[-1]["unknown_citations"]), ([], [self.entry["fragment_id"]]))

    def test_open_section_opens_one_entry(self):
        self.add("Какая комиссия за перевод?", "Комиссия — 1 %.")
        self.ask("Вопрос", reply(tool_calls=[call("open_section", {"fragment_id": self.entry["fragment_id"]})]),
                 reply("Ответ."))
        self.assertEqual(self.tool_output().count("[#"), 1)
        self.assertIn(ANSWER, self.tool_output())

    def test_service_document_is_not_in_the_registry(self):
        events = self.ask("Вопрос", reply(tool_calls=[call("find_document", {"text": "Q&A"})]), reply("Ответ."))
        self.assertEqual(self.tool_output(), "Документ не найден.")
        self.assertEqual(next(e for e in events if e["type"] == "documents")["docs"], [])

    def test_fragment_address_returns_the_entry(self):
        found = self.one.get(f"/api/chunks/{self.entry['fragment_id']}").json()
        self.assertEqual((found["path"], found["text"], found["answer_id"], found["answer_kind"]),
                         (QUESTION, ANSWER, self.entry["id"], "clarification"))
        clause = self.one.get(f"/api/chunks/{self.clause}").json()
        self.assertNotIn("answer_id", clause)


class SavedConversationTests(ChatCase):
    """Диалог, в котором запись уже процитирована, показывает её такой, какой она была."""

    def setUp(self):
        super().setUp()
        fragment = self.entry["fragment_id"]
        done = self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                        reply(f"В течение 30 дней [#{fragment}]."))[-1]
        self.conversation = done["conversation"]["id"]

    def saved_source(self) -> dict:
        (turn,) = self.one.get(f"/api/conversations/{self.conversation}").json()["turns"]
        (source,) = turn["sources"]
        return source

    def test_untouched_entry_is_current(self):
        source = self.saved_source()
        self.assertEqual((source["text"], source["stale"], source["answer_id"]), (ANSWER, False, self.entry["id"]))

    def test_after_a_change_the_old_text_is_shown_as_outdated(self):
        changed = self.one.put(f"{self.url}/{self.entry['id']}", json={"question": QUESTION, "answer": "В течение 45 дней."})
        self.assertEqual(changed.status_code, 200, changed.text)
        source = self.saved_source()
        self.assertEqual((source["id"], source["text"], source["stale"]), (self.entry["fragment_id"], ANSWER, True))

    def test_after_deletion_the_old_text_is_shown_as_outdated(self):
        self.one.delete(f"{self.url}/{self.entry['id']}")
        source = self.saved_source()
        self.assertEqual((source["text"], source["stale"]), (ANSWER, True))

    def test_follow_up_gets_the_current_wording(self):
        """Источники прошлого ответа модель получает из базы заново: изменённую запись — уже без старого текста."""
        self.one.put(f"{self.url}/{self.entry['id']}", json={"question": QUESTION, "answer": "В течение 45 дней."})
        self.ask("А точнее?", reply("Не знаю."), conversation=self.conversation)
        asked = self.llm.requests[-1][-1]["content"]
        self.assertNotIn(ANSWER, asked)
        self.assertIn(f"#{self.entry['fragment_id']} больше недоступны", asked)

    def test_follow_up_recalls_the_entry(self):
        self.ask("А точнее?", reply(f"30 дней [#{self.entry['fragment_id']}]."), conversation=self.conversation)
        asked = self.llm.requests[-1][-1]["content"]
        self.assertIn("Вопросы и ответы проекта (разъяснение владельца", asked)
        self.assertIn(ANSWER, asked)


class CitedCountTests(ChatCase):
    """Сколько ответов сослалось на запись: по нему владелец видит, какие записи работают."""

    def cite(self, client=None):
        done = self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                        reply(f"Через 30 дней [#{self.current()['fragment_id']}]."), client=client)[-1]
        self.assertEqual(done["type"], "done", done)
        return done["log_id"]

    def current(self) -> dict:
        return next(a for a in self.one.get(self.url).json() if a["id"] == self.entry["id"])

    def test_new_entry_is_not_cited(self):
        self.assertEqual(self.entry["cited"], 0)

    def test_every_answer_that_cited_the_entry_counts(self):
        self.describe(self.one, self.project, "Сроки отчётности")
        self.open_project(self.one, self.project)
        self.cite()
        self.cite(self.two)
        self.assertEqual(self.current()["cited"], 2)

    def test_answer_that_saw_but_did_not_cite_does_not_count(self):
        self.ask("Когда сдавать отчёт?", reply(tool_calls=[call("search", {"query": "срок отчёта"})]),
                 reply("В загруженных документах ответ не найден."))
        self.assertEqual(self.current()["cited"], 0)

    def test_count_survives_a_change_of_the_entry(self):
        """Ссылки считаются по номеру записи: у изменённой записи фрагмент уже другой."""
        self.cite()
        self.one.put(f"{self.url}/{self.entry['id']}", json={"question": QUESTION, "answer": "В течение 45 дней."})
        self.assertEqual(self.current()["cited"], 1)
        self.cite()
        self.assertEqual(self.current()["cited"], 2)

    def test_old_answers_do_not_count(self):
        log_id = self.cite()
        self.run_sql("UPDATE query_log SET created_at = now() - interval '31 days' WHERE id = %s", (log_id,))
        self.assertEqual(self.current()["cited"], 0)

    def test_another_entry_is_counted_apart(self):
        other = self.add("Какая комиссия за перевод?", "Комиссия — 1 %.")
        self.cite()
        cited = {a["id"]: a["cited"] for a in self.one.get(self.url).json()}
        self.assertEqual(cited, {self.entry["id"]: 1, other["id"]: 0})

    def test_days_are_named_by_the_server(self):
        self.assertEqual(self.one.get("/api/info").json()["popularity_days"], 30)


class CatalogTests(ChatCase):
    def test_project_is_found_in_the_catalog_by_its_entry(self):
        self.describe(self.one, self.project, "Правила расчётов")
        (card,) = self.catalog(self.one, "срок направления отчёта")
        self.assertEqual(card["id"], self.project)
        self.assertTrue(card["match"]["documents"])
        self.assertEqual((card["match"]["chunks"][0]["doc_type"], card["match"]["chunks"][0]["path"]),
                         ("project_answer", QUESTION))
        self.assertEqual(card["documents"], 1)


if __name__ == "__main__":
    unittest.main()
