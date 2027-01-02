"""Поиск по каталогу без модели: описания и документы, слова и смысл, доступ в поиске.
Нужна база: см. tests.support.DbCase. Эмбеддинги подставные: у каждой темы своя ось."""
from unittest.mock import patch

from sherpa import config
from tests.support import DbCase, call, reply

ASK = "где мне задать вопрос по требованиям ESMA к TradeRepository?"


class SearchCase(DbCase):
    # Тексты одной темы близки по смыслу, даже когда общих слов у них нет
    TOPICS = {
        "репозитарии": ["esma", "traderepository", "торговые репозитарии", "деривативам"],
        "отпуска": ["отпуск", "больничн"],
        "закупки": ["закупк", "тендер"],
    }

    def setUp(self):
        super().setUp()
        # Пространства считают эмбеддинги той же моделью, что и запрос
        model = patch.object(config, "EMBED_MODEL", "fake-embed")
        model.start()
        self.addCleanup(model.stop)

    def space(self, name: str, description: str, *texts: str, client=None, audience: str = "all") -> int:
        client = client or self.one
        space_id = self.new_space(client, name)
        self.add_document(space_id, "doc.md", *(texts or ("Общие положения.",)))
        self.describe(client, space_id, description)
        if audience != "private":
            self.open_space(client, space_id, audience)
        return space_id

    def names(self, query: str, client=None) -> list[str]:
        return [p["name"] for p in self.catalog(client or self.two, query)]


class SearchTests(SearchCase):
    def test_finds_by_words_of_the_description(self):
        self.space("Кадры", "Отпуска, больничные и командировки сотрудников")
        self.space("Снабжение", "Закупки и тендеры: порядок согласования")
        found = self.catalog(self.two, "порядок согласования")
        self.assertEqual([p["name"] for p in found], ["Снабжение"])
        self.assertEqual((found[0]["match"]["about"], found[0]["match"]["documents"]), (True, False))
        match = found[0]["match"]
        self.assertIn("согласования", match["snippet"])
        self.assertEqual([part["text"] for part in match["parts"] if part["hit"]], ["порядок", "согласования"])
        self.assertEqual("".join(part["text"] for part in match["parts"]), match["snippet"])

    def test_question_phrase_finds_the_space_without_shared_words(self):
        """«TradeRepository» слитно, в описании — «торговые репозитарии»: общих слов нет, тема одна."""
        self.space("EMIR", "Регулирование отчётности по деривативам в ЕС, торговые репозитарии")
        self.space("Кадры", "Отпуска и больничные")
        found = self.catalog(self.two, ASK)
        self.assertEqual([p["name"] for p in found], ["EMIR"])
        self.assertTrue(found[0]["match"]["about"])

    def test_service_words_alone_find_nothing(self):
        self.space("Кадры", "Отпуска и больничные", "Заявление подаётся за две недели.")
        self.assertEqual(self.names("где мне"), [])
        self.assertEqual(self.names("   "), ["Кадры"])   # пустой запрос — это каталог без поиска

    def test_topic_only_in_documents_still_finds_the_space(self):
        self.space("Регуляторика", "Разные требования регуляторов",
                     "Отчёты по деривативам направляются в торговый репозитарий ESMA.",
                     "ESMA публикует технические стандарты.", "Требования ESMA к сверке данных.")
        (found,) = self.catalog(self.two, "ESMA")
        self.assertEqual((found["match"]["about"], found["match"]["documents"]), (False, True))
        self.assertIsNone(found["match"]["snippet"])
        self.assertEqual(found["match"]["chunks"][0]["title"], "doc.md")
        self.assertIn("ESMA", found["match"]["chunks"][0]["text"])
        self.assertLessEqual(len(found["match"]["chunks"]), 2)

    def test_description_outweighs_documents(self):
        texts = [f"Пункт {n}: требования ESMA к репозитариям." for n in range(10)]
        self.space("Только документы", "Разные требования регуляторов", *texts)
        self.space("По описанию", "Требования ESMA к торговым репозитариям")
        self.assertEqual(self.names("требования ESMA"), ["По описанию", "Только документы"])

    def test_space_found_both_ways_comes_first(self):
        self.space("Только описание", "Требования ESMA к торговым репозитариям")
        self.space("И документы", "Требования ESMA к торговым репозитариям",
                     *[f"Пункт {n}: требования ESMA." for n in range(5)])
        self.assertEqual(self.names("требования ESMA"), ["И документы", "Только описание"])

    def test_many_mentions_outweigh_one(self):
        self.space("Одно упоминание", "Разное", "Один раз упомянут тендер.", "Прочее.", "Ещё прочее.")
        self.space("Десять упоминаний", "Разное", *[f"Тендер, этап {n}." for n in range(10)])
        self.assertEqual(self.names("тендер"), ["Десять упоминаний", "Одно упоминание"])

    def test_single_weak_mention_is_not_a_find(self):
        """Одно слово длинного вопроса в одном пункте — случайность, а не тема пространства."""
        self.space("Кадры", "Отпуска и больничные", "Работник вправе задать вопрос руководителю.")
        self.assertEqual(self.names("где мне задать вопрос по нормативам резервирования капитала банка?"), [])

    def test_without_embeddings_the_catalog_searches_by_words(self):
        self.space("EMIR", "Регулирование отчётности по деривативам в ЕС, торговые репозитарии")
        self.embedder.broken = True
        self.assertEqual(self.names(ASK), [])                       # по смыслу искать нечем
        self.assertEqual(self.names("отчётность по деривативам"), ["EMIR"])

    def test_description_of_another_embedding_model_is_found_by_words_only(self):
        self.space("EMIR", "Регулирование отчётности по деривативам в ЕС, торговые репозитарии")
        with patch.object(config, "EMBED_MODEL", "another-model"):
            self.assertEqual(self.names(ASK), [])
            self.assertEqual(self.names("деривативы"), ["EMIR"])

    def test_popularity_does_not_affect_search_order(self):
        popular = self.space("Популярный", "Закупки канцелярии")
        self.space("Подходящий", "Закупки и тендеры: порядок согласования тендеров")
        for _ in range(20):
            self.log_question(popular, self.id3, sources=[{"id": 1}])
        self.assertEqual(self.names(""), ["Популярный", "Подходящий"])
        self.assertEqual(self.names("порядок согласования тендеров"), ["Подходящий", "Популярный"])

    def test_own_private_spaces_are_searched_too(self):
        self.space("Черновик", "Закупки и тендеры", audience="private")
        self.assertEqual(self.names("тендеры", self.one), ["Черновик"])
        self.assertEqual(self.names("тендеры", self.two), [])


