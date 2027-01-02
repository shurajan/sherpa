"""Маршруты каталога: пространства, которые пользователь видит, поиск пространства по вопросу, совет модели, поиск людей."""
import logging

from fastapi import APIRouter, Depends, Request

from .. import config
from ..rag import advisor, catalog
from ..storage import catalog as store
from ..storage import spaces, users
from .auth import current_user
from .deps import db
from .schemas import AdviceRequest, iso

log = logging.getLogger("sherpa.catalog")

router = APIRouter()


def match_json(found: catalog.Found) -> dict:
    """Почему пространство подошло запросу: по описанию, по документам или по тому и другому."""
    return {
        "about": found.about > 0,
        "documents": found.documents > 0,
        "snippet": found.snippet,
        "parts": found.parts,
        "chunks": found.chunks,
    }


def card_json(card: dict, usage: dict | None, found: catalog.Found | None = None) -> dict:
    """Карточка пространства в каталоге. people и questions — кто спрашивал за последние дни, кроме владельцев."""
    return {
        "id": card["id"],
        "name": card["name"],
        "description": card["description"],
        "examples": spaces.split_examples(card["examples"]),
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
    """Каталог. Без запроса — все видимые пространства, самые популярные первыми; с запросом — подходящие
    вопросу, лучшие первыми: популярность на этот порядок не влияет."""
    scope = store.visible_to(user["id"])
    query = " ".join(q.split())[:1000]
    with db() as conn:
        if query:
            found = catalog.search(conn, request.app.state.embedder, scope, query)
            cards = {c["id"]: c for c in store.cards(conn, user["id"], scope, [f.space_id for f in found])}
            usage = catalog.usage(conn, list(cards))
            return {"query": query, "days": config.POPULARITY_DAYS, "spaces": [
                card_json(cards[f.space_id], usage.get(f.space_id), f) for f in found if f.space_id in cards
            ]}
        cards = store.cards(conn, user["id"], scope)
        usage = catalog.usage(conn, [c["id"] for c in cards])
    # При равной популярности выше пространство, документы которого обновлены позже
    cards.sort(key=lambda c: (c["docs_changed_at"] or c["created_at"]), reverse=True)
    cards.sort(key=lambda c: usage.get(c["id"], {}).get("score", 0.0), reverse=True)
    return {"query": "", "days": config.POPULARITY_DAYS,
            "spaces": [card_json(c, usage.get(c["id"])) for c in cards]}


@router.post("/catalog/advice")
def advice(req: AdviceRequest, request: Request, user: dict = Depends(current_user)):
    """Совет модели: в каком пространстве задать вопрос. Совета нет — каталог остаётся со списком."""
    question = " ".join(req.question.split())
    if not config.CATALOG_ADVICE or not question:
        return {"advice": None}
    scope = store.visible_to(user["id"])
    with db() as conn:
        try:
            found = advisor.advise(conn, request.app.state.models.bound(), request.app.state.embedder, user["id"], scope,
                                   question)
        except Exception as e:   # модель недоступна или не уложилась во время: список пространств уже на экране
            log.warning("catalog advice failed: %s", e)
            conn.rollback()
            return {"advice": None}
        if found is None:
            return {"advice": None}
        name = None
        if found.space_id is not None:
            current = spaces.get(conn, found.space_id, user["id"])
            if current is None:
                return {"advice": None}
            name = current["name"]
    return {"advice": {"space_id": found.space_id, "name": name, "text": found.reason,
                       "question": found.question}}


@router.get("/people")
def find_people(q: str = "", user: dict = Depends(current_user)):
    """Люди, которые уже входили в Sherpa: по началу имени или адреса почты. Не больше восьми, без перелистывания."""
    with db() as conn:
        return users.search(conn, q)
