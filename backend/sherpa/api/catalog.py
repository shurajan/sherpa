"""Маршруты каталога: проекты, которые пользователь видит, поиск проекта по вопросу, совет модели, поиск людей."""
import logging

from fastapi import APIRouter, Depends, Request

from .. import config
from ..rag import advisor, catalog
from ..storage import catalog as store
from ..storage import projects, users
from .auth import current_user
from .deps import db
from .schemas import AdviceRequest, iso

log = logging.getLogger("sherpa.catalog")

router = APIRouter()


def match_json(found: catalog.Found) -> dict:
    """Почему проект подошёл запросу: по описанию, по документам или по тому и другому."""
    return {
        "about": found.about > 0,
        "documents": found.documents > 0,
        "snippet": found.snippet,
        "parts": found.parts,
        "chunks": found.chunks,
    }


def card_json(card: dict, usage: dict | None, found: catalog.Found | None = None) -> dict:
    """Карточка проекта в каталоге. people и questions — кто спрашивал за последние дни, кроме владельцев."""
    return {
        "id": card["id"],
        "name": card["name"],
        "description": card["description"],
        "examples": projects.split_examples(card["examples"]),
        "audience": card["audience"],
        "role": card["role"],
        "owners": card["owners"],
        "documents": card["documents"],
        "docs_changed_at": iso(card["docs_changed_at"]),
        "created_at": iso(card["created_at"]),
        "asked_at": iso(card["asked_at"]),
        "people": usage["people"] if usage else 0,
        "questions": usage["questions"] if usage else 0,
        "match": match_json(found) if found else None,
    }


@router.get("/catalog")
def list_catalog(request: Request, q: str = "", user: dict = Depends(current_user)):
    """Каталог. Без запроса — все видимые проекты, самые популярные первыми; с запросом — подходящие
    вопросу, лучшие первыми: популярность на этот порядок не влияет."""
    scope = store.visible_to(user["id"])
    query = " ".join(q.split())[:1000]
    with db() as conn:
        if query:
            found = catalog.search(conn, request.app.state.embedder, scope, query)
            cards = {c["id"]: c for c in store.cards(conn, user["id"], scope, [f.project_id for f in found])}
            usage = catalog.usage(conn, list(cards))
            return {"query": query, "days": config.POPULARITY_DAYS, "projects": [
                card_json(cards[f.project_id], usage.get(f.project_id), f) for f in found if f.project_id in cards
            ]}
        cards = store.cards(conn, user["id"], scope)
        usage = catalog.usage(conn, [c["id"] for c in cards])
    # При равной популярности выше проект, документы которого обновлены позже
    cards.sort(key=lambda c: (c["docs_changed_at"] or c["created_at"]), reverse=True)
    cards.sort(key=lambda c: usage.get(c["id"], {}).get("score", 0.0), reverse=True)
    return {"query": "", "days": config.POPULARITY_DAYS,
            "projects": [card_json(c, usage.get(c["id"])) for c in cards]}


@router.post("/catalog/advice")
def advice(req: AdviceRequest, request: Request, user: dict = Depends(current_user)):
    """Совет модели: в каком проекте задать вопрос. Совета нет — каталог остаётся со списком."""
    question = " ".join(req.question.split())
    if not config.CATALOG_ADVICE or not question:
        return {"advice": None}
    scope = store.visible_to(user["id"])
    with db() as conn:
        try:
            found = advisor.advise(conn, request.app.state.models.bound(), request.app.state.embedder, user["id"], scope,
                                   question)
        except Exception as e:   # модель недоступна или не уложилась во время: список проектов уже на экране
            log.warning("catalog advice failed: %s", e)
            conn.rollback()
            return {"advice": None}
        if found is None:
            return {"advice": None}
        name = None
        if found.project_id is not None:
            current = projects.get(conn, found.project_id, user["id"])
            if current is None:
                return {"advice": None}
            name = current["name"]
    return {"advice": {"project_id": found.project_id, "name": name, "text": found.reason,
                       "question": found.question}}


@router.get("/people")
def find_people(q: str = "", user: dict = Depends(current_user)):
    """Люди, которые уже входили в Sherpa: по началу имени или адреса почты. Не больше восьми, без перелистывания."""
    with db() as conn:
        return users.search(conn, q)
