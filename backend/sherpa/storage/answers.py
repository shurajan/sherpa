"""Записи «вопрос — ответ»: знания проекта, которые пишут его владельцы.

Запись — это фрагмент служебного документа проекта: вопрос лежит в пути фрагмента, ответ — в его
тексте. Поэтому поиск, проверка ссылок и сохранённые источники диалога работают с записью так же,
как с пунктом документа. Таблица answers хранит то, чего у фрагмента нет: вид, язык, кто и когда
написал и правил.

Правка заменяет фрагмент новым, а не меняет его текст: номер фрагмента во всей системе значит
один и тот же текст, и ответ, сославшийся на прежнюю редакцию записи, показывает её такой, какой
она была.
"""
from .. import config
from ..errors import ProjectError
from .connection import to_pgvector
from .projects import ANSWERS_DOC

QUESTION_MAX_CHARS = 500
# Запись — один фрагмент, не длиннее фрагмента документа (ingest.chunker.MAX_CHARS)
ANSWER_MAX_CHARS = 2500

# cited — сколько ответов сослалось на запись за последние дни. Считается из журнала по номеру записи
# в источниках ответа, а не по номеру фрагмента: фрагмент меняется при каждой правке. Считаются ответы
# всем, кто спрашивал, и владельцам тоже: в личном проекте других спрашивающих нет.
_SELECT = """SELECT a.id, a.project_id, a.chunk_id, a.kind, a.lang, a.created_at, a.updated_at,
                    c.path AS question, c.text AS answer, cu.name AS created_by, uu.name AS updated_by,
                    (SELECT count(*) FROM query_log q
                     WHERE q.project_id = a.project_id
                       AND q.created_at > now() - make_interval(days => %(days)s)
                       AND jsonb_typeof(q.sources) = 'array'
                       AND q.sources @> jsonb_build_array(jsonb_build_object('answer_id', a.id))) AS cited
             FROM answers a JOIN chunks c ON c.id = a.chunk_id
             LEFT JOIN users cu ON cu.id = a.created_by
             LEFT JOIN users uu ON uu.id = a.updated_by"""


def clean(question: str, answer: str) -> tuple[str, str]:
    """Вопрос одной строкой и ответ без пустых краёв. Пустое и слишком длинное — ошибка для владельца."""
    question, answer = " ".join(question.split()), answer.strip()
    if not question:
        raise ProjectError("answers.no_question")
    if not answer:
        raise ProjectError("answers.no_answer")
    if len(question) > QUESTION_MAX_CHARS:
        raise ProjectError("answers.question_too_long", limit=QUESTION_MAX_CHARS, length=len(question))
    if len(answer) > ANSWER_MAX_CHARS:
        raise ProjectError("answers.answer_too_long", limit=ANSWER_MAX_CHARS, length=len(answer))
    return question, answer


def embed_text(question: str, answer: str) -> str:
    """Текст для вектора записи: вопрос и ответ вместе. Новый вопрос чаще похож на прежний вопрос,
    чем на текст документа; ответ нужен, чтобы запись находилась и по своим словам."""
    return f"{question}\n{answer}"


def list_for_project(conn, project_id: int) -> list[dict]:
    """Записи проекта, сначала новые."""
    return conn.execute(f"{_SELECT} WHERE a.project_id = %(project)s ORDER BY a.created_at DESC, a.id DESC",
                        {"project": project_id, "days": config.POPULARITY_DAYS}).fetchall()


def questions(conn, project_id: int) -> set[str]:
    """Вопросы записей проекта без учёта регистра: по ним загрузка из файла узнаёт повторы."""
    rows = conn.execute("SELECT c.path FROM answers a JOIN chunks c ON c.id = a.chunk_id WHERE a.project_id = %s",
                        (project_id,)).fetchall()
    return {row["path"].casefold() for row in rows}


def get(conn, project_id: int, answer_id: int) -> dict | None:
    return conn.execute(f"{_SELECT} WHERE a.project_id = %(project)s AND a.id = %(id)s",
                        {"project": project_id, "id": answer_id, "days": config.POPULARITY_DAYS}).fetchone()


