"""Журнал вопросов и оценок. Хранит название проекта текстом, поэтому переживает его удаление."""
import json


def add(conn, llm_model: str, project_name: str, question: str, tool_calls: list[dict],
        chunk_ids: list[int], answer: str) -> int:
    return conn.execute(
        """INSERT INTO query_log (llm_model, project_name, question, tool_calls, chunk_ids, answer)
           VALUES (%s, %s, %s, %s::jsonb, %s, %s) RETURNING id""",
        (llm_model, project_name, question, json.dumps(tool_calls, ensure_ascii=False), chunk_ids, answer),
    ).fetchone()["id"]


def rate(conn, log_id: int, rating: str, comment: str | None) -> bool:
    cur = conn.execute(
        "UPDATE query_log SET rating = %s, comment = %s WHERE id = %s",
        (rating, comment, log_id),
    )
    return cur.rowcount > 0
