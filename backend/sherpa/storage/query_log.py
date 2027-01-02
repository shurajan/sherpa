"""Журнал вопросов. Хранит название пространства текстом, поэтому переживает его удаление.

Запись журнала — она же ход диалога: по conversation_id диалог собирается обратно (storage.conversations).
По номеру пространства из журнала считается популярность (storage.catalog) и собираются вопросы к владельцам.
"""
import json


def add(conn, user_id: int, llm_model: str, space_name: str, question: str, tool_calls: list[dict],
        chunk_ids: list[int], answer: str, conversation_id: int | None = None,
        sources: list[dict] | None = None, unknown_citations: list[int] | None = None,
        context: dict | None = None, space_id: int | None = None) -> int:
    """user_id — кто спросил, space_id — в каком пространстве. sources — источники ответа в том виде, в каком их получил интерфейс: с текстом на момент ответа.
    context — справка пространства и термины словаря, которые модель получила с этим вопросом."""
    return conn.execute(
        """INSERT INTO query_log (user_id, llm_model, space_name, space_id, conversation_id, question,
                                  tool_calls, chunk_ids, answer, sources, unknown_citations, context)
           VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s::jsonb) RETURNING id""",
        (user_id, llm_model, space_name, space_id, conversation_id, question,
         json.dumps(tool_calls, ensure_ascii=False),
         chunk_ids, answer, json.dumps(sources or [], ensure_ascii=False), unknown_citations or [],
         json.dumps(context, ensure_ascii=False) if context else None),
    ).fetchone()["id"]


# Спросил не владелец пространства: владельцы задают вопросы, чтобы проверить пространство, и сами себе не пишут
_NOT_OWNER = """NOT EXISTS (SELECT 1 FROM space_people a
                  WHERE a.space_id = q.space_id AND a.user_id = q.user_id AND a.role = 'owner')"""

# Вопрос q ждёт владельцев: человек нажал под ответом «Уточнить у владельца», и вопрос ещё не закрыт.
# Другого пути к владельцам нет: сам вопрос, даже без ответа в документах, к ним не попадает.
WAITING = f"q.asked_at IS NOT NULL AND q.resolved_at IS NULL AND {_NOT_OWNER}"


def ask(conn, log_id: int, user_id: int, note: str | None) -> bool:
    """Передаёт свой вопрос владельцам пространства — один раз. note — что человек им написал.
    False — вопроса нет, он чужой, уже передан, пространство удалено или человек сам его владелец."""
    return conn.execute(
        f"""UPDATE query_log q SET asked_at = now(), comment = %s
            WHERE q.id = %s AND q.user_id = %s AND q.asked_at IS NULL AND q.space_id IS NOT NULL
              AND {_NOT_OWNER}""",
        (note, log_id, user_id),
    ).rowcount > 0


def model_stats(conn, space_id: int) -> list[dict]:
    """Сколько ответов дала в пространстве каждая модель и сколько из них люди передали владельцам.
    Только числа: вопросов здесь нет."""
    return conn.execute(
        """SELECT llm_model, count(*) AS answers, count(asked_at) AS asked
           FROM query_log
           WHERE space_id = %s AND llm_model IS NOT NULL
           GROUP BY llm_model""",
        (space_id,),
    ).fetchall()


# Как владелец закрыл вопрос: handled — что-то исправил; dismissed — оставил без ответа
# (вопрос ошибочный, грубый или бессмысленный, исправлять нечего); answered — ответил сам,
# и ответ стал записью знаний пространства (storage.answers)
RESOLUTIONS = ("handled", "dismissed", "answered")


def unanswered(conn, user_id: int, limit: int = 200) -> list[dict]:
    """Вопросы, которые люди передали владельцу, по всем его пространствам, сначала ранние: с ответом,
    который человек получил, его источниками, тем, что он написал, и тем, кто спросил: владелец
    может выяснить вопрос разговором."""
    return conn.execute(
        f"""SELECT q.id, q.space_id, p.name AS space_name, q.created_at, q.question, q.answer, q.sources,
                   q.comment, u.name AS asker_name, u.email AS asker_email
            FROM query_log q JOIN spaces p ON p.id = q.space_id
            LEFT JOIN users u ON u.id = q.user_id
            WHERE {WAITING}
              AND EXISTS (SELECT 1 FROM space_people m
                          WHERE m.space_id = p.id AND m.user_id = %(user)s AND m.role = 'owner')
            ORDER BY q.asked_at, q.id LIMIT %(limit)s""",
        {"user": user_id, "limit": limit},
    ).fetchall()


def waits(conn, space_id: int, log_id: int) -> bool:
    """Ждёт ли вопрос владельцев пространства: человек его передал, и он ещё не закрыт."""
    return waiting(conn, space_id, log_id) is not None


def waiting(conn, space_id: int, log_id: int) -> dict | None:
    """Вопрос, который ждёт владельцев пространства, с тем, что человек получил в ответ: текст ответа,
    источники с их текстом на момент ответа и то, что человек написал владельцам. None — вопроса нет или он не ждёт."""
    return conn.execute(
        f"""SELECT q.id, q.question, q.answer, q.sources, q.comment FROM query_log q
            WHERE q.id = %s AND q.space_id = %s AND {WAITING}""",
        (log_id, space_id),
    ).fetchone()


def resolve(conn, space_id: int, log_id: int, user_id: int, resolution: str,
            answer_id: int | None = None) -> bool:
    """Закрывает вопрос: он уходит из списка у всех владельцев. Чем закрыт, остаётся в журнале.
    answer_id — запись знаний, которой владелец на него ответил."""
    return conn.execute(
        f"""UPDATE query_log q SET resolved_at = now(), resolved_by = %(user)s, resolution = %(resolution)s,
                                    answer_id = %(answer)s
            WHERE q.id = %(id)s AND q.space_id = %(space)s AND {WAITING}""",
        {"space": space_id, "id": log_id, "user": user_id, "resolution": resolution, "answer": answer_id},
    ).rowcount > 0
