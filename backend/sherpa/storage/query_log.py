"""Журнал вопросов и оценок. Хранит название проекта текстом, поэтому переживает его удаление.

Запись журнала — она же ход диалога: по conversation_id диалог собирается обратно (storage.conversations).
По номеру проекта из журнала считается популярность (storage.catalog) и собираются вопросы без ответа.
"""
import json


def add(conn, user_id: int, llm_model: str, project_name: str, question: str, tool_calls: list[dict],
        chunk_ids: list[int], answer: str, conversation_id: int | None = None,
        sources: list[dict] | None = None, unknown_citations: list[int] | None = None,
        context: dict | None = None, project_id: int | None = None) -> int:
    """user_id — кто спросил, project_id — в каком проекте. sources — источники ответа в том виде, в каком их получил интерфейс: с текстом на момент ответа.
    context — справка проекта и термины словаря, которые модель получила с этим вопросом."""
    return conn.execute(
        """INSERT INTO query_log (user_id, llm_model, project_name, project_id, conversation_id, question,
                                  tool_calls, chunk_ids, answer, sources, unknown_citations, context)
           VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s::jsonb) RETURNING id""",
        (user_id, llm_model, project_name, project_id, conversation_id, question,
         json.dumps(tool_calls, ensure_ascii=False),
         chunk_ids, answer, json.dumps(sources or [], ensure_ascii=False), unknown_citations or [],
         json.dumps(context, ensure_ascii=False) if context else None),
    ).fetchone()["id"]


def rate(conn, log_id: int, rating: str, user_id: int) -> bool:
    """Ставит оценку своему вопросу. Комментарий не трогает: оценку можно поменять, не потеряв его."""
    return conn.execute("UPDATE query_log SET rating = %s WHERE id = %s AND user_id = %s",
                        (rating, log_id, user_id)).rowcount > 0


def set_comment(conn, log_id: int, comment: str | None, user_id: int) -> bool:
    """Записывает комментарий к своему вопросу; оценки для него не нужно."""
    return conn.execute("UPDATE query_log SET comment = %s WHERE id = %s AND user_id = %s",
                        (comment, log_id, user_id)).rowcount > 0


# Вопрос q без ответа: в ответе нет ни одной проверенной ссылки на источник, ответ оценён «неверно»
# или к нему оставлен комментарий без оценки — замечание, которое человек не стал называть ошибкой.
# Вопросы владельцев не считаются: ими проект проверяют.
_NO_SOURCES = "CASE WHEN jsonb_typeof(q.sources) = 'array' THEN jsonb_array_length(q.sources) ELSE 0 END = 0"
_UNANSWERED = f"""q.project_id = %(project)s AND q.resolved_at IS NULL
  AND (q.rating = 'incorrect' OR {_NO_SOURCES} OR (q.rating IS NULL AND q.comment IS NOT NULL))
  AND NOT EXISTS (SELECT 1 FROM project_people m
                  WHERE m.project_id = q.project_id AND m.user_id = q.user_id AND m.role = 'owner')"""


def unanswered(conn, project_id: int, limit: int = 200) -> list[dict]:
    """Вопросы пользователей проекта, на которые не нашлось ответа, сначала новые. Спросившего в ответе нет."""
    return conn.execute(
        f"""SELECT q.id, q.created_at, q.question, q.comment,
                   CASE WHEN q.rating = 'incorrect' THEN 'incorrect'
                        WHEN {_NO_SOURCES} THEN 'no_sources' ELSE 'comment' END AS reason
            FROM query_log q WHERE {_UNANSWERED} ORDER BY q.created_at DESC, q.id DESC LIMIT %(limit)s""",
        {"project": project_id, "limit": limit},
    ).fetchall()


def unanswered_count(conn, project_id: int) -> int:
    return conn.execute(f"SELECT count(*) AS n FROM query_log q WHERE {_UNANSWERED}",
                        {"project": project_id}).fetchone()["n"]


def resolve(conn, project_id: int, log_id: int, user_id: int) -> bool:
    """Отмечает вопрос без ответа разобранным: он уходит из списка у всех владельцев."""
    return conn.execute(
        f"""UPDATE query_log q SET resolved_at = now(), resolved_by = %(user)s
            WHERE q.id = %(id)s AND {_UNANSWERED}""",
        {"project": project_id, "id": log_id, "user": user_id},
    ).rowcount > 0
