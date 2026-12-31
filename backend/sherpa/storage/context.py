"""Контекст команды в базе: справка о проекте и словарь терминов.

И то и другое помогает модели понять вопрос и подобрать слова для поиска. Источником ответа они
не служат: в поиск по документам не попадают и в ответе не цитируются.
"""

MATCH_SQL = """
WITH asked AS (SELECT to_tsvector('russian', %(text)s) AS words)
SELECT g.term, g.synonyms, g.definition
FROM glossary g, asked
WHERE g.project_id = %(project_id)s
  AND EXISTS (
    SELECT 1 FROM unnest(array_prepend(g.term, g.synonyms)) AS name
    -- phraseto_tsquery приводит слова к основе: «ключевую ставку» находит термин «ключевая ставка»
    WHERE asked.words @@ phraseto_tsquery('russian', name)
  )
ORDER BY length(g.term) DESC, g.term
LIMIT %(limit)s
"""


def note(conn, project_id: int) -> str | None:
    row = conn.execute("SELECT note FROM projects WHERE id = %s", (project_id,)).fetchone()
    return row["note"] if row else None


def set_note(conn, project_id: int, text: str | None, user_id: int | None = None) -> None:
    conn.execute("UPDATE projects SET note = %s, note_by = %s, note_at = now() WHERE id = %s",
                 (text, user_id, project_id))


def changes(conn, project_id: int) -> dict:
    """Кто и когда последним менял справку и словарь: владельцев у проекта несколько."""
    return conn.execute(
        """SELECT n.name AS note_by, p.note_at, g.name AS glossary_by, p.glossary_at
           FROM projects p LEFT JOIN users n ON n.id = p.note_by LEFT JOIN users g ON g.id = p.glossary_by
           WHERE p.id = %s""",
        (project_id,),
    ).fetchone()


def _glossary_changed(conn, project_id: int, user_id: int | None) -> None:
    conn.execute("UPDATE projects SET glossary_by = %s, glossary_at = now() WHERE id = %s", (user_id, project_id))


def terms(conn, project_id: int) -> list[dict]:
    return conn.execute(
        "SELECT term, synonyms, definition FROM glossary WHERE project_id = %s ORDER BY lower(term), id",
        (project_id,),
    ).fetchall()


def replace_glossary(conn, project_id: int, rows: list[dict], user_id: int | None = None) -> int:
    """Заменяет словарь проекта целиком: файл словаря — единственный источник правды."""
    conn.execute("DELETE FROM glossary WHERE project_id = %s", (project_id,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO glossary (project_id, term, synonyms, definition) VALUES (%s, %s, %s, %s)",
            [(project_id, r["term"], r["synonyms"], r["definition"]) for r in rows],
        )
    _glossary_changed(conn, project_id, user_id)
    return len(rows)


def clear_glossary(conn, project_id: int, user_id: int | None = None) -> int:
    _glossary_changed(conn, project_id, user_id)
    return conn.execute("DELETE FROM glossary WHERE project_id = %s", (project_id,)).rowcount


def match(conn, project_id: int, text: str, limit: int) -> list[dict]:
    """Термины словаря, которые встречаются в тексте: по самому термину или по синониму, в любой форме слова."""
    if not text.strip():
        return []
    return conn.execute(MATCH_SQL, {"text": text, "project_id": project_id, "limit": limit}).fetchall()
