"""Запросы каталога: карточки проектов, вопросы за последние дни, кандидаты поиска по описаниям и документам.

Каждый запрос ограничен набором проектов scope — условием на проект p и его параметрами. Для каталога
пользователя это VISIBLE: ни описание, ни пункт документа проекта, который человек не видит,
не попадает ни в список, ни к модели.
"""
import re

from .projects import OWNED, UPLOADED, VISIBLE

Scope = tuple[str, dict]


def visible_to(user_id: int) -> Scope:
    """Всё, что видит пользователь: его каталог."""
    return VISIBLE, {"user": user_id}


def as_reader_of(project_id: int) -> Scope:
    """То, среди чего проект ищет его будущий пользователь: проекты, открытые всем, и сам проект."""
    return "(p.audience = 'all' OR p.id = %(only)s)", {"only": project_id}


def cards(conn, user_id: int, scope: Scope, ids: list[int] | None = None) -> list[dict]:
    """Карточки проектов: то, что каталог показывает о проекте. asked_at — когда пользователь спрашивал в нём сам."""
    where, params = scope
    return conn.execute(
        f"""SELECT p.id, p.name, p.description, p.examples, p.audience, p.created_at, p.docs_changed_at,
                   CASE WHEN {OWNED} THEN 'owner' ELSE 'user' END AS role,
                   (SELECT count(*) FROM documents d WHERE d.project_id = p.id AND {UPLOADED}) AS documents,
                   (SELECT coalesce(array_agg(u.name ORDER BY m.added_at, m.id), '{{}}')
                    FROM project_people m JOIN users u ON u.id = m.user_id
                    WHERE m.project_id = p.id AND m.role = 'owner') AS owners,
                   (SELECT max(q.created_at) FROM query_log q
                    WHERE q.project_id = p.id AND q.user_id = %(user)s) AS asked_at
            FROM projects p
            WHERE {where} AND (%(ids)s::bigint[] IS NULL OR p.id = ANY(%(ids)s))
            ORDER BY p.id""",
        {**params, "user": user_id, "ids": ids},
    ).fetchall()


def question_counts(conn, project_ids: list[int], days: int) -> dict[int, list[int]]:
    """Сколько вопросов задал каждый человек в проекте за последние дни: проект → числа по людям.
    Вопросы владельцев не считаются: ими проект проверяют."""
    rows = conn.execute(
        """SELECT t.project_id, array_agg(t.n) AS counts
           FROM (SELECT q.project_id, q.user_id, count(*) AS n
                 FROM query_log q
                 WHERE q.project_id = ANY(%(ids)s) AND q.user_id IS NOT NULL
                   AND q.created_at > now() - make_interval(days => %(days)s)
                   AND NOT EXISTS (SELECT 1 FROM project_people m
                                   WHERE m.project_id = q.project_id AND m.user_id = q.user_id AND m.role = 'owner')
                 GROUP BY q.project_id, q.user_id) t
           GROUP BY t.project_id""",
        {"ids": project_ids, "days": days},
    ).fetchall()
    return {row["project_id"]: row["counts"] for row in rows}


# Слова запроса в том виде, в каком их хранит полнотекстовый поиск, и запрос «любое из слов»:
# вопрос целой фразой иначе почти всегда возвращал бы пусто
_QUERY = """q AS (SELECT tsvector_to_array(to_tsvector('russian', %(query)s)) AS lex,
                         replace(plainto_tsquery('russian', %(query)s)::text, '&', '|') AS t)"""

# Какая доля слов запроса есть в тексте: 1 — все
_WORDS = """coalesce((SELECT count(*) FROM unnest(q.lex) AS l WHERE l = ANY(tsvector_to_array({tsv})))::float
                     / NULLIF(cardinality(q.lex), 0), 0)"""


