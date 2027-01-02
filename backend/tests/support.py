"""Общее для тестов: учебный сервис входа внутри процесса, хранилище сессий в памяти,
подставные модели и основа тестов, которым нужна база."""
import hashlib
import itertools
import json
import logging
import os
import types
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from fastapi.testclient import TestClient

import mock_oidc
from sherpa import config, main, models
from sherpa.api.auth import Auth
from sherpa.auth import oidc
from sherpa.auth.store import Store, digest
from sherpa.storage import connection, documents, query_log

IDP_URL = "http://idp.test"

# Причины неудачных входов пишутся в журнал сервера; в выводе тестов они только мешают
logging.getLogger("sherpa.auth").setLevel(logging.CRITICAL)
# То же — сбои подставных моделей в тестах каталога
logging.getLogger("sherpa.catalog").setLevel(logging.CRITICAL)
# И отказ сервиса эмбеддингов при сохранении записи «вопрос — ответ»
logging.getLogger("sherpa.answers").setLevel(logging.CRITICAL)


class MemoryStore:
    """То же, что auth.store.Store, но в памяти: тестам входа база не нужна."""

    def __init__(self):
        self.logins: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.users: dict[tuple, dict] = {}
        self._ids = itertools.count(1)

    def save_login(self, state, nonce, verifier):
        self.logins[state] = {"nonce": nonce, "verifier": verifier}

    def take_login(self, state):
        return self.logins.pop(state, None)

    def sign_in(self, who):
        key = (who["issuer"], who["subject"])
        user = self.users.setdefault(key, {"id": next(self._ids)})
        user.update(name=who["name"], email=who["email"])
        token = f"session-{len(self.sessions) + 1}-{who['subject']}"
        self.sessions[digest(token)] = user
        return dict(user), token, 3600.0

    def user_by_token(self, token):
        user = self.sessions.get(digest(token))
        return dict(user) if user else None

    def sign_out(self, token):
        self.sessions.pop(digest(token), None)


class Idp:
    """Учебный сервис входа, к которому Sherpa и «браузер» обращаются без сети."""

    def __init__(self):
        self.app = mock_oidc.create_app(IDP_URL)
        self.provider: mock_oidc.Provider = self.app.state.provider
        self.http = TestClient(self.app, base_url=IDP_URL)

    def fetch(self, url: str, form: dict | None = None, auth: tuple[str, str] | None = None) -> dict:
        """Запрос Sherpa к сервису входа — замена auth.oidc.http_fetch."""
        assert url.startswith(IDP_URL), url
        path = url[len(IDP_URL):]
        response = self.http.post(path, data=form, auth=auth) if form is not None else self.http.get(path)
        if response.status_code >= 400:
            raise oidc.LoginError(f"сервис входа ответил {response.status_code}: {response.text}")
        return response.json()

    def client(self) -> oidc.Client:
        return oidc.Client(IDP_URL, mock_oidc.CLIENT_ID, mock_oidc.CLIENT_SECRET, fetch=self.fetch)

    def choose(self, authorize_url: str, user: str) -> str:
        """Пользователь нажимает свою кнопку на странице входа. Возвращает адрес, куда его вернул сервис."""
        page = self.http.get(authorize_url[len(IDP_URL):])
        assert page.status_code == 200, page.text
        form = dict(parse_qsl(urlsplit(authorize_url).query))
        answer = self.http.post("/authorize", data={**form, "user": user}, follow_redirects=False)
        assert answer.status_code == 303, answer.text
        return answer.headers["location"]


def install(test, store=None, mock: bool = True) -> Idp:
    """Подключает к приложению учебный сервис входа и хранилище; после теста возвращает прежнее состояние."""
    idp = Idp()
    before = getattr(main.app.state, "auth", None)
    main.app.state.auth = Auth(idp.client(), store or MemoryStore(), mock=mock)

    def restore():
        if before is None:
            del main.app.state.auth
        else:
            main.app.state.auth = before

    test.addCleanup(restore)
    return idp


def browser() -> TestClient:
    """Браузер одного пользователя: помнит cookie, по перенаправлениям сам не ходит."""
    return TestClient(main.app, follow_redirects=False)


def sign_in(idp: Idp, client: TestClient, user: str = "user1"):
    """Проходит вход целиком. Возвращает ответ Sherpa на возврат с сервиса входа."""
    start = client.get("/api/auth/login")
    assert start.status_code == 302, start.text
    back = idp.choose(start.headers["location"], user)
    return client.get(back[len("http://testserver"):])


