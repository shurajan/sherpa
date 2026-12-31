"""Общее для маршрутов: соединение с базой на один запрос и поиск проекта."""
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


def project_or_404(conn, project_id: int) -> dict:
    current = projects.get(conn, project_id)
    if current is None:
        raise ApiError(404, "project.not_found")
    return current
