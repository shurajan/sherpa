"""Сессии, пользователи и начатые входы в базе.

Сессии лежат в базе, а не в памяти: переживают перезапуск сервера, выход удаляет запись.
В базе хранится хеш токена сессии: по копии базы чужую сессию не продолжить.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from ..storage import connection, people, users

# Сколько минут даётся на вход: от перехода на сервис входа до возврата с кодом
LOGIN_MINUTES = 10


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    """Хранилище входа. connect открывает соединение с базой на одно действие."""

    def __init__(self, session_hours: float, connect=connection.connect):
        self.session_hours = session_hours
        self._connect = connect

    def _run(self, action):
        conn = self._connect()
        try:
            result = action(conn)
            conn.commit()
            return result
        finally:
            conn.close()

    def save_login(self, state: str, nonce: str, verifier: str) -> None:
        """Запоминает начатый вход: по state его найдёт возврат с сервиса входа."""
        expires = _now() + timedelta(minutes=LOGIN_MINUTES)
        self._run(lambda conn: users.save_login(conn, state, nonce, verifier, expires))

    def take_login(self, state: str) -> dict | None:
        """Начатый вход, если он не просрочен. Забирается один раз: повтор с тем же state не пройдёт."""
        return self._run(lambda conn: users.take_login(conn, state))

    def sign_in(self, who: dict) -> tuple[dict, str, float]:
        """Заводит или обновляет пользователя и открывает ему сессию. Возвращает (пользователь, токен, срок в секундах)."""
        token = secrets.token_urlsafe(32)
        seconds = self.session_hours * 3600

        def action(conn):
            user = users.upsert(conn, who["issuer"], who["subject"], who["name"], who["email"])
            users.add_session(conn, digest(token), user["id"], _now() + timedelta(seconds=seconds))
            # Пространства, куда человека пригласили по адресу почты до его первого входа
            if who.get("email_verified", True):
                people.claim_invitations(conn, user["id"], user["email"])
            return user

        return self._run(action), token, seconds

    def user_by_token(self, token: str) -> dict | None:
        return self._run(lambda conn: users.by_session(conn, digest(token)))

    def sign_out(self, token: str) -> None:
        self._run(lambda conn: users.delete_session(conn, digest(token)))
