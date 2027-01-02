"""Клиент сервиса входа по OpenID Connect: адреса сервиса, обмен кода на токен, проверка токена."""
import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.request
from typing import Callable
from urllib.parse import urlencode

import jwt

# Подпись только открытым ключом сервиса. Симметричные алгоритмы (HS*) и «none» не принимаются:
# с ними токен мог бы подписать тот, кто знает лишь открытые данные.
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"]
# Допуск на расхождение часов Sherpa и сервиса входа, секунды
LEEWAY = 60
TIMEOUT = 10

# Запрос к сервису входа: (адрес, поля формы или None, пара «клиент, секрет» или None) -> разобранный JSON.
# Подменяется в тестах, чтобы учебный сервис работал внутри процесса, без сети.
Fetch = Callable[[str, dict | None, tuple[str, str] | None], dict]


class LoginError(Exception):
    """Вход не удался. Текст — для журнала сервера: пользователю причина не показывается."""


def http_fetch(url: str, form: dict | None = None, auth: tuple[str, str] | None = None) -> dict:
    headers = {"Accept": "application/json"}
    if auth:
        headers["Authorization"] = "Basic " + base64.b64encode(":".join(auth).encode()).decode()
    data = urlencode(form).encode() if form is not None else None
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise LoginError(f"сервис входа ответил {e.code} на {url}: {e.read()[:300]!r}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise LoginError(f"сервис входа недоступен ({url}): {e}") from None


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def challenge(verifier: str) -> str:
    """PKCE: в запросе на вход уходит хеш, сам verifier — только при обмене кода."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


class Client:
    def __init__(self, issuer: str, client_id: str, client_secret: str, scopes: str = "openid profile email",
                 fetch: Fetch = http_fetch):
        self.issuer = issuer.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.scopes = scopes
        self.fetch = fetch
        self._metadata: dict | None = None
        self._keys: dict[str, dict] = {}

    def metadata(self) -> dict:
        """Адреса сервиса входа. Читаются при первом входе, а не при запуске: сервис может стартовать позже."""
        if self._metadata is None:
            found = self.fetch(f"{self.issuer}/.well-known/openid-configuration", None, None)
            if str(found.get("issuer", "")).rstrip("/") != self.issuer:
                raise LoginError(f"сервис входа называет себя {found.get('issuer')!r}, а настроен {self.issuer!r}")
            for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                if not found.get(name):
                    raise LoginError(f"в описании сервиса входа нет {name}")
            self._metadata = found
        return self._metadata

    def authorization_url(self, redirect_uri: str, state: str, nonce: str, verifier: str) -> str:
        query = urlencode({
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "scope": self.scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge(verifier),
            "code_challenge_method": "S256",
        })
        endpoint = self.metadata()["authorization_endpoint"]
        return endpoint + ("&" if "?" in endpoint else "?") + query

    def exchange(self, code: str, redirect_uri: str, verifier: str) -> str:
        """Меняет код авторизации на токен личности (id_token)."""
        answer = self.fetch(
            self.metadata()["token_endpoint"],
            {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
             "code_verifier": verifier},
            (self.client_id, self.client_secret),
        )
        token = answer.get("id_token")
        if not isinstance(token, str):
            raise LoginError("сервис входа не вернул id_token")
        return token

    def _key(self, kid: str | None):
        """Открытый ключ подписи по его номеру. Незнакомый номер — ключи перечитываются: сервис мог их сменить."""
        if kid not in self._keys:
            listed = self.fetch(self.metadata()["jwks_uri"], None, None).get("keys") or []
            self._keys = {key.get("kid"): key for key in listed if key.get("use", "sig") == "sig"}
        found = self._keys.get(kid)
        if found is None and kid is None and len(self._keys) == 1:
            found = next(iter(self._keys.values()))   # сервис с единственным ключом вправе не называть его
        if found is None:
            raise LoginError(f"у сервиса входа нет ключа подписи {kid!r}")
        return jwt.PyJWK(found).key

    def verify(self, token: str, nonce: str) -> dict:
        """Проверяет токен личности: подпись, кто выдал, кому, срок и то, что он выдан на этот вход."""
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") not in ALGORITHMS:
                raise LoginError(f"алгоритм подписи {header.get('alg')!r} не принимается")
            claims = jwt.decode(
                token, self._key(header.get("kid")), algorithms=ALGORITHMS,
                audience=self.client_id, issuer=self.metadata()["issuer"], leeway=LEEWAY,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as e:
            raise LoginError(f"токен сервиса входа не прошёл проверку: {e}") from None
        if not nonce or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise LoginError("токен выдан не на этот вход (nonce)")
        # Токен на несколько получателей обязан назвать того, кому выдан
        if isinstance(claims["aud"], list) and len(claims["aud"]) > 1 and claims.get("azp") != self.client_id:
            raise LoginError("токен выдан другому клиенту (azp)")
        return claims


def identity(claims: dict) -> dict:
    """Кто вошёл: постоянный номер у сервиса входа, имя для показа и адрес почты.

    Имя берётся из первого заполненного поля; названия полей — стандартные для OpenID Connect.
    """
    name = next((str(claims[field]).strip() for field in ("name", "preferred_username", "email")
                 if str(claims.get(field) or "").strip()), str(claims["sub"]))
    email = str(claims.get("email") or "").strip().lower() or None
    # Адрес, который сервис входа прямо назвал неподтверждённым, приглашений в пространства не получает
    return {"issuer": claims["iss"], "subject": str(claims["sub"]), "name": name, "email": email,
            "email_verified": claims.get("email_verified") is not False}