def similar(conn, project_id: int, vector: list[float], floor: float, limit: int = 3) -> list[dict]:
    """Записи проекта, близкие по смыслу к тексту с вектором vector, сначала самые близкие.
    floor — близость, ниже которой сходство считается случайным."""
    return conn.execute(
        """SELECT a.id, c.path AS question, c.text AS answer, a.updated_at
           FROM answers a JOIN chunks c ON c.id = a.chunk_id
           WHERE a.project_id = %(project)s AND 1 - (c.embedding <=> %(vector)s::vector) >= %(floor)s
           ORDER BY c.embedding <=> %(vector)s::vector, a.id
           LIMIT %(limit)s""",
        {"project": project_id, "vector": to_pgvector(vector), "floor": floor, "limit": limit},
    ).fetchall()


def _document(conn, project_id: int) -> str:
    """Служебный документ проекта; создаётся с первой записью. Номер с двоеточием не совпадёт
    с номером загруженного файла: в тех двоеточия не бывает."""
    doc_id = f"p{project_id}:answers"
    conn.execute(
        """INSERT INTO documents (id, project_id, title, doc_type) VALUES (%s, %s, %s, %s)
           ON CONFLICT (project_id) WHERE doc_type = 'project_answer' DO NOTHING""",
        (doc_id, project_id, "Q&A", ANSWERS_DOC),
    )
    return doc_id


def _add_fragment(conn, project_id: int, question: str, answer: str, vector: list[float]) -> int:
    """Фрагмент записи. Раздел у каждой записи свой — её вопрос: open_section открывает одну запись."""
    return conn.execute(
        """INSERT INTO chunks (doc_id, seq, section, path, text, doc_type, embedding)
           SELECT %(doc)s, coalesce(max(seq), -1) + 1, %(question)s, %(question)s, %(answer)s, %(type)s,
                  %(vector)s::vector
           FROM chunks WHERE doc_id = %(doc)s
           RETURNING id""",
        {"doc": _document(conn, project_id), "question": question, "answer": answer, "type": ANSWERS_DOC,
         "vector": to_pgvector(vector)},
    ).fetchone()["id"]


def create(conn, project_id: int, question: str, answer: str, lang: str, vector: list[float],
           user_id: int, kind: str = "clarification") -> dict:
    """Добавляет запись в знания проекта. question и answer — после clean, vector — эмбеддинг embed_text.
    Запись и её фрагмент появляются одной транзакцией вызывающего."""
    chunk_id = _add_fragment(conn, project_id, question, answer, vector)
    answer_id = conn.execute(
        """INSERT INTO answers (project_id, chunk_id, kind, lang, created_by, updated_by)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
        (project_id, chunk_id, kind, lang, user_id, user_id),
    ).fetchone()["id"]
    return get(conn, project_id, answer_id)


def update(conn, project_id: int, answer_id: int, question: str, answer: str, lang: str,
           vector: list[float], user_id: int) -> dict | None:
    """Меняет запись: прежний фрагмент заменяется новым. None — записи в проекте нет."""
    row = conn.execute("SELECT chunk_id FROM answers WHERE project_id = %s AND id = %s FOR UPDATE",
                       (project_id, answer_id)).fetchone()
    if row is None:
        return None
    chunk_id = _add_fragment(conn, project_id, question, answer, vector)
    conn.execute("UPDATE answers SET chunk_id = %s, lang = %s, updated_by = %s, updated_at = now() WHERE id = %s",
                 (chunk_id, lang, user_id, answer_id))
    conn.execute("DELETE FROM chunks WHERE id = %s", (row["chunk_id"],))
    return get(conn, project_id, answer_id)


def delete(conn, project_id: int, answer_id: int) -> bool:
    """Удаляет запись вместе с её фрагментом: со следующего вопроса модель её не находит."""
    return conn.execute(
        """DELETE FROM chunks c USING answers a
           WHERE a.id = %s AND a.project_id = %s AND c.id = a.chunk_id""",
        (answer_id, project_id),
    ).rowcount > 0
