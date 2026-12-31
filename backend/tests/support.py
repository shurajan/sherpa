"""Общее для тестов входа: учебный сервис входа внутри процесса и хранилище сессий в памяти."""
import itertools
import logging
from urllib.parse import parse_qsl, urlsplit

from fastapi.testclient import TestClient

import mock_oidc
from sherpa import main
from sherpa.api.auth import Auth
from sherpa.auth import oidc
from sherpa.auth.store import digest

IDP_URL = "http://idp.test"

# Причины неудачных входов пишутся в журнал сервера; в выводе тестов они только мешают
logging.getLogger("sherpa.auth").setLevel(logging.CRITICAL)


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
