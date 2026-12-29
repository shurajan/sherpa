"""Маршруты проектов: список, создание, переименование, удаление."""
from fastapi import APIRouter, HTTPException

from ..errors import ProjectError
from ..storage import projects
from .deps import db
from .schemas import ProjectRequest, project_json

router = APIRouter()


@router.get("/projects")
def list_projects():
    with db() as conn:
        return [project_json(p) for p in projects.list_all(conn)]


@router.post("/projects")
def create_project(req: ProjectRequest):
    with db() as conn:
        try:
            return project_json(projects.create(conn, req.name))
        except ProjectError as e:
            raise HTTPException(400, str(e))


@router.patch("/projects/{project_id}")
def rename_project(project_id: int, req: ProjectRequest):
    with db() as conn:
        try:
            renamed = projects.rename(conn, project_id, req.name)
        except ProjectError as e:
            raise HTTPException(400, str(e))
        if renamed is None:
            raise HTTPException(404, "Проект не найден: возможно, он удалён")
        return project_json(renamed)


@router.delete("/projects/{project_id}")
def delete_project(project_id: int):
    with db() as conn:
        if not projects.delete(conn, project_id):
            raise HTTPException(404, "Проект не найден: возможно, он уже удалён")
    return {"ok": True}
