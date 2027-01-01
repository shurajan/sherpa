"""Маршруты моделей: каталог, модель проекта и проверка модели. Выбирает модель владелец проекта."""
from fastapi import APIRouter, Depends, Request

from ..rag import probe
from ..storage import projects, query_log
from .auth import current_user
from .deps import db, owned_or_403
from .errors import ApiError, language
from .schemas import ModelRequest, project_json

router = APIRouter()


def model_json(model) -> dict:
    """Модель каталога для интерфейса: без адреса сервера и ключа."""
    return {"id": model.id, "title": model.title, "description": model.description}


@router.get("/models")
def list_models(request: Request):
    """Каталог моделей: из него владельцы выбирают модель проекта."""
    catalog = request.app.state.models
    return {"default": catalog.default.id, "models": [model_json(model) for model in catalog]}


@router.get("/projects/{project_id}/models")
def project_models(project_id: int, request: Request, user: dict = Depends(current_user)):
    """Каталог глазами проекта: какая модель выбрана, сколько ответов дала каждая и сколько из них
    люди передали владельцам — числа, без вопросов."""
    catalog = request.app.state.models
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        stats = {row["llm_model"]: row for row in query_log.model_stats(conn, project_id)}
    empty = {"answers": 0, "asked": 0}
    return {
        "current": catalog.resolve(current["llm_model"]).id,
        "default": catalog.default.id,
        # Проект выбирал модель, которой в каталоге больше нет: отвечает модель по умолчанию
        "lost": current["llm_model"] if catalog.lost(current["llm_model"]) else None,
        "models": [{**model_json(model),
                    **{name: stats.get(model.id, empty)[name] for name in empty}} for model in catalog],
    }


@router.put("/projects/{project_id}/model")
def set_model(project_id: int, req: ModelRequest, request: Request, user: dict = Depends(current_user)):
    """Выбирает модель проекта. Действует со следующего вопроса — для всех, кто спрашивает в проекте."""
    catalog = request.app.state.models
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if catalog.get(req.model) is None:
            raise ApiError(400, "model.unknown")
        projects.set_model(conn, project_id, req.model)
        return project_json(projects.get(conn, project_id, user["id"]), catalog)


@router.post("/projects/{project_id}/model/check")
def check_model(project_id: int, req: ModelRequest, request: Request, user: dict = Depends(current_user)):
    """Проверяет, умеет ли модель вызывать инструменты: один короткий запрос. Проверять может владелец
    проекта — у облачной модели это платный вызов."""
    catalog = request.app.state.models
    with db() as conn:
        owned_or_403(conn, project_id, user)
    if catalog.get(req.model) is None:
        raise ApiError(400, "model.unknown")
    found = probe.check(catalog.bound(req.model))
    return {"ok": found.ok, "seconds": round(found.seconds, 1),
            "problem": found.problem.render(language(request)) if found.problem else None}
