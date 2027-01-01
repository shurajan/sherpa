"""Сообщения сервера на языках интерфейса: каталог, выбор языка, перевод ошибок и событий."""
import ast
import json
import re
import string
import unittest
from pathlib import Path

from fastapi import FastAPI
from starlette.requests import Request

from sherpa import texts
from sherpa.api import errors as api_errors
from sherpa.api.errors import ApiError
from sherpa.api.sse import _sse
from sherpa.errors import ProjectError
from sherpa.ingest import context
from sherpa.rag.agent import ToolProblem, parse_args
from sherpa.texts import Joined, Text

PACKAGE = Path(texts.__file__).parent.parent
CYRILLIC = re.compile("[А-Яа-яЁё]")

# Русский текст в коде вне каталога сообщений. Его читает не пользователь интерфейса:
ALLOWED = {
    "rag/agent.py": "промпт, описания и ответы инструментов — их читает модель",
    "rag/search.py": "подписи типов документов в результатах поиска — их читает модель",
    "rag/advisor.py": "промпты совета каталога и черновика описания, ответы инструментов — их читает модель",
    "ingest/chunker.py": "слова, по которым распознаётся структура русских документов, и пути фрагментов",
    "ingest/convert.py": "названия стилей заголовков в русских файлах DOCX",
    "ingest/context.py": "русские названия колонок словаря и файла записей «вопрос — ответ»",
    "storage/context.py": "конфигурация russian полнотекстового поиска в SQL",
    "storage/connection.py": "сообщение тому, кто запускает сервер",
    "main.py": "вывод в консоль и страница для того, кто запускает сервер",
    "api/auth.py": "причины неудачного входа — в журнал сервера; пользователю они не показываются",
    "auth/oidc.py": "то же: причины неудачного входа для журнала сервера",
}


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def request(accept_language: str | None) -> Request:
    headers = [(b"accept-language", accept_language.encode())] if accept_language else []
    return Request({"type": "http", "headers": headers})


class CatalogTests(unittest.TestCase):
    def test_languages(self):
        self.assertEqual(set(texts.LANGUAGES), {"ru", "en"})
        self.assertIn(texts.DEFAULT, texts.LANGUAGES)

    def test_same_keys_and_placeholders(self):
        base = texts.CATALOGS[texts.DEFAULT]
        for language, catalog in texts.CATALOGS.items():
            self.assertEqual(set(catalog), set(base), language)
            for key, template in catalog.items():
                self.assertEqual(placeholders(template), placeholders(base[key]), f"{language}: {key}")

    def test_only_default_language_is_russian(self):
        for key, template in texts.CATALOGS["en"].items():
            self.assertIsNone(CYRILLIC.search(template), key)

    def test_every_key_is_used(self):
        code = "\n".join(path.read_text(encoding="utf-8") for path in PACKAGE.rglob("*.py"))
        for key in texts.CATALOGS[texts.DEFAULT]:
            self.assertIn(f'"{key}"', code, f"ключ {key} не используется")

    def test_no_russian_text_outside_catalog(self):
        found = []
        for path in sorted(PACKAGE.rglob("*.py")):
            name = path.relative_to(PACKAGE).as_posix()
            if name in ALLOWED:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = {
                id(node.body[0].value)
                for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                and node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            }
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    if CYRILLIC.search(node.value):
                        found.append(f"{name}:{node.lineno}: {node.value[:50]}")
        self.assertEqual(found, [], "текст для пользователя должен лежать в sherpa/texts")

    def test_allowed_files_exist(self):
        for name in ALLOWED:
            self.assertTrue((PACKAGE / name).is_file(), name)


