"""Общее для маршрутов: соединение с базой на один запрос и проверка доступа к проекту.

Уровней доступа два: project_or_404 — проект виден пользователю, owned_or_403 — он его владелец.
Каждый маршрут, который называет проект, начинает с одной из этих проверок.
"""
from contextlib import contextmanager

from ..storage import connection, projects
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


def project_or_404(conn, project_id: int, user: dict) -> dict:
    """Проект, который пользователь видит. Недоступный проект отвечает так же, как несуществующий:
    о нём нельзя даже узнать."""
    current = projects.get(conn, project_id, user["id"])
    if current is None:
        raise ApiError(404, "project.not_found")
    return current


def owned_or_403(conn, project_id: int, user: dict) -> dict:
    """Проект, которым пользователь владеет. Тому, кто проект видит, но не владеет им, — отказ;
    остальным, как всегда, «не найдено»."""
    current = project_or_404(conn, project_id, user)
    if current["role"] != "owner":
        raise ApiError(403, "project.owners_only")
    return current
