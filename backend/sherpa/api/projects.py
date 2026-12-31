"""Маршруты проектов: список, создание, переименование, удаление."""
from fastapi import APIRouter, Depends

from ..storage import projects
from .auth import current_user
from .deps import db
from .errors import ApiError
from .schemas import ProjectRequest, project_json

router = APIRouter()


@router.get("/projects")
def list_projects(user: dict = Depends(current_user)):
    with db() as conn:
        return [project_json(p) for p in projects.list_for(conn, user["id"])]


@router.post("/projects")
def create_project(req: ProjectRequest, user: dict = Depends(current_user)):
    with db() as conn:
        return project_json(projects.create(conn, req.name, user["id"]))


@router.patch("/projects/{project_id}")
def rename_project(project_id: int, req: ProjectRequest, user: dict = Depends(current_user)):
    with db() as conn:
        renamed = projects.rename(conn, project_id, req.name, user["id"])
        if renamed is None:
            raise ApiError(404, "project.not_found")
        return project_json(renamed)


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        if not projects.delete(conn, project_id, user["id"]):
            raise ApiError(404, "project.already_deleted")
    return {"ok": True}
