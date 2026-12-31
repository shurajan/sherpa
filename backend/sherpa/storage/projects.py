"""Проекты в базе. Проект — набор документов; удаление проекта каскадом удаляет документы и фрагменты.

Проект видит и меняет только владелец. Условие доступа записано один раз — VISIBLE; его же
используют запросы к документам и диалогам, поэтому правило доступа меняется в одном месте.
"""
from .. import config
from ..errors import ProjectError

# Проект p доступен пользователю %(user)s
VISIBLE = "p.owner_id = %(user)s"

_SUMMARY = """SELECT p.id, p.name, p.created_at, p.embed_model,
                     (SELECT count(*) FROM documents d WHERE d.project_id = p.id) AS documents,
                     (SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.doc_id
                      WHERE d.project_id = p.id) AS chunks
              FROM projects p"""


def list_for(conn, user_id: int) -> list[dict]:
    """Проекты пользователя."""
    return conn.execute(f"{_SUMMARY} WHERE {VISIBLE} ORDER BY p.created_at, p.id", {"user": user_id}).fetchall()


def get(conn, project_id: int, user_id: int) -> dict | None:
    """Проект, если он доступен пользователю. Чужой проект для него не существует."""
    return conn.execute(f"{_SUMMARY} WHERE p.id = %(id)s AND {VISIBLE}",
                        {"id": project_id, "user": user_id}).fetchone()


def totals(conn) -> dict:
    """Сколько всего проектов и фрагментов в базе — для строки при запуске сервера."""
    return conn.execute("SELECT (SELECT count(*) FROM projects) AS projects, "
                        "(SELECT count(*) FROM chunks) AS chunks").fetchone()


def clean_title(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ProjectError("project.no_name")
    return name


def create(conn, name: str, user_id: int) -> dict:
    project_id = conn.execute(
        "INSERT INTO projects (owner_id, name, embed_model) VALUES (%s, %s, %s) RETURNING id",
        (user_id, clean_title(name), config.EMBED_MODEL),
    ).fetchone()["id"]
    return get(conn, project_id, user_id)


def rename(conn, project_id: int, name: str, user_id: int) -> dict | None:
    conn.execute(f"UPDATE projects p SET name = %(name)s WHERE p.id = %(id)s AND {VISIBLE}",
                 {"name": clean_title(name), "id": project_id, "user": user_id})
    return get(conn, project_id, user_id)


def delete(conn, project_id: int, user_id: int) -> bool:
    """Удаляет проект; каскадом — его документы с фрагментами, диалоги и словарь."""
    return conn.execute(f"DELETE FROM projects p WHERE p.id = %(id)s AND {VISIBLE}",
                        {"id": project_id, "user": user_id}).rowcount > 0
