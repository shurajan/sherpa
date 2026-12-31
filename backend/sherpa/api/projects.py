"""Маршруты проектов: список, создание, переименование, удаление."""
from fastapi import APIRouter

from ..storage import projects
from .deps import db
from .errors import ApiError
from .schemas import ProjectRequest, project_json

router = APIRouter()


@router.get("/projects")
def list_projects():
    with db() as conn:
        return [project_json(p) for p in projects.list_all(conn)]


@router.post("/projects")
def create_project(req: ProjectRequest):
    with db() as conn:
        return project_json(projects.create(conn, req.name))


@router.patch("/projects/{project_id}")
def rename_project(project_id: int, req: ProjectRequest):
    with db() as conn:
        renamed = projects.rename(conn, project_id, req.name)
        if renamed is None:
            raise ApiError(404, "project.not_found")
        return project_json(renamed)


@router.delete("/projects/{project_id}")
def delete_project(project_id: int):
    with db() as conn:
        if not projects.delete(conn, project_id):
            raise ApiError(404, "project.already_deleted")
    return {"ok": True}