class TextTests(unittest.TestCase):
    def test_render(self):
        text = Text("upload.too_big", limit=200)
        self.assertEqual(str(text), "Файлы больше 200 МБ за одну загрузку (MAX_UPLOAD_MB)")
        self.assertEqual(text.render("en"), "The files exceed 200 MB per upload (MAX_UPLOAD_MB)")

    def test_unknown_language_falls_back_to_default(self):
        self.assertEqual(Text("chat.empty_question").render("de"), "Пустой вопрос")

    def test_unknown_key(self):
        with self.assertRaises(KeyError):
            Text("no.such.key")

    def test_nested_text_is_translated(self):
        text = Text("upload.unreadable", reason=Text("convert.unsupported", name="a.xls"))
        self.assertEqual(text.render("ru"), "не удалось прочитать: Неподдерживаемый формат: a.xls")
        self.assertEqual(text.render("en"), "could not read: Unsupported format: a.xls")

    def test_joined(self):
        joined = Joined([Text("glossary.row.no_term", line=3), Text("glossary.row.no_term", line=5)])
        self.assertEqual(joined.render("en"), "row 3: the term is missing; row 5: the term is missing")

    def test_braces_in_values_are_kept(self):
        self.assertEqual(Text("convert.unsupported", name="{x}.bin").render("en"), "Unsupported format: {x}.bin")


class PickTests(unittest.TestCase):
    def test_pick(self):
        self.assertEqual(texts.pick("en"), "en")
        self.assertEqual(texts.pick("en-US,en;q=0.9,ru;q=0.8"), "en")
        self.assertEqual(texts.pick("ru-RU,ru;q=0.9,en;q=0.8"), "ru")
        self.assertEqual(texts.pick("de-DE,de;q=0.9,en;q=0.5"), "en")
        self.assertEqual(texts.pick("en;q=0.3,ru;q=0.7"), "ru")

    def test_default(self):
        for header in (None, "", "de", "*", ";q=", "en;q=abc"):
            self.assertEqual(texts.pick(header), texts.DEFAULT, header)


class ErrorTests(unittest.TestCase):
    def test_project_error_keeps_russian_string(self):
        error = ProjectError("project.no_name")
        self.assertEqual(str(error), "Укажите название проекта")
        self.assertEqual(error.text.render("en"), "Enter a project name")

    def test_glossary_problems_are_translated(self):
        with self.assertRaises(ProjectError) as ctx:
            context.read_glossary("term,definition\n,пусто\nA,\n".encode())
        english = ctx.exception.text.render("en")
        self.assertIn("The glossary was not loaded", english)
        self.assertIn("row 2: the term is missing", english)
        self.assertIn("row 3: the term “A” has neither a definition nor synonyms", english)
        self.assertIsNone(CYRILLIC.search(english))

    def test_tool_problem_is_russian_for_the_model(self):
        with self.assertRaises(ToolProblem) as ctx:
            parse_args("[1]")
        self.assertEqual(str(ctx.exception), "аргументы должны быть JSON-объектом")
        self.assertEqual(ctx.exception.text.render("en"), "the arguments must be a JSON object")

    def test_handlers_answer_in_request_language(self):
        app = FastAPI()
        api_errors.install(app)
        cases = [
            (ApiError(404, "fragment.not_found"), 404, "The fragment was not found", "Фрагмент не найден"),
            (ProjectError("glossary.no_terms"), 400, "The glossary has no terms", "В словаре нет ни одного термина"),
        ]
        for error, status, english, russian in cases:
            handler = app.exception_handlers[type(error)]
            for header, expected in (("en-US,en;q=0.9", english), ("ru", russian), (None, russian)):
                response = handler(request(header), error)
                self.assertEqual(response.status_code, status)
                self.assertEqual(json.loads(response.body), {"detail": expected})

    def test_api_error_detail_is_default_language(self):
        self.assertEqual(ApiError(409, "upload.busy").detail, "Уже идёт загрузка документов. Дождитесь её окончания.")


class EventTests(unittest.TestCase):
    def event(self, kind: str, data: dict, language: str) -> dict:
        line = _sse(kind, data, language)
        self.assertTrue(line.startswith("data: ") and line.endswith("\n\n"))
        return json.loads(line[len("data: "):])

    def test_text_in_event_is_translated(self):
        data = {"file": "a.pdf", "message": Text("upload.no_text")}
        self.assertEqual(self.event("file_error", data, "en")["message"], "the file has no text (a scan without a text layer?)")
        self.assertEqual(self.event("file_error", data, "ru")["message"], "в файле нет текста (скан без текстового слоя?)")

    def test_plain_values_are_kept(self):
        self.assertEqual(self.event("done", {"answer": "Ответ", "ids": [1, 2]}, "en"), {"type": "done", "answer": "Ответ", "ids": [1, 2]})


if __name__ == "__main__":
    unittest.main()
