"""Маршруты входа: уход на сервис входа, возврат с кодом, выход. Единственные адреса API без сессии.

Браузер после входа получает только cookie сессии, недоступную скриптам страницы.
"""
import logging
import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .. import config
from ..auth import oidc
from ..auth.oidc import LoginError
from ..auth.store import Store
from .errors import ApiError

log = logging.getLogger("sherpa.auth")

SESSION_COOKIE = "sherpa_session"
# state начатого входа: связывает возврат с сервиса входа с браузером, который вход начал
LOGIN_COOKIE = "sherpa_login"
LOGIN_COOKIE_SECONDS = 600
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

router = APIRouter(prefix="/auth")


class Auth:
    """Всё, что нужно для входа: клиент сервиса входа и хранилище сессий. Лежит в app.state.auth."""

    def __init__(self, client: oidc.Client, store: Store, mock: bool = False):
        self.client = client
        self.store = store
        self.mock = mock


def public_url(request: Request) -> str:
    """Адрес, по которому Sherpa открыта в браузере. Не задан настройкой — берётся из запроса."""
    return config.PUBLIC_URL or f"{request.url.scheme}://{request.headers.get('host', request.url.netloc)}"


def _cookie(request: Request) -> dict:
    # Secure — только по HTTPS: на локальном адресе без него cookie не вернулась бы
    return {"httponly": True, "samesite": "lax", "secure": public_url(request).startswith("https://"), "path": "/"}


def check_origin(request: Request) -> None:
    """Защита от подделки запросов: меняющий запрос со страницы другого сайта отклоняется.

    Браузер называет сайт страницы в заголовке Origin. У запросов не из браузера его нет —
    но у них нет и чужой cookie.
    """
    origin = request.headers.get("origin")
    if request.method in SAFE_METHODS or origin is None:
        return
    if urlsplit(origin).netloc != urlsplit(public_url(request)).netloc:
        raise ApiError(403, "auth.cross_site")


def current_user(request: Request) -> dict:
    """Пользователь запроса по cookie сессии. Без действующей сессии запрос не выполняется."""
    check_origin(request)
    token = request.cookies.get(SESSION_COOKIE)
    user = request.app.state.auth.store.user_by_token(token) if token else None
    if user is None:
        raise ApiError(401, "auth.required")
    return user


def _failed(request: Request, reason: str) -> RedirectResponse:
    """Вход не удался: причина — в журнал сервера, пользователь возвращается на экран входа."""
    log.warning("Вход не удался: %s", reason)
    response = RedirectResponse(f"{public_url(request)}/?login=failed", status_code=302)
    response.delete_cookie(LOGIN_COOKIE, path="/")
    return response


@router.get("/info")
def info(request: Request):
    """Что экрану входа нужно знать до входа: не учебный ли сервис входа подключён."""
    return {"mock": request.app.state.auth.mock}


@router.get("/login")
def login(request: Request):
    auth: Auth = request.app.state.auth
    state, nonce, verifier = oidc.new_secret(), oidc.new_secret(), oidc.new_secret()
    try:
        target = auth.client.authorization_url(f"{public_url(request)}/api/auth/callback", state, nonce, verifier)
    except LoginError as e:
        return _failed(request, str(e))
    auth.store.save_login(state, nonce, verifier)
    response = RedirectResponse(target, status_code=302)
    response.set_cookie(LOGIN_COOKIE, state, max_age=LOGIN_COOKIE_SECONDS, **_cookie(request))
    return response


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    auth: Auth = request.app.state.auth
    if error:
        return _failed(request, f"сервис входа ответил ошибкой {error!r}")
    expected = request.cookies.get(LOGIN_COOKIE, "")
    # state из адреса должен совпасть с cookie: иначе вход начинал другой браузер
    if not code or not state or not secrets.compare_digest(state, expected):
        return _failed(request, "параметр state не совпал с начатым входом")
    started = auth.store.take_login(state)
    if started is None:
        return _failed(request, "начатый вход не найден или просрочен")
    try:
        token = auth.client.exchange(code, f"{public_url(request)}/api/auth/callback", started["verifier"])
        who = oidc.identity(auth.client.verify(token, started["nonce"]))
    except LoginError as e:
        return _failed(request, str(e))
    _, session, seconds = auth.store.sign_in(who)
    response = RedirectResponse(f"{public_url(request)}/", status_code=302)
    response.delete_cookie(LOGIN_COOKIE, path="/")
    response.set_cookie(SESSION_COOKIE, session, max_age=int(seconds), **_cookie(request))
    return response


@router.post("/logout")
def logout(request: Request):
    """Завершает сессию Sherpa. Вход у самого сервиса входа остаётся: это его сессия."""
    check_origin(request)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        request.app.state.auth.store.sign_out(token)
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
