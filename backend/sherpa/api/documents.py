"""Маршруты документов: список, загрузка в проект, удаление, просмотр фрагментов.

Читать документы может каждый, кто видит проект; добавлять и удалять — владелец.
"""
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile

from .. import config
from ..events import Emit
from ..ingest import convert, pipeline
from ..ingest.registry import REGISTRY_FILE, normalize_name, read_registry
from ..storage import documents, projects
from .auth import current_user
from .deps import connect, db, owned_or_403, project_or_404
from .errors import ApiError, language
from .schemas import document_json, source_json
from .sse import stream

router = APIRouter()


@router.get("/projects/{project_id}/documents")
def project_documents(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        project_or_404(conn, project_id, user)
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
            raise ApiError(413, "upload.too_big", limit=config.MAX_UPLOAD_MB)
        if is_registry:
            try:
                registry = target.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                raise ApiError(400, "registry.not_utf8", file=REGISTRY_FILE) from None
        else:
            saved.append((name, target))
    return sorted(saved), registry


@router.post("/projects/{project_id}/documents")
def add_documents(project_id: int, request: Request, files: list[UploadFile] = File(),
                  user: dict = Depends(current_user)):
    """Добавляет документы в проект. registry.csv среди файлов задаёт реквизиты документов."""
    if not _upload_lock.acquire(blocking=False):
        raise ApiError(409, "upload.busy")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-upload-"))
    try:
        with db() as conn:
            current = owned_or_403(conn, project_id, user)
        saved, registry_text = save_uploads(files, folder)
        registry = read_registry(registry_text) if registry_text is not None else {}
        if not saved and not registry:
            raise ApiError(400, "upload.no_documents", formats=", ".join(sorted(convert.SUPPORTED)))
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
                pipeline.add_documents(conn, embedder, current, saved, registry, emit, user["id"])
            finally:
                conn.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            _upload_lock.release()

    return stream(work, language(request))


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: dict = Depends(current_user)):
    with db() as conn:
        project_id = documents.project_of(conn, doc_id)
        # Проект документа не виден — документа для пользователя нет; виден, но не свой — отказ
        if project_id is None or projects.get(conn, project_id, user["id"]) is None:
            raise ApiError(404, "document.not_found")
        owned_or_403(conn, project_id, user)
        if not documents.delete(conn, doc_id, user["id"]):
            raise ApiError(404, "document.not_found")
    return {"ok": True}


@router.get("/documents/{doc_id}/chunks")
def document_chunks(doc_id: str, user: dict = Depends(current_user)):
    with db() as conn:
        found = documents.chunks(conn, doc_id, user["id"])
    if found is None:
        raise ApiError(404, "document.not_found")
    return found


@router.get("/chunks/{chunk_id}")
def chunk(chunk_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        row = documents.chunk(conn, chunk_id, user["id"])
    if row is None:
        raise ApiError(404, "fragment.not_found")
    return source_json(row)
