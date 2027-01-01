"""Проверка ответов в живых тестах и выбор моделей для прогона. Сами модели здесь не нужны."""
import tempfile
import unittest
from pathlib import Path

from sherpa import config
from tests.live import checks, servers, settings
from tests.live.checks import Outcome, Question

SOURCE = {"id": 5, "title": "Rules on the Reporting of Derivative Contracts (sample)",
          "path": "TITLE II — REPORTING > Article 3 — Duty to report > para. 2", "text": "…"}
ASKED = Question(id="deadline", question="When must the details be reported?", language="en",
                 document="Rules on the Reporting", path="Article 3", facts=("working day",), search_language="en")
GOOD = Outcome(answer="No later than the following working day [#5].", sources=[SOURCE],
               tool_calls=[{"name": "search", "args": {"query": "reporting deadline derivative contract"}}])


class EvaluateTests(unittest.TestCase):
    def verdict(self, question=ASKED, **changes) -> checks.Verdict:
        return checks.evaluate(question, Outcome(**{**GOOD.__dict__, **changes}))

    def test_good_answer_passes_everything(self):
        verdict = self.verdict()
        self.assertEqual((verdict.failed_must, verdict.failed_quality), ([], []))
        self.assertEqual(sorted(verdict.quality), ["document", "fact1", "path", "search_language", "sources"])

    def test_must_checks(self):
        for changes, failed in (
            ({"error": "модель не ответила", "answer": ""}, ["finished", "answer", "language"]),
            ({"answer": "<think>ищу</think>The following working day [#5]."}, ["no_thinking"]),
            ({"answer": "searching\n</think>\nThe following working day [#5]."}, ["no_thinking"]),
            ({"unknown_citations": [9]}, ["citations"]),
            ({"answer": "Не позднее следующего рабочего дня [#5]."}, ["language"]),
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.verdict(**changes).failed_must, failed)

    def test_quotes_in_the_document_language_do_not_change_the_answer_language(self):
        russian = Question(id="ru", question="Когда передавать сведения?", language="ru")
        answer = "Не позднее следующего дня: «The details shall be reported no later than the working day» [#5]."
        self.assertEqual(self.verdict(russian, answer=answer).failed_must, [])
        self.assertEqual(checks.answer_language("«Only a quote»"), "en")     # кроме цитаты ничего нет

    def test_quality_checks(self):
        other = {**SOURCE, "title": "Records Retention Policy (sample)"}
        wrong_path = {**SOURCE, "path": "TITLE III — SUPERVISION > Article 7 — Penalties > para. 1"}
        for changes, failed in (
            ({"sources": []}, ["sources", "document", "path"]),
            ({"sources": [other]}, ["document", "path"]),
            ({"sources": [wrong_path]}, ["path"]),
            ({"answer": "Within a week [#5]."}, ["fact1"]),
            ({"tool_calls": [{"name": "search", "args": {"query": "срок отчётности"}}]}, ["search_language"]),
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.verdict(**changes).failed_quality, failed)

    def test_one_query_in_the_document_language_is_enough(self):
        calls = [{"name": "search", "args": {"query": "срок отчётности"}},
                 {"name": "open_section", "args": {"fragment_id": 5}},
                 {"name": "search", "args": {"query": "reporting deadline"}}]
        self.assertEqual(self.verdict(tool_calls=calls).failed_quality, [])

    def test_answer_without_search_has_no_search_language_check(self):
        self.assertNotIn("search_language", self.verdict(tool_calls=[]).quality)

    def test_question_without_an_answer(self):
        question = Question(id="none", question="What is the tax rate?", language="en", answerable=False)
        good = self.verdict(question, answer="No answer was found in the uploaded documents.", sources=[])
        self.assertEqual((good.failed_must, good.failed_quality), ([], []))
        invented = self.verdict(question, answer="The tax rate is 13% [#5].")
        self.assertEqual(invented.failed_quality, ["no_sources", "says_not_found"])
        russian = Question(id="none-ru", question="Какая ставка?", language="ru", answerable=False)
        found = self.verdict(russian, answer="В загруженных документах ответ не найден.", sources=[])
        self.assertEqual((found.failed_must, found.failed_quality), ([], []))

    def test_score_and_report(self):
        rows = [(ASKED, GOOD, self.verdict()), (ASKED, GOOD, self.verdict(answer="Within a week [#5]."))]
        self.assertEqual(checks.score([v for _, _, v in rows]), 0.9)
        self.assertEqual(checks.score([]), 1.0)
        text = checks.report("gemma", rows, 1.5)
        self.assertIn("## gemma", text)
        self.assertIn("90%", text)
        self.assertIn("нет: fact1", text)
        self.assertIn("reporting deadline derivative contract", text)


