"""Диалоги проекта. Диалог — заголовок и ходы; ходы лежат в журнале (query_log) и ссылаются на диалог.

Диалог личный: его видит и меняет только автор, и только пока ему доступен проект.
Удаление проекта каскадом удаляет его диалоги. Записи журнала при этом остаются: у них обнуляется ссылка.
"""
from ..errors import ProjectError
from .projects import VISIBLE

TITLE_MAX = 60

_SUMMARY = """SELECT c.id, c.project_id, c.title, c.created_at, c.updated_at,
                     (SELECT count(*) FROM query_log q WHERE q.conversation_id = c.id) AS turns
              FROM conversations c JOIN projects p ON p.id = c.project_id"""

# Диалог c принадлежит пользователю %(user)s, и проект диалога ему доступен
_OWN = f"c.user_id = %(user)s AND {VISIBLE}"


def title_from(question: str) -> str:
    """Название диалога по первому вопросу: одна строка, не длиннее TITLE_MAX, обрезанная по слову."""
    text = " ".join(question.split())
    if len(text) <= TITLE_MAX:
        return text
    cut = text[:TITLE_MAX]
    if " " in cut[TITLE_MAX // 2:]:
        cut = cut[:cut.rindex(" ")]
    return cut.rstrip(" ,.;:—-") + "…"


def clean_title(title: str) -> str:
    title = " ".join(title.split())
    if not title:
        raise ProjectError("conversation.no_title")
    return title


def list_for_project(conn, project_id: int, user_id: int) -> list[dict]:
    """Диалоги пользователя в проекте, сначала те, в которых отвечали последними."""
    return conn.execute(
        f"{_SUMMARY} WHERE c.project_id = %(project)s AND {_OWN} ORDER BY c.updated_at DESC, c.id DESC",
        {"project": project_id, "user": user_id},
    ).fetchall()


def get(conn, conversation_id: int, user_id: int) -> dict | None:
    """Диалог, если он принадлежит пользователю. Чужой диалог для него не существует."""
    return conn.execute(f"{_SUMMARY} WHERE c.id = %(id)s AND {_OWN}",
                        {"id": conversation_id, "user": user_id}).fetchone()


def create(conn, project_id: int, user_id: int, title: str) -> int:
    return conn.execute(
        "INSERT INTO conversations (project_id, user_id, title) VALUES (%s, %s, %s) RETURNING id",
        (project_id, user_id, clean_title(title)),
    ).fetchone()["id"]


def touch(conn, conversation_id: int, user_id: int) -> bool:
    """Отмечает новый ответ в диалоге: он поднимается в начало списка."""
    return conn.execute("UPDATE conversations SET updated_at = now() WHERE id = %s AND user_id = %s",
                        (conversation_id, user_id)).rowcount > 0


def rename(conn, conversation_id: int, title: str, user_id: int) -> dict | None:
    conn.execute("UPDATE conversations SET title = %s WHERE id = %s AND user_id = %s",
                 (clean_title(title), conversation_id, user_id))
    return get(conn, conversation_id, user_id)


def delete(conn, conversation_id: int, user_id: int) -> bool:
    """Удаляет диалог. Его вопросы и ответы остаются в журнале без ссылки на диалог."""
    return conn.execute("DELETE FROM conversations WHERE id = %s AND user_id = %s",
                        (conversation_id, user_id)).rowcount > 0


def turns(conn, conversation_id: int, last: int | None = None) -> list[dict]:
    """Ходы диалога по порядку. last — только столько последних: для контекста модели.
    Доступ к диалогу проверяет вызывающий: сначала get."""
    rows = conn.execute(
        """SELECT id, created_at, llm_model, question, answer, tool_calls, sources, unknown_citations, context, rating,
                  comment
           FROM query_log
           WHERE conversation_id = %s
           ORDER BY id DESC
           LIMIT %s""",
        (conversation_id, last),
    ).fetchall()
    return rows[::-1]
