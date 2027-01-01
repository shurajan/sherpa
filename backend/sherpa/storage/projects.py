"""Проекты в базе. Проект — набор документов; удаление проекта каскадом удаляет документы и фрагменты.

У проекта два вида людей (project_people): владельцы — им можно всё — и пользователи, которые
спрашивают и оценивают ответы. Кому проект виден, решает audience. Оба условия доступа записаны
здесь один раз — VISIBLE и OWNED; их же используют запросы к документам, диалогам и каталогу,
поэтому правило доступа меняется в одном месте.
"""
from .. import config
from ..errors import ProjectError
from .query_log import WAITING

AUDIENCES = ("private", "listed", "all")

# Пользователь %(user)s — владелец проекта p
OWNED = """EXISTS (SELECT 1 FROM project_people m
                   WHERE m.project_id = p.id AND m.user_id = %(user)s AND m.role = 'owner')"""

# Проект p виден пользователю %(user)s: он открыт всем, либо человек — владелец,
# либо проект открыт названным людям и человек среди них
VISIBLE = """(p.audience = 'all'
              OR EXISTS (SELECT 1 FROM project_people m
                         WHERE m.project_id = p.id AND m.user_id = %(user)s
                           AND (m.role = 'owner' OR p.audience = 'listed')))"""

# Тип служебного документа проекта: его фрагменты — записи «вопрос — ответ» (storage.answers).
# Это не загруженный документ: в списках и счётчиках документов его нет.
ANSWERS_DOC = "project_answer"
# Документ d загружен человеком
UPLOADED = f"d.doc_type <> '{ANSWERS_DOC}'"

# documents и chunks — загруженные документы и их фрагменты, answers — записи «вопрос — ответ».
# unanswered — сколько вопросов без ответа ждут владельца; пользователю проекта число не сообщается
_SUMMARY = f"""SELECT p.id, p.name, p.created_at, p.embed_model, p.llm_model, p.audience,
                      CASE WHEN {OWNED} THEN 'owner' ELSE 'user' END AS role,
                      (SELECT count(*) FROM documents d WHERE d.project_id = p.id AND {UPLOADED}) AS documents,
                      (SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.doc_id
                       WHERE d.project_id = p.id AND {UPLOADED}) AS chunks,
                      (SELECT count(*) FROM answers a WHERE a.project_id = p.id) AS answers,
                      CASE WHEN {OWNED} THEN (SELECT count(*) FROM query_log q
                                              WHERE q.project_id = p.id AND {WAITING}) ELSE 0 END AS unanswered
               FROM projects p"""


def list_for(conn, user_id: int) -> list[dict]:
    """Проекты, которые пользователь видит: свои и открытые ему. role — кто он в каждом."""
    return conn.execute(f"{_SUMMARY} WHERE {VISIBLE} ORDER BY p.created_at, p.id", {"user": user_id}).fetchall()


def get(conn, project_id: int, user_id: int) -> dict | None:
    """Проект, если пользователь его видит. Недоступный проект для него не существует."""
    return conn.execute(f"{_SUMMARY} WHERE p.id = %(id)s AND {VISIBLE}",
                        {"id": project_id, "user": user_id}).fetchone()


def totals(conn) -> dict:
    """Сколько всего проектов и фрагментов в базе — для строки при запуске сервера."""
    return conn.execute("SELECT (SELECT count(*) FROM projects) AS projects, "
                        "(SELECT count(*) FROM chunks) AS chunks").fetchone()


def clean_title(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ProjectError("project.no_name")
    return name


def create(conn, name: str, user_id: int) -> dict:
    """Новый проект — личный; создавший становится его первым владельцем."""
    project_id = conn.execute(
        "INSERT INTO projects (created_by, name, embed_model) VALUES (%s, %s, %s) RETURNING id",
        (user_id, clean_title(name), config.EMBED_MODEL),
    ).fetchone()["id"]
    conn.execute("INSERT INTO project_people (project_id, user_id, role, added_by) VALUES (%s, %s, 'owner', %s)",
                 (project_id, user_id, user_id))
    return get(conn, project_id, user_id)


def rename(conn, project_id: int, name: str, user_id: int) -> dict | None:
    """Переименовывает проект, если пользователь — владелец. Вектор описания не пересчитывается:
    название — малая его часть, а строка для поиска по словам обновляется сама."""
    conn.execute(f"UPDATE projects p SET name = %(name)s WHERE p.id = %(id)s AND {OWNED}",
                 {"name": clean_title(name), "id": project_id, "user": user_id})
    return get(conn, project_id, user_id)


def delete(conn, project_id: int, user_id: int) -> bool:
    """Удаляет проект владельца; каскадом — его документы с фрагментами, диалоги, словарь и людей."""
    return conn.execute(f"DELETE FROM projects p WHERE p.id = %(id)s AND {OWNED}",
                        {"id": project_id, "user": user_id}).rowcount > 0


def touch_documents(conn, project_id: int) -> None:
    """Отмечает, что состав документов изменился: дата видна на карточке проекта в каталоге."""
    conn.execute("UPDATE projects SET docs_changed_at = now() WHERE id = %s", (project_id,))


def split_examples(text: str) -> list[str]:
    return [line for line in text.split("\n") if line]


def about(conn, project_id: int) -> dict:
    """Описание проекта для каталога: текст, примеры вопросов, кому открыт, кто и когда менял."""
    row = conn.execute(
        """SELECT p.description, p.examples, p.audience, p.about_at, u.name AS about_by,
                  p.about_embedding IS NOT NULL AND p.about_embed_model = %s AS by_meaning
           FROM projects p LEFT JOIN users u ON u.id = p.about_by WHERE p.id = %s""",
        (config.EMBED_MODEL, project_id),
    ).fetchone()
    return {**row, "examples": split_examples(row["examples"])}


def about_text(name: str, description: str, examples: list[str]) -> str:
    """Текст, по которому проект находят по смыслу: название, описание и примеры вопросов."""
    return "\n".join([name, description, *examples]).strip()


def set_about(conn, project_id: int, description: str, examples: list[str], vector: str | None,
              user_id: int) -> None:
    """Сохраняет описание. vector — его эмбеддинг в виде pgvector; None — сервис эмбеддингов не ответил,
    и до следующего сохранения проект ищется только по словам."""
    conn.execute(
        """UPDATE projects SET description = %s, examples = %s, about_embedding = %s::vector,
                               about_embed_model = %s, about_by = %s, about_at = now()
           WHERE id = %s""",
        (description, "\n".join(examples), vector, config.EMBED_MODEL if vector else None, user_id, project_id),
    )


def set_audience(conn, project_id: int, audience: str) -> None:
    conn.execute("UPDATE projects SET audience = %s WHERE id = %s", (audience, project_id))


def set_model(conn, project_id: int, model_id: str) -> None:
    """Модель проекта — идентификатор из каталога моделей. Пусто — модель по умолчанию."""
    conn.execute("UPDATE projects SET llm_model = %s WHERE id = %s", (model_id, project_id))