class CodeAndDiagramTests(unittest.TestCase):
    """Проверки фичи 24: код — дословно и блоком, диаграмма — только когда её просили."""
    SCRIPT = Question(id="script", question="What script installs the service?", language="en",
                      document="Rules on the Reporting", code=("pip install -r requirements\\.txt",), diagram="none")
    DRAWN = Question(id="flow", question="Show it as a sequence diagram.", language="en",
                     document="Rules on the Reporting", diagram="drawn")
    DIAGRAM = "```mermaid\nsequenceDiagram\n    Counterparty->>Service: Report\n```"

    def quality(self, question: Question, answer: str) -> dict[str, bool]:
        return checks.evaluate(question, Outcome(**{**GOOD.__dict__, "answer": answer})).quality

    def test_code_counts_only_inside_a_block(self):
        block = "Run the script [#5]:\n\n```bash\n# deps\npip install -r requirements.txt\n```"
        self.assertTrue(self.quality(self.SCRIPT, block)["code1"])
        self.assertFalse(self.quality(self.SCRIPT, "Run pip install -r requirements.txt [#5].")["code1"])
        self.assertFalse(self.quality(self.SCRIPT, "Run `pip install -r requirements.txt` [#5].")["code1"])

    def test_diagram_nobody_asked_for_is_a_failure(self):
        self.assertTrue(self.quality(self.SCRIPT, "Run the script [#5].")["no_diagram"])
        self.assertFalse(self.quality(self.SCRIPT, f"Run the script [#5].\n\n{self.DIAGRAM}")["no_diagram"])

    def test_requested_diagram_is_drawn_of_an_allowed_kind_and_cited(self):
        good = self.quality(self.DRAWN, f"The report passes three participants [#5]:\n\n{self.DIAGRAM}")
        self.assertEqual((good["diagram"], good["diagram_kind"], good["diagram_cited"]), (True, True, True))
        self.assertNotIn("no_diagram", good)
        words = self.quality(self.DRAWN, "The counterparty sends the report to the service [#5].")
        self.assertEqual((words["diagram"], words["diagram_kind"], words["diagram_cited"]), (False, False, False))
        pie = self.quality(self.DRAWN, "Shares [#5]:\n\n```mermaid\npie\n    \"A\" : 1\n```")
        self.assertEqual((pie["diagram"], pie["diagram_kind"]), (True, False))
        bare = self.quality(self.DRAWN, self.DIAGRAM.replace("Report", "Report [#5]"))
        self.assertFalse(bare["diagram_cited"])                  # ссылка внутри диаграммы не считается

    def test_code_and_diagram_do_not_change_the_answer_language(self):
        answer = ("Сервис ставится скриптом [#5]:\n\n```bash\n# Install dependencies and start the service\n"
                  "python3 -m venv .venv\npip install -r requirements.txt\n```\n\nПорт задаёт `service.toml`.")
        self.assertEqual(checks.answer_language(answer), "ru")

    def test_citation_on_the_closing_fence_line_does_not_break_the_block(self):
        """Так ответила локальная модель: «``` [#1]». Интерфейс переносит ссылку на строку ниже."""
        answer = "Сервис ставится скриптом [#5]:\n\n```bash\npip install -r requirements.txt\n``` [#5]"
        self.assertEqual(checks.code_blocks(answer), [("bash", "pip install -r requirements.txt\n")])
        self.assertEqual(checks.answer_language(answer), "ru")
        self.assertTrue(self.quality(self.SCRIPT, answer)["code1"])

    def test_old_questions_get_no_new_checks(self):
        self.assertEqual(sorted(checks.evaluate(ASKED, GOOD).quality),
                         ["document", "fact1", "path", "search_language", "sources"])

    def test_unknown_diagram_mode_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "q.toml"
            path.write_text('corpus = "corpus-en"\n[[questions]]\nid = "a"\nquestion = "?"\nlanguage = "en"\n'
                            'diagram = "maybe"\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                checks.load(path)


class QuestionsTests(unittest.TestCase):
    def test_example_questions_are_valid(self):
        for path in sorted((config.ROOT / "examples" / "questions").glob("*.toml")):
            with self.subTest(file=path.name):
                corpus, questions = checks.load(path)
                self.assertTrue((config.ROOT / "examples" / corpus).is_dir())
                self.assertGreaterEqual(len(questions), 5)
                for question in questions:
                    self.assertIn(question.language, ("ru", "en"))
                    self.assertEqual(question.answerable, bool(question.document), question.id)

    def test_repeated_id_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "q.toml"
            one = '[[questions]]\nid = "a"\nquestion = "?"\nlanguage = "en"\n'
            path.write_text('corpus = "corpus-en"\n' + one + one, encoding="utf-8")
            with self.assertRaises(ValueError):
                checks.load(path)


class PlanTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def put(self, *names: str) -> None:
        for name in names:
            (self.folder / name).write_bytes(b"gguf")

    def plan(self, **env) -> settings.Plan:
        return settings.plan({"SHERPA_LIVE_MODELS": str(self.folder), **env})

    def test_files_in_the_folder(self):
        self.put("bge-m3-Q8_0.gguf", "gemma-12b-it-Q6_K.gguf", "qwen-14b-Q6_K.gguf", "mmproj-gemma.gguf", "notes.txt")
        plan = self.plan()
        self.assertEqual(plan.embed.name, "bge-m3-Q8_0")
        self.assertEqual([t.name for t in plan.chats], ["gemma-12b-it-Q6_K", "qwen-14b-Q6_K"])
        self.assertEqual((plan.context, plan.min_score, plan.key), (16384, 0.7, "none"))

    def test_models_in_nested_folders(self):
        (self.folder / "gemma-4-E4B-it-GGUF").mkdir()
        (self.folder / "embeddings").mkdir()
        self.put("gemma-4-E4B-it-GGUF/gemma-4-E4B-it-Q8_0.gguf", "gemma-4-E4B-it-GGUF/mmproj-gemma-4-E4B-it-BF16.gguf",
                 "embeddings/bge-m3-Q8_0.gguf")
        plan = self.plan()
        self.assertEqual((plan.embed.name, [t.name for t in plan.chats]), ("bge-m3-Q8_0", ["gemma-4-E4B-it-Q8_0"]))

    def test_nothing_to_run(self):
        with self.assertRaises(settings.NotConfigured) as caught:
            self.plan()
        self.assertIn("эмбеддингов", str(caught.exception))
        self.put("bge-m3.gguf")
        with self.assertRaises(settings.NotConfigured) as caught:
            self.plan()
        self.assertIn("для ответов", str(caught.exception))

    def test_running_servers_instead_of_files(self):
        plan = self.plan(SHERPA_LIVE_LLM_URL="http://localhost:1234/v1", SHERPA_LIVE_LLM_MODEL="qwen",
                         SHERPA_LIVE_EMBED_URL="http://localhost:11434/v1", SHERPA_LIVE_EMBED_MODEL="bge-m3",
                         SHERPA_LIVE_CONTEXT="32768", SHERPA_LIVE_MIN_SCORE="0.8")
        self.assertEqual((plan.embed.url, plan.embed.name, plan.embed.gguf), ("http://localhost:11434/v1", "bge-m3", None))
        self.assertEqual([(t.name, t.url) for t in plan.chats], [("qwen", "http://localhost:1234/v1")])
        self.assertEqual((plan.context, plan.min_score), (32768, 0.8))

    def test_server_without_a_model_name(self):
        self.put("bge-m3.gguf")
        with self.assertRaises(settings.NotConfigured):
            self.plan(SHERPA_LIVE_LLM_URL="http://localhost:1234/v1")

    def test_named_files(self):
        self.put("a.gguf", "b.gguf", "vectors.gguf")
        plan = self.plan(SHERPA_LIVE_CHAT_GGUF=f"{self.folder / 'b.gguf'}", SHERPA_LIVE_EMBED_GGUF=str(self.folder / "vectors.gguf"))
        self.assertEqual((plan.embed.name, [t.name for t in plan.chats]), ("vectors", ["b"]))
        with self.assertRaises(settings.NotConfigured):
            self.plan(SHERPA_LIVE_CHAT_GGUF=str(self.folder / "missing.gguf"), SHERPA_LIVE_EMBED_GGUF=str(self.folder / "a.gguf"))

    def test_only_the_small_set_runs_by_default(self):
        available = ["corpus-en", "corpus-esma"]
        self.assertEqual(settings.question_sets(available, {}), ["corpus-en"])
        self.assertEqual(settings.question_sets(available, {"SHERPA_LIVE_SETS": "corpus-esma"}), ["corpus-esma"])
        self.assertEqual(settings.question_sets(available, {"SHERPA_LIVE_SETS": "all"}), available)
        with self.assertRaises(settings.NotConfigured) as refused:
            settings.question_sets(available, {"SHERPA_LIVE_SETS": "corpus-fr"})
        self.assertIn("corpus-fr", str(refused.exception))

    def test_enabled_only_on_request(self):
        self.assertFalse(settings.enabled())


class CommandTests(unittest.TestCase):
    def test_chat_model(self):
        line = servers.command("llama-server", Path("/m/gemma.gguf"), "gemma", 8101, 16384, embedding=False)
        self.assertEqual(line, ["llama-server", "--model", "/m/gemma.gguf", "--alias", "gemma", "--host", "127.0.0.1",
                                "--port", "8101", "--jinja", "--ctx-size", "16384"])

    def test_embedding_model(self):
        line = servers.command("llama-server", Path("/m/bge-m3.gguf"), "bge-m3", 8102, 16384, embedding=True)
        self.assertIn("--embedding", line)
        self.assertNotIn("--jinja", line)
        self.assertEqual(line[line.index("--ctx-size") + 1], line[line.index("--ubatch-size") + 1])

    def test_running_server_is_not_started_or_stopped(self):
        server = servers.start(settings.Target("qwen", url="http://localhost:1234/v1/"), 16384)
        self.assertEqual((server.url, server.process), ("http://localhost:1234/v1", None))
        servers.stop(server)
