"""Тесты агента без базы и моделей: разбор ссылок и аргументов, цикл с подставной моделью."""
import types
import unittest
from unittest.mock import patch

from sherpa.rag import agent, search


def reply(content=None, tool_calls=None):
    message = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])


def call(name: str, arguments: str, call_id: str = "c1"):
    return types.SimpleNamespace(id=call_id, function=types.SimpleNamespace(name=name, arguments=arguments))


class FakeLLM:
    """Отдаёт заготовленные ответы по очереди и запоминает, что ей прислали."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[list[dict]] = []
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(list(kwargs["messages"]))
        return self.replies.pop(0)


class FakeConn:
    def rollback(self):
        pass


def row(chunk_id: int) -> dict:
    return {"id": chunk_id, "doc_id": "d", "path": f"п. {chunk_id}", "section": "Раздел", "text": "текст",
            "title": "Документ", "doc_type": "law", "number": None, "edition_date": None}


class CitedIdsTests(unittest.TestCase):
    def test_single_and_grouped(self):
        self.assertEqual(agent.cited_ids("Так [#12]. И так [#3, #12], и ещё [см. #7]."), [12, 3, 7])

    def test_ignores_brackets_without_numbers(self):
        self.assertEqual(agent.cited_ids("Текст [не ссылка] и #5 без скобок."), [])

    def test_empty(self):
        self.assertEqual(agent.cited_ids(""), [])
        self.assertEqual(agent.cited_ids(None), [])


class ParseArgsTests(unittest.TestCase):
    def test_object(self):
        self.assertEqual(agent.parse_args('{"query": "ключи"}'), {"query": "ключи"})

    def test_empty_means_no_arguments(self):
        self.assertEqual(agent.parse_args(""), {})
        self.assertEqual(agent.parse_args(None), {})

    def test_broken_json(self):
        with self.assertRaises(ValueError):
            agent.parse_args('{"query": "ключи')

    def test_not_an_object(self):
        with self.assertRaises(ValueError):
            agent.parse_args('["ключи"]')


class FormatTermTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(agent.format_term({"term": "ОЦВ", "synonyms": [], "definition": "оператор"}), "ОЦВ — оператор")
        self.assertEqual(agent.format_term({"term": "Крипта", "synonyms": ["ЦВ", "крипто"], "definition": ""}),
                         "Крипта (также: ЦВ, крипто)")


class RunTests(unittest.TestCase):
    def run_agent(self, llm, **kwargs):
        events = []
        result = agent.run(FakeConn(), llm, None, 1, "вопрос", on_event=lambda kind, data: events.append((kind, data)),
                           **kwargs)
        return result, events

    def test_found_fragment_becomes_source(self):
        llm = FakeLLM(reply(tool_calls=[call("search", '{"query": "ключи"}')]), reply("Ответ [#5]."))
        with patch.object(search, "hybrid_search", return_value=[row(5)]) as found, \
                patch.object(search, "fragments", return_value=[]):
            result, _ = self.run_agent(llm)
        self.assertEqual(found.call_args.args[3], "ключи")
        self.assertEqual([s["id"] for s in result.sources], [5])
        self.assertEqual(result.unknown_citations, [])

    def test_invented_number_is_unknown(self):
        llm = FakeLLM(reply("Ответ [#99]."))
        with patch.object(search, "fragments", return_value=[]) as lookup:
            result, _ = self.run_agent(llm)
        self.assertEqual(result.sources, [])
        self.assertEqual(result.unknown_citations, [99])
        self.assertEqual(lookup.call_args.args[2], [])     # в базе ищутся только источники прошлых ответов

    def test_source_of_earlier_answer_is_accepted(self):
        llm = FakeLLM(reply("Как сказано выше [#5], а это выдумано [#99]."))
        with patch.object(search, "fragments", return_value=[row(5)]) as lookup:
            result, _ = self.run_agent(llm, earlier_sources=[5, 6])
        self.assertEqual(lookup.call_args.args[1:], (1, [5]))
        self.assertEqual([s["id"] for s in result.sources], [5])
        self.assertEqual(result.unknown_citations, [99])
        self.assertEqual(result.seen_ids, [])               # в этом вопросе модель фрагментов не получала

    def test_earlier_source_deleted_from_space_is_unknown(self):
        llm = FakeLLM(reply("Как сказано выше [#5]."))
        with patch.object(search, "fragments", return_value=[]):
            result, _ = self.run_agent(llm, earlier_sources=[5])
        self.assertEqual(result.unknown_citations, [5])

    def test_sources_of_last_answer_go_to_model_with_text(self):
        llm = FakeLLM(reply("Уточнение [#5]."))
        by_id = lambda conn, space_id, ids: [row(i) for i in (7, 5) if i in ids]   # порядок базы произвольный
        with patch.object(search, "fragments", side_effect=by_id), patch.object(search, "hybrid_search") as found:
            result, events = self.run_agent(llm, earlier_sources=[5, 7], recall=[5, 7, 5])
        found.assert_not_called()                           # уточнение дано без поиска
        sent = llm.requests[0][-1]
        self.assertEqual(sent["role"], "user")
        self.assertLess(sent["content"].index("[#5]"), sent["content"].index("[#7]"))   # в порядке прошлого ответа
        self.assertTrue(sent["content"].endswith("Вопрос: вопрос"))
        self.assertEqual([s["id"] for s in result.sources], [5])
        self.assertEqual(result.unknown_citations, [])
        self.assertEqual(result.seen_ids, [5, 7])           # модель видела текст обоих
        self.assertEqual([[r["id"] for r in data["rows"]] for kind, data in events if kind == "recalled"], [[5, 7]])

    def test_deleted_source_of_last_answer_is_named_as_unavailable(self):
        llm = FakeLLM(reply("Как и раньше [#6]."))
        by_id = lambda conn, space_id, ids: [row(i) for i in ids if i == 5]
        with patch.object(search, "fragments", side_effect=by_id):
            result, _ = self.run_agent(llm, earlier_sources=[5, 6], recall=[5, 6])
        sent = llm.requests[0][-1]["content"]
        self.assertIn("#6 больше недоступны", sent)
        self.assertNotIn("[#6]", sent)                      # текста удалённого фрагмента модель не получает
        self.assertEqual(result.unknown_citations, [6])

    def test_no_recall_sends_plain_question(self):
        llm = FakeLLM(reply("В загруженных документах ответ не найден."))
        with patch.object(search, "fragments", return_value=[]):
            _, events = self.run_agent(llm)
        self.assertEqual(llm.requests[0][-1], {"role": "user", "content": "вопрос"})
        self.assertNotIn("recalled", [kind for kind, _ in events])

    def test_recall_is_capped(self):
        llm = FakeLLM(reply("Ответ."))
        ids = list(range(1, agent.RECALL_LIMIT + 4))
        with patch.object(search, "fragments", side_effect=lambda conn, space_id, wanted: [row(i) for i in wanted]):
            result, _ = self.run_agent(llm, recall=ids)
        self.assertEqual(result.seen_ids, ids[:agent.RECALL_LIMIT])
        self.assertNotIn("недоступны", llm.requests[0][-1]["content"])   # лишние не названы удалёнными

    def test_team_context_goes_to_system_prompt_and_is_not_a_source(self):
        llm = FakeLLM(reply("В загруженных документах ответ не найден."))
        terms = [{"term": "ОЦВ", "synonyms": ["обменник"], "definition": "оператор обмена цифровых валют"}]
        with patch.object(search, "fragments", return_value=[]):
            result, events = self.run_agent(llm, note="Мы — оператор обмена.", terms=terms)
        system, user = llm.requests[0][0], llm.requests[0][-1]
        self.assertTrue(system["content"].startswith(agent.SYSTEM_PROMPT))
        self.assertIn("Мы — оператор обмена.", system["content"])
        self.assertIn("- ОЦВ (также: обменник) — оператор обмена цифровых валют", system["content"])
        self.assertIn("не источник", system["content"])
        self.assertEqual(user["content"], "вопрос")          # вопрос пользователя контекстом не дополняется
        self.assertEqual([data for kind, data in events if kind == "context"], [{"note": True, "terms": ["ОЦВ"]}])
        self.assertEqual((result.sources, result.seen_ids), ([], []))

    def test_prompt_names_the_languages_of_space_documents(self):
        def prompt(languages):
            llm = FakeLLM(reply("Ответ."))
            with patch.object(search, "fragments", return_value=[]):
                self.run_agent(llm, languages=languages)
            return llm.requests[0][0]["content"]

        self.assertIn("Документы пространства — на русском. Запрос для поиска формулируй по-русски", prompt(["ru"]))
        self.assertIn("Документы пространства — на английском. Запрос для поиска формулируй по-английски", prompt(["en"]))
        mixed = prompt(["ru", "en"])
        self.assertIn("на русском и на английском", mixed)
        self.assertIn("поищи дважды", mixed)
        self.assertEqual(prompt(["en", "ru"]), mixed)                 # порядок языков не важен
        for text in (prompt(["ru"]), prompt(["en"]), mixed):
            self.assertTrue(text.startswith(agent.SYSTEM_PROMPT))
        self.assertEqual(prompt([]), agent.SYSTEM_PROMPT)            # языков не знаем — правила нет
        self.assertEqual(prompt(["de"]), agent.SYSTEM_PROMPT)

    def test_languages_stand_before_team_context(self):
        llm = FakeLLM(reply("Ответ."))
        with patch.object(search, "fragments", return_value=[]):
            self.run_agent(llm, note="Мы — оператор обмена.", languages=["en"])
        content = llm.requests[0][0]["content"]
        self.assertLess(content.index("Документы пространства — на английском"), content.index("Мы — оператор обмена."))

    def test_prompt_asks_for_the_language_of_the_question(self):
        self.assertIn("Отвечай на языке вопроса", agent.SYSTEM_PROMPT)
        self.assertNotIn("Отвечай по-русски", agent.SYSTEM_PROMPT)

    def test_prompt_tells_how_to_show_code_and_when_to_draw(self):
        """Фича 24: код — дословно и блоком; диаграмма — только по прямой просьбе, из документа — ссылкой."""
        for rule in ("приводи дословно, в блоке кода с названием языка",
                     "только когда пользователь прямо попросил",
                     "sequenceDiagram или flowchart",
                     "Без прямой просьбы диаграмм не рисуй",
                     "не перерисовывай и не переноси в ответ"):
            self.assertIn(rule, agent.SYSTEM_PROMPT)
        self.assertIn("No answer was found in the uploaded documents", agent.SYSTEM_PROMPT)

    def test_without_team_context_prompt_is_unchanged(self):
        llm = FakeLLM(reply("Ответ."))
        with patch.object(search, "fragments", return_value=[]):
            _, events = self.run_agent(llm, note=None, terms=[])
        self.assertEqual(llm.requests[0][0], {"role": "system", "content": agent.SYSTEM_PROMPT})
        self.assertNotIn("context", [kind for kind, _ in events])

    def test_broken_arguments_are_reported_not_searched(self):
        llm = FakeLLM(reply(tool_calls=[call("search", '{"query": "ключи')]), reply("В загруженных документах ответ не найден."))
        with patch.object(search, "hybrid_search") as found, patch.object(search, "fragments", return_value=[]):
            result, events = self.run_agent(llm)
        found.assert_not_called()
        tool_message = llm.requests[1][-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertIn("Ошибка вызова", tool_message["content"])
        self.assertIn("error", [kind for kind, _ in events])
        self.assertEqual(result.tool_calls, [{"step": 1, "name": "search", "args": {}}])

    def test_empty_query_is_reported_not_searched(self):
        llm = FakeLLM(reply(tool_calls=[call("search", '{"query": "  "}')]), reply("В загруженных документах ответ не найден."))
        with patch.object(search, "hybrid_search") as found, patch.object(search, "fragments", return_value=[]):
            self.run_agent(llm)
        found.assert_not_called()
        self.assertIn("не задан запрос", llm.requests[1][-1]["content"])


if __name__ == "__main__":
    unittest.main()
