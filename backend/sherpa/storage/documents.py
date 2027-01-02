"""Документы и их фрагменты в базе. Эмбеддинг хранится в строке фрагмента."""
import re

from . import spaces
from .connection import to_pgvector
from .spaces import OWNED, UPLOADED, VISIBLE


def list_for_space(conn, space_id: int) -> list[dict]:
    """Загруженные документы пространства. Служебного документа с записями «вопрос — ответ» среди них нет."""
    return conn.execute(
        f"""SELECT d.id, d.title, d.doc_type, d.issuer, d.number, d.edition_date, d.source_file, d.lang,
                  d.added_at, u.name AS added_by,
                  (SELECT count(*) FROM chunks c WHERE c.doc_id = d.id) AS chunks
           FROM documents d LEFT JOIN users u ON u.id = d.added_by
           WHERE d.space_id = %s AND {UPLOADED} ORDER BY d.title, d.id""",
        (space_id,),
    ).fetchall()


def languages(conn, space_id: int) -> list[str]:
    """На каких языках документы пространства и его записи «вопрос — ответ»: от этого зависит,
    на каком языке модель ищет."""
    rows = conn.execute(
        f"""SELECT d.lang FROM documents d WHERE d.space_id = %(id)s AND {UPLOADED}
            UNION SELECT a.lang FROM answers a WHERE a.space_id = %(id)s
            ORDER BY lang""",
        {"id": space_id},
    ).fetchall()
    return [row["lang"] for row in rows]


def space_of(conn, doc_id: str) -> int | None:
    """Пространство документа. Доступ не проверяет: это делает вызывающий по номеру пространства."""
    row = conn.execute("SELECT space_id FROM documents WHERE id = %s", (doc_id,)).fetchone()
    return row["space_id"] if row else None


def delete(conn, doc_id: str, user_id: int) -> bool:
    """Удаляет документ пространства, если пользователь — его владелец; каскадом — фрагменты с эмбеддингами.
    Служебный документ так не удалить: его записи удаляются по одной (storage.answers)."""
    row = conn.execute(
        f"""DELETE FROM documents d USING spaces p
            WHERE d.id = %(id)s AND p.id = d.space_id AND {OWNED} AND {UPLOADED} RETURNING d.space_id""",
        {"id": doc_id, "user": user_id},
    ).fetchone()
    if row is None:
        return False
    spaces.touch_documents(conn, row["space_id"])
    return True


def slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", name.lower()).strip("-") or "doc"


def _new_id(conn, space_id: int, name: str) -> str:
    """Идентификатор документа, уникальный во всей базе: в разных пространствах бывают одинаковые файлы."""
    base = f"s{space_id}-{slug(name)}"
    candidate, n = base, 2
    while conn.execute("SELECT 1 FROM documents WHERE id = %s", (candidate,)).fetchone():
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def save(conn, space_id: int, doc: dict, chunks: list, vectors: list[list[float]],
         user_id: int | None = None) -> bool:
    """Записывает документ с фрагментами одной транзакцией: поиск не видит его наполовину загруженным.

    doc — реквизиты из ingest.registry.describe, chunks — фрагменты из ingest.chunker.split,
    vectors — их эмбеддинги в том же порядке, user_id — кто загрузил. Документ пространства с тем же
    именем файла заменяется.
    Возвращает True, если это была замена. conn должен быть в режиме autocommit.
    """
    with conn.transaction():
        old = conn.execute(
            "DELETE FROM documents WHERE space_id = %s AND normalize(source_file, NFC) = %s RETURNING id",
            (space_id, doc["source_file"]),
        ).fetchall()
        doc_id = _new_id(conn, space_id, doc["source_file"])
        conn.execute(
            """INSERT INTO documents (id, space_id, title, doc_type, issuer, number, edition_date, source_file,
                                      lang, added_by)
               VALUES (%(id)s, %(space_id)s, %(title)s, %(doc_type)s, %(issuer)s, %(number)s,
                       %(edition_date)s, %(source_file)s, %(lang)s, %(added_by)s)""",
            {**doc, "lang": doc.get("lang") or "ru", "id": doc_id, "space_id": space_id, "added_by": user_id},
        )
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chunks (doc_id, seq, section, path, text, doc_type, embedding)
                   VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                [(doc_id, seq, c.section, c.path, c.text, doc["doc_type"], to_pgvector(v))
                 for seq, (c, v) in enumerate(zip(chunks, vectors, strict=True))],
            )
        spaces.touch_documents(conn, space_id)
    return bool(old)


def update_metadata(conn, space_id: int, source_file: str, meta: dict) -> int:
    """Обновляет реквизиты уже загруженного документа по строке реестра. Возвращает число документов.

    Язык меняется, только если он в строке указан. Нарезка при этом остаётся прежней: оригинал не хранится,
    и чтобы документ разрезался по правилам другого языка, его загружают заново."""
    with conn.transaction():
        rows = conn.execute(
            """UPDATE documents
               SET title = coalesce(%(title)s, title), doc_type = %(doc_type)s, issuer = %(issuer)s,
                   number = %(number)s, edition_date = %(edition_date)s, lang = coalesce(%(lang)s, lang)
               WHERE space_id = %(space_id)s AND normalize(source_file, NFC) = %(name)s
               RETURNING id""",
            {**meta, "lang": meta.get("lang"), "space_id": space_id, "name": source_file},
        ).fetchall()
        for row in rows:
            # Тип дублируется во фрагментах для фильтра поиска без join
            conn.execute("UPDATE chunks SET doc_type = %s WHERE doc_id = %s", (meta["doc_type"], row["id"]))
    return len(rows)


def chunks(conn, doc_id: str, user_id: int) -> list[dict] | None:
    """Оглавление документа: его фрагменты по порядку, без текста. None — документа нет или пространство не видно."""
    found = conn.execute(
        f"""SELECT 1 FROM documents d JOIN spaces p ON p.id = d.space_id
            WHERE d.id = %(id)s AND {VISIBLE} AND {UPLOADED}""",
        {"id": doc_id, "user": user_id},
    ).fetchone()
    if found is None:
        return None
    return conn.execute(
        "SELECT id, seq, path, section FROM chunks WHERE doc_id = %s ORDER BY seq",
        (doc_id,),
    ).fetchall()


def chunk(conn, chunk_id: int, user_id: int) -> dict | None:
    """Фрагмент с текстом и реквизитами документа, если пространство документа видно пользователю.
    Запись «вопрос — ответ» — тоже фрагмент: у неё заполнены answer_id, answer_kind и answer_date."""
    return conn.execute(
        f"""SELECT c.id, c.path, c.section, c.text,
                   d.title, d.doc_type, d.number, d.edition_date,
                   a.id AS answer_id, a.kind AS answer_kind, a.updated_at::date AS answer_date
            FROM chunks c JOIN documents d ON d.id = c.doc_id JOIN spaces p ON p.id = d.space_id
                 LEFT JOIN answers a ON a.chunk_id = c.id
            WHERE c.id = %(id)s AND {VISIBLE}""",
        {"id": chunk_id, "user": user_id},
    ).fetchone()
