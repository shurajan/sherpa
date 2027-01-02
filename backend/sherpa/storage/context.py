"""Контекст команды в базе: справка о пространстве и словарь терминов.

И то и другое помогает модели понять вопрос и подобрать слова для поиска. Источником ответа они
не служат: в поиск по документам не попадают и в ответе не цитируются.
"""

MATCH_SQL = """
WITH asked AS (SELECT to_tsvector('russian', %(text)s) AS words)
SELECT g.term, g.synonyms, g.definition
FROM glossary g, asked
WHERE g.space_id = %(space_id)s
  AND EXISTS (
    SELECT 1 FROM unnest(array_prepend(g.term, g.synonyms)) AS name
    -- phraseto_tsquery приводит слова к основе: «ключевую ставку» находит термин «ключевая ставка»
    WHERE asked.words @@ phraseto_tsquery('russian', name)
  )
ORDER BY length(g.term) DESC, g.term
LIMIT %(limit)s
"""


def note(conn, space_id: int) -> str | None:
    row = conn.execute("SELECT note FROM spaces WHERE id = %s", (space_id,)).fetchone()
    return row["note"] if row else None


def set_note(conn, space_id: int, text: str | None, user_id: int | None = None) -> None:
    conn.execute("UPDATE spaces SET note = %s, note_by = %s, note_at = now() WHERE id = %s",
                 (text, user_id, space_id))


def changes(conn, space_id: int) -> dict:
    """Кто и когда последним менял справку и словарь: владельцев у пространства несколько."""
    return conn.execute(
        """SELECT n.name AS note_by, p.note_at, g.name AS glossary_by, p.glossary_at
           FROM spaces p LEFT JOIN users n ON n.id = p.note_by LEFT JOIN users g ON g.id = p.glossary_by
           WHERE p.id = %s""",
        (space_id,),
    ).fetchone()


def _glossary_changed(conn, space_id: int, user_id: int | None) -> None:
    conn.execute("UPDATE spaces SET glossary_by = %s, glossary_at = now() WHERE id = %s", (user_id, space_id))


def terms(conn, space_id: int) -> list[dict]:
    return conn.execute(
        "SELECT term, synonyms, definition FROM glossary WHERE space_id = %s ORDER BY lower(term), id",
        (space_id,),
    ).fetchall()


def replace_glossary(conn, space_id: int, rows: list[dict], user_id: int | None = None) -> int:
    """Заменяет словарь пространства целиком: файл словаря — единственный источник правды."""
    conn.execute("DELETE FROM glossary WHERE space_id = %s", (space_id,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO glossary (space_id, term, synonyms, definition) VALUES (%s, %s, %s, %s)",
            [(space_id, r["term"], r["synonyms"], r["definition"]) for r in rows],
        )
    _glossary_changed(conn, space_id, user_id)
    return len(rows)


def clear_glossary(conn, space_id: int, user_id: int | None = None) -> int:
    _glossary_changed(conn, space_id, user_id)
    return conn.execute("DELETE FROM glossary WHERE space_id = %s", (space_id,)).rowcount


def match(conn, space_id: int, text: str, limit: int) -> list[dict]:
    """Термины словаря, которые встречаются в тексте: по самому термину или по синониму, в любой форме слова."""
    if not text.strip():
        return []
    return conn.execute(MATCH_SQL, {"text": text, "space_id": space_id, "limit": limit}).fetchall()
