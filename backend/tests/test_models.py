"""Каталог моделей: разбор models.toml, привязка клиента к модели, проверка вызова инструментов."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sherpa import config, models
from sherpa.errors import ProjectError
from sherpa.rag import agent, probe
from tests.support import FakeLLM, call, reply

TWO = """
default = "qwen"

[[models]]
id = "gemma"
model = "gemma-12b-it"
title = "Gemma 12B"
description = "Local; good at English"
base_url = "http://localhost:8080/v1"

[models.local]
gguf = "~/models/gemma-12b-it-Q6_K.gguf"
context = 16384

[[models]]
id = "qwen"
model = "qwen-14b"
api_key_env = "CLOUD_KEY"

[models.params]
temperature = 0.2

[models.params.extra_body]
enable_thinking = false
"""


class ReadTests(unittest.TestCase):
    def read(self, text: str, env: dict | None = None) -> models.Catalog:
        with patch.object(config, "LLM_BASE_URL", "http://main/v1"), patch.object(config, "LLM_API_KEY", "main-key"):
            return models.read(text, {"CLOUD_KEY": "secret"} if env is None else env)

    def problem(self, text: str, env: dict | None = None) -> str:
        with self.assertRaises(ProjectError) as caught:
            self.read(text, env)
        return caught.exception.text.key

    def test_reads_models(self):
        catalog = self.read(TWO)
        self.assertEqual([m.id for m in catalog], ["gemma", "qwen"])
        self.assertEqual(catalog.default.id, "qwen")
        gemma, qwen = catalog.get("gemma"), catalog.get("qwen")
        self.assertEqual((gemma.name, gemma.title, gemma.description), ("gemma-12b-it", "Gemma 12B", "Local; good at English"))
        self.assertEqual(gemma.local, {"gguf": "~/models/gemma-12b-it-Q6_K.gguf", "context": 16384})
        self.assertEqual(qwen.params, {"temperature": 0.2, "extra_body": {"enable_thinking": False}})

    def test_title_defaults_to_model_name(self):
        self.assertEqual(self.read(TWO).get("qwen").title, "qwen-14b")

    def test_server_and_key(self):
        catalog = self.read(TWO)
        # Свой сервер без названного ключа — ключ не нужен; без адреса — сервер и ключ основной модели
        self.assertEqual((catalog.get("gemma").base_url, catalog.get("gemma").api_key), ("http://localhost:8080/v1", "none"))
        self.assertEqual((catalog.get("qwen").base_url, catalog.get("qwen").api_key), ("http://main/v1", "secret"))
        plain = self.read('[[models]]\nid = "a"\nmodel = "a"\n')
        self.assertEqual(plain.get("a").api_key, "main-key")

    def test_key_is_not_printed(self):
        self.assertNotIn("secret", repr(self.read(TWO).get("qwen")))

    def test_first_model_is_default(self):
        self.assertEqual(self.read('[[models]]\nid = "a"\nmodel = "x"\n[[models]]\nid = "b"\nmodel = "y"\n').default.id, "a")

    def test_problems(self):
        one = '[[models]]\nid = "a"\nmodel = "x"\n'
        for text, key in (
            ("[[models", "models.bad_file"),
            ("default = 'a'\n", "models.empty"),
            ("models = []\n", "models.empty"),
            ('[[models]]\nmodel = "x"\n', "models.no_field"),
            ('[[models]]\nid = "a"\n', "models.no_field"),
            ('[[models]]\nid = "a"\nmodel = 5\n', "models.bad_field"),
            (one + 'params = "hot"\n', "models.bad_field"),
            (one + 'temperature = 0\n', "models.unknown_field"),
            (one + one, "models.duplicate"),
            ('default = "b"\n' + one, "models.unknown_default"),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.problem(text), key)

    def test_missing_key_variable(self):
        self.assertEqual(self.problem(TWO, env={}), "models.no_key")

    def test_problem_names_the_model_and_the_field(self):
        with self.assertRaises(ProjectError) as caught:
            self.read('[[models]]\nid = "a"\nmodel = "x"\n[[models]]\nid = "b"\n')
        self.assertIn("2", str(caught.exception))
        self.assertIn("model", str(caught.exception))


class LoadTests(unittest.TestCase):
    def test_without_file_the_catalog_is_the_model_from_env(self):
        with patch.object(config, "LLM_MODEL", "Vendor/Model-1"), patch.object(config, "LLM_BASE_URL", "http://main/v1"):
            catalog = models.load(Path(tempfile.gettempdir()) / "sherpa-no-such-models.toml")
        self.assertEqual([(m.id, m.name, m.title, m.base_url) for m in catalog],
                         [("Vendor/Model-1", "Vendor/Model-1", "Vendor/Model-1", "http://main/v1")])
        self.assertEqual(catalog.default.id, "Vendor/Model-1")

    def test_reads_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "models.toml"
            path.write_text('[[models]]\nid = "a"\nmodel = "x"\n', encoding="utf-8")
            self.assertEqual([m.id for m in models.load(path)], ["a"])


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.made: list[str] = []
        self.llm = FakeLLM()

        def make(model):
            self.made.append(model.id)
            return self.llm

        self.catalog = models.Catalog([
            models.Model(id="a", name="srv-a", title="А", base_url="http://one/v1", api_key="k"),
            models.Model(id="b", name="srv-b", title="Б", base_url="http://one/v1", api_key="k",
                         params={"temperature": 0.3, "extra_body": {"enable_thinking": False}}),
            models.Model(id="c", name="srv-c", title="В", base_url="http://two/v1", api_key="k"),
        ], "a", make_client=make)

    def test_resolve(self):
        self.assertEqual(self.catalog.resolve("b").id, "b")
        self.assertEqual(self.catalog.resolve(None).id, "a")
        self.assertEqual(self.catalog.resolve("gone").id, "a")
        self.assertEqual((self.catalog.lost("gone"), self.catalog.lost(None), self.catalog.lost("b")), (True, False, False))

    def test_title(self):
        self.assertEqual((self.catalog.title("b"), self.catalog.title("gone"), self.catalog.title(None)), ("Б", "gone", None))

    def test_models_on_one_server_share_a_client(self):
        for model_id in ("a", "b", "c", "a"):
            self.catalog.bound(model_id)
        self.assertEqual(self.made, ["a", "c"])

    def test_bound_client_sends_the_model_name_and_its_parameters(self):
        sent = []
        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(
            create=lambda **kwargs: sent.append(kwargs) or reply("ok"))))
        bound = models.Bound(client, self.catalog.get("b"))
        bound.chat.completions.create(messages=[], temperature=0, model="ignored")
        self.assertEqual(sent, [{"messages": [], "temperature": 0.3, "extra_body": {"enable_thinking": False},
                                 "model": "srv-b"}])

    def test_bound_client_keeps_the_model_when_narrowed(self):
        options = []
        narrowed = FakeLLM(reply("ok"))
        client = types.SimpleNamespace(with_options=lambda **kwargs: options.append(kwargs) or narrowed)
        models.Bound(client, self.catalog.get("c")).with_options(timeout=5).chat.completions.create(messages=[])
        self.assertEqual((options, narrowed.models), ([{"timeout": 5}], ["srv-c"]))

    def test_agent_asks_the_bound_model(self):
        self.llm.replies.append(reply("Ответ."))
        with patch.object(agent.search, "fragments", return_value=[]):
            agent.run(None, self.catalog.bound("c"), None, 1, "вопрос")
        self.assertEqual(self.llm.models, ["srv-c"])


class ProbeTests(unittest.TestCase):
    def check(self, answer) -> probe.Check:
        self.llm = FakeLLM(answer)
        return probe.check(self.llm)

    def test_model_that_calls_the_tool_passes(self):
        found = self.check(reply(tool_calls=[call("echo", {"word": "sherpa"})]))
        self.assertTrue(found.ok)
        self.assertIsNone(found.problem)
        self.assertEqual(self.llm.requests[0][-1]["role"], "user")

    def test_text_instead_of_a_tool_call(self):
        found = self.check(reply("sherpa"))
        self.assertEqual((found.ok, found.problem.key), (False, "model.check.no_tool_call"))

    def test_another_tool(self):
        self.assertEqual(self.check(reply(tool_calls=[call("search", {"query": "x"})])).problem.key,
                         "model.check.no_tool_call")

    def test_broken_arguments(self):
        for arguments in ("{word:", "[]", {"word": ""}, {}):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.check(reply(tool_calls=[call("echo", arguments)])).problem.key,
                                 "model.check.bad_arguments")

    def test_unreachable_model(self):
        found = self.check(TimeoutError("timed out"))
        self.assertEqual((found.ok, found.problem.key), (False, "model.check.unreachable"))
        self.assertIn("timed out", str(found.problem))


class ThinkingTests(unittest.TestCase):
    def test_closed_block_is_removed(self):
        self.assertEqual(agent._strip_thinking("<think>ищу</think>Ответ [#1]."), "Ответ [#1].")
        self.assertEqual(agent._strip_thinking("<think>а</think>Ответ <think>б</think>здесь."), "Ответ здесь.")

    def test_closing_tag_without_opening(self):
        self.assertEqual(agent._strip_thinking("ищу пункт\n</think>\nОтвет [#1]."), "Ответ [#1].")

    def test_opening_tag_without_closing(self):
        self.assertEqual(agent._strip_thinking("Ответ [#1].<think>проверю ещё"), "Ответ [#1].")
        self.assertEqual(agent._strip_thinking("<think>не успела договорить"), "")

    def test_plain_answer(self):
        self.assertEqual(agent._strip_thinking(" Ответ. "), "Ответ.")
        self.assertEqual(agent._strip_thinking(None), "")
