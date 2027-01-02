"""Маршруты личного контекста: что человек сообщил о себе для вопросов в одном пространстве.

Читает и меняет его только сам человек; задать его может каждый, кто видит пространство.
Контекст по умолчанию — заготовка в настройках человека: к вопросам он сам не прикладывается.
"""
from fastapi import APIRouter, Depends

from ..storage import personal
from .auth import current_user
from .deps import db, space_or_404
from .schemas import PersonalContextRequest

router = APIRouter()


@router.get("/spaces/{space_id}/personal-context")
def read_personal_context(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        space_or_404(conn, space_id, user)
        return {"text": personal.get(conn, space_id, user["id"]) or "", "limit": personal.PERSONAL_MAX}


@router.put("/spaces/{space_id}/personal-context")
def write_personal_context(space_id: int, req: PersonalContextRequest, user: dict = Depends(current_user)):
    """Сохраняет личный контекст; пустой текст его убирает. Действует со следующего вопроса."""
    text = personal.clean(req.text)
    with db() as conn:
        space_or_404(conn, space_id, user)
        personal.put(conn, space_id, user["id"], text)
        return {"text": text, "limit": personal.PERSONAL_MAX}


@router.get("/personal-context")
def read_default_context(user: dict = Depends(current_user)):
    """Контекст по умолчанию из настроек человека."""
    with db() as conn:
        return {"text": personal.get_default(conn, user["id"]) or "", "limit": personal.PERSONAL_MAX}


@router.put("/personal-context")
def write_default_context(req: PersonalContextRequest, user: dict = Depends(current_user)):
    """Сохраняет контекст по умолчанию; пустой текст его убирает. Контексты пространств от этого не меняются."""
    text = personal.clean(req.text)
    with db() as conn:
        personal.put_default(conn, user["id"], text)
        return {"text": text, "limit": personal.PERSONAL_MAX}
