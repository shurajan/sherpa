"""Учебный сервис входа по OpenID Connect: пять пользователей, вход одной кнопкой, без пароля.

Нужен только для разработки и тестов: Sherpa входит через него тем же кодом, каким в рабочей
установке входит через сервис организации. Отвечает на адреса, которые нужны протоколу:
описание сервиса, страница входа, выдача токенов, открытые ключи подписи, сведения о пользователе.

Это не настоящий сервис входа. Пароля нет, выданные коды и токены живут в памяти процесса,
адрес возврата принимается только локальный. В рабочей установке ему не место.

Запуск:  python -m mock_oidc   →  http://127.0.0.1:8001
"""
import base64
import hashlib
import html
import json
import secrets
import time
from urllib.parse import urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

# Клиент, под которым Sherpa обращается к учебному сервису. Секрет не секретен: сервис учебный.
CLIENT_ID = "sherpa"
CLIENT_SECRET = "sherpa-mock-secret"

# Пятерых хватает, чтобы руками проверить общее пространство: два владельца, названный человек, посторонний
USERS = {
    name: {"sub": name, "name": name, "preferred_username": name, "email": f"{name}@sherpa.test"}
    for name in ("user1", "user2", "user3", "user4", "user5")
}

CODE_SECONDS = 60       # код авторизации одноразовый и короткий
TOKEN_SECONDS = 300
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"}   # testserver — адрес тестового клиента

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Учебный сервис входа</title>
<style>
  body {{ font: 15px/1.5 system-ui, sans-serif; background: #f4f5f7; color: #1c1e21; margin: 0;
         display: grid; place-items: center; min-height: 100vh; }}
  main {{ background: #fff; border: 1px solid #d9dce1; border-radius: 10px; padding: 28px; width: min(360px, 90vw); }}
  h1 {{ font-size: 18px; margin: 0 0 4px; }}
  p {{ margin: 0 0 18px; color: #5a6068; }}
  button {{ display: block; width: 100%; margin-top: 10px; padding: 10px; font: inherit; font-weight: 600;
           border: 1px solid #c3c8d0; border-radius: 8px; background: #fff; cursor: pointer; }}
  button:hover, button:focus-visible {{ background: #eef2ff; border-color: #4f6bed; }}
  .error {{ color: #b3261e; }}
</style></head>
<body><main>{body}</main></body></html>"""


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Provider:
    """Состояние сервиса: ключ подписи, выданные коды и токены. issuer — адрес, под которым сервис виден Sherpa."""

    def __init__(self, issuer: str):
        self.issuer = issuer.rstrip("/")
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = secrets.token_hex(8)
        self.codes: dict[str, dict] = {}
        self.tokens: dict[str, dict] = {}

    def jwks(self) -> dict:
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [{**jwk, "kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def sign(self, claims: dict, key=None, kid: str | None = None) -> str:
        """Подписанный токен. key и kid подменяются в тестах, чтобы получить токен с чужой подписью."""
        return jwt.encode(claims, key or self.key, algorithm="RS256", headers={"kid": kid or self.kid})

    def id_token(self, user: dict, client_id: str, nonce: str | None, **override) -> str:
        now = int(time.time())
        claims = {"iss": self.issuer, "aud": client_id, "iat": now, "exp": now + TOKEN_SECONDS,
                  "email_verified": True, **user}
        if nonce:
            claims["nonce"] = nonce
        return self.sign({**claims, **override})

    def metadata(self) -> dict:
        return {
            "issuer": self.issuer,
            "authorization_endpoint": f"{self.issuer}/authorize",
            "token_endpoint": f"{self.issuer}/token",
            "jwks_uri": f"{self.issuer}/jwks",
            "userinfo_endpoint": f"{self.issuer}/userinfo",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
            "scopes_supported": ["openid", "profile", "email"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
            "code_challenge_methods_supported": ["S256"],
        }


def _problem(request: dict) -> str | None:
    """Что не так с запросом на вход. При любой ошибке сервис показывает её сам и никуда не перенаправляет."""
    if request.get("client_id") != CLIENT_ID:
        return "неизвестный клиент (client_id)"
    if request.get("response_type") != "code":
        return "поддерживается только response_type=code"
    target = urlsplit(request.get("redirect_uri") or "")
    if target.scheme != "http" or target.netloc.rsplit(":", 1)[0] not in LOCAL_HOSTS:
        return "адрес возврата (redirect_uri) должен быть локальным"
    if not request.get("code_challenge") or request.get("code_challenge_method") != "S256":
        return "нужен PKCE: code_challenge с методом S256"
    return None


def _client_credentials(request: Request, client_id: str | None, client_secret: str | None) -> tuple:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("basic "):
        try:
            name, _, secret = base64.b64decode(header[6:]).decode().partition(":")
            return name, secret
        except ValueError:
            return None, None
    return client_id, client_secret


def create_app(issuer: str = "http://127.0.0.1:8001") -> FastAPI:
    provider = Provider(issuer)
    app = FastAPI(title="Sherpa: учебный сервис входа", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.provider = provider

    @app.get("/.well-known/openid-configuration")
    def configuration():
        return provider.metadata()

    @app.get("/jwks")
    def jwks():
        return provider.jwks()

    @app.get("/authorize", response_class=HTMLResponse)
    def choose_user(request: Request):
        query = dict(request.query_params)
        problem = _problem(query)
        if problem:
            return HTMLResponse(PAGE.format(body=f"<h1>Вход не начат</h1><p class='error'>{html.escape(problem)}</p>"),
                                status_code=400)
        hidden = "".join(
            f'<input type="hidden" name="{html.escape(name)}" value="{html.escape(query.get(name, ""))}">'
            for name in ("client_id", "response_type", "redirect_uri", "state", "nonce",
                         "code_challenge", "code_challenge_method")
        )
        buttons = "".join(f'<button name="user" value="{name}">Войти как {name}</button>' for name in USERS)
        body = ("<h1>Учебный сервис входа</h1><p>Только для разработки и тестов: пароля нет. "
                f"Выберите пользователя.</p><form method='post' action='authorize'>{hidden}{buttons}</form>")
        return PAGE.format(body=body)

    @app.post("/authorize")
    def sign_in(user: str = Form(), client_id: str = Form(""), response_type: str = Form(""),
                redirect_uri: str = Form(""), state: str = Form(""), nonce: str = Form(""),
                code_challenge: str = Form(""), code_challenge_method: str = Form("")):
        query = {"client_id": client_id, "response_type": response_type, "redirect_uri": redirect_uri,
                 "code_challenge": code_challenge, "code_challenge_method": code_challenge_method}
        problem = _problem(query) or (None if user in USERS else "неизвестный пользователь")
        if problem:
            return HTMLResponse(PAGE.format(body=f"<h1>Вход не начат</h1><p class='error'>{html.escape(problem)}</p>"),
                                status_code=400)
        code = secrets.token_urlsafe(24)
        provider.codes[code] = {"user": user, "client_id": client_id, "redirect_uri": redirect_uri,
                                "nonce": nonce, "challenge": code_challenge, "expires": time.time() + CODE_SECONDS}
        joiner = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(redirect_uri + joiner + urlencode({"code": code, "state": state}), status_code=303)

    @app.post("/token")
    def token(request: Request, grant_type: str = Form(""), code: str = Form(""), redirect_uri: str = Form(""),
              code_verifier: str = Form(""), client_id: str | None = Form(None),
              client_secret: str | None = Form(None)):
        def refuse(error: str, status: int = 400):
            return JSONResponse({"error": error}, status_code=status)

        if _client_credentials(request, client_id, client_secret) != (CLIENT_ID, CLIENT_SECRET):
            return refuse("invalid_client", 401)
        if grant_type != "authorization_code":
            return refuse("unsupported_grant_type")
        issued = provider.codes.pop(code, None)   # код одноразовый: вторая попытка с ним не пройдёт
        if issued is None or issued["expires"] < time.time() or issued["redirect_uri"] != redirect_uri:
            return refuse("invalid_grant")
        if b64url(hashlib.sha256(code_verifier.encode()).digest()) != issued["challenge"]:
            return refuse("invalid_grant")
        user = USERS[issued["user"]]
        access = secrets.token_urlsafe(24)
        provider.tokens[access] = {"user": issued["user"], "expires": time.time() + TOKEN_SECONDS}
        return {"access_token": access, "token_type": "Bearer", "expires_in": TOKEN_SECONDS,
                "id_token": provider.id_token(user, issued["client_id"], issued["nonce"])}

    @app.get("/userinfo")
    def userinfo(request: Request):
        header = request.headers.get("authorization", "")
        issued = provider.tokens.get(header[7:]) if header.lower().startswith("bearer ") else None
        if issued is None or issued["expires"] < time.time():
            return JSONResponse({"error": "invalid_token"}, status_code=401)
        return USERS[issued["user"]]

    return app