def about_matches(conn, scope: Scope, query: str, vector: str | None, model: str) -> list[dict]:
    """Насколько описание каждого проекта подходит запросу: доля найденных слов и близость по смыслу.
    similarity — только у описаний, посчитанных той же моделью, что и запрос; у остальных None."""
    where, params = scope
    return conn.execute(
        f"""WITH {_QUERY}
            SELECT p.id, {_WORDS.format(tsv="p.about_tsv")} AS words,
                   CASE WHEN %(vector)s::text IS NOT NULL AND p.about_embedding IS NOT NULL
                             AND p.about_embed_model = %(model)s
                        THEN 1 - (p.about_embedding <=> %(vector)s::vector) END AS similarity
            FROM projects p, q
            WHERE {where}""",
        {**params, "query": query, "vector": vector, "model": model},
    ).fetchall()


def chunk_matches(conn, scope: Scope, query: str, vector: str | None, model: str, pool: int) -> list[dict]:
    """Фрагменты документов и записи «вопрос — ответ», лучше всего подходящие запросу, по всем проектам набора:
    по словам и по смыслу. Частые вопросы говорят, о чём проект, не хуже его документов.
    По смыслу сравниваются только проекты с той же моделью эмбеддингов, что у запроса."""
    where, params = scope
    return conn.execute(
        f"""WITH {_QUERY},
            scope AS (SELECT p.id, p.embed_model = %(model)s AS comparable FROM projects p WHERE {where}),
            fts AS (
              SELECT c.id
              FROM chunks c JOIN documents d ON d.id = c.doc_id JOIN scope s ON s.id = d.project_id, q
              WHERE q.t <> '' AND c.tsv @@ q.t::tsquery
              ORDER BY ts_rank_cd(c.tsv, q.t::tsquery) DESC
              LIMIT %(pool)s
            ),
            vec AS (
              SELECT c.id
              FROM chunks c JOIN documents d ON d.id = c.doc_id JOIN scope s ON s.id = d.project_id
              WHERE %(vector)s::text IS NOT NULL AND s.comparable
              ORDER BY CASE WHEN s.comparable THEN c.embedding <=> %(vector)s::vector END
              LIMIT %(pool)s
            )
            SELECT c.id, d.project_id, d.title, d.doc_type, c.path, left(c.text, 240) AS text,
                   {_WORDS.format(tsv="c.tsv")} AS words,
                   CASE WHEN %(vector)s::text IS NOT NULL AND s.comparable
                        THEN 1 - (c.embedding <=> %(vector)s::vector) END AS similarity
            FROM chunks c JOIN documents d ON d.id = c.doc_id JOIN scope s ON s.id = d.project_id, q
            WHERE c.id IN (SELECT id FROM fts UNION SELECT id FROM vec)""",
        {**params, "query": query, "vector": vector, "model": model, "pool": pool},
    ).fetchall()


def _marked(headline: str) -> list[dict]:
    """Текст по частям: {text, hit}; hit — слово запроса. Части подряд дают текст без меток."""
    parts = [{"text": part, "hit": bool(index % 2)} for index, part in enumerate(re.split(r"</?m>", headline))]
    return [part for part in parts if part["text"]]


def about_snippets(conn, project_ids: list[int], query: str) -> dict[int, list[dict]]:
    """Место в описании или примерах вопросов, где нашлись слова запроса, — по частям, слова запроса помечены.
    Проекта нет в ответе — слова нашлись только в названии."""
    rows = conn.execute(
        f"""WITH {_QUERY}
            SELECT p.id, ts_headline('russian', p.description || E'\\n' || p.examples, q.t::tsquery,
                                     'MaxFragments=1, MaxWords=26, MinWords=10, StartSel=<m>, StopSel=</m>') AS snippet,
                   to_tsvector('russian', p.description || ' ' || p.examples) @@ q.t::tsquery AS found
            FROM projects p, q
            WHERE p.id = ANY(%(ids)s) AND q.t <> ''""",
        {"ids": project_ids, "query": query},
    ).fetchall()
    return {row["id"]: _marked(row["snippet"]) for row in rows if row["found"]}
