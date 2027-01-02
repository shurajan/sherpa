"""Вопросы владельцам пространства. Вопрос владельцу — отдельное сообщение со своим текстом:
к сообщениям чата он не привязан и в ленте диалога не показывается.

Человек пишет вопрос и контекст — краткое содержание диалога, которое он видел и мог поправить.
Владельцы видят только это и имя спросившего: сам диалог остаётся личным. Ответ владельца
становится записью знаний пространства (storage.answers), а спросивший видит его под своим вопросом.
"""
from ..errors import SpaceError

QUESTION_MAX = 2000
CONTEXT_MAX = 4000

# Вопрос q ждёт владельцев: он задан и ещё не закрыт. Другого пути к владельцам нет.
WAITING = "q.resolved_at IS NULL"

# Как владелец закрыл вопрос: answered — ответил, и ответ стал записью знаний пространства;
# dismissed — закрыл без ответа (вопрос ошибочный, грубый, бессмысленный или решён разговором)
RESOLUTIONS = ("answered", "dismissed")

# Вопрос глазами спросившего. answer_* — ответ владельца в нынешнем виде: запись знаний, которой он
# ответил. Запись правили — текст новый; удалили — ответа нет, и вопрос выглядит закрытым без ответа.
# unread — вопрос закрыт, а спросивший этого ещё не видел.
_MINE = """SELECT q.id, q.space_id, q.question, q.context, q.created_at, q.resolved_at,
                  CASE WHEN q.resolved_at IS NULL THEN 'waiting'
                       WHEN a.id IS NOT NULL THEN 'answered' ELSE 'closed' END AS state,
                  c.text AS answer, a.updated_at AS answer_at, o.name AS answer_by,
                  (q.resolved_at IS NOT NULL AND q.seen_at IS NULL) AS unread
           FROM owner_questions q
           LEFT JOIN answers a ON a.id = q.answer_id
           LEFT JOIN chunks c ON c.id = a.chunk_id
           LEFT JOIN users o ON o.id = q.resolved_by AND a.id IS NOT NULL"""


def clean(question: str, context: str | None) -> tuple[str, str | None]:
    """Вопрос и контекст в том виде, в каком они хранятся. Вопрос обязателен, контекст может быть пустым."""
    question, context = question.strip(), (context or "").strip()
    if not question:
        raise SpaceError("questions.empty")
    if len(question) > QUESTION_MAX:
        raise SpaceError("questions.too_long", limit=QUESTION_MAX, size=len(question))
    if len(context) > CONTEXT_MAX:
        raise SpaceError("questions.context_too_long", limit=CONTEXT_MAX, size=len(context))
    return question, context or None


def create(conn, space_id: int, user_id: int, question: str, context: str | None) -> dict:
    """Новый вопрос владельцам пространства. Доступ проверяет вызывающий: пространство видно, и человек не его владелец."""
    question, context = clean(question, context)
    question_id = conn.execute(
        "INSERT INTO owner_questions (space_id, user_id, question, context) VALUES (%s, %s, %s, %s) RETURNING id",
        (space_id, user_id, question, context),
    ).fetchone()["id"]
    return get(conn, question_id, user_id)


def list_mine(conn, space_id: int, user_id: int) -> list[dict]:
    """Вопросы человека владельцам пространства, сначала поздние."""
    return conn.execute(f"{_MINE} WHERE q.space_id = %s AND q.user_id = %s ORDER BY q.id DESC",
                        (space_id, user_id)).fetchall()


def get(conn, question_id: int, user_id: int) -> dict | None:
    """Вопрос, если его задал этот человек. Чужой вопрос для него не существует."""
    return conn.execute(f"{_MINE} WHERE q.id = %s AND q.user_id = %s", (question_id, user_id)).fetchone()


def mark_seen(conn, question_id: int, user_id: int) -> bool:
    """Спросивший открыл свой вопрос: отметка о том, что его закрыли, снимается. False — вопроса у него нет."""
    return conn.execute(
        """UPDATE owner_questions
           SET seen_at = CASE WHEN resolved_at IS NULL THEN seen_at ELSE COALESCE(seen_at, now()) END
           WHERE id = %s AND user_id = %s""",
        (question_id, user_id),
    ).rowcount > 0


def for_owner(conn, user_id: int, limit: int = 200) -> list[dict]:
    """Вопросы, которые ждут владельца, по всем его пространствам, сначала ранние: вопрос, контекст
    от спросившего и кто спросил — владелец может выяснить вопрос разговором."""
    return conn.execute(
        f"""SELECT q.id, q.space_id, p.name AS space_name, q.created_at, q.question, q.context,
                   u.name AS asker_name, u.email AS asker_email
            FROM owner_questions q JOIN spaces p ON p.id = q.space_id
            JOIN users u ON u.id = q.user_id
            WHERE {WAITING}
              AND EXISTS (SELECT 1 FROM space_people m
                          WHERE m.space_id = p.id AND m.user_id = %(user)s AND m.role = 'owner')
            ORDER BY q.created_at, q.id LIMIT %(limit)s""",
        {"user": user_id, "limit": limit},
    ).fetchall()


def waiting(conn, space_id: int, question_id: int) -> dict | None:
    """Вопрос, который ждёт владельцев пространства: его текст и контекст. None — вопроса нет или он закрыт."""
    return conn.execute(
        f"""SELECT q.id, q.question, q.context FROM owner_questions q
            WHERE q.id = %s AND q.space_id = %s AND {WAITING}""",
        (question_id, space_id),
    ).fetchone()


def resolve(conn, space_id: int, question_id: int, user_id: int, resolution: str,
            answer_id: int | None = None) -> bool:
    """Закрывает вопрос: он уходит из списка у всех владельцев. answer_id — запись знаний,
    которой владелец на него ответил. False — вопроса нет или его уже закрыли."""
    return conn.execute(
        f"""UPDATE owner_questions q SET resolved_at = now(), resolved_by = %(user)s,
                                         resolution = %(resolution)s, answer_id = %(answer)s
            WHERE q.id = %(id)s AND q.space_id = %(space)s AND {WAITING}""",
        {"space": space_id, "id": question_id, "user": user_id, "resolution": resolution, "answer": answer_id},
    ).rowcount > 0
