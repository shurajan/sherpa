"""Модель пространства: выбор владельцем, вопрос уходит выбранной модели, её имя — в журнале и у ответа."""
from sherpa import main, models
from tests.support import DbCase, call, reply


class SpaceModelTests(DbCase):
    def setUp(self):
        super().setUp()
        self.space = self.new_space(self.one, "Пространство")
        self.add_document(self.space, "policy.md", "Отчёт направляется в срок до 30 дней.")

    def info(self, client=None) -> dict:
        return next(p for p in (client or self.one).get("/api/spaces").json() if p["id"] == self.space)

    def choose(self, model: str, client=None):
        return (client or self.one).put(f"/api/spaces/{self.space}/model", json={"model": model})

    def ask(self, client=None, conversation: int | None = None) -> dict:
        self.llm.replies.append(reply("В загруженных документах ответ не найден."))
        events = self.events((client or self.one).post(
            "/api/chat", json={"space_id": self.space, "question": "срок?", "conversation_id": conversation}))
        self.assertEqual(events[-1]["type"], "done", events[-1])
        return events[-1]

    def logged(self) -> list[str]:
        return [row["llm_model"] for row in self.run_sql("SELECT llm_model FROM query_log ORDER BY id")]

    def test_catalog_is_listed(self):
        found = self.one.get("/api/models").json()
        self.assertEqual(found, {"default": "main", "models": [
            {"id": "main", "title": "Основная", "description": ""},
            {"id": "second", "title": "Вторая", "description": "быстрая"},
        ]})

    def test_new_space_uses_the_default_model(self):
        info = self.info()
        self.assertEqual((info["model"], info["model_title"], info["model_lost"]), ("main", "Основная", False))
        self.assertNotIn("llm_model", info)
        done = self.ask()
        self.assertEqual((self.llm.models, self.logged(), done["model"]), (["fake-main"], ["main"], "Основная"))

    def test_owner_chooses_a_model_and_the_next_question_goes_to_it(self):
        first = self.ask()
        changed = self.choose("second")
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual((changed.json()["model"], changed.json()["model_title"]), ("second", "Вторая"))
        self.assertEqual(self.info()["model"], "second")
        # Смена действует посреди диалога: тот же диалог, следующий вопрос — другой модели
        second = self.ask(conversation=first["conversation"]["id"])
        self.assertEqual(self.llm.models, ["fake-main", "fake-second"])
        self.assertEqual(self.logged(), ["main", "second"])
        self.assertEqual(second["model"], "Вторая")
        turns = self.one.get(f"/api/conversations/{first['conversation']['id']}").json()["turns"]
        self.assertEqual([turn["model"] for turn in turns], ["Основная", "Вторая"])

    def test_unknown_model_is_refused(self):
        answer = self.choose("gone")
        self.assertEqual(answer.status_code, 400)
        self.assertEqual(self.info()["model"], "main")

    def test_user_of_a_shared_space_sees_the_model_but_cannot_change_it(self):
        self.choose("second")
        self.describe(self.one, self.space, "Сроки отчётности")
        self.assertEqual(self.one.put(f"/api/spaces/{self.space}/audience", json={"audience": "all"}).status_code, 200)
        self.assertEqual(self.info(self.two)["model_title"], "Вторая")
        self.assertEqual(self.choose("main", self.two).status_code, 403)
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/models").status_code, 403)
        self.assertEqual(self.info()["model"], "second")
        # Вопрос пользователя уходит модели, которую выбрал владелец
        self.ask(self.two)
        self.assertEqual(self.llm.models, ["fake-second"])

    def test_model_removed_from_catalog_falls_back_to_default(self):
        self.choose("second")
        main.app.state.models = models.Catalog([models.Model(id="main", name="fake-main", title="Основная")], "main",
                                               make_client=lambda model: self.llm)
        info = self.info()
        self.assertEqual((info["model"], info["model_lost"]), ("main", True))
        listed = self.one.get(f"/api/spaces/{self.space}/models").json()
        self.assertEqual((listed["current"], listed["lost"]), ("main", "second"))
        self.ask()
        self.assertEqual((self.llm.models, self.logged()), (["fake-main"], ["main"]))

    def test_answers_are_counted_per_model(self):
        for model, answers in (("main", 3), ("second", 1)):
            self.choose(model)
            for _ in range(answers):
                self.ask()
        other = self.new_space(self.one, "Другой")      # ответы другого пространства в счёт не идут
        self.log_question(other, self.id1)
        listed = self.one.get(f"/api/spaces/{self.space}/models").json()
        self.assertEqual((listed["current"], listed["default"], listed["lost"]), ("second", "main", None))
        self.assertEqual([(m["id"], m["answers"]) for m in listed["models"]], [("main", 3), ("second", 1)])
        self.assertNotIn("asked", listed["models"][0])   # вопрос владельцу к ответу модели не привязан

    def test_check_asks_the_chosen_model_to_call_a_tool(self):
        self.llm.replies.append(reply(tool_calls=[call("echo", {"word": "sherpa"})]))
        found = self.one.post(f"/api/spaces/{self.space}/model/check", json={"model": "second"}).json()
        self.assertEqual((found["ok"], found["problem"], self.llm.models), (True, None, ["fake-second"]))
        self.assertEqual(self.info()["model"], "main")             # проверка модель пространства не меняет

    def test_check_reports_a_model_without_tool_calls(self):
        self.llm.replies.append(reply("sherpa"))
        answer = self.one.post(f"/api/spaces/{self.space}/model/check", json={"model": "main"},
                               headers={"Accept-Language": "en"})
        self.assertEqual(answer.json()["ok"], False)
        self.assertIn("did not call the tool", answer.json()["problem"])

    def test_check_of_an_unknown_model(self):
        self.assertEqual(self.one.post(f"/api/spaces/{self.space}/model/check", json={"model": "gone"}).status_code, 400)

    def test_description_draft_is_written_by_the_space_model(self):
        self.choose("second")
        self.llm.replies.append(reply(tool_calls=[call("propose", {"description": "О сроках отчётности.",
                                                                   "examples": ["Какой срок?"]})]))
        answer = self.one.post(f"/api/spaces/{self.space}/about/draft")
        self.assertEqual((answer.status_code, answer.json()["changed"]), (200, True), answer.text)
        self.assertEqual(self.llm.models, ["fake-second"])

    def test_written_description_is_checked_against_the_documents(self):
        was = {"description": "О сроках отчётности.", "examples": ["Какой срок?"]}
        self.llm.replies.append(reply(tool_calls=[call("propose", {
            "changed": True, "description": "О сроках отчётности. И о швейцарском FinfraG.",
            "examples": ["Какой срок?", "Кто отчитывается по FinfraG?"]})]))
        found = self.one.post(f"/api/spaces/{self.space}/about/draft", json=was).json()
        self.assertEqual(found, {"description": "О сроках отчётности. И о швейцарском FinfraG.",
                                 "examples": ["Какой срок?", "Кто отчитывается по FinfraG?"], "changed": True})
        self.assertIn("Нынешнее описание:\nО сроках отчётности.", self.llm.requests[-1][1]["content"])
        # Ничего не сохранено: дополнение — черновик в полях владельца
        self.assertEqual(self.one.get(f"/api/spaces/{self.space}/about").json()["description"], "")
        # Описание покрывает документы — возвращается как было
        self.llm.replies.append(reply(tool_calls=[call("propose", {"changed": False, "description": "x", "examples": []})]))
        self.assertEqual(self.one.post(f"/api/spaces/{self.space}/about/draft", json=was).json(), {**was, "changed": False})

    def test_documents_added_after_the_description_are_counted(self):
        about = lambda: self.one.get(f"/api/spaces/{self.space}/about").json()
        self.assertEqual(about()["new_documents"], 0)          # описания нет — отставать нечему
        self.one.put(f"/api/spaces/{self.space}/about", json={"description": "О сроках отчётности.", "examples": []})
        self.assertEqual(about()["new_documents"], 0)
        self.add_document(self.space, "finfrag.md", "Отчёт по FinfraG направляется в торговый репозиторий.")
        self.assertEqual(about()["new_documents"], 1)
        self.one.put(f"/api/spaces/{self.space}/about", json={"description": "О сроках отчётности.", "examples": []})
        self.assertEqual(about()["new_documents"], 0)          # сохранение описания снимает напоминание
