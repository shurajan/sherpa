"""Маршруты общего проекта: описание для каталога, кому проект открыт, люди проекта, вопросы без ответа.

Страницу «О проекте» видит каждый, кому виден проект; всё остальное здесь — только владельцы.
"""
import logging
import re

from fastapi import APIRouter, Depends, Request

from .. import config, llm
from ..errors import ProjectError
from ..rag import advisor, catalog
from ..storage import catalog as store
from ..storage import context, documents, people, projects, query_log, users
from ..storage.connection import to_pgvector
from .auth import current_user
from .catalog import match_json
from .deps import db, owned_or_403, project_or_404
from .errors import ApiError
from .schemas import AboutRequest, AudienceRequest, PersonRequest, ResolveRequest, RoleRequest, iso

log = logging.getLogger("sherpa.catalog")

router = APIRouter()

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def about_json(conn, project: dict) -> dict:
    about = projects.about(conn, project["id"])
    used = catalog.usage(conn, [project["id"]]).get(project["id"])
    return {
        "description": about["description"],
        "examples": about["examples"],
        "audience": about["audience"],
        "about_by": about["about_by"],
        "about_at": iso(about["about_at"]),
        # Найдётся ли проект по смыслу: вектор описания посчитан нынешней моделью эмбеддингов
        "by_meaning": about["by_meaning"],
        "owners": people.owners(conn, project["id"]),
        "people": used["people"] if used else 0,
        "questions": used["questions"] if used else 0,
        "days": config.POPULARITY_DAYS,
    }


def people_json(conn, project_id: int, user: dict) -> list[dict]:
    return [{**row, "added_at": iso(row["added_at"]), "me": row["user_id"] == user["id"]}
            for row in people.list_for_project(conn, project_id)]


@router.get("/projects/{project_id}/about")
def project_about(project_id: int, user: dict = Depends(current_user)):
    """О проекте: описание, примеры вопросов, владельцы. Видит каждый, кому проект открыт."""
    with db() as conn:
        return about_json(conn, project_or_404(conn, project_id, user))


@router.get("/projects/{project_id}/access")
def project_access(project_id: int, user: dict = Depends(current_user)):
    """Страница «Доступ»: описание, кому проект открыт, люди проекта."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        return {**about_json(conn, current), "members": people_json(conn, project_id, user)}


@router.put("/projects/{project_id}/about")
def save_about(project_id: int, req: AboutRequest, request: Request, user: dict = Depends(current_user)):
    """Сохраняет описание и примеры вопросов и считает вектор, по которому проект находят по смыслу."""
    description = req.description.strip()
    examples = [e for e in (" ".join(e.split()) for e in req.examples) if e]
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        if not description and projects.about(conn, project_id)["audience"] != "private":
            raise ProjectError("access.description_required")
    vector = None
    if description or examples:
        try:
            text = projects.about_text(current["name"], description, examples)
            vector = to_pgvector(llm.embed(request.app.state.embedder, [text])[0])
        except Exception as e:   # описание сохраняется и без вектора: проект найдётся по словам
            log.warning("description embedding failed: %s", e)
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        projects.set_about(conn, project_id, description, examples, vector, user["id"])
        return about_json(conn, current)


@router.put("/projects/{project_id}/audience")
def set_audience(project_id: int, req: AudienceRequest, user: dict = Depends(current_user)):
    """Открывает проект всем или названным людям либо закрывает его. Открыть можно проект с описанием и документами."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        if req.audience != "private":
            if not projects.about(conn, project_id)["description"]:
                raise ProjectError("access.needs_description")
            if current["documents"] == 0:
                raise ProjectError("access.needs_documents")
        projects.set_audience(conn, project_id, req.audience)
        return about_json(conn, current)


@router.post("/projects/{project_id}/about/draft")
def draft_about(project_id: int, request: Request, user: dict = Depends(current_user)):
    """Черновик описания от модели — по названиям и реквизитам документов и по словарю. Ничего не сохраняет."""
    with db() as conn:
        current = owned_or_403(conn, project_id, user)
        docs = documents.list_for_project(conn, project_id)
        if not docs:
            raise ProjectError("draft.no_documents")
        terms, note = context.terms(conn, project_id), context.note(conn, project_id)
    try:
        found = advisor.draft(request.app.state.models.bound(current["llm_model"]), current["name"], docs, terms, note)
    except Exception as e:
        log.warning("description draft failed: %s", e)
        found = None
    if found is None:
        raise ApiError(502, "draft.failed")
    return found


