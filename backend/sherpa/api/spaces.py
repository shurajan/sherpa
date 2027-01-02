"""Маршруты пространств: список видимых, создание, переименование, удаление. Менять пространство может владелец."""
from fastapi import APIRouter, Depends, Request

from ..storage import spaces
from .auth import current_user
from .deps import db, owned_or_403
from .errors import ApiError
from .schemas import SpaceRequest, space_json

router = APIRouter()


@router.get("/spaces")
def list_spaces(request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        return [space_json(p, request.app.state.models) for p in spaces.list_for(conn, user["id"])]


@router.post("/spaces")
def create_space(req: SpaceRequest, request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        return space_json(spaces.create(conn, req.name, user["id"]), request.app.state.models)


@router.patch("/spaces/{space_id}")
def rename_space(space_id: int, req: SpaceRequest, request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        renamed = spaces.rename(conn, space_id, req.name, user["id"])
        if renamed is None:
            raise ApiError(404, "space.not_found")
        return space_json(renamed, request.app.state.models)


@router.delete("/spaces/{space_id}")
def delete_space(space_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if not spaces.delete(conn, space_id, user["id"]):
            raise ApiError(404, "space.already_deleted")
    return {"ok": True}
