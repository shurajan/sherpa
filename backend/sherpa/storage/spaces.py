"""Пространства в базе. Пространство — набор документов; удаление пространства каскадом удаляет документы и фрагменты.

У пространства два вида людей (space_people): владельцы — им можно всё — и пользователи, которые
спрашивают и оценивают ответы. Кому пространство видно, решает audience. Оба условия доступа записаны
здесь один раз — VISIBLE и OWNED; их же используют запросы к документам, диалогам и каталогу,
поэтому правило доступа меняется в одном месте.
"""
from .. import config
from ..errors import SpaceError
from .questions import WAITING

AUDIENCES = ("private", "listed", "all")

# Пользователь %(user)s — владелец пространства p
OWNED = """EXISTS (SELECT 1 FROM space_people m
                   WHERE m.space_id = p.id AND m.user_id = %(user)s AND m.role = 'owner')"""

# Пространство p видно пользователю %(user)s: оно открыто всем, либо человек — владелец,
# либо пространство открыто названным людям и человек среди них
VISIBLE = """(p.audience = 'all'
              OR EXISTS (SELECT 1 FROM space_people m
                         WHERE m.space_id = p.id AND m.user_id = %(user)s
                           AND (m.role = 'owner' OR p.audience = 'listed')))"""

# Тип служебного документа пространства: его фрагменты — записи «вопрос — ответ» (storage.answers).
# Это не загруженный документ: в списках и счётчиках документов его нет.
ANSWERS_DOC = "space_answer"
# Документ d загружен человеком
UPLOADED = f"d.doc_type <> '{ANSWERS_DOC}'"

# documents и chunks — загруженные документы и их фрагменты, answers — записи «вопрос — ответ».
# unanswered — сколько вопросов владельцам ждут ответа; пользователю пространства число не сообщается
_SUMMARY = f"""SELECT p.id, p.name, p.created_at, p.embed_model, p.llm_model, p.audience,
                      CASE WHEN {OWNED} THEN 'owner' ELSE 'user' END AS role,
                      (SELECT count(*) FROM documents d WHERE d.space_id = p.id AND {UPLOADED}) AS documents,
                      (SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.doc_id
                       WHERE d.space_id = p.id AND {UPLOADED}) AS chunks,
                      (SELECT count(*) FROM answers a WHERE a.space_id = p.id) AS answers,
                      CASE WHEN {OWNED} THEN (SELECT count(*) FROM owner_questions q
                                              WHERE q.space_id = p.id AND {WAITING}) ELSE 0 END AS unanswered
               FROM spaces p"""


def list_for(conn, user_id: int) -> list[dict]:
    """Пространства, которые пользователь видит: свои и открытые ему. role — кто он в каждом."""
    return conn.execute(f"{_SUMMARY} WHERE {VISIBLE} ORDER BY p.created_at, p.id", {"user": user_id}).fetchall()


def get(conn, space_id: int, user_id: int) -> dict | None:
    """Пространство, если пользователь его видит. Недоступное пространство для него не существует."""
    return conn.execute(f"{_SUMMARY} WHERE p.id = %(id)s AND {VISIBLE}",
                        {"id": space_id, "user": user_id}).fetchone()


def totals(conn) -> dict:
    """Сколько всего пространств и фрагментов в базе — для строки при запуске сервера."""
    return conn.execute("SELECT (SELECT count(*) FROM spaces) AS spaces, "
                        "(SELECT count(*) FROM chunks) AS chunks").fetchone()


def clean_title(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise SpaceError("space.no_name")
    return name


def create(conn, name: str, user_id: int) -> dict:
    """Новое пространство — личное; создавший становится его первым владельцем."""
    space_id = conn.execute(
        "INSERT INTO spaces (created_by, name, embed_model) VALUES (%s, %s, %s) RETURNING id",
        (user_id, clean_title(name), config.EMBED_MODEL),
    ).fetchone()["id"]
    conn.execute("INSERT INTO space_people (space_id, user_id, role, added_by) VALUES (%s, %s, 'owner', %s)",
                 (space_id, user_id, user_id))
    return get(conn, space_id, user_id)


def rename(conn, space_id: int, name: str, user_id: int) -> dict | None:
    """Переименовывает пространство, если пользователь — владелец. Вектор описания не пересчитывается:
    название — малая его часть, а строка для поиска по словам обновляется сама."""
    conn.execute(f"UPDATE spaces p SET name = %(name)s WHERE p.id = %(id)s AND {OWNED}",
                 {"name": clean_title(name), "id": space_id, "user": user_id})
    return get(conn, space_id, user_id)


def delete(conn, space_id: int, user_id: int) -> bool:
    """Удаляет пространство владельца; каскадом — его документы с фрагментами, диалоги, словарь и людей."""
    return conn.execute(f"DELETE FROM spaces p WHERE p.id = %(id)s AND {OWNED}",
                        {"id": space_id, "user": user_id}).rowcount > 0


def touch_documents(conn, space_id: int) -> None:
    """Отмечает, что состав документов изменился: дата видна на карточке пространства в каталоге."""
    conn.execute("UPDATE spaces SET docs_changed_at = now() WHERE id = %s", (space_id,))


def split_examples(text: str) -> list[str]:
    return [line for line in text.split("\n") if line]


def documents_since(conn, space_id: int, moment) -> int:
    """Сколько документов добавлено в пространство после этого момента; момента нет — ноль."""
    if moment is None:
        return 0
    row = conn.execute("SELECT count(*) AS n FROM documents WHERE space_id = %s AND added_at > %s AND doc_type <> 'space_answer'",
                       (space_id, moment)).fetchone()
    return row["n"]


def about(conn, space_id: int) -> dict:
    """Описание пространства для каталога: текст, примеры вопросов, кому открыто, кто и когда менял."""
    row = conn.execute(
        """SELECT p.description, p.examples, p.audience, p.about_at, u.name AS about_by,
                  p.about_embedding IS NOT NULL AND p.about_embed_model = %s AS by_meaning
           FROM spaces p LEFT JOIN users u ON u.id = p.about_by WHERE p.id = %s""",
        (config.EMBED_MODEL, space_id),
    ).fetchone()
    return {**row, "examples": split_examples(row["examples"])}


def about_text(name: str, description: str, examples: list[str]) -> str:
    """Текст, по которому пространство находят по смыслу: название, описание и примеры вопросов."""
    return "\n".join([name, description, *examples]).strip()


def set_about(conn, space_id: int, description: str, examples: list[str], vector: str | None,
              user_id: int) -> None:
    """Сохраняет описание. vector — его эмбеддинг в виде pgvector; None — сервис эмбеддингов не ответил,
    и до следующего сохранения пространство ищется только по словам."""
    conn.execute(
        """UPDATE spaces SET description = %s, examples = %s, about_embedding = %s::vector,
                               about_embed_model = %s, about_by = %s, about_at = now()
           WHERE id = %s""",
        (description, "\n".join(examples), vector, config.EMBED_MODEL if vector else None, user_id, space_id),
    )


def set_audience(conn, space_id: int, audience: str) -> None:
    conn.execute("UPDATE spaces SET audience = %s WHERE id = %s", (audience, space_id))


def set_model(conn, space_id: int, model_id: str) -> None:
    """Модель пространства — идентификатор из каталога моделей. Пусто — модель по умолчанию."""
    conn.execute("UPDATE spaces SET llm_model = %s WHERE id = %s", (model_id, space_id))