@router.get("/projects/{project_id}/search-check")
def search_check(project_id: int, request: Request, q: str = "", user: dict = Depends(current_user)):
    """Проверка описания: найдётся ли проект по такому вопросу, на каком месте и по чему именно.
    Ищет так, как искал бы человек, которому открыты этот проект и проекты, открытые всем."""
    with db() as conn:
        owned_or_403(conn, project_id, user)
        found = catalog.search(conn, request.app.state.embedder, store.as_reader_of(project_id), q)
    at = next((i for i, item in enumerate(found) if item.project_id == project_id), None)
    return {"position": None if at is None else at + 1, "total": len(found),
            "match": None if at is None else match_json(found[at])}


@router.post("/projects/{project_id}/people")
def add_person(project_id: int, req: PersonRequest, user: dict = Depends(current_user)):
    """Добавляет в проект владельца или пользователя: найденного поиском людей либо по адресу почты."""
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if req.user_id is not None:
            who = users.get(conn, req.user_id)
            if who is None:
                raise ApiError(404, "people.not_found")
            people.add(conn, project_id, req.role, user["id"], user_id=who["id"])
        else:
            email = (req.email or "").strip().lower()
            if not EMAIL.match(email):
                raise ProjectError("people.bad_email")
            # Человек с таким адресом уже входил — добавляется сразу, без приглашения
            who = users.by_email(conn, email)
            people.add(conn, project_id, req.role, user["id"], user_id=who["id"] if who else None, email=email)
        return people_json(conn, project_id, user)


@router.patch("/projects/{project_id}/people/{person_id}")
def change_role(project_id: int, person_id: int, req: RoleRequest, user: dict = Depends(current_user)):
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if not people.set_role(conn, project_id, person_id, req.role):
            raise ApiError(404, "people.entry_not_found")
        return people_json(conn, project_id, user)


@router.delete("/projects/{project_id}/people/{person_id}")
def remove_person(project_id: int, person_id: int, user: dict = Depends(current_user)):
    """Убирает человека из проекта. Владелец так же выходит из проекта сам — если он не последний."""
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if not people.remove(conn, project_id, person_id):
            raise ApiError(404, "people.entry_not_found")
        return people_json(conn, project_id, user)


def unanswered_json(row: dict) -> dict:
    """Вопрос, который человек передал владельцам: что спросил, что им написал, что ответила модель
    и на что она сослалась.
    Текст источников не нужен: документы проекта владельцу открыты и так."""
    sources = [{key: s.get(key) for key in ("id", "title", "doc_type", "number", "edition_date", "path")}
               for s in row["sources"] or []]
    name, email = row.pop("asker_name"), row.pop("asker_email")
    # Кто спросил: вопрос бывает проще выяснить разговором. None — человека в Sherpa уже нет
    asker = {"name": name, "email": email} if name is not None else None
    return {**row, "created_at": iso(row["created_at"]), "answer": row["answer"] or "", "sources": sources,
            "asker": asker}


@router.get("/unanswered")
def unanswered(user: dict = Depends(current_user)):
    """Вопросы без ответа по всем проектам, где человек владелец, сначала ранние, с именем и почтой спросившего.
    Проектов без права владельца в списке нет: у того, кто ничем не владеет, он пуст."""
    with db() as conn:
        return [unanswered_json(row) for row in query_log.unanswered(conn, user["id"])]


@router.post("/projects/{project_id}/unanswered/{log_id}/resolve")
def resolve(project_id: int, log_id: int, req: ResolveRequest, user: dict = Depends(current_user)):
    """Закрывает вопрос: разобран или оставлен без ответа. Из списка он уходит у всех владельцев."""
    with db() as conn:
        owned_or_403(conn, project_id, user)
        if not query_log.resolve(conn, project_id, log_id, user["id"], req.resolution):
            raise ApiError(404, "unanswered.not_found")
    return {"ok": True}
