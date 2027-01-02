"""Диалоги пространства. Диалог — заголовок и ходы; ходы лежат в журнале (query_log) и ссылаются на диалог.

Диалог личный: его видит и меняет только автор, и только пока ему доступно пространство.
Владелец пространства может ответить на вопрос из диалога (storage.answers): его разъяснение показывается
под ответом модели, а диалог отмечен, пока автор его не открыл.
Удаление пространства каскадом удаляет его диалоги. Записи журнала при этом остаются: у них обнуляется ссылка.
"""
from ..errors import SpaceError
from .spaces import VISIBLE

TITLE_MAX = 60

# unread — в диалоге есть разъяснение владельца, которое автор ещё не видел
_SUMMARY = """SELECT c.id, c.space_id, c.title, c.created_at, c.updated_at,
                     (SELECT count(*) FROM query_log q WHERE q.conversation_id = c.id) AS turns,
                     EXISTS (SELECT 1 FROM query_log q
                             WHERE q.conversation_id = c.id AND q.answer_id IS NOT NULL
                               AND q.answer_seen_at IS NULL) AS unread
              FROM conversations c JOIN spaces p ON p.id = c.space_id"""

# Диалог c принадлежит пользователю %(user)s, и пространство диалога ему доступно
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
        raise SpaceError("conversation.no_title")
    return title


def list_for_space(conn, space_id: int, user_id: int) -> list[dict]:
    """Диалоги пользователя в пространстве, сначала те, в которых отвечали последними."""
    return conn.execute(
        f"{_SUMMARY} WHERE c.space_id = %(space)s AND {_OWN} ORDER BY c.updated_at DESC, c.id DESC",
        {"space": space_id, "user": user_id},
    ).fetchall()


def get(conn, conversation_id: int, user_id: int) -> dict | None:
    """Диалог, если он принадлежит пользователю. Чужой диалог для него не существует."""
    return conn.execute(f"{_SUMMARY} WHERE c.id = %(id)s AND {_OWN}",
                        {"id": conversation_id, "user": user_id}).fetchone()


def create(conn, space_id: int, user_id: int, title: str) -> int:
    return conn.execute(
        "INSERT INTO conversations (space_id, user_id, title) VALUES (%s, %s, %s) RETURNING id",
        (space_id, user_id, clean_title(title)),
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
    Доступ к диалогу проверяет вызывающий: сначала get.
    clarification_* — разъяснение владельца к этому вопросу в нынешнем виде: запись знаний, которой он
    ответил. Запись правили — текст новый; удалили — разъяснения нет."""
    rows = conn.execute(
        """SELECT q.id, q.created_at, q.llm_model, q.question, q.answer, q.tool_calls, q.sources,
                  q.unknown_citations, q.context, q.asked_at, q.comment, q.resolved_at,
                  a.id AS clarification_id, c.path AS clarification_question, c.text AS clarification_text,
                  a.updated_at AS clarification_at
           FROM query_log q
           LEFT JOIN answers a ON a.id = q.answer_id
           LEFT JOIN chunks c ON c.id = a.chunk_id
           WHERE q.conversation_id = %s
           ORDER BY q.id DESC
           LIMIT %s""",
        (conversation_id, last),
    ).fetchall()
    return rows[::-1]


def mark_seen(conn, conversation_id: int) -> None:
    """Автор открыл диалог: разъяснения владельцев в нём больше не новые. Доступ проверяет вызывающий."""
    conn.execute(
        """UPDATE query_log SET answer_seen_at = now()
           WHERE conversation_id = %s AND answer_id IS NOT NULL AND answer_seen_at IS NULL""",
        (conversation_id,),
    )
