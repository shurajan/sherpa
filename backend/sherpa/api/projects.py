"""Маршруты проектов: список видимых, создание, переименование, удаление. Менять проект может владелец."""
from fastapi import APIRouter, Depends, Request

from ..storage import projects
from .auth import current_user
from .deps import db, owned_or_403
from .errors import ApiError
from .schemas import ProjectRequest, project_json

router = APIRouter()


@router.get("/projects")
def list_projects(request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        return [project_json(p, request.app.state.models) for p in projects.list_for(conn, user["id"])]


@router.post("/projects")
def create_project(req: ProjectRequest, request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        return project_json(projects.create(conn, req.name, user["id"]), request.app.state.models)


@router.patch("/projects/{project_id}")
def rename_project(project_id: int, req: ProjectRequest, request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, project_id, user)
        renamed = projects.rename(conn, project_id, req.name, user["id"])
        if renamed is None:
            raise ApiError(404, "project.not_found")
        return project_json(renamed, request.app.state.models)


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if not projects.delete(conn, project_id, user["id"]):
            raise ApiError(404, "project.already_deleted")
    return {"ok": True}
