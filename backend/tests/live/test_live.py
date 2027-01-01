"""Живой прогон: документы примера загружаются через API с настоящими эмбеддингами, каждая модель
отвечает на эталонные вопросы, ответы проверяются и сводятся в отчёт.

Запуск — ./live-test.sh из корня. Нужны тестовая база и модели: см. tests.live.settings.
"""
import json
import time
import unittest
from datetime import datetime
from unittest.mock import patch

from openai import OpenAI

from sherpa import config, main, models
from sherpa.ingest import convert, registry
from tests.live import checks, servers, settings
from tests.support import DbCase

QUESTIONS = config.ROOT / "examples" / "questions"
REPORTS = config.ROOT / ".live"


@unittest.skipUnless(settings.enabled(), "живые тесты запускаются отдельной командой: ./live-test.sh")
class LiveTests(DbCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.plan = settings.plan()
            cls.sets = settings.question_sets(sorted(path.stem for path in QUESTIONS.glob("*.toml")))
            cls.embed = servers.start(cls.plan.embed, cls.plan.context, embedding=True)
        except (settings.NotConfigured, servers.ServerProblem) as e:
            raise unittest.SkipTest(str(e))
        cls.addClassCleanup(servers.stop, cls.embed)

    def setUp(self):
        super().setUp()
        embed_model = patch.object(config, "EMBED_MODEL", self.plan.embed.name)
        embed_model.start()
        self.addCleanup(embed_model.stop)
        main.app.state.embedder = OpenAI(base_url=self.embed.url, api_key=self.plan.key)

    def upload(self, project: int, corpus: str) -> None:
        folder = config.ROOT / "examples" / corpus
        # В папке настоящих документов лежит и то, что Sherpa не читает (таблицы XLSX): такие файлы не загружаются
        files = [("files", (path.name, path.read_bytes())) for path in sorted(folder.iterdir())
                 if path.is_file() and (convert.is_document(path.name) or path.name == registry.REGISTRY_FILE)]
        events = self.events(self.one.post(f"/api/projects/{project}/documents", files=files))
        problems = [e for e in events if e["type"] in ("file_error", "fatal")]
        self.assertEqual(problems, [], "документы примера не загрузились")

    def ask(self, project: int, question: checks.Question) -> checks.Outcome:
        started = time.monotonic()
        answer = self.one.post("/api/chat", json={"project_id": project, "question": question.question})
        seconds = time.monotonic() - started
        events = [json.loads(line[6:]) for line in answer.text.split("\n") if line.startswith("data: ")]
        calls = [{"name": e["name"], "args": e["args"]} for e in events if e["type"] == "tool_call"]
        last = events[-1] if events else {"type": "fatal", "message": f"HTTP {answer.status_code}"}
        if last["type"] != "done":
            return checks.Outcome(tool_calls=calls, error=str(last.get("message")), seconds=seconds)
        return checks.Outcome(answer=last["answer"], sources=last["sources"],
                              unknown_citations=last["unknown_citations"], tool_calls=calls, seconds=seconds)

    def test_models_answer_the_golden_questions(self):
        sets = [checks.load(QUESTIONS / f"{name}.toml") for name in self.sets]
        projects = {}
        for corpus, _ in sets:
            projects[corpus] = self.new_project(self.one, corpus)
            self.upload(projects[corpus], corpus)

        parts, failures = [], []
        for target in self.plan.chats:
            with servers.running(target, self.plan.context) as server:
                entry = models.Model(id=target.name, name=target.name, title=target.name,
                                     base_url=server.url, api_key=self.plan.key)
                main.app.state.models = models.Catalog([entry], entry.id)
                rows, check_seconds = [], None
                for corpus, questions in sets:
                    project = projects[corpus]
                    chosen = self.one.put(f"/api/projects/{project}/model", json={"model": entry.id})
                    self.assertEqual(chosen.status_code, 200, chosen.text)
                    if check_seconds is None:
                        found = self.one.post(f"/api/projects/{project}/model/check", json={"model": entry.id}).json()
                        check_seconds = found["seconds"]
                        if not found["ok"]:
                            failures.append(f"{target.name}: проверка вызова инструмента не прошла — {found['problem']}")
                    for question in questions:
                        outcome = self.ask(project, question)
                        rows.append((question, outcome, checks.evaluate(question, outcome)))
                        print(f"  {target.name} · {question.id}: {outcome.seconds:.0f} с", flush=True)
            verdicts = [v for _, _, v in rows]
            parts.append(checks.report(target.name, rows, check_seconds))
            broken = [q.id for q, _, v in rows if v.failed_must]
            if broken:
                failures.append(f"{target.name}: обязательные проверки не прошли в вопросах {', '.join(broken)}")
            if checks.score(verdicts) < self.plan.min_score:
                failures.append(f"{target.name}: качество {checks.score(verdicts):.0%} ниже порога "
                                f"{self.plan.min_score:.0%}")

        REPORTS.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        text = "\n".join([f"# Живой прогон {stamp}", "",
                          f"Эмбеддинги: {self.plan.embed.name}. Контекст модели: {self.plan.context} токенов.", "", *parts])
        path = REPORTS / f"report-{stamp}.md"
        path.write_text(text, encoding="utf-8")
        print(f"\n{text}\nОтчёт: {path}", flush=True)
        self.assertEqual(failures, [], f"отчёт: {path}")
