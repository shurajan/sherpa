"""Маршруты вопросов владельцам пространства.

Вопрос владельцу — отдельное сообщение: человек пишет его рядом с чатом и там же получает ответ.
Спрашивает тот, кто пространство видит, но не владеет им; очередь вопросов видят владельцы.
Ответ владельца — запись знаний пространства, поэтому «Ответить» и набросок лежат в api/answers.py.
"""
import logging

from fastapi import APIRouter, Depends, Request

from ..rag import advisor
from ..storage import conversations, questions
from .auth import current_user
from .deps import db, owned_or_403, space_or_404
from .errors import ApiError
from .schemas import QuestionContextRequest, QuestionRequest, iso

log = logging.getLogger("sherpa.questions")

router = APIRouter()


def asker_space(conn, space_id: int, user: dict) -> dict:
    """Пространство, владельцев которого человек может спросить: он его видит и сам им не владеет.
    Владельцу спрашивать некого."""
    current = space_or_404(conn, space_id, user)
    if current["role"] == "owner":
        raise ApiError(403, "questions.owner")
    return current


def question_json(row: dict) -> dict:
    """Вопрос глазами спросившего: что он написал, чем кончилось и ответ владельца в нынешнем виде."""
    answer = None
    if row["state"] == "answered":
        answer = {"text": row["answer"], "by": row["answer_by"], "at": iso(row["answer_at"])}
    return {"id": row["id"], "space_id": row["space_id"], "question": row["question"], "context": row["context"],
            "created_at": iso(row["created_at"]), "state": row["state"], "unread": row["unread"], "answer": answer}


@router.post("/spaces/{space_id}/questions/context")
def question_context(space_id: int, req: QuestionContextRequest, request: Request,
                     user: dict = Depends(current_user)):
    """Краткое содержание диалога для вопроса владельцу: человек увидит его в форме и поправит.
    Диалога нет или он пуст — содержание пустое, и модель не вызывается. Ничего не сохраняет."""
    with db() as conn:
        current = asker_space(conn, space_id, user)
        turns = []
        if req.conversation_id is not None:
            found = conversations.get(conn, req.conversation_id, user["id"])
            if found is None or found["space_id"] != space_id:
                raise ApiError(404, "conversation.not_found")
            turns = conversations.turns(conn, req.conversation_id, last=advisor.SUMMARY_TURNS)
    if not turns:
        return {"context": ""}
    try:
        summary = advisor.summarize(request.app.state.models.bound(current["llm_model"]), turns)
    except Exception as e:
        log.warning("dialog summary failed: %s", e)
        summary = None
    if summary is None:
        raise ApiError(502, "questions.context_failed")
    return {"context": summary}


@router.post("/spaces/{space_id}/questions")
def ask_owners(space_id: int, req: QuestionRequest, user: dict = Depends(current_user)):
    """Человек задаёт вопрос владельцам пространства. Владельцы увидят вопрос, контекст и его имя — и ничего больше."""
    with db() as conn:
        asker_space(conn, space_id, user)
        return question_json(questions.create(conn, space_id, user["id"], req.question, req.context))


@router.get("/spaces/{space_id}/questions")
def my_questions(space_id: int, user: dict = Depends(current_user)):
    """Вопросы человека владельцам этого пространства, сначала поздние. Чужих вопросов здесь нет."""
    with db() as conn:
        space_or_404(conn, space_id, user)
        return [question_json(row) for row in questions.list_mine(conn, space_id, user["id"])]


@router.post("/questions/{question_id}/seen")
def question_seen(question_id: int, user: dict = Depends(current_user)):
    """Спросивший открыл свой вопрос: отметка о том, что его закрыли, снимается."""
    with db() as conn:
        if not questions.mark_seen(conn, question_id, user["id"]):
            raise ApiError(404, "questions.not_found")
    return {"ok": True}


def unanswered_json(row: dict) -> dict:
    """Вопрос в очереди владельца: что спросили, контекст от спросившего и кто спросил."""
    # Кто спросил: вопрос бывает проще выяснить разговором
    asker = {"name": row.pop("asker_name"), "email": row.pop("asker_email")}
    return {**row, "created_at": iso(row["created_at"]), "asker": asker}


@router.get("/unanswered")
def unanswered(user: dict = Depends(current_user)):
    """Открытые вопросы по всем пространствам, где человек владелец, сначала ранние, с именем и почтой спросившего.
    Пространств без права владельца в списке нет: у того, кто ничем не владеет, он пуст."""
    with db() as conn:
        return [unanswered_json(row) for row in questions.for_owner(conn, user["id"])]


@router.post("/spaces/{space_id}/unanswered/{question_id}/dismiss")
def dismiss(space_id: int, question_id: int, user: dict = Depends(current_user)):
    """Закрывает вопрос без ответа. Из списка он уходит у всех владельцев; спросивший видит, что вопрос закрыт."""
    with db() as conn:
        owned_or_403(conn, space_id, user)
        if not questions.resolve(conn, space_id, question_id, user["id"], "dismissed"):
            raise ApiError(404, "unanswered.not_found")
    return {"ok": True}
