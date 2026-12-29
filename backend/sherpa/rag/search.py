"""Инструменты поиска: гибридный поиск, открытие раздела, поиск документа в реестре.

Все три работают в пределах одного проекта: чужие документы агент не видит.
"""
from .. import config, llm
from ..storage.connection import to_pgvector

TYPE_LABELS = {
    "law": "закон",
    "regulator_act": "акт регулятора",
    "internal_policy": "внутренняя политика",
    "unknown": "тип не указан",
}

# Два поиска в одном запросе, объединение по позициям (reciprocal rank fusion).
# Полнотекстовая часть ищет по ЛЮБОМУ из слов запроса (& заменяется на |),
# иначе вопрос, заданный целой фразой, почти всегда возвращал бы пусто.
# Векторная часть — точный перебор без индекса: на тысячах фрагментов это миллисекунды.
HYBRID_SQL = """
WITH q AS (
  SELECT replace(plainto_tsquery('russian', %(query)s)::text, '&', '|') AS t
),
scope AS (
  SELECT id FROM documents WHERE project_id = %(project_id)s
),
fts AS (
  SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q.t::tsquery) DESC) AS r
  FROM chunks c, q
  WHERE q.t <> '' AND c.tsv @@ q.t::tsquery
    AND c.doc_id IN (SELECT id FROM scope)
    AND (%(doc_type)s::text IS NULL OR c.doc_type = %(doc_type)s)
  ORDER BY ts_rank_cd(c.tsv, q.t::tsquery) DESC
  LIMIT %(pool)s
),
vec AS (
  SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> %(vector)s::vector) AS r
  FROM chunks c
  WHERE c.doc_id IN (SELECT id FROM scope)
    AND (%(doc_type)s::text IS NULL OR c.doc_type = %(doc_type)s)
  ORDER BY c.embedding <=> %(vector)s::vector
  LIMIT %(pool)s
)
SELECT c.id, c.doc_id, c.path, c.section, c.text,
       d.title, d.doc_type, d.number, d.edition_date,
       fts.r AS fts_rank, vec.r AS vec_rank,
       coalesce(1.0 / (60 + fts.r), 0) + coalesce(1.0 / (60 + vec.r), 0) AS score
FROM fts
FULL JOIN vec USING (id)
JOIN chunks c USING (id)
JOIN documents d ON d.id = c.doc_id
ORDER BY score DESC
LIMIT %(limit)s
"""


def hybrid_search(conn, embed_client, project_id: int, query: str, doc_type: str | None = None,
                  limit: int | None = None) -> list[dict]:
    vector = llm.embed(embed_client, [query])[0]
    return conn.execute(HYBRID_SQL, {
        "project_id": project_id,
        "query": query,
        "vector": to_pgvector(vector),
        "doc_type": doc_type or None,
        "pool": config.SEARCH_POOL,
        "limit": limit or config.SEARCH_LIMIT,
    }).fetchall()


def open_section(conn, project_id: int, chunk_id: int) -> list[dict]:
    """Все фрагменты того же раздела или статьи, что и указанный, по порядку."""
    return conn.execute(
        """SELECT c.id, c.doc_id, c.path, c.section, c.text,
                  d.title, d.doc_type, d.number, d.edition_date
           FROM chunks c
           JOIN documents d ON d.id = c.doc_id
           JOIN chunks src ON src.id = %s
           WHERE c.doc_id = src.doc_id AND c.section = src.section AND d.project_id = %s
           ORDER BY c.seq""",
        (chunk_id, project_id),
    ).fetchall()


def find_document(conn, project_id: int, text: str) -> list[dict]:
    """Поиск в реестре по номеру, названию или органу."""
    like = f"%{text}%"
    return conn.execute(
        """SELECT d.id, d.title, d.doc_type, d.issuer, d.number, d.edition_date,
                  (SELECT count(*) FROM chunks c WHERE c.doc_id = d.id) AS chunks,
                  (SELECT min(c.id) FROM chunks c WHERE c.doc_id = d.id) AS first_chunk_id
           FROM documents d
           WHERE d.project_id = %(project_id)s
             AND (d.number ILIKE %(like)s OR d.title ILIKE %(like)s OR d.issuer ILIKE %(like)s)
           ORDER BY d.title""",
        {"like": like, "project_id": project_id},
    ).fetchall()


def fragments(conn, project_id: int, ids: list[int]) -> list[dict]:
    """Фрагменты проекта по номерам, в том же виде, что и результаты поиска. Чужие и удалённые не возвращаются."""
    if not ids:
        return []
    return conn.execute(
        """SELECT c.id, c.doc_id, c.path, c.section, c.text,
                  d.title, d.doc_type, d.number, d.edition_date
           FROM chunks c
           JOIN documents d ON d.id = c.doc_id
           WHERE d.project_id = %s AND c.id = ANY(%s)""",
        (project_id, ids),
    ).fetchall()


def existing_ids(conn, project_id: int, ids: list[int]) -> set[int]:
    """Какие из номеров фрагментов по-прежнему есть в проекте. Номера не переиспользуются,
    поэтому существующий номер — это тот же самый фрагмент с тем же текстом."""
    if not ids:
        return set()
    rows = conn.execute(
        """SELECT c.id FROM chunks c JOIN documents d ON d.id = c.doc_id
           WHERE d.project_id = %s AND c.id = ANY(%s)""",
        (project_id, ids),
    ).fetchall()
    return {row["id"] for row in rows}


def format_source(row: dict) -> str:
    """Строка-ссылка на источник: название, тип, номер, редакция, путь до пункта."""
    parts = [TYPE_LABELS.get(row["doc_type"], row["doc_type"])]
    if row.get("number"):
        parts.append(f"№ {row['number']}")
    if row.get("edition_date"):
        parts.append(f"ред. {row['edition_date']:%d.%m.%Y}")
    return f"{row['title']} ({', '.join(parts)}) — {row['path']}"


def format_fragment(row: dict) -> str:
    """Фрагмент в том виде, в каком его получает модель."""
    return f"[#{row['id']}] {format_source(row)}\n{row['text']}"
