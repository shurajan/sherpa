"""Проекты: наборы документов. Проектов может быть несколько, поиск идёт по одному — выбранному.

Документы добавляются в проект по одному: файл -> Markdown -> фрагменты -> эмбеддинги -> PostgreSQL.
Каждый документ пишется своей транзакцией: поиск не видит наполовину загруженный документ,
а ошибка в одном файле не мешает остальным.
"""
import csv
import io
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Callable

from . import chunker, config, convert, db

REGISTRY_FILE = "registry.csv"
DOC_TYPES = ("law", "regulator_act", "internal_policy", "unknown")

Emit = Callable[[str, dict], None]


class ProjectError(Exception):
    """Ошибка в данных пользователя. Текст показывается ему как есть."""


# --- Имена файлов и реестр ---

def normalize_name(name: str) -> str:
    """Имя файла без пути, в одной форме Юникода: macOS и браузеры отдают «й» и «ё» по-разному."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return unicodedata.normalize("NFC", base).strip()


def is_document(name: str) -> bool:
    return not name.startswith(".") and Path(name).suffix.lower() in convert.SUPPORTED


def slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", name.lower()).strip("-") or "doc"


def read_registry(text: str) -> dict[str, dict]:
    """Реестр: по строке на документ, ключ — имя файла.

    Колонки: file, title, doc_type, issuer, number, edition_date. Обязательна только file.
    Значения проверяются сразу, чтобы ошибка в реестре не всплыла посреди загрузки.
    """
    reader = csv.DictReader(io.StringIO(text))
    if "file" not in (reader.fieldnames or []):
        raise ProjectError(f"В {REGISTRY_FILE} нет колонки file")
    rows: dict[str, dict] = {}
    for row in reader:
        def field(key: str) -> str:
            return (row.get(key) or "").strip()

        name = normalize_name(field("file"))
        if not name:
            continue
        doc_type = field("doc_type") or "unknown"
        if doc_type not in DOC_TYPES:
            raise ProjectError(
                f"{REGISTRY_FILE}: у файла «{name}» неизвестный тип «{doc_type}». "
                f"Допустимые значения: {', '.join(DOC_TYPES[:-1])} или пусто"
            )
        edition = None
        if field("edition_date"):
            try:
                edition = date.fromisoformat(field("edition_date"))
            except ValueError:
                raise ProjectError(
                    f"{REGISTRY_FILE}: у файла «{name}» дата редакции «{field('edition_date')}» "
                    f"не в формате ГГГГ-ММ-ДД"
                ) from None
        rows[name] = {
            "title": field("title") or None,
            "doc_type": doc_type,
            "issuer": field("issuer") or None,
            "number": field("number") or None,
            "edition_date": edition,
        }
    return rows


def describe(name: str, meta: dict | None, found_title: str | None) -> dict:
    """Реквизиты документа: из строки реестра, а чего в ней нет — по умолчанию."""
    meta = meta or {}
    return {
        "title": meta.get("title") or found_title or Path(name).stem,
        "doc_type": meta.get("doc_type") or "unknown",
        "issuer": meta.get("issuer"),
        "number": meta.get("number"),
        "edition_date": meta.get("edition_date"),
        "source_file": name,
    }


# --- Проекты ---

_SUMMARY = """SELECT p.id, p.name, p.created_at, p.embed_model,
                     (SELECT count(*) FROM documents d WHERE d.project_id = p.id) AS documents,
                     (SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.doc_id
                      WHERE d.project_id = p.id) AS chunks
              FROM projects p"""


def list_all(conn) -> list[dict]:
    return conn.execute(_SUMMARY + " ORDER BY p.created_at, p.id").fetchall()


def get(conn, project_id: int) -> dict | None:
    return conn.execute(_SUMMARY + " WHERE p.id = %s", (project_id,)).fetchone()


def clean_title(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ProjectError("Укажите название проекта")
    return name


def create(conn, name: str) -> dict:
    project_id = conn.execute(
        "INSERT INTO projects (name, embed_model) VALUES (%s, %s) RETURNING id",
        (clean_title(name), config.EMBED_MODEL),
    ).fetchone()["id"]
    return get(conn, project_id)


def rename(conn, project_id: int, name: str) -> dict | None:
    conn.execute("UPDATE projects SET name = %s WHERE id = %s", (clean_title(name), project_id))
    return get(conn, project_id)


def delete(conn, project_id: int) -> bool:
    """Удаляет проект; каскадом — его документы и фрагменты."""
    return conn.execute("DELETE FROM projects WHERE id = %s", (project_id,)).rowcount > 0


# --- Документы проекта ---

def documents(conn, project_id: int) -> list[dict]:
    return conn.execute(
        """SELECT d.id, d.title, d.doc_type, d.issuer, d.number, d.edition_date, d.source_file,
                  (SELECT count(*) FROM chunks c WHERE c.doc_id = d.id) AS chunks
           FROM documents d WHERE d.project_id = %s ORDER BY d.title, d.id""",
        (project_id,),
    ).fetchall()


def delete_document(conn, doc_id: str) -> bool:
    return conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,)).rowcount > 0


def _new_id(conn, project_id: int, name: str) -> str:
    """Идентификатор документа, уникальный во всей базе: в разных проектах бывают одинаковые файлы."""
    base = f"p{project_id}-{slug(name)}"
    candidate, n = base, 2
    while conn.execute("SELECT 1 FROM documents WHERE id = %s", (candidate,)).fetchone():
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def add_documents(conn, embed_client, project: dict, files: list[tuple[str, Path]],
                  registry: dict[str, dict], emit: Emit) -> None:
    """Добавляет документы в проект. files — пары (имя файла, путь на диске).

    Файл с именем уже загруженного документа заменяет его. Ошибка в файле сообщается
    событием file_error и не прерывает остальные. conn должен быть в режиме autocommit:
    тогда каждый документ — отдельная транзакция.
    """
    if project["embed_model"] != config.EMBED_MODEL:
        raise ProjectError(
            f"Проект создан с моделью эмбеддингов «{project['embed_model']}», а сейчас задана "
            f"«{config.EMBED_MODEL}». Векторы разных моделей несравнимы: создайте новый проект."
        )
    project_id = project["id"]
    seen: set[str] = set()
    added = replaced = failed = 0

    def fail(name: str, message: str) -> None:
        nonlocal failed
        failed += 1
        emit("file_error", {"name": name, "message": message})

    for index, (name, path) in enumerate(files, 1):
        emit("file_start", {"name": name, "index": index, "total": len(files)})
        if name in seen:
            fail(name, "в наборе два файла с таким именем — загружен первый")
            continue
        seen.add(name)
        try:
            found_title, chunks = chunker.split(convert.to_markdown(path))
        except Exception as e:
            # В тексте ошибки библиотеки — путь временной копии; пользователю нужно имя файла
            fail(name, f"не удалось прочитать: {str(e).replace(str(path), name)}")
            continue
        if not chunks:
            fail(name, "в файле нет текста (скан без текстового слоя?)")
            continue
        doc = describe(name, registry.get(name), found_title)

        # В текст для эмбеддинга добавляем название документа и путь:
        # вырванный из контекста пункт ищется плохо
        inputs = [f"{doc['title']}. {c.path}\n{c.text}" for c in chunks]
        done = 0

        def on_batch(count: int) -> None:
            nonlocal done
            done += count
            emit("embedding", {"name": name, "done": done, "total": len(inputs)})

        vectors = db.embed(
            embed_client, inputs, on_batch=on_batch,
            on_wait=lambda s: emit("notice", {"message": f"Лимит запросов к API: пауза {s} с, затем повтор…"}),
        )

        with conn.transaction():
            old = conn.execute(
                "DELETE FROM documents WHERE project_id = %s AND normalize(source_file, NFC) = %s RETURNING id",
                (project_id, name),
            ).fetchall()
            doc_id = _new_id(conn, project_id, name)
            conn.execute(
                """INSERT INTO documents (id, project_id, title, doc_type, issuer, number, edition_date, source_file)
                   VALUES (%(id)s, %(project_id)s, %(title)s, %(doc_type)s, %(issuer)s, %(number)s,
                           %(edition_date)s, %(source_file)s)""",
                {**doc, "id": doc_id, "project_id": project_id},
            )
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO chunks (doc_id, seq, section, path, text, doc_type, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                    [(doc_id, seq, c.section, c.path, c.text, doc["doc_type"], db.to_pgvector(v))
                     for seq, (c, v) in enumerate(zip(chunks, vectors, strict=True))],
                )
        if old:
            replaced += 1
        else:
            added += 1
        emit("file_done", {"name": name, "chunks": len(chunks), "replaced": bool(old),
                           "in_registry": name in registry})

    # Строки реестра про документы, загруженные раньше: обновляем их реквизиты
    updated = apply_registry(conn, project_id, {n: m for n, m in registry.items() if n not in seen})
    emit("done", {"added": added, "replaced": replaced, "failed": failed, "updated": updated})


def apply_registry(conn, project_id: int, registry: dict[str, dict]) -> int:
    """Обновляет реквизиты уже загруженных документов по строкам реестра. Возвращает число документов."""
    updated = 0
    for name, meta in registry.items():
        with conn.transaction():
            rows = conn.execute(
                """UPDATE documents
                   SET title = coalesce(%(title)s, title), doc_type = %(doc_type)s, issuer = %(issuer)s,
                       number = %(number)s, edition_date = %(edition_date)s
                   WHERE project_id = %(project_id)s AND normalize(source_file, NFC) = %(name)s
                   RETURNING id""",
                {**meta, "project_id": project_id, "name": name},
            ).fetchall()
            for row in rows:
                # Тип дублируется во фрагментах для фильтра поиска без join
                conn.execute("UPDATE chunks SET doc_type = %s WHERE doc_id = %s", (meta["doc_type"], row["id"]))
            updated += len(rows)
    return updated
