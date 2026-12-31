"""Маршруты контекста команды: справка о проекте и словарь терминов. Оба загружаются файлом."""
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile

from ..ingest import context as files
from ..ingest.registry import normalize_name
from ..storage import context
from .auth import current_user
from .deps import db, project_or_404
from .errors import ApiError

router = APIRouter()

MAX_FILE_MB = 5
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024


def read_upload(upload: UploadFile) -> bytes:
    raw = upload.file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ApiError(413, "context.file_too_big", limit=MAX_FILE_MB)
    return raw


@router.get("/projects/{project_id}/context")
def project_context(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        project_or_404(conn, project_id, user)
        return {"note": context.note(conn, project_id), "terms": context.terms(conn, project_id)}


@router.put("/projects/{project_id}/glossary")
def upload_glossary(project_id: int, file: UploadFile = File(), user: dict = Depends(current_user)):
    """Заменяет словарь проекта содержимым файла."""
    rows = files.read_glossary(read_upload(file))
    with db() as conn:
        project_or_404(conn, project_id, user)
        return {"terms": context.replace_glossary(conn, project_id, rows)}


@router.delete("/projects/{project_id}/glossary")
def delete_glossary(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        project_or_404(conn, project_id, user)
        context.clear_glossary(conn, project_id)
    return {"ok": True}


@router.put("/projects/{project_id}/note")
def upload_note(project_id: int, file: UploadFile = File(), user: dict = Depends(current_user)):
    """Заменяет справку о проекте текстом из файла."""
    name = normalize_name(file.filename or "")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-note-"))
    try:
        target = folder / (name or "note")
        target.write_bytes(read_upload(file))
        text = files.read_note(target)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    with db() as conn:
        project_or_404(conn, project_id, user)
        context.set_note(conn, project_id, text)
    return {"note": text}


@router.delete("/projects/{project_id}/note")
def delete_note(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        project_or_404(conn, project_id, user)
        context.set_note(conn, project_id, None)
    return {"ok": True}