class AdviceTests(SearchCase):
    """Совет модели через API: подставная модель, настоящий поиск кандидатов."""

    def setUp(self):
        super().setUp()
        self.emir = self.space("EMIR", "Регулирование отчётности по деривативам в ЕС, торговые репозитарии")
        self.space("Кадры", "Отпуска и больничные")

    def advice(self, question: str = ASK):
        answer = self.two.post("/api/catalog/advice", json={"question": question})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["advice"]

    def test_advice_names_the_space_and_the_question_to_ask(self):
        self.llm.replies.append(reply(tool_calls=[call("recommend", {
            "space_id": self.emir, "reason": "Пространство про торговые репозитарии.",
            "question": "Какие требования ESMA к торговым репозитариям?"})]))
        self.assertEqual(self.advice(), {"space_id": self.emir, "name": "EMIR",
                                         "text": "Пространство про торговые репозитарии.",
                                         "question": "Какие требования ESMA к торговым репозитариям?"})
        self.assertIn(f"[{self.emir}] EMIR", self.llm.requests[0][1]["content"])
        self.assertNotIn("Кадры", self.llm.requests[0][1]["content"])   # не нашлось — модели не показано

    def test_nothing_fits(self):
        self.llm.replies.append(reply(tool_calls=[call("recommend", {
            "space_id": None, "reason": "Подходящего пространства нет.", "question": "Курс валют"})]))
        self.assertEqual(self.advice("курс валют"), {"space_id": None, "name": None,
                                                     "text": "Подходящего пространства нет.", "question": "Курс валют"})

    def test_model_failure_leaves_the_list_without_advice(self):
        self.llm.replies.append(TimeoutError("модель не ответила"))
        self.assertIsNone(self.advice())
        self.assertEqual(self.names(ASK), ["EMIR"])

    def test_advice_can_be_switched_off(self):
        with patch.object(config, "CATALOG_ADVICE", False):
            self.assertIsNone(self.advice())
            self.assertFalse(self.two.get("/api/info").json()["advice"])
        self.assertEqual(self.llm.requests, [])


