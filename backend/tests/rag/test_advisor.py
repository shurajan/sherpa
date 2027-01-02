"""Советчик каталога с подставной моделью: совет «где спросить» и черновик описания. База не нужна."""
import unittest
from unittest.mock import patch

from sherpa.rag import advisor
from sherpa.rag.catalog import Found
from tests.support import FakeLLM, call, reply

QUESTION = "где мне задать вопрос по требованиям ESMA к TradeRepository?"

CARDS = {
    7: {"id": 7, "name": "EMIR", "description": "Отчётность по деривативам в ЕС", "examples": "Что сообщать в репозитарий?"},
    9: {"id": 9, "name": "Кадры", "description": "Отпуска и больничные", "examples": ""},
    12: {"id": 12, "name": "Торговые репозитарии", "description": "", "examples": ""},
}


class AdviseCase(unittest.TestCase):
    """Поиск по каталогу подменён: первый запрос находит пространства 7 и 9, запрос «торговый репозитарий» — ещё и 12."""

    def setUp(self):
        self.queries: list[str] = []

        def search(conn, embed_client, scope, query, limit):
            self.queries.append(query)
            ids = [12, 7] if "торговый репозитарий" in query else [7, 9]
            chunks = [{"title": "Регламент", "path": "п. 4", "text": "Данные передаются в репозитарий."}]
            return [Found(i, 0.5, 0.5, 0.1, chunks=chunks if i == 12 else []) for i in ids]

        def cards(conn, user_id, scope, ids):
            return [CARDS[i] for i in ids]

        for target, replacement in ((advisor.catalog, search), (advisor.store, cards)):
            patcher = patch.object(target, replacement.__name__, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def advise(self, *replies):
        self.llm = FakeLLM(*replies)
        return advisor.advise(None, self.llm, None, 1, ("TRUE", {}), QUESTION)


class AdviseTests(AdviseCase):
    def test_names_a_found_space_and_the_essence_of_the_question(self):
        advice = self.advise(reply(tool_calls=[call("recommend", {
            "space_id": 7, "reason": "Пространство про отчётность по деривативам.",
            "question": "Какие требования ESMA к торговым репозитариям?"})]))
        self.assertEqual((advice.space_id, advice.reason, advice.question),
                         (7, "Пространство про отчётность по деривативам.", "Какие требования ESMA к торговым репозитариям?"))
        self.assertEqual(self.queries, [QUESTION])

    def test_model_reads_the_candidates_and_the_question(self):
        self.advise(reply(tool_calls=[call("recommend", {"space_id": None, "reason": "Нет.", "question": "x"})]))
        system, user = self.llm.requests[0]
        self.assertIn("Не отвечай на вопрос по существу", system["content"])
        self.assertIn(QUESTION, user["content"])
        self.assertIn("[7] EMIR\nОписание: Отчётность по деривативам в ЕС\nПримеры вопросов: Что сообщать в репозитарий?",
                      user["content"])
        self.assertIn("[9] Кадры", user["content"])
        self.assertNotIn("[12]", user["content"])

    def test_one_more_search_adds_a_candidate(self):
        advice = self.advise(
            reply(tool_calls=[call("search_catalog", {"query": "торговый репозитарий"})]),
            reply(tool_calls=[call("recommend", {"space_id": 12, "reason": "Тема есть в документах.",
                                                 "question": "Требования ESMA"})]),
        )
        self.assertEqual(advice.space_id, 12)
        self.assertEqual(self.queries, [QUESTION, "торговый репозитарий"])
        found = self.llm.requests[1][-1]
        self.assertEqual(found["role"], "tool")
        self.assertIn("[12] Торговые репозитарии\nНайдено в документах: Регламент — п. 4: Данные передаются", found["content"])

    def test_second_search_is_refused(self):
        advice = self.advise(
            reply(tool_calls=[call("search_catalog", {"query": "торговый репозитарий"})]),
            reply(tool_calls=[call("search_catalog", {"query": "ещё раз"})]),
            reply(tool_calls=[call("recommend", {"space_id": 7, "reason": "Подходит.", "question": "x"})]),
        )
        self.assertEqual(advice.space_id, 7)
        self.assertEqual(self.queries, [QUESTION, "торговый репозитарий"])
        self.assertIn("уже использован", self.llm.requests[2][-1]["content"])

    def test_space_outside_the_candidates_is_not_advised(self):
        for made_up in (12, 999, "abc", True, 7.5):   # 12 нашёл бы только уточняющий поиск, которого не было
            with self.subTest(space=made_up):
                self.assertIsNone(self.advise(reply(tool_calls=[call("recommend", {
                    "space_id": made_up, "reason": "Подходит.", "question": "x"})])))

    def test_nothing_fits_is_passed_on_as_it_is(self):
        advice = self.advise(reply(tool_calls=[call("recommend", {
            "space_id": None, "reason": "Подходящего пространства в каталоге нет.", "question": "Требования ESMA"})]))
        self.assertEqual((advice.space_id, advice.reason), (None, "Подходящего пространства в каталоге нет."))

    def test_advice_without_a_reason_is_dropped(self):
        self.assertIsNone(self.advise(reply(tool_calls=[call("recommend", {"space_id": 7, "reason": " "})])))

    def test_missing_essence_falls_back_to_the_question(self):
        advice = self.advise(reply(tool_calls=[call("recommend", {"space_id": 7, "reason": "Подходит."})]))
        self.assertEqual(advice.question, QUESTION)

    def test_answer_as_text_is_understood_when_it_is_json(self):
        advice = self.advise(reply('<think>думаю</think>Вот: {"space_id": "7", "reason": "Подходит.", "question": "x"}'))
        self.assertEqual((advice.space_id, advice.question), (7, "x"))
        self.assertIsNone(self.advise(reply("Спросите в пространстве EMIR.")))

    def test_broken_call_can_be_repeated(self):
        advice = self.advise(
            reply(tool_calls=[call("recommend", "не JSON")]),
            reply(tool_calls=[call("recommend", {"space_id": 9, "reason": "Подходит.", "question": "x"})]),
        )
        self.assertEqual(advice.space_id, 9)
        self.assertIn("Ошибка вызова", self.llm.requests[1][-1]["content"])

    def test_model_that_never_answers_gives_no_advice(self):
        self.assertIsNone(self.advise(*[reply(tool_calls=[call("unknown", {})])] * advisor.MAX_CALLS))
        self.assertEqual(len(self.llm.requests), advisor.MAX_CALLS)

    def test_model_failure_is_left_to_the_caller(self):
        with self.assertRaises(TimeoutError):
            self.advise(TimeoutError("слишком долго"))


class DraftTests(unittest.TestCase):
    DOCS = [{"title": "Регламент EMIR", "doc_type": "regulator_act", "issuer": "ESMA", "number": "648/2012"},
            {"title": "Памятка", "doc_type": "unknown", "issuer": None, "number": None}]
    TERMS = [{"term": "TR", "synonyms": ["репозитарий"], "definition": "торговый репозитарий"}]

    def draft(self, answer):
        self.llm = FakeLLM(answer)
        return advisor.draft(self.llm, "EMIR", self.DOCS, self.TERMS, "Команда отчётности")

    def test_draft_comes_from_documents_and_glossary(self):
        found = self.draft(reply(tool_calls=[call("propose", {
            "description": " Пространство об отчётности\nпо деривативам. ",
            "examples": ["Что сообщать в TR?", "", "2", "3", "4", "5", "6"]})]))
        self.assertEqual(found, {"description": "Пространство об отчётности по деривативам.",
                                 "examples": ["Что сообщать в TR?", "2", "3", "4", "5"]})
        asked = self.llm.requests[0][1]["content"]
        self.assertIn("Пространство: EMIR", asked)
        self.assertIn("- Регламент EMIR (акт регулятора, ESMA, № 648/2012)", asked)
        self.assertIn("- Памятка (тип не указан)", asked)
        self.assertIn("- TR (также: репозитарий) — торговый репозитарий", asked)
        self.assertIn("Команда отчётности", asked)

    def test_draft_as_json_text(self):
        self.assertEqual(self.draft(reply('{"description": "Описание", "examples": "не список"}')),
                         {"description": "Описание", "examples": []})

    def test_no_usable_draft(self):
        for answer in (reply("Не знаю."), reply(tool_calls=[call("propose", {"description": " "})]),
                       reply(tool_calls=[call("propose", "не JSON")])):
            self.assertIsNone(self.draft(answer))


if __name__ == "__main__":
    unittest.main()
