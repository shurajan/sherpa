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


# Вопрос q ждёт владельцев: в ответе нет ни одной проверенной ссылки на источник, ответ оценён «неверно»
# или к нему оставлен комментарий без оценки — замечание, которое человек не стал называть ошибкой.
def model_stats(conn, project_id: int) -> list[dict]:
    """Сколько ответов дала в проекте каждая модель и как их оценили. Только числа: вопросов здесь нет."""
    return conn.execute(
        """SELECT llm_model, count(*) AS answers,
                  count(*) FILTER (WHERE rating = 'correct') AS correct,
                  count(*) FILTER (WHERE rating = 'incorrect') AS incorrect
           FROM query_log
           WHERE project_id = %s AND llm_model IS NOT NULL
           GROUP BY llm_model""",
        (project_id,),
    ).fetchall()


# Вопросы владельцев не считаются: ими проект проверяют. Закрытый вопрос больше не ждёт.
_NO_SOURCES = "CASE WHEN jsonb_typeof(q.sources) = 'array' THEN jsonb_array_length(q.sources) ELSE 0 END = 0"
WAITING = f"""q.resolved_at IS NULL
  AND (q.rating = 'incorrect' OR {_NO_SOURCES} OR (q.rating IS NULL AND q.comment IS NOT NULL))
  AND NOT EXISTS (SELECT 1 FROM project_people a
                  WHERE a.project_id = q.project_id AND a.user_id = q.user_id AND a.role = 'owner')"""

# Как владелец закрыл вопрос: handled — что-то исправил; dismissed — оставил без ответа
# (вопрос ошибочный, грубый или бессмысленный, исправлять нечего); answered — ответил сам,
# и ответ стал записью знаний проекта (storage.answers)
RESOLUTIONS = ("handled", "dismissed", "answered")


def unanswered(conn, user_id: int, limit: int = 200) -> list[dict]:
    """Вопросы, которые ждут владельца, по всем его проектам, сначала ранние: с ответом, который
    человек получил, его источниками и тем, кто спросил: владелец может выяснить вопрос разговором."""
    return conn.execute(
        f"""SELECT q.id, q.project_id, p.name AS project_name, q.created_at, q.question, q.answer, q.sources,
                   q.comment, u.name AS asker_name, u.email AS asker_email,
                   CASE WHEN q.rating = 'incorrect' THEN 'incorrect'
                        WHEN {_NO_SOURCES} THEN 'no_sources' ELSE 'comment' END AS reason
            FROM query_log q JOIN projects p ON p.id = q.project_id
            LEFT JOIN users u ON u.id = q.user_id
            WHERE {WAITING}
              AND EXISTS (SELECT 1 FROM project_people m
                          WHERE m.project_id = p.id AND m.user_id = %(user)s AND m.role = 'owner')
            ORDER BY q.created_at, q.id LIMIT %(limit)s""",
        {"user": user_id, "limit": limit},
    ).fetchall()


def waits(conn, project_id: int, log_id: int) -> bool:
    """Ждёт ли вопрос владельцев проекта: не закрыт и попал в список по одному из признаков."""
    return waiting(conn, project_id, log_id) is not None


def waiting(conn, project_id: int, log_id: int) -> dict | None:
    """Вопрос, который ждёт владельцев проекта, с тем, что человек получил в ответ: текст ответа,
    источники с их текстом на момент ответа и комментарий. None — вопроса нет или он не ждёт."""
    return conn.execute(
        f"""SELECT q.id, q.question, q.answer, q.sources, q.comment FROM query_log q
            WHERE q.id = %s AND q.project_id = %s AND {WAITING}""",
        (log_id, project_id),
    ).fetchone()


def resolve(conn, project_id: int, log_id: int, user_id: int, resolution: str,
            answer_id: int | None = None) -> bool:
    """Закрывает вопрос: он уходит из списка у всех владельцев. Чем закрыт, остаётся в журнале.
    answer_id — запись знаний, которой владелец на него ответил."""
    return conn.execute(
        f"""UPDATE query_log q SET resolved_at = now(), resolved_by = %(user)s, resolution = %(resolution)s,
                                    answer_id = %(answer)s
            WHERE q.id = %(id)s AND q.project_id = %(project)s AND {WAITING}""",
        {"project": project_id, "id": log_id, "user": user_id, "resolution": resolution, "answer": answer_id},
    ).rowcount > 0
