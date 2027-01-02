"""Журнал вопросов. Хранит название пространства текстом, поэтому переживает его удаление.

Запись журнала — она же ход диалога: по conversation_id диалог собирается обратно (storage.conversations).
По номеру пространства из журнала считается популярность (storage.catalog).
"""
import json


def add(conn, user_id: int, llm_model: str, space_name: str, question: str, tool_calls: list[dict],
        chunk_ids: list[int], answer: str, conversation_id: int | None = None,
        sources: list[dict] | None = None, unknown_citations: list[int] | None = None,
        context: dict | None = None, space_id: int | None = None) -> int:
    """user_id — кто спросил, space_id — в каком пространстве. sources — источники ответа в том виде, в каком их получил интерфейс: с текстом на момент ответа.
    context — справка пространства, термины словаря и личный контекст спросившего, которые модель получила с этим вопросом."""
    return conn.execute(
        """INSERT INTO query_log (user_id, llm_model, space_name, space_id, conversation_id, question,
                                  tool_calls, chunk_ids, answer, sources, unknown_citations, context)
           VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s::jsonb) RETURNING id""",
        (user_id, llm_model, space_name, space_id, conversation_id, question,
         json.dumps(tool_calls, ensure_ascii=False),
         chunk_ids, answer, json.dumps(sources or [], ensure_ascii=False), unknown_citations or [],
         json.dumps(context, ensure_ascii=False) if context else None),
    ).fetchone()["id"]


def model_stats(conn, space_id: int) -> list[dict]:
    """Сколько ответов дала в пространстве каждая модель. Только числа: вопросов здесь нет."""
    return conn.execute(
        """SELECT llm_model, count(*) AS answers
           FROM query_log
           WHERE space_id = %s AND llm_model IS NOT NULL
           GROUP BY llm_model""",
        (space_id,),
    ).fetchall()
