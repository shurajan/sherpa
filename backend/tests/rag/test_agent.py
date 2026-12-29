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

    def test_earlier_source_deleted_from_project_is_unknown(self):
        llm = FakeLLM(reply("Как сказано выше [#5]."))
        with patch.object(search, "fragments", return_value=[]):
            result, _ = self.run_agent(llm, earlier_sources=[5])
        self.assertEqual(result.unknown_citations, [5])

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
