"""Маршруты общего пространства: описание для каталога, кому пространство открыто, люди пространства.

Страницу «О пространстве» видит каждый, кому видно пространство; всё остальное здесь — только владельцы.
"""
import logging
import re

from fastapi import APIRouter, Depends, Request

from .. import config, llm
from ..errors import SpaceError
from ..rag import advisor, catalog
from ..storage import catalog as store
from ..storage import context, documents, people, spaces, users
from ..storage.connection import to_pgvector
from .auth import current_user
from .catalog import match_json
from .deps import db, owned_or_403, space_or_404
from .errors import ApiError
from .schemas import AboutRequest, AudienceRequest, DraftRequest, PersonRequest, RoleRequest, iso

log = logging.getLogger("sherpa.catalog")

router = APIRouter()

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def about_json(conn, space: dict) -> dict:
    about = spaces.about(conn, space["id"])
    used = catalog.usage(conn, [space["id"]]).get(space["id"])
    return {
        "description": about["description"],
        "examples": about["examples"],
        "audience": about["audience"],
        "about_by": about["about_by"],
        "about_at": iso(about["about_at"]),
        # Найдётся ли пространство по смыслу: вектор описания посчитан нынешней моделью эмбеддингов
        "by_meaning": about["by_meaning"],
        # Сколько документов добавлено после того, как описание сохранили: оно могло от них отстать
        "new_documents": spaces.documents_since(conn, space["id"], about["about_at"]) if about["description"] else 0,
        "owners": people.owners(conn, space["id"]),
        "people": used["people"] if used else 0,
        "questions": used["questions"] if used else 0,
        "days": config.POPULARITY_DAYS,
    }


def people_json(conn, space_id: int, user: dict) -> list[dict]:
    return [{**row, "added_at": iso(row["added_at"]), "me": row["user_id"] == user["id"]}
            for row in people.list_for_space(conn, space_id)]


@router.get("/spaces/{space_id}/about")
def space_about(space_id: int, user: dict = Depends(current_user)):
    """О пространстве: описание, примеры вопросов, владельцы. Видит каждый, кому пространство открыто."""
    with db() as conn:
        return about_json(conn, space_or_404(conn, space_id, user))


@router.get("/spaces/{space_id}/access")
def space_access(space_id: int, user: dict = Depends(current_user)):
    """Страница «Доступ»: описание, кому пространство открыто, люди пространства."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        return {**about_json(conn, current), "members": people_json(conn, space_id, user)}


@router.put("/spaces/{space_id}/about")
def save_about(space_id: int, req: AboutRequest, request: Request, user: dict = Depends(current_user)):
    """Сохраняет описание и примеры вопросов и считает вектор, по которому пространство находят по смыслу."""
    description = req.description.strip()
    examples = [e for e in (" ".join(e.split()) for e in req.examples) if e]
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        if not description and spaces.about(conn, space_id)["audience"] != "private":
            raise SpaceError("access.description_required")
    vector = None
    if description or examples:
        try:
            text = spaces.about_text(current["name"], description, examples)
            vector = to_pgvector(llm.embed(request.app.state.embedder, [text])[0])
        except Exception as e:   # описание сохраняется и без вектора: пространство найдётся по словам
            log.warning("description embedding failed: %s", e)
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        spaces.set_about(conn, space_id, description, examples, vector, user["id"])
        return about_json(conn, current)


@router.put("/spaces/{space_id}/audience")
def set_audience(space_id: int, req: AudienceRequest, user: dict = Depends(current_user)):
    """Открывает пространство всем или названным людям либо закрывает его. Открыть можно пространство с описанием и документами."""
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        if req.audience != "private":
            if not spaces.about(conn, space_id)["description"]:
                raise SpaceError("access.needs_description")
            if current["documents"] == 0:
                raise SpaceError("access.needs_documents")
        spaces.set_audience(conn, space_id, req.audience)
        return about_json(conn, current)


@router.post("/spaces/{space_id}/about/draft")
def draft_about(space_id: int, request: Request, req: DraftRequest | None = None, user: dict = Depends(current_user)):
    """Черновик описания от модели — по названиям и реквизитам документов и по словарю. Ничего не сохраняет.
    Описание уже есть — модель сверяет его с документами и дополняет, если оно их не покрывает:
    changed говорит, пришлось ли дополнять."""
    written = " ".join(req.description.split()) if req else ""
    examples = [e.strip() for e in req.examples if e.strip()] if req else []
    with db() as conn:
        current = owned_or_403(conn, space_id, user)
        docs = documents.list_for_space(conn, space_id)
        if not docs:
            raise SpaceError("draft.no_documents")
        terms, note = context.terms(conn, space_id), context.note(conn, space_id)
    try:
        llm = request.app.state.models.bound(current["llm_model"])
        if written:
            found = advisor.extend(llm, current["name"], req.description.strip(), examples, docs, terms, note)
        else:
            found = advisor.draft(llm, current["name"], docs, terms, note)
            found = {**found, "changed": True} if found else None
    except Exception as e:
        log.warning("description draft failed: %s", e)
        found = None
    if found is None:
        raise ApiError(502, "draft.failed")
    return found


@router.get("/spaces/{space_id}/search-check")
def search_check(space_id: int, request: Request, q: str = "", user: dict = Depends(current_user)):
    """Проверка описания: найдётся ли пространство по такому вопросу, на каком месте и по чему именно.
    Ищет так, как искал бы человек, которому открыты это пространство и пространства, открытые всем."""
    with db() as conn:
        owned_or_403(conn, space_id, user)
        found = catalog.search(conn, request.app.state.embedder, store.as_reader_of(space_id), q)
    at = next((i for i, item in enumerate(found) if item.space_id == space_id), None)
    return {"position": None if at is None else at + 1, "total": len(found),
            "match": None if at is None else match_json(found[at])}


@router.post("/spaces/{space_id}/people")
def add_person(space_id: int, req: PersonRequest, user: dict = Depends(current_user)):
    """Добавляет в пространство владельца или пользователя: найденного поиском людей либо по адресу почты."""
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if req.user_id is not None:
            who = users.get(conn, req.user_id)
            if who is None:
                raise ApiError(404, "people.not_found")
            people.add(conn, space_id, req.role, user["id"], user_id=who["id"])
        else:
            email = (req.email or "").strip().lower()
            if not EMAIL.match(email):
                raise SpaceError("people.bad_email")
            # Человек с таким адресом уже входил — добавляется сразу, без приглашения
            who = users.by_email(conn, email)
            people.add(conn, space_id, req.role, user["id"], user_id=who["id"] if who else None, email=email)
        return people_json(conn, space_id, user)


@router.patch("/spaces/{space_id}/people/{person_id}")
def change_role(space_id: int, person_id: int, req: RoleRequest, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if not people.set_role(conn, space_id, person_id, req.role):
            raise ApiError(404, "people.entry_not_found")
        return people_json(conn, space_id, user)


@router.delete("/spaces/{space_id}/people/{person_id}")
def remove_person(space_id: int, person_id: int, user: dict = Depends(current_user)):
    """Убирает человека из пространства. Владелец так же выходит из пространства сам — если он не последний."""
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if not people.remove(conn, space_id, person_id):
            raise ApiError(404, "people.entry_not_found")
        return people_json(conn, space_id, user)
