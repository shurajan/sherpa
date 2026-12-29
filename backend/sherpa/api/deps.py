"""Общее для маршрутов: соединение с базой на один запрос и поиск проекта."""
from contextlib import contextmanager

from fastapi import HTTPException

from ..storage import connection, projects


def connect():
    try:
        return connection.connect()
    except SystemExit:
        raise HTTPException(503, "База недоступна. Запустите контейнер: docker compose up -d")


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
        raise HTTPException(404, "Проект не найден: возможно, он удалён")
    return current
