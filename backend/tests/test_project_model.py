"""Модель проекта: выбор владельцем, вопрос уходит выбранной модели, её имя — в журнале и у ответа."""
from sherpa import main, models
from tests.support import DbCase, call, reply


class ProjectModelTests(DbCase):
    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Проект")
        self.add_document(self.project, "policy.md", "Отчёт направляется в срок до 30 дней.")

    def info(self, client=None) -> dict:
        return next(p for p in (client or self.one).get("/api/projects").json() if p["id"] == self.project)

    def choose(self, model: str, client=None):
        return (client or self.one).put(f"/api/projects/{self.project}/model", json={"model": model})

    def ask(self, client=None, conversation: int | None = None) -> dict:
        self.llm.replies.append(reply("В загруженных документах ответ не найден."))
        events = self.events((client or self.one).post(
            "/api/chat", json={"project_id": self.project, "question": "срок?", "conversation_id": conversation}))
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

    def test_new_project_uses_the_default_model(self):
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

    def test_user_of_a_shared_project_sees_the_model_but_cannot_change_it(self):
        self.choose("second")
        self.describe(self.one, self.project, "Сроки отчётности")
        self.assertEqual(self.one.put(f"/api/projects/{self.project}/audience", json={"audience": "all"}).status_code, 200)
        self.assertEqual(self.info(self.two)["model_title"], "Вторая")
        self.assertEqual(self.choose("main", self.two).status_code, 403)
        self.assertEqual(self.two.get(f"/api/projects/{self.project}/models").status_code, 403)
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
        listed = self.one.get(f"/api/projects/{self.project}/models").json()
        self.assertEqual((listed["current"], listed["lost"]), ("main", "second"))
        self.ask()
        self.assertEqual((self.llm.models, self.logged()), (["fake-main"], ["main"]))

    def test_answers_and_questions_to_owners_are_counted_per_model(self):
        for model, answers in (("main", 3), ("second", 1)):
            self.choose(model)
            for _ in range(answers):
                self.ask()
        # Сколько ответов каждой модели люди передали владельцам: два у первой, ни одного у второй
        self.run_sql("UPDATE query_log SET asked_at = now() WHERE id IN "
                     "(SELECT id FROM query_log WHERE llm_model = 'main' ORDER BY id LIMIT 2) RETURNING id")
        other = self.new_project(self.one, "Другой")      # ответы другого проекта в счёт не идут
        self.log_question(other, self.id1)
        listed = self.one.get(f"/api/projects/{self.project}/models").json()
        self.assertEqual((listed["current"], listed["default"], listed["lost"]), ("second", "main", None))
        self.assertEqual([(m["id"], m["answers"], m["asked"]) for m in listed["models"]],
                         [("main", 3, 2), ("second", 1, 0)])

    def test_check_asks_the_chosen_model_to_call_a_tool(self):
        self.llm.replies.append(reply(tool_calls=[call("echo", {"word": "sherpa"})]))
        found = self.one.post(f"/api/projects/{self.project}/model/check", json={"model": "second"}).json()
        self.assertEqual((found["ok"], found["problem"], self.llm.models), (True, None, ["fake-second"]))
        self.assertEqual(self.info()["model"], "main")             # проверка модель проекта не меняет

    def test_check_reports_a_model_without_tool_calls(self):
        self.llm.replies.append(reply("sherpa"))
        answer = self.one.post(f"/api/projects/{self.project}/model/check", json={"model": "main"},
                               headers={"Accept-Language": "en"})
        self.assertEqual(answer.json()["ok"], False)
        self.assertIn("did not call the tool", answer.json()["problem"])

    def test_check_of_an_unknown_model(self):
        self.assertEqual(self.one.post(f"/api/projects/{self.project}/model/check", json={"model": "gone"}).status_code, 400)

    def test_description_draft_is_written_by_the_project_model(self):
        self.choose("second")
        self.llm.replies.append(reply(tool_calls=[call("propose", {"description": "О сроках отчётности.",
                                                                   "examples": ["Какой срок?"]})]))
        self.assertEqual(self.one.post(f"/api/projects/{self.project}/about/draft").status_code, 200)
        self.assertEqual(self.llm.models, ["fake-second"])
