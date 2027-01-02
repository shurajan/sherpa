"""Личный контекст (фича 26): человек сообщает о себе для вопросов в пространстве, и модель получает
этот текст с каждым его вопросом. Видит текст только он сам. Нужна база: см. tests.support.DbCase.
"""
from sherpa.rag import agent
from sherpa.storage import personal
from tests.support import DbCase, browser, reply, sign_in

NOT_FOUND = 404
ABOUT_ME = "Я сотрудник комплаенса в Швейцарии, вопросы относятся к регулированию этой страны."


class PersonalCase(DbCase):
    """Открытое всем пространство user1; user2 — его пользователь."""
    TOPICS = {"report": ["отчёт", "report"]}

    def setUp(self):
        super().setUp()
        self.space = self.shared_space(self.one, "Правила", "Правила отчётности")

    def url(self, space: int | None = None) -> str:
        return f"/api/spaces/{space or self.space}/personal-context"

    def read(self, client=None, space: int | None = None) -> str:
        answer = (client or self.two).get(self.url(space))
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["text"]

    def write(self, text: str, client=None, space: int | None = None):
        return (client or self.two).put(self.url(space), json={"text": text})

    def chat(self, client, question: str = "Когда сдавать отчёт?", conversation: int | None = None) -> dict:
        """Вопрос модели; документов по нему не нашлось."""
        self.llm.replies.append(reply("В документах ответа нет."))
        body = {"space_id": self.space, "question": question, "conversation_id": conversation}
        done = self.events(client.post("/api/chat", json=body))[-1]
        self.assertEqual(done["type"], "done", done)
        return done

    def system(self) -> str:
        """Системный промпт последнего обращения к модели."""
        return self.llm.requests[-1][0]["content"]

    def turns(self, client, conversation: int) -> list[dict]:
        return client.get(f"/api/conversations/{conversation}").json()["turns"]


class PersonalContextTests(PersonalCase):

    def test_empty_until_written(self):
        answer = self.two.get(self.url())
        self.assertEqual((answer.status_code, answer.json()), (200, {"text": "", "limit": personal.PERSONAL_MAX}))

    def test_saved_as_written_without_edges(self):
        saved = self.write(f"  {ABOUT_ME}\n")
        self.assertEqual((saved.status_code, saved.json()["text"]), (200, ABOUT_ME))
        self.assertEqual(self.read(), ABOUT_ME)

    def test_rewritten_not_added(self):
        self.write(ABOUT_ME)
        self.write("Я аудитор.")
        self.assertEqual(self.read(), "Я аудитор.")
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM personal_contexts")[0]["n"], 1)

    def test_empty_text_removes_it(self):
        self.write(ABOUT_ME)
        self.assertEqual(self.write("   ").status_code, 200)
        self.assertEqual(self.read(), "")
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM personal_contexts")[0]["n"], 0)

    def test_too_long_is_refused_in_words(self):
        answer = self.write("я" * (personal.PERSONAL_MAX + 1))
        self.assertEqual(answer.status_code, 400, answer.text)
        self.assertIn(str(personal.PERSONAL_MAX), answer.json()["detail"])
        self.assertEqual(self.read(), "")
        self.assertEqual(self.write("я" * personal.PERSONAL_MAX).status_code, 200)

    def test_only_the_author_sees_it(self):
        self.write(ABOUT_ME)
        self.assertEqual(self.read(self.one), "")      # владелец пространства чужого контекста не видит
        fourth = browser()
        sign_in(self.idp, fourth, "user4")
        self.assertEqual(self.read(fourth), "")

    def test_one_per_space(self):
        other = self.shared_space(self.one, "Тарифы", "Тарифы и комиссии")
        self.write(ABOUT_ME)
        self.assertEqual(self.read(space=other), "")
        self.write("Я из отдела продаж.", space=other)
        self.assertEqual((self.read(), self.read(space=other)), (ABOUT_ME, "Я из отдела продаж."))

    def test_space_must_be_visible(self):
        hidden = self.new_space(self.one, "Личное")
        self.assertEqual(self.two.get(self.url(hidden)).status_code, NOT_FOUND)
        self.assertEqual(self.write(ABOUT_ME, space=hidden).status_code, NOT_FOUND)
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM personal_contexts")[0]["n"], 0)

    def test_owner_has_one_too(self):
        self.write("Я владелец, проверяю ответы для отдела продаж.", self.one)
        self.chat(self.one)
        self.assertIn("Я владелец, проверяю ответы для отдела продаж.", self.system())

    def test_model_gets_it_with_the_question(self):
        self.write(ABOUT_ME)
        done = self.chat(self.two)
        self.assertIn(agent.PERSONAL_RULES, self.system())
        self.assertIn(f"Спрашивающий о себе:\n{ABOUT_ME}", self.system())
        self.assertEqual(done["personal"], ABOUT_ME)

    def test_no_context_no_rule(self):
        done = self.chat(self.two)
        self.assertNotIn(agent.PERSONAL_RULES, self.system())
        self.assertNotIn("Спрашивающий о себе", self.system())
        self.assertIsNone(done["personal"])

    def test_other_people_ask_without_it(self):
        self.write(ABOUT_ME)
        self.chat(self.one)
        self.assertNotIn(ABOUT_ME, self.system())
        self.assertNotIn(agent.PERSONAL_RULES, self.system())

    def test_answer_keeps_the_context_it_was_given_with(self):
        self.write(ABOUT_ME)
        conversation = self.chat(self.two)["conversation"]["id"]
        self.write("Я аудитор.")
        self.chat(self.two, "А отделу продаж?", conversation)
        self.assertIn("Я аудитор.", self.system())      # правка действует со следующего вопроса
        self.assertNotIn(ABOUT_ME, self.system())
        self.write("")
        self.chat(self.two, "А если просрочить?", conversation)
        self.assertEqual([turn["personal"] for turn in self.turns(self.two, conversation)],
                         [ABOUT_ME, "Я аудитор.", None])

    def test_owner_check_asks_without_it(self):
        self.write("Я владелец.", self.one)
        self.llm.replies.append(reply("В документах ответа нет."))
        answer = self.one.post(f"/api/spaces/{self.space}/answers/check", json={"question": "Когда сдавать отчёт?"})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertNotIn("Я владелец.", self.system())
        self.assertNotIn(agent.PERSONAL_RULES, self.system())

    def test_gone_with_the_space(self):
        self.write(ABOUT_ME)
        self.assertEqual(self.one.delete(f"/api/spaces/{self.space}").status_code, 200)
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM personal_contexts")[0]["n"], 0)


