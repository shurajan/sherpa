"""Маршруты контекста команды: справка о пространстве и словарь терминов. Оба загружаются файлом.

Контекст — подсказка модели, а не документ: его видят и меняют только владельцы пространства.
"""
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile

from ..ingest import context as files
from ..ingest.registry import normalize_name
from ..storage import context
from .auth import current_user
from .deps import db, owned_or_403
from .errors import ApiError

router = APIRouter()

MAX_FILE_MB = 5
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024


def read_upload(upload: UploadFile) -> bytes:
    raw = upload.file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ApiError(413, "context.file_too_big", limit=MAX_FILE_MB)
    return raw


@router.get("/spaces/{space_id}/context")
def space_context(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        changes = context.changes(conn, space_id)
        return {
            "note": context.note(conn, space_id),
            "terms": context.terms(conn, space_id),
            "note_by": changes["note_by"],
            "note_at": changes["note_at"].isoformat() if changes["note_at"] else None,
            "glossary_by": changes["glossary_by"],
            "glossary_at": changes["glossary_at"].isoformat() if changes["glossary_at"] else None,
        }


@router.put("/spaces/{space_id}/glossary")
def upload_glossary(space_id: int, file: UploadFile = File(), user: dict = Depends(current_user)):
    """Заменяет словарь пространства содержимым файла."""
    rows = files.read_glossary(read_upload(file))
    with db() as conn:
        owned_or_403(conn, space_id, user)
        return {"terms": context.replace_glossary(conn, space_id, rows, user["id"])}


@router.delete("/spaces/{space_id}/glossary")
def delete_glossary(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        context.clear_glossary(conn, space_id, user["id"])
    return {"ok": True}


@router.put("/spaces/{space_id}/note")
def upload_note(space_id: int, file: UploadFile = File(), user: dict = Depends(current_user)):
    """Заменяет справку о пространстве текстом из файла."""
    name = normalize_name(file.filename or "")
    folder = Path(tempfile.mkdtemp(prefix="sherpa-note-"))
    try:
        target = folder / (name or "note")
        target.write_bytes(read_upload(file))
        text = files.read_note(target)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    with db() as conn:
        owned_or_403(conn, space_id, user)
        context.set_note(conn, space_id, text, user["id"])
    return {"note": text}


@router.delete("/spaces/{space_id}/note")
def delete_note(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        context.set_note(conn, space_id, None, user["id"])
    return {"ok": True}
