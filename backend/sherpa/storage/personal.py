"""Личный контекст: что человек сообщил о себе и о своих вопросах в одном пространстве.

Например: «Я сотрудник комплаенса в Швейцарии, вопросы относятся к регулированию этой страны».
Текст получает модель с каждым вопросом этого человека в этом пространстве. Видит его только он сам:
владельцам, в журнал для владельцев и в знания пространства он не попадает.

В каждом пространстве контекст свой и сначала пустой. В настройках человек может держать заготовку —
контекст по умолчанию: модель его не получает, он только предлагается, когда человек пишет контекст
в пространстве, где его ещё нет.
"""
from ..errors import SpaceError

PERSONAL_MAX = 500


def clean(text: str | None) -> str:
    """Текст в том виде, в каком он хранится; пустая строка — контекста нет."""
    text = (text or "").strip()
    if len(text) > PERSONAL_MAX:
        raise SpaceError("personal.too_long", limit=PERSONAL_MAX, size=len(text))
    return text


def get(conn, space_id: int, user_id: int) -> str | None:
    """Личный контекст человека в пространстве; None — не задан."""
    row = conn.execute("SELECT text FROM personal_contexts WHERE space_id = %s AND user_id = %s",
                       (space_id, user_id)).fetchone()
    return row["text"] if row else None


def put(conn, space_id: int, user_id: int, text: str) -> None:
    """Сохраняет личный контекст; пустой текст его убирает. text — после clean."""
    if not text:
        conn.execute("DELETE FROM personal_contexts WHERE space_id = %s AND user_id = %s", (space_id, user_id))
        return
    conn.execute(
        """INSERT INTO personal_contexts (space_id, user_id, text) VALUES (%s, %s, %s)
           ON CONFLICT (space_id, user_id) DO UPDATE SET text = EXCLUDED.text, updated_at = now()""",
        (space_id, user_id, text),
    )


def get_default(conn, user_id: int) -> str | None:
    """Контекст по умолчанию из настроек человека; None — не задан."""
    row = conn.execute("SELECT text FROM personal_defaults WHERE user_id = %s", (user_id,)).fetchone()
    return row["text"] if row else None


def put_default(conn, user_id: int, text: str) -> None:
    """Сохраняет контекст по умолчанию; пустой текст его убирает. text — после clean."""
    if not text:
        conn.execute("DELETE FROM personal_defaults WHERE user_id = %s", (user_id,))
        return
    conn.execute(
        """INSERT INTO personal_defaults (user_id, text) VALUES (%s, %s)
           ON CONFLICT (user_id) DO UPDATE SET text = EXCLUDED.text, updated_at = now()""",
        (user_id, text),
    )
