"""Документы и их фрагменты в базе. Эмбеддинг хранится в строке фрагмента."""
import re

from . import projects
from .connection import to_pgvector
from .projects import OWNED, UPLOADED, VISIBLE


def list_for_project(conn, project_id: int) -> list[dict]:
    """Загруженные документы проекта. Служебного документа с записями «вопрос — ответ» среди них нет."""
    return conn.execute(
        f"""SELECT d.id, d.title, d.doc_type, d.issuer, d.number, d.edition_date, d.source_file, d.lang,
                  d.added_at, u.name AS added_by,
                  (SELECT count(*) FROM chunks c WHERE c.doc_id = d.id) AS chunks
           FROM documents d LEFT JOIN users u ON u.id = d.added_by
           WHERE d.project_id = %s AND {UPLOADED} ORDER BY d.title, d.id""",
        (project_id,),
    ).fetchall()


def languages(conn, project_id: int) -> list[str]:
    """На каких языках документы проекта и его записи «вопрос — ответ»: от этого зависит,
    на каком языке модель ищет."""
    rows = conn.execute(
        f"""SELECT d.lang FROM documents d WHERE d.project_id = %(id)s AND {UPLOADED}
            UNION SELECT a.lang FROM answers a WHERE a.project_id = %(id)s
            ORDER BY lang""",
        {"id": project_id},
    ).fetchall()
    return [row["lang"] for row in rows]


def project_of(conn, doc_id: str) -> int | None:
    """Проект документа. Доступ не проверяет: это делает вызывающий по номеру проекта."""
    row = conn.execute("SELECT project_id FROM documents WHERE id = %s", (doc_id,)).fetchone()
    return row["project_id"] if row else None


def delete(conn, doc_id: str, user_id: int) -> bool:
    """Удаляет документ проекта, если пользователь — его владелец; каскадом — фрагменты с эмбеддингами.
    Служебный документ так не удалить: его записи удаляются по одной (storage.answers)."""
    row = conn.execute(
        f"""DELETE FROM documents d USING projects p
            WHERE d.id = %(id)s AND p.id = d.project_id AND {OWNED} AND {UPLOADED} RETURNING d.project_id""",
        {"id": doc_id, "user": user_id},
    ).fetchone()
    if row is None:
        return False
    projects.touch_documents(conn, row["project_id"])
    return True


def slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", name.lower()).strip("-") or "doc"


def _new_id(conn, project_id: int, name: str) -> str:
    """Идентификатор документа, уникальный во всей базе: в разных проектах бывают одинаковые файлы."""
    base = f"p{project_id}-{slug(name)}"
    candidate, n = base, 2
    while conn.execute("SELECT 1 FROM documents WHERE id = %s", (candidate,)).fetchone():
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def save(conn, project_id: int, doc: dict, chunks: list, vectors: list[list[float]],
         user_id: int | None = None) -> bool:
    """Записывает документ с фрагментами одной транзакцией: поиск не видит его наполовину загруженным.

    doc — реквизиты из ingest.registry.describe, chunks — фрагменты из ingest.chunker.split,
    vectors — их эмбеддинги в том же порядке, user_id — кто загрузил. Документ проекта с тем же
    именем файла заменяется.
    Возвращает True, если это была замена. conn должен быть в режиме autocommit.
    """
    with conn.transaction():
        old = conn.execute(
            "DELETE FROM documents WHERE project_id = %s AND normalize(source_file, NFC) = %s RETURNING id",
            (project_id, doc["source_file"]),
        ).fetchall()
        doc_id = _new_id(conn, project_id, doc["source_file"])
        conn.execute(
            """INSERT INTO documents (id, project_id, title, doc_type, issuer, number, edition_date, source_file,
                                      lang, added_by)
               VALUES (%(id)s, %(project_id)s, %(title)s, %(doc_type)s, %(issuer)s, %(number)s,
                       %(edition_date)s, %(source_file)s, %(lang)s, %(added_by)s)""",
            {**doc, "lang": doc.get("lang") or "ru", "id": doc_id, "project_id": project_id, "added_by": user_id},
        )
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chunks (doc_id, seq, section, path, text, doc_type, embedding)
                   VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                [(doc_id, seq, c.section, c.path, c.text, doc["doc_type"], to_pgvector(v))
                 for seq, (c, v) in enumerate(zip(chunks, vectors, strict=True))],
            )
        projects.touch_documents(conn, project_id)
    return bool(old)


def update_metadata(conn, project_id: int, source_file: str, meta: dict) -> int:
    """Обновляет реквизиты уже загруженного документа по строке реестра. Возвращает число документов.

    Язык меняется, только если он в строке указан. Нарезка при этом остаётся прежней: оригинал не хранится,
    и чтобы документ разрезался по правилам другого языка, его загружают заново."""
    with conn.transaction():
        rows = conn.execute(
            """UPDATE documents
               SET title = coalesce(%(title)s, title), doc_type = %(doc_type)s, issuer = %(issuer)s,
                   number = %(number)s, edition_date = %(edition_date)s, lang = coalesce(%(lang)s, lang)
               WHERE project_id = %(project_id)s AND normalize(source_file, NFC) = %(name)s
               RETURNING id""",
            {**meta, "lang": meta.get("lang"), "project_id": project_id, "name": source_file},
        ).fetchall()
        for row in rows:
            # Тип дублируется во фрагментах для фильтра поиска без join
            conn.execute("UPDATE chunks SET doc_type = %s WHERE doc_id = %s", (meta["doc_type"], row["id"]))
    return len(rows)


def chunks(conn, doc_id: str, user_id: int) -> list[dict] | None:
    """Оглавление документа: его фрагменты по порядку, без текста. None — документа нет или проект не виден."""
    found = conn.execute(
        f"""SELECT 1 FROM documents d JOIN projects p ON p.id = d.project_id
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
    """Фрагмент с текстом и реквизитами документа, если проект документа виден пользователю.
    Запись «вопрос — ответ» — тоже фрагмент: у неё заполнены answer_id, answer_kind и answer_date."""
    return conn.execute(
        f"""SELECT c.id, c.path, c.section, c.text,
                   d.title, d.doc_type, d.number, d.edition_date,
                   a.id AS answer_id, a.kind AS answer_kind, a.updated_at::date AS answer_date
            FROM chunks c JOIN documents d ON d.id = c.doc_id JOIN projects p ON p.id = d.project_id
                 LEFT JOIN answers a ON a.chunk_id = c.id
            WHERE c.id = %(id)s AND {VISIBLE}""",
        {"id": chunk_id, "user": user_id},
    ).fetchone()
