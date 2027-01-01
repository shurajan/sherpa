"""Маршруты диалогов: список диалогов проекта, сохранённый диалог, переименование, удаление.
Открытие сохранённого диалога снимает с него отметку о новом разъяснении владельца.

Новый диалог создаёт первый вопрос (api.chat): отдельного маршрута создания нет.
"""
from fastapi import APIRouter, Depends, Request

from ..rag import search
from ..storage import conversations
from .auth import current_user
from .deps import db, project_or_404
from .errors import ApiError
from .schemas import ConversationRequest, conversation_json, turn_json

router = APIRouter()

def not_found() -> ApiError:
    return ApiError(404, "conversation.not_found")


@router.get("/projects/{project_id}/conversations")
def list_conversations(project_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        project_or_404(conn, project_id, user)
        return [conversation_json(c) for c in conversations.list_for_project(conn, project_id, user["id"])]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, request: Request, user: dict = Depends(current_user)):
    with db() as conn:
        found = conversations.get(conn, conversation_id, user["id"])
        if found is None:
            raise not_found()
        turns = conversations.turns(conn, conversation_id)
        cited = [s["id"] for turn in turns for s in turn["sources"] or []]
        alive = search.existing_ids(conn, found["project_id"], cited)
        # Диалог открыт автором: отметка о новом разъяснении владельца снимается
        conversations.mark_seen(conn, conversation_id)
        return {**conversation_json(found), "unread": False,
                "turns": [turn_json(t, alive, request.app.state.models) for t in turns]}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, req: ConversationRequest, user: dict = Depends(current_user)):
    with db() as conn:
        renamed = conversations.rename(conn, conversation_id, req.title, user["id"])
        if renamed is None:
            raise not_found()
        return conversation_json(renamed)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        if not conversations.delete(conn, conversation_id, user["id"]):
            raise not_found()
    return {"ok": True}
