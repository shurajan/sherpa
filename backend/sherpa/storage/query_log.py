"""Журнал вопросов и оценок. Хранит название проекта текстом, поэтому переживает его удаление.

Запись журнала — она же ход диалога: по conversation_id диалог собирается обратно (storage.conversations).
"""
import json


def add(conn, user_id: int, llm_model: str, project_name: str, question: str, tool_calls: list[dict],
        chunk_ids: list[int], answer: str, conversation_id: int | None = None,
        sources: list[dict] | None = None, unknown_citations: list[int] | None = None,
        context: dict | None = None) -> int:
    """user_id — кто спросил. sources — источники ответа в том виде, в каком их получил интерфейс: с текстом на момент ответа.
    context — справка проекта и термины словаря, которые модель получила с этим вопросом."""
    return conn.execute(
        """INSERT INTO query_log (user_id, llm_model, project_name, conversation_id, question, tool_calls,
                                  chunk_ids, answer, sources, unknown_citations, context)
           VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s::jsonb) RETURNING id""",
        (user_id, llm_model, project_name, conversation_id, question, json.dumps(tool_calls, ensure_ascii=False),
         chunk_ids, answer, json.dumps(sources or [], ensure_ascii=False), unknown_citations or [],
         json.dumps(context, ensure_ascii=False) if context else None),
    ).fetchone()["id"]


def rate(conn, log_id: int, rating: str, user_id: int) -> bool:
    """Ставит оценку своему вопросу. Комментарий не трогает: оценку можно поменять, не потеряв его."""
    return conn.execute("UPDATE query_log SET rating = %s WHERE id = %s AND user_id = %s",
                        (rating, log_id, user_id)).rowcount > 0


def set_comment(conn, log_id: int, comment: str | None, user_id: int) -> bool:
    return conn.execute("UPDATE query_log SET comment = %s WHERE id = %s AND user_id = %s",
                        (comment, log_id, user_id)).rowcount > 0
