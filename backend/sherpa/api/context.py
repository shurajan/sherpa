"""Маршруты контекста команды: справка о проекте и словарь терминов. Оба загружаются файлом."""
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..errors import ProjectError
from ..ingest import context as files
from ..ingest.registry import normalize_name
from ..storage import context
from .deps import db, project_or_404

router = APIRouter()

MAX_FILE_BYTES = 5 * 1024 * 1024


def read_upload(upload: UploadFile) -> bytes:
    raw = upload.file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, "Файл больше 5 МБ")
    return raw


@router.get("/projects/{project_id}/context")
def project_context(project_id: int):
    with db() as conn:
        project_or_404(conn, project_id)
        return {"note": context.note(conn, project_id), "terms": context.terms(conn, project_id)}


@router.put("/projects/{project_id}/glossary")
def upload_glossary(project_id: int, file: UploadFile = File()):
    """Заменяет словарь проекта содержимым файла."""
    try:
        rows = files.read_glossary(read_upload(file))
    except ProjectError as e:
        raise HTTPException(400, str(e))
    with db() as conn:
        project_or_404(conn, project_id)
        return {"terms": context.replace_glossary(conn, project_id, rows)}


@router.delete("/projects/{project_id}/glossary")
def delete_glossary(project_id: int):
    with db() as conn:
        project_or_404(conn, project_id)
        context.clear_glossary(conn, project_id)
    return {"ok": True}


@router.put("/projects/{project_id}/note")
def upload_note(project_id: int, file: UploadFile = File()):
    """Заменяет справку о проекте текстом из файла."""
    name = normalize_name(file.filename or "")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-note-"))
    try:
        target = folder / (name or "note")
        target.write_bytes(read_upload(file))
        try:
            text = files.read_note(target)
        except ProjectError as e:
            raise HTTPException(400, str(e))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    with db() as conn:
        project_or_404(conn, project_id)
        context.set_note(conn, project_id, text)
    return {"note": text}


@router.delete("/projects/{project_id}/note")
def delete_note(project_id: int):
    with db() as conn:
        project_or_404(conn, project_id)
        context.set_note(conn, project_id, None)
    return {"ok": True}