# --- Подставные модели ---

def reply(content=None, tool_calls=None):
    """Ответ модели в том виде, в каком его отдаёт OpenAI-совместимый API."""
    message = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])


def call(name: str, arguments: dict | str, call_id: str = "c1"):
    """Вызов инструмента моделью. arguments — словарь или готовая строка (для неправильного JSON)."""
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    return types.SimpleNamespace(id=call_id, function=types.SimpleNamespace(name=name, arguments=raw))


class FakeLLM:
    """Отдаёт заготовленные ответы по очереди и запоминает, что ей прислали. Ответ-исключение бросается."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[list[dict]] = []
        self.models: list[str | None] = []     # имя модели в каждом запросе
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(list(kwargs["messages"]))
        self.models.append(kwargs.get("model"))
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeEmbedder:
    """Эмбеддинги по темам: у каждой темы своя ось, текст получает вектор тем, слова которых в нём есть.

    Тексты одной темы близки по смыслу, даже если общих слов у них нет, — как у настоящей модели.
    Остальные оси у каждого текста свои и случайные по виду: два текста без общей темы друг от друга далеки.
    broken=True — сервис эмбеддингов недоступен.
    """
    TOPIC_WEIGHT = 3.0

    def __init__(self, topics: dict[str, list[str]]):
        self.topics = topics
        self.broken = False
        self.embeddings = types.SimpleNamespace(create=self._create)

    def vector(self, text: str) -> list[float]:
        lowered = text.lower()
        axes = [self.TOPIC_WEIGHT if any(word in lowered for word in words) else 0.0
                for words in self.topics.values()]
        seed = hashlib.sha512(lowered.encode()).digest()
        return axes + [(byte / 127.5 - 1) / 8 for byte in seed]

    def _create(self, model, input):
        if self.broken:
            raise RuntimeError("embedding service is down")
        return types.SimpleNamespace(data=[types.SimpleNamespace(embedding=self.vector(text)) for text in input])


# --- Тесты с базой ---

DATABASE_URL = os.environ.get("SHERPA_TEST_DATABASE_URL")
THIRD = {"sub": "user3", "name": "Анна Третья", "preferred_username": "user3", "email": "user3@sherpa.test"}


@unittest.skipUnless(DATABASE_URL, "нужна тестовая база: задайте SHERPA_TEST_DATABASE_URL")
class DbCase(unittest.TestCase):
    """Основа тестов с настоящими запросами к базе. Тест выполняется, когда задан адрес тестовой базы,
    и сам пересоздаёт в ней таблицы:

        SHERPA_TEST_DATABASE_URL=postgresql://sherpa:sherpa@localhost:5433/sherpa_test \\
            ../.venv/bin/python -m unittest discover -s tests -t .      (из каталога backend)

    Вошли трое: one, two и three (user1, user2, user3). Третьему на время теста дано имя из двух слов —
    на нём проверяется поиск людей.
    """
    TOPICS: dict[str, list[str]] = {}

    @classmethod
    def setUpClass(cls):
        patcher = patch.object(config, "DATABASE_URL", DATABASE_URL)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        conn = connection.connect()
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        connection.init_schema(conn)
        conn.close()

    def setUp(self):
        # Каждый тест начинает с пустой базы: пользователи и пространства, а каскадом — всё, что им принадлежит
        self.run_sql("TRUNCATE users, spaces, query_log RESTART IDENTITY CASCADE")
        self.embedder = FakeEmbedder(self.TOPICS)
        self.llm = FakeLLM()
        before = (getattr(main.app.state, "models", None), getattr(main.app.state, "embedder", None))
        # Каталог из двух моделей на одном подставном сервере: какой ушёл вопрос, видно в self.llm.models
        catalog = models.Catalog([models.Model(id="main", name="fake-main", title="Основная"),
                                  models.Model(id="second", name="fake-second", title="Вторая", description="быстрая")],
                                 "main", make_client=lambda model: self.llm)
        main.app.state.models, main.app.state.embedder = catalog, self.embedder
        self.addCleanup(lambda: setattr(main.app.state, "models", before[0]))
        self.addCleanup(lambda: setattr(main.app.state, "embedder", before[1]))
        users = patch.dict(mock_oidc.USERS, {"user3": THIRD})
        users.start()
        self.addCleanup(users.stop)
        self.idp = install(self, Store(session_hours=1))
        self.one, self.two, self.three = browser(), browser(), browser()
        for client, name in ((self.one, "user1"), (self.two, "user2"), (self.three, "user3")):
            sign_in(self.idp, client, name)
        self.id1, self.id2, self.id3 = (c.get("/api/me").json()["id"] for c in (self.one, self.two, self.three))

    def run_sql(self, sql: str, params=None) -> list[dict]:
        conn = connection.connect()
        try:
            cursor = conn.execute(sql, params)
            rows = cursor.fetchall() if cursor.description else []
            conn.commit()
            return rows
        finally:
            conn.close()

    def new_space(self, client, name: str) -> int:
        answer = client.post("/api/spaces", json={"name": name})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["id"]

    def add_document(self, space_id: int, name: str, *texts: str, user_id: int | None = None) -> tuple[str, list[int]]:
        """Документ с фрагментами texts, минуя разбор файла. Возвращает номер документа и номера фрагментов."""
        conn = connection.connect()
        conn.autocommit = True
        meta = {"title": name, "doc_type": "unknown", "issuer": None, "number": None, "edition_date": None,
                "source_file": name}
        chunks = [types.SimpleNamespace(section="Раздел 1", path=f"Раздел 1 > п. {i}", text=text)
                  for i, text in enumerate(texts, 1)]
        documents.save(conn, space_id, meta, chunks, [self.embedder.vector(text) for text in texts], user_id)
        rows = conn.execute(
            "SELECT d.id AS doc, c.id AS chunk FROM documents d JOIN chunks c ON c.doc_id = d.id "
            "WHERE d.space_id = %s AND d.source_file = %s ORDER BY c.seq", (space_id, name)).fetchall()
        conn.close()
        return rows[0]["doc"], [row["chunk"] for row in rows]

    def describe(self, client, space_id: int, description: str, examples: list[str] | None = None):
        answer = client.put(f"/api/spaces/{space_id}/about",
                            json={"description": description, "examples": examples or []})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def open_space(self, client, space_id: int, audience: str = "all"):
        answer = client.put(f"/api/spaces/{space_id}/audience", json={"audience": audience})
        self.assertEqual(answer.status_code, 200, answer.text)

    def shared_space(self, client, name: str, description: str, audience: str = "all") -> int:
        """Пространство с одним документом и описанием, открытое другим."""
        space_id = self.new_space(client, name)
        self.add_document(space_id, "policy.md", "Отчёт направляется в срок до 30 дней.")
        self.describe(client, space_id, description)
        self.open_space(client, space_id, audience)
        return space_id

    def add_person(self, client, space_id: int, role: str, user_id: int | None = None, email: str | None = None):
        answer = client.post(f"/api/spaces/{space_id}/people",
                             json={"role": role, "user_id": user_id, "email": email})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def log_question(self, space_id: int, user_id: int, question: str = "вопрос", sources: list | None = None,
                     days_ago: float = 0) -> int:
        """Запись журнала, как после вопроса в пространстве."""
        conn = connection.connect()
        try:
            log_id = query_log.add(conn, user_id, "model", "пространство", question, [], [], "ответ",
                                   sources=sources, space_id=space_id)
            at = datetime.now(timezone.utc) - timedelta(days=days_ago)
            conn.execute("UPDATE query_log SET created_at = %s WHERE id = %s", (at, log_id))
            conn.commit()
            return log_id
        finally:
            conn.close()

    def owner_question(self, space_id: int, user_id: int, question: str = "вопрос владельцу",
                       context: str | None = None, days_ago: float = 0) -> int:
        """Вопрос владельцам пространства, как после «Отправить владельцу»: прямо в базу, без проверки доступа."""
        at = datetime.now(timezone.utc) - timedelta(days=days_ago)
        return self.run_sql("INSERT INTO owner_questions (space_id, user_id, question, context, created_at) "
                            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                            (space_id, user_id, question, context, at))[0]["id"]

    def catalog(self, client, query: str = "") -> list[dict]:
        answer = client.get("/api/catalog", params={"q": query})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["spaces"]

    def events(self, answer) -> list[dict]:
        """События потока SSE."""
        self.assertEqual(answer.status_code, 200, answer.text)
        return [json.loads(line[6:]) for line in answer.text.split("\n") if line.startswith("data: ")]
