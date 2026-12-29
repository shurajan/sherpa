"""Проекты в базе. Проект — набор документов; удаление проекта каскадом удаляет документы и фрагменты."""
from .. import config
from ..errors import ProjectError

_SUMMARY = """SELECT p.id, p.name, p.created_at, p.embed_model,
                     (SELECT count(*) FROM documents d WHERE d.project_id = p.id) AS documents,
                     (SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.doc_id
                      WHERE d.project_id = p.id) AS chunks
              FROM projects p"""


def list_all(conn) -> list[dict]:
    return conn.execute(_SUMMARY + " ORDER BY p.created_at, p.id").fetchall()


def get(conn, project_id: int) -> dict | None:
    return conn.execute(_SUMMARY + " WHERE p.id = %s", (project_id,)).fetchone()


def clean_title(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ProjectError("Укажите название проекта")
    return name


def create(conn, name: str) -> dict:
    project_id = conn.execute(
        "INSERT INTO projects (name, embed_model) VALUES (%s, %s) RETURNING id",
        (clean_title(name), config.EMBED_MODEL),
    ).fetchone()["id"]
    return get(conn, project_id)


def rename(conn, project_id: int, name: str) -> dict | None:
    conn.execute("UPDATE projects SET name = %s WHERE id = %s", (clean_title(name), project_id))
    return get(conn, project_id)


def delete(conn, project_id: int) -> bool:
    """Удаляет проект; каскадом — его документы с фрагментами, диалоги и словарь."""
    return conn.execute("DELETE FROM projects WHERE id = %s", (project_id,)).rowcount > 0