class DefaultContextTests(PersonalCase):
    """Контекст по умолчанию — заготовка в настройках человека: в вопросы он сам не попадает."""
    DEFAULT = "Я сотрудник комплаенса."

    def default(self, client=None) -> str:
        answer = (client or self.two).get("/api/personal-context")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["text"]

    def set_default(self, text: str, client=None):
        return (client or self.two).put("/api/personal-context", json={"text": text})

    def test_default_is_empty_until_written(self):
        answer = self.two.get("/api/personal-context")
        self.assertEqual((answer.status_code, answer.json()), (200, {"text": "", "limit": personal.PERSONAL_MAX}))

    def test_default_is_saved_rewritten_and_removed(self):
        self.assertEqual(self.set_default(f" {self.DEFAULT} ").json()["text"], self.DEFAULT)
        self.set_default("Я аудитор.")
        self.assertEqual(self.default(), "Я аудитор.")
        self.set_default("")
        self.assertEqual(self.default(), "")
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM personal_defaults")[0]["n"], 0)

    def test_default_has_the_same_limit(self):
        answer = self.set_default("я" * (personal.PERSONAL_MAX + 1))
        self.assertEqual(answer.status_code, 400, answer.text)
        self.assertEqual(self.default(), "")

    def test_default_belongs_to_one_person(self):
        self.set_default(self.DEFAULT)
        self.assertEqual(self.default(self.one), "")

    def test_default_does_not_fill_a_space(self):
        self.set_default(self.DEFAULT)
        self.assertEqual(self.read(), "")               # в пространстве контекст по-прежнему пустой
        done = self.chat(self.two)
        self.assertNotIn(self.DEFAULT, self.system())   # и модель заготовку не получает
        self.assertIsNone(done["personal"])

    def test_default_and_space_context_do_not_touch_each_other(self):
        self.set_default(self.DEFAULT)
        self.write(ABOUT_ME)
        self.set_default("Я аудитор.")
        self.assertEqual((self.read(), self.default()), (ABOUT_ME, "Я аудитор."))
        self.write("")
        self.assertEqual(self.default(), "Я аудитор.")

    def test_default_needs_sign_in(self):
        self.assertEqual(browser().get("/api/personal-context").status_code, 401)
