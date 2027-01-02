"""HTTP-слой: маршруты принимают запрос, вызывают логику и отдают ответ. Все адреса начинаются с /api.

Без входа отвечают только адреса /api/auth. Остальные собраны в private: у него проверка сессии
стоит на всём наборе сразу, поэтому новый маршрут не может оказаться открытым по забывчивости.
"""
from fastapi import APIRouter, Depends, Request

from .. import config
from ..ingest import convert
from . import (access, answers, auth, catalog, chat, context, conversations, documents, models, personal,
               questions, spaces)
from .auth import current_user

private = APIRouter(dependencies=[Depends(current_user)])
private.include_router(spaces.router)
private.include_router(documents.router)
private.include_router(context.router)
private.include_router(conversations.router)
private.include_router(chat.router)
private.include_router(catalog.router)
private.include_router(access.router)
private.include_router(models.router)
private.include_router(answers.router)
private.include_router(questions.router)
private.include_router(personal.router)


@private.get("/info")
def info(request: Request):
    return {
        # Модель по умолчанию; какая модель отвечает в пространстве, сказано у пространства
        "model": request.app.state.models.default.title,
        "embed_model": config.EMBED_MODEL,
        "formats": sorted(convert.SUPPORTED),
        "advice": config.CATALOG_ADVICE,   # даёт ли каталог совет модели
        # За сколько последних дней считаются люди и вопросы пространства и ссылки на записи «вопрос — ответ»
        "popularity_days": config.POPULARITY_DAYS,
    }


@private.get("/me")
def me(user: dict = Depends(current_user)):
    """Кто вошёл."""
    return user


router = APIRouter(prefix="/api")
router.include_router(auth.router)
router.include_router(private)
