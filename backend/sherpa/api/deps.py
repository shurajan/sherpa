"""Общее для маршрутов: соединение с базой на один запрос и проверка доступа к пространству.

Уровней доступа два: space_or_404 — пространство видно пользователю, owned_or_403 — он его владелец.
Каждый маршрут, который называет пространство, начинает с одной из этих проверок.
"""
from contextlib import contextmanager

from ..storage import connection, spaces
from .errors import ApiError


def connect():
    try:
        return connection.connect()
    except SystemExit:
        raise ApiError(503, "db.unavailable")


@contextmanager
def db():
    """Соединение на один запрос: фиксирует изменения при успехе и всегда закрывается."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def space_or_404(conn, space_id: int, user: dict) -> dict:
    """Пространство, которое пользователь видит. Недоступное пространство отвечает так же, как несуществующее:
    о нём нельзя даже узнать."""
    current = spaces.get(conn, space_id, user["id"])
    if current is None:
        raise ApiError(404, "space.not_found")
    return current


def owned_or_403(conn, space_id: int, user: dict) -> dict:
    """Пространство, которым пользователь владеет. Тому, кто пространство видит, но не владеет им, — отказ;
    остальным, как всегда, «не найдено»."""
    current = space_or_404(conn, space_id, user)
    if current["role"] != "owner":
        raise ApiError(403, "space.owners_only")
    return current