class SearchAccessTests(SearchCase):
    """Пространство, которого человек не видит, не находится — даже дословным повторением его текста."""

    def setUp(self):
        super().setUp()
        self.description = "Закрытый тендер на поставку серверов"
        self.text = "Победитель тендера определяется комиссией."
        self.private = self.space("Личный", self.description, self.text, audience="private")
        self.listed = self.space("По приглашению", self.description, self.text, audience="listed")
        self.add_person(self.one, self.listed, "user", user_id=self.id3)

    def test_hidden_spaces_are_not_found(self):
        for query in (self.description, self.text, "тендер"):
            with self.subTest(query=query):
                self.assertEqual(self.names(query, self.two), [])
                self.assertEqual(self.names(query, self.three), ["По приглашению"])
                self.assertEqual(sorted(self.names(query, self.one)), ["Личный", "По приглашению"])

    def test_each_search_query_is_limited_to_visible_spaces(self):
        """Условие доступа стоит в самих запросах поиска, а не только на выходе из каталога."""
        from sherpa.storage import catalog as store, connection
        conn = connection.connect()
        try:
            vector = "[" + ",".join(map(str, self.embedder.vector("тендер"))) + "]"
            for user_id, spaces in ((self.id2, set()), (self.id3, {self.listed}),
                                      (self.id1, {self.private, self.listed})):
                scope = store.visible_to(user_id)
                chunks = store.chunk_matches(conn, scope, "тендер", vector, config.EMBED_MODEL, 50)
                about = store.about_matches(conn, scope, "тендер", vector, config.EMBED_MODEL)
                self.assertEqual({c["space_id"] for c in chunks}, spaces)
                self.assertEqual({a["id"] for a in about}, spaces)
        finally:
            conn.close()

    def test_hidden_spaces_do_not_reach_the_model(self):
        """Кандидаты для совета собирает тот же поиск: чужого описания и пункта модель не получает."""
        from sherpa.rag import advisor
        from sherpa.storage import catalog as store, connection
        conn = connection.connect()
        try:
            known: dict[int, str] = {}
            listed = advisor._candidates(conn, self.embedder, self.id2, store.visible_to(self.id2), "тендер", known)
            self.assertEqual((known, listed), ({}, "Ничего не найдено."))
            advisor._candidates(conn, self.embedder, self.id3, store.visible_to(self.id3), "тендер", known)
            self.assertEqual(known, {self.listed: "По приглашению"})
        finally:
            conn.close()

    def test_advice_cannot_name_a_hidden_space(self):
        self.llm.replies.append(reply(tool_calls=[call("recommend", {
            "space_id": self.private, "reason": "Там про тендер", "question": "Кто победитель тендера?"})]))
        answer = self.two.post("/api/catalog/advice", json={"question": "тендер"})
        self.assertEqual(answer.json(), {"advice": None})


class SearchCheckTests(SearchCase):
    """Проверка описания владельцем: место пространства в выдаче, как её увидит будущий пользователь."""

    def check(self, space: int, query: str) -> dict:
        answer = self.one.get(f"/api/spaces/{space}/search-check", params={"q": query})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def test_says_where_the_space_stands_and_why(self):
        self.space("Чужой открытый", "Требования ESMA к торговым репозитариям", client=self.two)
        self.space("Чужой личный", "Требования ESMA к торговым репозитариям", client=self.two, audience="private")
        mine = self.space("Мой", "Разные требования регуляторов", audience="private",
                            *[f"Пункт {n}: требования ESMA." for n in range(4)])
        found = self.check(mine, "требования ESMA")
        self.assertEqual((found["position"], found["total"]), (2, 2))   # чужое личное пространство в счёт не идёт
        self.assertEqual((found["match"]["about"], found["match"]["documents"]), (True, True))
        only_documents = self.check(mine, "ESMA")
        self.assertEqual((only_documents["match"]["about"], only_documents["match"]["documents"]), (False, True))

    def test_says_when_the_space_is_not_found(self):
        mine = self.space("Мой", "Отпуска и больничные", audience="private")
        self.assertEqual(self.check(mine, "тендер"), {"position": None, "total": 0, "match": None})


if __name__ == "__main__":
    import unittest
    unittest.main()
