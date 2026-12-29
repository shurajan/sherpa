"""HTTP-слой: маршруты принимают запрос, вызывают логику и отдают ответ. Все адреса начинаются с /api."""
from fastapi import APIRouter

from .. import config
from ..ingest import convert
from . import chat, context, conversations, documents, projects

router = APIRouter(prefix="/api")
router.include_router(projects.router)
router.include_router(documents.router)
router.include_router(context.router)
router.include_router(conversations.router)
router.include_router(chat.router)


@router.get("/info")
def info():
    return {
        "model": config.LLM_MODEL,
        "embed_model": config.EMBED_MODEL,
        "formats": sorted(convert.SUPPORTED),
    }
