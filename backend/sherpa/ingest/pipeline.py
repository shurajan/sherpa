"""Загрузка документов в проект: файл -> Markdown -> фрагменты -> эмбеддинги -> PostgreSQL.

Документы обрабатываются по одному, и каждый пишется своей транзакцией: поиск не видит
наполовину загруженный документ, а ошибка в одном файле не мешает остальным.
"""
from pathlib import Path

from .. import config, llm
from ..errors import ProjectError
from ..events import Emit
from ..storage import documents
from ..texts import Text
from . import chunker, convert, language
from .registry import describe


def add_documents(conn, embed_client, project: dict, files: list[tuple[str, Path]],
                  registry: dict[str, dict], emit: Emit, user_id: int | None = None) -> None:
    """Добавляет документы в проект. files — пары (имя файла, путь на диске), user_id — кто загружает.

    Файл с именем уже загруженного документа заменяет его. Ошибка в файле сообщается
    событием file_error и не прерывает остальные. conn должен быть в режиме autocommit:
    тогда каждый документ — отдельная транзакция.
    """
    if project["embed_model"] != config.EMBED_MODEL:
        raise ProjectError("project.embed_mismatch_upload", was=project["embed_model"], now=config.EMBED_MODEL)
    project_id = project["id"]
    seen: set[str] = set()
    added = replaced = failed = 0

    def fail(name: str, message: Text) -> None:
        nonlocal failed
        failed += 1
        emit("file_error", {"name": name, "message": message})

    for index, (name, path) in enumerate(files, 1):
        emit("file_start", {"name": name, "index": index, "total": len(files)})
        if name in seen:
            fail(name, Text("upload.duplicate_name"))
            continue
        seen.add(name)
        try:
            markdown = convert.to_markdown(path)
            # Язык из реестра важнее определённого по тексту: от него зависят правила нарезки
            lang = (registry.get(name) or {}).get("lang") or language.detect(markdown)
            found_title, chunks = chunker.split(markdown, lang)
        except ProjectError as e:
            fail(name, Text("upload.unreadable", reason=e.text))
            continue
        except Exception as e:
            # В тексте ошибки библиотеки — путь временной копии; пользователю нужно имя файла
            fail(name, Text("upload.unreadable", reason=str(e).replace(str(path), name)))
            continue
        if not chunks:
            fail(name, Text("upload.no_text"))
            continue
        doc = describe(name, registry.get(name), found_title, lang)

        # В текст для эмбеддинга добавляем название документа и путь:
        # вырванный из контекста пункт ищется плохо
        inputs = [f"{doc['title']}. {c.path}\n{c.text}" for c in chunks]
        done = 0

        def on_batch(count: int) -> None:
            nonlocal done
            done += count
            emit("embedding", {"name": name, "done": done, "total": len(inputs)})

        vectors = llm.embed(
            embed_client, inputs, on_batch=on_batch,
            on_wait=lambda s: emit("notice", {"message": Text("llm.rate_pause", seconds=s)}),
        )

        was_replaced = documents.save(conn, project_id, doc, chunks, vectors, user_id)
        if was_replaced:
            replaced += 1
        else:
            added += 1
        emit("file_done", {"name": name, "chunks": len(chunks), "replaced": was_replaced,
                           "in_registry": name in registry, "lang": doc["lang"]})

    # Строки реестра про документы, загруженные раньше: обновляем их реквизиты
    updated = apply_registry(conn, project_id, {n: m for n, m in registry.items() if n not in seen})
    emit("done", {"added": added, "replaced": replaced, "failed": failed, "updated": updated})


def apply_registry(conn, project_id: int, registry: dict[str, dict]) -> int:
    """Обновляет реквизиты уже загруженных документов по строкам реестра. Возвращает число документов."""
    return sum(documents.update_metadata(conn, project_id, name, meta) for name, meta in registry.items())
