"""Маршруты документов: список, загрузка в проект, удаление, просмотр фрагментов."""
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from .. import config
from ..errors import ProjectError
from ..events import Emit
from ..ingest import convert, pipeline
from ..ingest.registry import REGISTRY_FILE, normalize_name, read_registry
from ..storage import documents
from .deps import connect, db, project_or_404
from .schemas import document_json, source_json
from .sse import stream

router = APIRouter()


@router.get("/projects/{project_id}/documents")
def project_documents(project_id: int):
    with db() as conn:
        project_or_404(conn, project_id)
        return [document_json(d) for d in documents.list_for_project(conn, project_id)]


# Эмбеддинги упираются в лимит частоты API, поэтому загрузка одновременно идёт только одна
_upload_lock = threading.Lock()


def save_uploads(files: list[UploadFile], folder: Path) -> tuple[list[tuple[str, Path]], str | None]:
    """Кладёт документы во временную папку. Возвращает (документы, текст registry.csv или None)."""
    saved: list[tuple[str, Path]] = []
    registry: str | None = None
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    for index, upload in enumerate(files):
        name = normalize_name(upload.filename or "")
        is_registry = name.lower() == REGISTRY_FILE
        if not is_registry and not convert.is_document(name):
            continue   # посторонние файлы папки (.DS_Store, картинки) молча пропускаем
        target = folder / str(index) / name   # своя папка на файл: имена из разных подпапок могут совпадать
        target.parent.mkdir()
        with target.open("wb") as out:
            shutil.copyfileobj(upload.file, out)
        size += target.stat().st_size
        if size > limit:
            raise HTTPException(413, f"Файлы больше {config.MAX_UPLOAD_MB} МБ за одну загрузку (MAX_UPLOAD_MB)")
        if is_registry:
            try:
                registry = target.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                raise HTTPException(400, f"{REGISTRY_FILE} должен быть в кодировке UTF-8")
        else:
            saved.append((name, target))
    return sorted(saved), registry


@router.post("/projects/{project_id}/documents")
def add_documents(project_id: int, request: Request, files: list[UploadFile] = File()):
    """Добавляет документы в проект. registry.csv среди файлов задаёт реквизиты документов."""
    if not _upload_lock.acquire(blocking=False):
        raise HTTPException(409, "Уже идёт загрузка документов. Дождитесь её окончания.")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-upload-"))
    try:
        with db() as conn:
            current = project_or_404(conn, project_id)
        saved, registry_text = save_uploads(files, folder)
        try:
            registry = read_registry(registry_text) if registry_text is not None else {}
        except ProjectError as e:
            raise HTTPException(400, str(e))
        if not saved and not registry:
            formats = ", ".join(sorted(convert.SUPPORTED))
            raise HTTPException(400, f"Среди файлов нет документов. Поддерживаются: {formats}")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        _upload_lock.release()
        raise
    embedder = request.app.state.embedder

    def work(emit: Emit) -> None:
        try:
            conn = connect()
            conn.autocommit = True   # каждый документ — своя транзакция
            try:
                pipeline.add_documents(conn, embedder, current, saved, registry, emit)
            finally:
                conn.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            _upload_lock.release()

    return stream(work)


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    with db() as conn:
        if not documents.delete(conn, doc_id):
            raise HTTPException(404, "Документ не найден: возможно, он уже удалён")
    return {"ok": True}


@router.get("/documents/{doc_id}/chunks")
def document_chunks(doc_id: str):
    with db() as conn:
        return documents.chunks(conn, doc_id)


@router.get("/chunks/{chunk_id}")
def chunk(chunk_id: int):
    with db() as conn:
        row = documents.chunk(conn, chunk_id)
    if row is None:
        raise HTTPException(404, "Фрагмент не найден")
    return source_json(row)
